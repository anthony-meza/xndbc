"""Get NDBC observations from many files as one dataset.

A request travels like this. ``observations()`` lists the files to get, one row
per file. Each file is downloaded and turned into a dataset (``ndbc_files.py``).
The datasets are then joined along time for each station, and the stations are
stacked.
"""

import warnings
from datetime import UTC, datetime
from functools import cache

import numpy as np
import pandas as pd
import xarray as xr
from tqdm.contrib.concurrent import thread_map

from . import ndbc_files
from .ndbc_files import read_observations
from .settings import NDBC
from .stations import as_station_ids, read_station_table

# Errors that mean "this file could not be used": network trouble, a missing
# file, a damaged download, or text that is not NDBC observations
UNUSABLE_FILE_ERRORS = (OSError, EOFError, ValueError)


class RetrievalError(RuntimeError):
    """Raised when no requested file could be read, or any could not under ``errors="raise"``.

    Attributes
    ----------
    report : pandas.DataFrame
        One row per requested file, as returned by ``ds.ndbc.report()``.
    """

    def __init__(self, message, report):
        super().__init__(message)
        self.report = report


def list_data_types() -> pd.DataFrame:
    """List the data types xndbc can read.

    The list comes from ``ndbc.yaml``, which is part of the package,
    so no download is needed. NDBC publishes some data types xndbc does not read.

    Returns
    -------
    pandas.DataFrame
        One row per data type, with its ``description`` and whether NDBC publishes
        ``historical`` and ``realtime`` files of it.

    Examples
    --------
    >>> list_data_types()
    """
    df = pd.DataFrame(NDBC["data_types"]).T
    df.index.name = "data_type"
    df["historical"] = df["file_letter"].notna()
    df["realtime"] = df["realtime_ending"].notna()

    return df[["description", "historical", "realtime"]]


@cache
def _list_files(data_type: str, mode: str) -> pd.DataFrame:
    """List the files NDBC has for one data type.

    Parameters
    ----------
    data_type : str
        Data type from ``list_data_types()``.
    mode : {"historical", "realtime"}
        Which of NDBC's two kinds of file to list, as in ``observations()``.

    Returns
    -------
    pandas.DataFrame
        One row per file with ``station_id`` and ``url``. Historical files also
        have a ``year``.
    """
    details = NDBC["data_types"][data_type]
    needed = {"historical": "file_letter", "realtime": "realtime_ending"}

    if needed[mode] not in details:
        raise ValueError(f"NDBC has no {mode} {data_type!r} files. See list_data_types().")

    if mode == "historical":
        folder = f"{NDBC['addresses']['historical']}/{data_type}/"
        ending = ".txt.gz"
    else:
        folder = f"{NDBC['addresses']['realtime']}/"
        ending = "." + details["realtime_ending"]

    # The folder is a web page, with each file name between quotes
    names = pd.Series(ndbc_files.download_text(folder).split('"'))
    names = names[names.str.endswith(ending)]
    df = pd.DataFrame({"station_id": names.str.removesuffix(ending), "url": folder + names})

    if mode == "historical":
        # Cut each name at the data type's letter: 44013h2020 becomes 44013 and 2020
        pieces = df["station_id"].str.rsplit(details["file_letter"], n=1, expand=True)
        df[["station_id", "year"]] = pieces

        # Some years of wave data have a second file, marked b: 41002w2007 and 41002wb2007
        df["year"] = df["year"].str.removeprefix("b").astype(int)

    df["station_id"] = df["station_id"].str.lower()

    return df


