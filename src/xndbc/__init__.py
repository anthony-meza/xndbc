"""Read NOAA NDBC buoy observations into xarray.

Where things are::

    station_table.py       stations(): names, positions and deployment facts
    observations.py        historical() and realtime(): observations from many files
    read_ndbc_text.py      the text of one NDBC file, turned into a dataset
    download_ndbc_file.py  downloading one file
    settings.py            NDBC's web addresses and the folder for saved files
    accessor.py            ds.ndbc: the station map and the download report

    ndbc_variables.yaml          each data type's columns, units and missing codes
    ndbc_file_conventions.yaml   how NDBC writes dates and missing values
    ndbc_station_table.yaml      the fields of NDBC's two station lists
"""

from . import accessor  # noqa: F401 -- makes the ds.ndbc tools available
from .observations import (
    RetrievalError,
    historical,
    list_data_types,
    list_historical_files,
    realtime,
)
from .station_table import stations

__all__ = [
    "stations",
    "list_data_types",
    "list_historical_files",
    "historical",
    "realtime",
    "RetrievalError",
]
