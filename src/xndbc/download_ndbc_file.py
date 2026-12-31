"""NDBC's web address and downloading one file from it."""

import gzip
from pathlib import Path
from urllib.request import urlopen

import pooch

NDBC_URL = "https://www.ndbc.noaa.gov"

# Historical files are kept here after the first download
SAVED_FILES_FOLDER = pooch.os_cache("xndbc")
pooch.get_logger().setLevel("WARNING")  # no message for every download


def download_text(url: str) -> str:
    """Download one NDBC file and return its contents as text.

    Historical files (``.gz``) do not change, so each is downloaded once and
    kept in ``SAVED_FILES_FOLDER``. Delete that folder to download them again.

    Parameters
    ----------
    url : str
        Address of the file.

    Returns
    -------
    str
        Contents of the file.
    """
    if url.endswith(".gz"):
        saved_copy = pooch.retrieve(url=url, known_hash=None, path=SAVED_FILES_FOLDER)
        return gzip.decompress(Path(saved_copy).read_bytes()).decode()

    with urlopen(url, timeout=30) as response:
        return response.read().decode()
