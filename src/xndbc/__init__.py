"""Read NOAA NDBC buoy observations into xarray.

Where things are::

    station_list.py   stations(): which stations exist, and where
    observations.py   historical() and realtime(): observations from many files
    ndbc_files.py     download one file, and turn it into a dataset
    accessor.py       ds.ndbc: the station map and the download report
    ndbc.yaml         every fact about NDBC: addresses, columns, units, missing codes
    settings.py       loads ndbc.yaml, and says where downloaded files are kept
"""

from . import accessor  # noqa: F401 -- makes the ds.ndbc tools available
from .observations import (
    RetrievalError,
    historical,
    list_data_types,
    list_historical_files,
    realtime,
)
from .station_list import stations

__all__ = [
    "stations",
    "list_data_types",
    "list_historical_files",
    "historical",
    "realtime",
    "RetrievalError",
]
