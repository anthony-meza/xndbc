"""Download one file from NDBC."""

import gzip
from pathlib import Path
from urllib.request import urlopen

import pooch

from . import settings

pooch.get_logger().setLevel("WARNING")  # no message for every download


def download_text(url: str) -> str:
    """Download one NDBC file and return its contents as text.

    Historical files (``.gz``) do not change, so each is downloaded once and
    kept in ``settings.SAVED_FILES_FOLDER``. Delete that folder to download them again.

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
        saved_copy = pooch.retrieve(url=url, known_hash=None, path=settings.SAVED_FILES_FOLDER)
        return gzip.decompress(Path(saved_copy).read_bytes()).decode()

    with urlopen(url, timeout=30) as response:
        return response.read().decode()
