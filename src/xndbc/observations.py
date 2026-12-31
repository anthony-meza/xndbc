"""Get NDBC observations from many files as one dataset.

A request travels like this. ``historical()`` or ``realtime()`` lists the files
to get, one row per file. Each file is downloaded and turned into
a dataset (``ndbc_files.py``). The datasets are then joined
along time for each station, and the stations are stacked.
"""

import warnings
from datetime import UTC, datetime
from functools import cache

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


def list_data_types() -> xr.Dataset:
    """List the data types xndbc can read.

    The list comes from ``ndbc.yaml``, which is part of the package,
    so no download is needed. NDBC publishes some data types xndbc does not read.

    Returns
    -------
    xarray.Dataset
        Dataset by ``data_type`` with a ``description`` and the flags ``historical``
        and ``realtime``, which say whether NDBC publishes such files.

    Examples
    --------
    >>> list_data_types().description.sel(data_type="swden").item()
    'Spectral wave density'
    """
    df = pd.DataFrame.from_dict(NDBC["data_types"], orient="index")
    df.index.name = "data_type"
    df["historical"] = df["historical_letter"].notna()
    df["realtime"] = df["realtime_extension"].notna()

    return df[["description", "historical", "realtime"]].to_xarray()


@cache
def list_historical_files(data_type: str) -> pd.DataFrame:
    """List NDBC's historical files for one data type.

    Parameters
    ----------
    data_type : str
        Data type from ``list_data_types()`` that has historical files.

    Returns
    -------
    pandas.DataFrame
        One row per file with ``file_name``, ``station_id``, ``year`` and ``url``.

    Examples
    --------
    >>> files = list_historical_files("stdmet")
    >>> files[files.station_id == "44013"].year
    """
    folder = f"{NDBC['addresses']['historical']}/{data_type}/"
    letter = NDBC["data_types"][data_type]["historical_letter"]

    # The folder is a web page, with each file name between quotes
    names = pd.Series(ndbc_files.download_text(folder).split('"'))
    df = pd.DataFrame({"file_name": names[names.str.endswith(".txt.gz")]})

    # Cut each name at the data type's letter: 44013h2020 becomes 44013 and 2020
    name = df["file_name"].str.removesuffix(".txt.gz")
    df[["station_id", "year"]] = name.str.rsplit(letter, n=1, expand=True)
    df["station_id"] = df["station_id"].str.lower()

    # Some years of wave data have a second file, marked b: 41002w2007 and 41002wb2007
    df["year"] = df["year"].str.removeprefix("b").astype(int)
    df["url"] = folder + df["file_name"]

    return df


def historical(
    stations, *, start_time, end_time, data_type="stdmet", errors="warn", progress=True,
    max_workers=6,
) -> xr.Dataset:
    """Get historical observations between two times.

    Parameters
    ----------
    stations : str, list of str, xarray.DataArray or xarray.Dataset
        Station ID or IDs, or a dataset from ``stations()``.
    start_time : str
        First time wanted, such as ``"2019-06-15"`` or ``"2019"``.
    end_time : str
        Last time wanted. ``"2020"`` includes all of 2020.
    data_type : str
        Data type from ``list_data_types()``.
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
        other stations reported. Each file is downloaded once and kept on disk.
        ``ds.ndbc.report()`` lists what happened to each file.

    Examples
    --------
    >>> ds = historical("44013", start_time="2020-06", end_time="2020-08")
    >>> ds.WTMP.resample(time="D").mean()
    """
    if "historical_letter" not in NDBC["data_types"][data_type]:
        raise ValueError(f"NDBC has no historical {data_type!r} files. See list_data_types().")

    # NDBC keeps historical files by station and year
    first_year = pd.Timestamp(str(start_time)).year
    last_year = pd.Timestamp(str(end_time)).year

    files = pd.MultiIndex.from_product(
        [as_station_ids(stations), range(first_year, last_year + 1)],
        names=["station_id", "year"],
    ).to_frame(index=False)

    # Look up each file's address. A file NDBC does not list gets an empty url.
    listing = list_historical_files(data_type)[["station_id", "year", "url"]]
    files = files.merge(listing, how="left", on=["station_id", "year"])
    files["url"] = files["url"].fillna("")

    files["data_type"] = data_type
    files["category"] = "historical"

    ds = _download_files(files, errors=errors, progress=progress, max_workers=max_workers)

    return ds.sel(time=slice(str(start_time), str(end_time)))


