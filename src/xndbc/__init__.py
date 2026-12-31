"""Read NOAA NDBC buoy observations into xarray.

Where things are::

    stations.py       stations(): which stations exist, and where
    observations.py   observations(): historical or realtime observations
    ndbc_files.py     download one file, and turn it into a dataset
    accessor.py       ds.ndbc: the station map and the download report
    ndbc.yaml         every fact about NDBC: addresses, columns, units, missing codes
    settings.py       loads ndbc.yaml, and says where downloaded files are kept
"""

from . import accessor  # noqa: F401 -- makes the ds.ndbc tools available
from .observations import (
    RetrievalError,
    list_data_types,
    observations,
)
from .stations import stations

__all__ = [
    "stations",
    "list_data_types",
    "observations",
    "RetrievalError",
]
