"""The facts about NDBC in ``ndbc.yaml``, and where downloaded files are kept."""

from pathlib import Path

import pooch
import yaml

NDBC = yaml.safe_load(Path(__file__).with_name("ndbc.yaml").read_text())

# Historical files are kept here after the first download
SAVED_FILES_FOLDER = pooch.os_cache("xndbc")
