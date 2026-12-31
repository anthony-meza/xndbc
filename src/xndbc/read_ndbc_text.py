"""Turn the text of one NDBC observation file into a dataset.

Nothing in this file uses the network: text goes in, a dataset comes out.

NDBC publishes its data as whitespace-separated text. A file starts with a row
of column names, then holds one row per observation. The date and time fill
the first four or five columns. Most data types are plain tables with one row
per time. Three are arranged differently, and each has its own reader below:

- wave spectra: a value for each frequency
- ADCP data (``adcp``): depth, direction and speed for each depth bin
- the expanded ADCP format (``adcp2``): one row per instrument and depth bin

The facts are kept in two tables next to this file, so the code holds only the
steps:

- ``ndbc_variables.yaml``: each data type with its columns, units and
  missing-value codes. A new column is added there.
- ``ndbc_file_conventions.yaml``: the date columns, the text NDBC writes for a
  missing value, and the dimensions.

NDBC's description of the files: https://www.ndbc.noaa.gov/faq/measdes.shtml
"""

from io import StringIO
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr
import yaml

# Data types with their columns, units and missing-value codes
OBS_TYPES = yaml.safe_load(Path(__file__).with_name("ndbc_variables.yaml").read_text())

# How NDBC writes dates and missing values
CONVENTIONS = yaml.safe_load(Path(__file__).with_name("ndbc_file_conventions.yaml").read_text())

DATE_COLUMNS = CONVENTIONS["date_columns"]
TEXT_FOR_MISSING = CONVENTIONS["text_for_missing"]
DIMENSIONS = CONVENTIONS["dimensions"]


def _read_table(rows, date_names, names, data_type) -> pd.DataFrame:
    """Read observation rows into a table with one row per time.

    Parameters
    ----------
    rows : list of str
        Observation rows of the file.
    date_names : list of str
        Header names of the date and time columns.
    names : list of str
        Names of the other columns.
    data_type : str
        Data type, for example ``"stdmet"``.

    Returns
    -------
    pandas.DataFrame
        One row per observation, with a ``time`` column in place of the date
        and time columns.
    """
    variables = OBS_TYPES[data_type]["variables"]
    types = {n: str if variables.get(n, {}).get("text") else float for n in names}

    # A row that stops early gets missing values
    df = pd.read_csv(
        StringIO("\n".join(rows)),
        sep=r"\s+",
        names=date_names + names,
        na_values=TEXT_FOR_MISSING,
        keep_default_na=False,
        dtype=types,
        index_col=False,
    )

    # Files before 1999 write the year with two digits (for example 44007h1982)
    date = df[date_names].rename(columns=DATE_COLUMNS)
    date.loc[date["year"] < 100, "year"] += 1900

    # Files without minutes are on the hour
    time = pd.to_datetime(date).rename("time")

    return df.drop(columns=date_names).join(time)


