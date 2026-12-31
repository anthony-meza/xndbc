"""NDBC's web addresses, and where downloaded files are kept."""

import pooch

NDBC_URL = "https://www.ndbc.noaa.gov"

HISTORICAL_URL = f"{NDBC_URL}/data/historical"
REALTIME_URL = f"{NDBC_URL}/data/realtime2"
STATION_TABLE_URL = f"{NDBC_URL}/data/stations/station_table.txt"
STATION_METADATA_URL = f"{NDBC_URL}/metadata/stationmetadata.xml"

# Historical files are kept here after the first download
SAVED_FILES_FOLDER = pooch.os_cache("xndbc")
