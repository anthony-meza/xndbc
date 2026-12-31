"""NDBC's stations: names, positions and deployment facts.

NDBC keeps two lists. The station table names every station and gives its
position. The station metadata file adds the program, site elevation and
anemometer height for the stations it covers. ``ndbc_station_table.yaml``, next
to this file, lists the fields taken from each.
"""

from functools import cache
from html import unescape
from io import StringIO
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import pandas as pd
import xarray as xr
import yaml

from . import download_ndbc_file

FIELDS = yaml.safe_load(Path(__file__).with_name("ndbc_station_table.yaml").read_text())

# A position in the station table is written like "42.346 N 70.651 W"
POSITION = (
    r"(?P<latitude>[\d.]+)\s*(?P<north_south>[NS])\s+"
    r"(?P<longitude>[\d.]+)\s*(?P<east_west>[EW])"
)


def as_station_ids(selection) -> list[str]:
    """Return station IDs as a list.

    Parameters
    ----------
    selection : str, list of str, xarray.DataArray or xarray.Dataset
        Station ID or IDs, or a dataset with a ``station_id`` coordinate.

    Returns
    -------
    list of str
        Lower-case station IDs without repeats, in the order given.
    """
    if isinstance(selection, xr.Dataset):
        selection = selection.station_id

    ids = pd.Series(np.atleast_1d(selection)).astype(str)

    return ids.str.strip().str.lower().drop_duplicates().tolist()


@cache
def read_station_metadata() -> xr.Dataset:
    """Download NDBC's station metadata once per session.

    Returns
    -------
    xarray.Dataset
        Dataset by ``station_id`` with ``program``, ``elevation`` and
        ``anemometer_height`` from each station's newest deployment.
    """
    url = f"{download_ndbc_file.NDBC_URL}/metadata/stationmetadata.xml"
    root = ElementTree.fromstring(download_ndbc_file.download_text(url))

    # A station holds one <history> per deployment, newest first. Copy the
    # newest deployment's fields onto the station.
    for station in root.findall("station[history]"):
        station.attrib.update(station.find("history").attrib)

    df = pd.read_xml(
        StringIO(ElementTree.tostring(root, encoding="unicode")),
        xpath="./station",
        attrs_only=True,
        parser="etree",
        dtype={"id": str},
    )

    df["station_id"] = df["id"].str.lower()
    df = df.set_index("station_id")[list(FIELDS["metadata"])]

    ds = df.to_xarray()

    for old_name, facts in FIELDS["metadata"].items():
        ds[old_name].attrs = {k: facts[k] for k in ("long_name", "units") if k in facts}
        ds = ds.rename({old_name: facts["name"]})

    return ds


@cache
def read_station_table() -> xr.Dataset:
    """Download NDBC's station table once per session.

    Returns
    -------
    xarray.Dataset
        Dataset by ``station_id`` with ``latitude``, ``longitude``, ``name``,
        ``owner``, ``station_type`` and ``notes``. Stations without a listed
        position have NaN latitude and longitude.
    """
    url = f"{download_ndbc_file.NDBC_URL}/data/stations/station_table.txt"

    df = pd.read_csv(
        StringIO(download_ndbc_file.download_text(url)),
        sep="|",
        skiprows=[1],
        dtype=str,
        keep_default_na=False,
    )

    # The first line names the columns: "# STATION_ID | OWNER | TTYPE | ..."
    df.columns = df.columns.str.strip("# ").str.lower()

    # Station IDs
    df["station_id"] = df["station_id"].str.strip().str.lower()
    df = df.drop_duplicates(subset="station_id", keep="last")
    df = df.set_index("station_id").sort_index()

    # Positions, north and east positive
    position = df["location"].str.extract(POSITION)
    latitude = position["latitude"].astype(float)
    longitude = position["longitude"].astype(float)
    latitude *= position["north_south"].map({"N": 1, "S": -1})
    longitude *= position["east_west"].map({"E": 1, "W": -1})

    # Names and notes, which can hold HTML tags and entities such as &amp;
    df = df[list(FIELDS["station_table"])].rename(columns=FIELDS["station_table"])
    df = df.replace(r"<[^>]+>", " ", regex=True)
    df = df.map(lambda text: " ".join(unescape(text).split()))

    df["latitude"] = latitude
    df["longitude"] = longitude

    ds = df.to_xarray().set_coords(["latitude", "longitude"])
    ds.latitude.attrs = {"long_name": "Station latitude", "units": "degrees_north"}
    ds.longitude.attrs = {"long_name": "Station longitude", "units": "degrees_east"}

    return ds


def stations(station_ids=None, *, bounds=None) -> xr.Dataset:
    """Return NDBC's stations with their names, positions and deployment facts.

    Parameters
    ----------
    station_ids : str, list of str or xarray.DataArray, optional
        Stations to return. IDs that NDBC does not list are left out. None
        returns every station.
    bounds : dict, optional
        Region with the keys ``west``, ``south``, ``east`` and ``north`` in
        degrees. West greater than east selects a region across the dateline.

    Returns
    -------
    xarray.Dataset
        Dataset by ``station_id`` with ``latitude``, ``longitude``, ``name``,
        ``owner``, ``station_type`` and ``notes`` from the station table, and
        ``program``, ``elevation`` and ``anemometer_height`` from the station
        metadata, which covers fewer stations. Positions and heights are those
        of the newest deployment, and can differ from earlier years.

    Examples
    --------
    >>> stations(bounds={"north": 43, "south": 42, "west": -71, "east": -70})
    """
    ds = xr.merge([read_station_table(), read_station_metadata()], join="left")
    ds["program"] = ds["program"].fillna("")

    # Keep the stations asked for, in the order asked
    if station_ids is not None:
        ids = pd.Index(as_station_ids(station_ids))
        ds = ds.sel(station_id=ids.intersection(ds.indexes["station_id"], sort=False))

    # Keep the stations inside the region
    if bounds is not None:
        west, east = bounds["west"], bounds["east"]
        in_longitude = (ds.longitude >= west) & (ds.longitude <= east)

        if west > east:  # the region crosses the dateline
            in_longitude = (ds.longitude >= west) | (ds.longitude <= east)

        in_latitude = (ds.latitude >= bounds["south"]) & (ds.latitude <= bounds["north"])
        ds = ds.isel(station_id=in_longitude & in_latitude)

    return ds