def _download_one_file(file) -> dict:
    """Download one file and read it.

    Parameters
    ----------
    file : row of the table of requested files
        Has ``url`` ("" when NDBC lists no such file), ``data_type``, ``mode``
        ("historical" or "realtime") and ``resample``.

    Returns
    -------
    dict
        ``status`` ("success", "no link" or "failed"), ``error`` (the reason, or "") and
        ``ds`` (the dataset, or None).
    """
    if not file.url:
        return {"status": "no link", "error": "No NDBC link found", "ds": None}

    try:
        text = ndbc_files.download_text(file.url)
        ds = read_observations(
            text, data_type=file.data_type, mode=file.mode, resample=file.resample
        )

    except UNUSABLE_FILE_ERRORS as error:
        return {"status": "failed", "error": f"{type(error).__name__}: {error}", "ds": None}

    # Note the file each time came from
    links = np.full(ds.sizes["time"], file.url, dtype=object)
    ds = ds.assign_coords(data_link=("time", links))

    return {"status": "success", "error": "", "ds": ds}


def _describe_missing(report) -> str:
    """Say which stations, years and files are missing.

    Parameters
    ----------
    report : pandas.DataFrame
        One row per requested file with ``station_id``, ``url``, ``status``, ``error``
        and, for historical files, ``year``.

    Returns
    -------
    str
        One line for each kind of problem, or "" when every file was read.
    """
    no_link = report["status"] == "no link"
    failed = report[report["status"] == "failed"]
    lines = []

    # Stations with no link at all, and stations missing only some years
    empty = no_link.groupby(report["station_id"]).all()
    some_years = report[no_link & ~report["station_id"].map(empty)]

    if empty.any():
        lines.append(f"No NDBC link found for {empty.sum()} of {len(empty)} stations.")

    if len(some_years):
        missing = some_years["station_id"] + " in " + some_years["year"].astype(str)
        lines.append(f"No NDBC link found for {', '.join(missing)}.")

    if len(failed):
        lines.append(f"{len(failed)} of {len(report)} files could not be read:")
        lines.append(failed[["url", "error"]].to_string(index=False, header=False, max_rows=10))

    return "\n".join(lines)


def _download_files(files, errors, progress, max_workers) -> tuple[xr.Dataset, pd.DataFrame]:
    """Download and read every requested file, then join them into one dataset.

    Parameters
    ----------
    files : pandas.DataFrame
        One row per file with ``station_id``, ``url`` ("" when NDBC lists no
        such file), ``data_type`` and ``mode`` ("historical" or
        "realtime"). Historical requests also have ``year``.
    errors : {"warn", "raise"}
        ``"warn"`` returns the files that were read and warns about the rest.
        ``"raise"`` raises unless every file was read.
    progress : bool
        Show a progress bar.
    max_workers : int
        Number of files to download at the same time.

    Returns
    -------
    ds : xarray.Dataset
        Dataset by ``station_id`` and ``time``, with station positions and
        names as coordinates.
    report : pandas.DataFrame
        What happened to each file, one row per file.

    Raises
    ------
    RetrievalError
        If no file could be read, or any could not under ``errors="raise"``.
    """
    # Download the files side by side. Results come back in the order requested.
    results = thread_map(
        _download_one_file,
        files.itertuples(index=False),
        total=len(files),
        max_workers=max_workers,
        desc="Downloading files",
        disable=not progress,
    )

    # Put each file's dataset and error beside its address
    files = files.join(pd.DataFrame(results))
    report = files.drop(columns="ds")
    read = files[files["status"] == "success"]

    # Say what is missing
    missing = _describe_missing(report)
    if missing and (errors == "raise" or read.empty):
        raise RetrievalError(missing, report)
    if missing:
        warnings.warn(f"{missing}\nSee ds.ndbc.report().", UserWarning, stacklevel=3)

    # Join each station's files along time. Where two files hold the same
    # time, the earlier file is kept.
    per_station = []

    for station, datasets in read.groupby("station_id", sort=False)["ds"]:
        ds = xr.concat(list(datasets), dim="time", join="outer")
        ds = ds.drop_duplicates(dim="time", keep="first").sortby("time")
        per_station.append(ds.expand_dims(station_id=[station]))

    # Stack the stations. A station has no link at times when only others reported.
    ds = xr.concat(
        per_station, dim="station_id", join="outer", coords=["data_link"],
        fill_value={"data_link": ""},
    )
    ds = ds.assign_coords(data_found=ds.data_link != "")

    # Add positions and names. A station NDBC's table does not list gets NaN and "".
    station_table = read_station_table()
    blank_text = dict.fromkeys(station_table.data_vars, "")
    station_table = station_table.reindex(station_id=ds.station_id, fill_value=blank_text)
    ds = ds.assign_coords(station_table.drop_vars("station_id").variables)

    ds.attrs = {
        "source": "NOAA National Data Buoy Center",
        "retrieved_at": datetime.now(UTC).isoformat(),
    }

    return ds, report