def realtime(
    stations, *, data_type="stdmet", errors="warn", progress=True, max_workers=6
) -> xr.Dataset:
    """Get the most recent observations, about the last 45 days.

    Parameters
    ----------
    stations : str, list of str, xarray.DataArray or xarray.Dataset
        Station ID or IDs, or a dataset from ``stations()``.
    data_type : str
        Data type from ``list_data_types()`` that has realtime files.
    errors : {"warn", "raise"}
        As in ``historical()``.
    progress : bool
        Show a progress bar.
    max_workers : int
        Number of files to download at the same time.

    Returns
    -------
    xarray.Dataset
        Dataset with the same form as ``historical()``. Realtime values have
        had less quality control than historical ones.

    Examples
    --------
    >>> realtime("44013").WVHT.plot()
    """
    if "realtime_extension" not in NDBC["data_types"][data_type]:
        raise ValueError(f"NDBC has no realtime {data_type!r} files. See list_data_types().")

    # NDBC keeps one realtime file per station, with the ID in capitals
    folder = NDBC["addresses"]["realtime"]
    extension = NDBC["data_types"][data_type]["realtime_extension"]

    files = pd.DataFrame({"station_id": as_station_ids(stations)})
    files["url"] = folder + "/" + files["station_id"].str.upper() + "." + extension

    files["data_type"] = data_type
    files["category"] = "realtime"

    return _download_files(files, errors=errors, progress=progress, max_workers=max_workers)


def _download_one_file(file) -> dict:
    """Download one file and read it.

    Parameters
    ----------
    file : row of the table of requested files
        Has ``url`` ("" when NDBC lists no such file), ``data_type`` and
        ``category`` ("historical" or "realtime").

    Returns
    -------
    dict
        ``status`` ("success" or "failed"), ``error`` (the reason, or "") and
        ``ds`` (the dataset, or None).
    """
    if not file.url:
        return {"status": "failed", "error": "NDBC lists no such file", "ds": None}

    try:
        text = ndbc_files.download_text(file.url)
        ds = read_observations(text, data_type=file.data_type, category=file.category)

    except UNUSABLE_FILE_ERRORS as error:
        return {"status": "failed", "error": f"{type(error).__name__}: {error}", "ds": None}

    return {"status": "success", "error": "", "ds": ds}


def _download_files(files, errors, progress, max_workers) -> xr.Dataset:
    """Download and read every requested file, then join them into one dataset.

    Parameters
    ----------
    files : pandas.DataFrame
        One row per file with ``station_id``, ``url`` ("" when NDBC lists no
        such file), ``data_type`` and ``category`` ("historical" or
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
    xarray.Dataset
        Dataset by ``station_id`` and ``time``, with station positions and
        names as coordinates and the download report in its attributes.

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
    failed = report[report["status"] == "failed"]

    if len(failed):
        summary = (
            f"{len(failed)} of {len(files)} files could not be read:\n"
            f"{failed[['station_id', 'error']].to_string(index=False, max_rows=10)}\n"
            "See ds.ndbc.report()."
        )
        if len(failed) == len(files) or errors == "raise":
            raise RetrievalError(summary, report)
        warnings.warn(summary, UserWarning, stacklevel=3)

    # Join each station's files along time. Where two files hold the same
    # time, the earlier file is kept.
    read = files[files["status"] == "success"]
    per_station = []

    for station, datasets in read.groupby("station_id", sort=False)["ds"]:
        ds = xr.concat(list(datasets), dim="time", join="outer")
        ds = ds.drop_duplicates(dim="time", keep="first").sortby("time")
        per_station.append(ds.expand_dims(station_id=[station]))

    # Stack the stations
    ds = xr.concat(per_station, dim="station_id", join="outer")

    # Add positions and names. A station NDBC's table does not list gets NaN and "".
    station_table = read_station_table()
    blank_text = dict.fromkeys(station_table.data_vars, "")
    station_table = station_table.reindex(station_id=ds.station_id, fill_value=blank_text)
    ds = ds.assign_coords(station_table.drop_vars("station_id").variables)

    ds.attrs = {
        "source": "NOAA National Data Buoy Center",
        "retrieved_at": datetime.now(UTC).isoformat(),
        "ndbc_report": report.to_json(orient="records"),
    }

    return ds