def _read_spectrum(rows, date_names, names, data_type, category) -> pd.DataFrame:
    """Read wave spectra into one row per time and frequency.

    Historical files have one column per frequency. Realtime files pair each
    value with its frequency: NDBC's header for them is "spec_1 (freq_1)
    spec_2 (freq_2) ...", and the frequencies can change from row to row.
    Realtime spectral wave density files give the separation frequency
    (``Sep_Freq``) first.

    Parameters
    ----------
    rows : list of str
        Observation rows of the file.
    date_names : list of str
        Header names of the date and time columns.
    names : list of str
        Header names of the other columns. In historical files these are the
        frequencies in Hz.
    data_type : str
        Data type, for example ``"swden"``. Its capitals name the variable.
    category : {"historical", "realtime"}
        Which of NDBC's two kinds of file this is.

    Returns
    -------
    pandas.DataFrame
        Columns ``time``, ``frequency`` and the spectrum, plus ``SEP_FREQ`` in
        realtime spectral wave density files.
    """
    spectrum = data_type.upper()

    if category == "historical":
        df = _read_table(rows, date_names, names, data_type)
        df = df.melt(id_vars="time", var_name="frequency", value_name=spectrum)

        return df.astype({"frequency": float})

    # Realtime: "0.52 (0.033)" is a value and its frequency
    separation = [n for n in names if n == "SEP_FREQ"]

    rows = pd.Series(rows).str.replace(r"[()]", " ", regex=True)
    values_per_row = rows.str.split().str.len().max() - len(date_names) - len(separation)

    pairs = range(1, values_per_row // 2 + 1)
    names = [f"{field}_{pair}" for pair in pairs for field in (spectrum, "frequency")]

    # One row per pair. The row number keeps apart two rows with the same time.
    df = _read_table(rows, date_names, separation + names, data_type)
    df = df.rename_axis("row").reset_index()
    df = pd.wide_to_long(
        df, stubnames=[spectrum, "frequency"], i=["row", "time"] + separation, j="pair", sep="_"
    )

    return df.reset_index().drop(columns=["row", "pair"]).dropna(subset="frequency")


def _read_adcp(rows, date_names, data_type) -> pd.DataFrame:
    """Read ADCP data into one row per time and depth bin.

    NDBC's header for these files is "DEP01 DIR01 SPD01 DEP02 DIR02 SPD02 ...".
    Older files name the first bin only, and a row stops at its last measured
    bin, so the columns are named here for every bin.

    Parameters
    ----------
    rows : list of str
        Observation rows of the file.
    date_names : list of str
        Header names of the date and time columns.
    data_type : str
        Data type, ``"adcp"``.

    Returns
    -------
    pandas.DataFrame
        Columns ``time``, ``depth_bin``, ``DEP``, ``DIR`` and ``SPD``.
    """
    fields = list(OBS_TYPES[data_type]["variables"])
    values_per_row = pd.Series(rows).str.split().str.len().max() - len(date_names)

    bins = range(1, values_per_row // len(fields) + 1)
    names = [f"{field}{depth_bin:02d}" for depth_bin in bins for field in fields]

    # One row per depth bin. The row number keeps apart two rows with the same time.
    df = _read_table(rows, date_names, names, data_type)
    df = df.rename_axis("row").reset_index()
    df = pd.wide_to_long(df, stubnames=fields, i=["row", "time"], j="depth_bin")

    return df.dropna(how="all").reset_index().drop(columns="row")


def _read_adcp2(rows, date_names, names, data_type) -> pd.DataFrame:
    """Read the expanded ADCP format: one row per time, instrument and depth bin.

    Each profile opens with a row that gives its position, like
    "... LATITUDE: 31.40 LONGITUDE: -80.87 PROFILE_STATUS: 2".

    Parameters
    ----------
    rows : list of str
        Observation rows of the file.
    date_names : list of str
        Header names of the date and time columns.
    names : list of str
        Header names of the other columns.
    data_type : str
        Data type, ``"adcp2"``.

    Returns
    -------
    pandas.DataFrame
        One row per depth bin, with the position of its profile in
        ``PROFILE_LATITUDE``, ``PROFILE_LONGITUDE`` and ``PROFILE_STATUS``.
    """
    position_row = (
        r"LATITUDE:\s*(?P<PROFILE_LATITUDE>\S+)\s+"
        r"LONGITUDE:\s*(?P<PROFILE_LONGITUDE>\S+)\s+"
        r"PROFILE_STATUS:\s*(?P<PROFILE_STATUS>\S+)"
    )

    # Copy each profile's position down onto the rows of its depth bins
    rows = pd.Series(rows)
    is_bin_row = ~rows.str.contains("LATITUDE:")
    position = rows.str.extract(position_row).ffill()[is_bin_row]
    position = position.apply(pd.to_numeric, errors="coerce").reset_index(drop=True)

    df = _read_table(rows[is_bin_row], date_names, names, data_type)
    df = df.join(position)

    return df.astype({"instrument": int, "depth_bin": int})


def read_observations(text: str, data_type: str, category: str) -> xr.Dataset:
    """Turn the text of one NDBC observation file into a dataset.

    Parameters
    ----------
    text : str
        Contents of one file.
    data_type : str
        Data type, for example ``"stdmet"``.
    category : {"historical", "realtime"}
        Which of NDBC's two kinds of file this is.

    Returns
    -------
    xarray.Dataset
        Dataset by ``time`` (UTC). Spectra add ``frequency``, ADCP data add
        ``depth_bin``, and the expanded ADCP format also adds ``instrument``.
        Variables keep NDBC's column names and missing values are NaN.

    Examples
    --------
    >>> text = "#YY MM DD hh mm WSPD\\n2020 01 01 00 00 5.0"
    >>> read_observations(text, data_type="stdmet", category="historical").WSPD.item()
    5.0
    """
    details = OBS_TYPES[data_type]
    variables = details["variables"]
    old_names = details.get("old_names", {})

    # Separate headers and observations
    header, rows = [], []

    for line in map(str.strip, text.splitlines()):
        if not line:
            continue
        if line[0].isdigit():
            rows.append(line)
        else:
            header.append(line.lstrip("#").split())

    # The first header row names the columns, and every NDBC file has a day column
    if not header or not rows or "DD" not in header[0]:
        raise ValueError("Text is not an NDBC observation file")

    # Extract column names
    column_names = header[0]
    date_names = [n for n in column_names if n in DATE_COLUMNS]
    names = [n.upper() for n in column_names if n not in DATE_COLUMNS]
    names = [old_names.get(n, n) for n in names]

    # Read the rows the way NDBC arranges this data type
    file_format = details["file_format"]

    if file_format == "spectrum":
        df = _read_spectrum(rows, date_names, names, data_type, category)

    elif file_format == "adcp":
        df = _read_adcp(rows, date_names, data_type)

    elif file_format == "adcp2":
        df = _read_adcp2(rows, date_names, names, data_type)

    else:
        df = _read_table(rows, date_names, names, data_type)

    # Replace missing-value codes. NDBC: "a variable number of 9's are used to
    # denote missing data in the Historical files, depending on the data type".
    # 99 is a missing wind speed but a valid wind direction.
    codes = {n: {facts["missing"]: np.nan} for n, facts in variables.items() if "missing" in facts}
    df = df.replace(codes)

    # Some files list a time twice, once with missing values and once with
    # measurements (for example 41001c1996). Keep the first value of each
    # variable that is not missing.
    dimensions = [n for n in DIMENSIONS if n in df]
    df = df.groupby(dimensions).first()

    # Convert to xarray
    ds = df.to_xarray()

    # NDBC: "The R1 and R2 values in the monthly and yearly historical data
    # files are scaled by 100 ... should be multiplied by 0.01."
    if category == "historical" and "multiply_historical_by" in details:
        ds = ds * details["multiply_historical_by"]

    # Attach names and units from ndbc_variables.yaml
    for n in ds.data_vars:
        facts = variables.get(n, {})

        # Given once per spectrum or ADCP profile, so keep that one value
        if "same_for_every" in facts:
            ds[n] = ds[n].max(dim=facts["same_for_every"])

        if facts.get("text"):
            ds[n] = ds[n].fillna("").astype(str)

        ds[n].attrs = {k: facts[k] for k in ("long_name", "units") if k in facts}

    for n in ds.coords:
        ds[n].attrs = DIMENSIONS[n]

    return ds