def observations(
    stations, *, data_type, start_time=None, end_time=None, mode="historical",
    resample=None, errors="warn", progress=True, max_workers=6,
) -> xr.Dataset:
    """Get one type of NDBC observations between two times.

    Parameters
    ----------
    stations : str, list of str, xarray.DataArray or xarray.Dataset
        Station ID or IDs, or a dataset from ``stations()``.
    data_type : str
        Data type from ``list_data_types()``, such as ``"stdmet"`` for standard
        meteorological data or ``"adcp"`` for ocean currents.
    start_time : str
        First time wanted, such as ``"2019-06-15"`` or ``"2019"``.
    end_time : str
        Last time wanted. ``"2020"`` includes all of 2020.
    mode : {"historical", "realtime"}
        ``"historical"`` reads NDBC's yearly files, and needs both times.
        ``"realtime"`` reads about the last 45 days, which have had less quality
        control. Without times it returns everything NDBC has.
    resample : str, optional
        Interval such as ``"1h"`` or ``"1D"``, to get less data. Keeps the first value
        of each variable in each interval, and does not average. None keeps every
        observation.
    errors : {"warn", "raise"}
        ``"warn"`` returns the files that were read and warns about the
        rest. ``"raise"`` raises unless every file was read.
    progress : bool
        Show a progress bar.
    max_workers : int
        Number of files to download at the same time.

    Returns
    -------
    xarray.Dataset
        Dataset by ``station_id`` and ``time`` (UTC) at the original sampling
        times. Spectra add ``frequency`` and ADCP data add ``depth_bin``.
        Stations share one time axis, so a station has NaN at times when only
        other stations reported. The coordinate ``data_found`` is True where
        NDBC has observations for that station and time, and ``data_link`` is
        the file they came from. ``ds.ndbc.report()`` lists what happened to each
        file. Historical files are downloaded once and kept on disk.
        Missing values are kept as NaN. They are common, because sensors report at
        different times: waves are usually measured less often than wind.
        ``ds.WVHT.dropna("time")`` leaves them out.

    Examples
    --------
    >>> ds = observations("44013", data_type="stdmet", start_time="2020-06", end_time="2020-08")
    >>> ds.WTMP.resample(time="D").mean()
    >>> observations("44013", data_type="stdmet", mode="realtime").WVHT.plot()
    """
    if mode == "historical" and (start_time is None or end_time is None):
        raise ValueError("Historical observations need a start_time and an end_time")

    files = pd.DataFrame({"station_id": as_station_ids(stations)})

    # Historical files come one per year
    if mode == "historical":
        first_year = pd.Timestamp(str(start_time)).year
        last_year = pd.Timestamp(str(end_time)).year
        years = pd.DataFrame({"year": range(first_year, last_year + 1)})
        files = files.merge(years, how="cross")

    # Look up each file's address. A file NDBC does not list gets an empty url.
    files = files.merge(_list_files(data_type, mode), how="left")
    files["url"] = files["url"].fillna("")
    files["data_type"] = data_type
    files["mode"] = mode
    files["resample"] = resample

    ds, report = _download_files(
        files, errors=errors, progress=progress, max_workers=max_workers
    )

    # Keep the times asked for
    start, end = [None if t is None else str(t) for t in (start_time, end_time)]

    ds = ds.sel(time=slice(start, end))
    ds.ndbc.files = report

    return ds
