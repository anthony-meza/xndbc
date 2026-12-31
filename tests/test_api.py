"""Tests of the public workflow, with sample files served in place of NOAA."""

from pathlib import Path

import cartopy.mpl.geoaxes
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
import xarray as xr

import xndbc
from xndbc import ndbc_files, observations
from xndbc.stations import read_station_metadata, read_station_table

matplotlib.use("Agg")  # draw without opening a window

SAMPLES = Path(__file__).parent / "sample_data"
BOSTON = {"north": 43, "south": 42, "west": -71, "east": -70}


def sample_text(url):
    if url.endswith("station_table.txt"):
        return (SAMPLES / "stations.txt").read_text()
    if url.endswith("stationmetadata.xml"):
        return (SAMPLES / "stationmetadata.xml").read_text()
    if url.endswith("/stdmet/"):
        return '<a href="44013h2020.txt.gz">file</a><a href="41043h2020.txt.gz">file</a>'
    return (SAMPLES / "stdmet.txt").read_text()


@pytest.fixture
def noaa(monkeypatch):
    """Serve sample files, and let a test replace the server with its own function."""
    kept_for_the_session = [
        read_station_table,
        read_station_metadata,
        observations.list_historical_files,
    ]
    for function in kept_for_the_session:
        function.cache_clear()
    serve = lambda function: monkeypatch.setattr(ndbc_files, "download_text", function)
    serve(sample_text)
    yield serve
    for function in kept_for_the_session:
        function.cache_clear()


def test_list_data_types_needs_no_network():
    data_types = xndbc.list_data_types()
    assert data_types.historical.sel(data_type="stdmet") and data_types.realtime.sel(
        data_type="stdmet"
    )
    assert not data_types.historical.sel(data_type="spec")
    assert not data_types.realtime.sel(data_type="adcp2")


def test_stations_by_id_and_region(noaa):
    assert xndbc.stations(bounds=BOSTON).station_id.values.tolist() == ["44013"]
    across_dateline = {"north": 40, "south": 20, "west": 170, "east": -170}
    assert set(xndbc.stations(bounds=across_dateline).station_id.values) == {"46001", "46002"}
    assert xndbc.stations(["44013", "41043"], bounds=BOSTON).station_id.item() == "44013"
    assert xndbc.stations("absent").sizes["station_id"] == 0
    boston = xndbc.stations(" 44013 ")
    assert boston.notes.item() == "Boston harbor"  # HTML tags removed
    assert (boston.latitude.item(), boston.longitude.item()) == (42.346, -70.651)
    assert np.isnan(xndbc.stations("unknown").latitude.item())


def test_stations_carry_the_newest_deployment(noaa):
    ds = xndbc.stations(["44013", "bzbm3", "41043"])
    assert ds.program.values.tolist() == ["NDBC Meteorological/Ocean"] * 2 + [""]
    assert ds.anemometer_height.sel(station_id="44013").item() == 5.0  # 3.8 m before 2024
    assert np.isnan(ds.anemometer_height.sel(station_id="bzbm3").item())  # blank in the file
    assert np.isnan(ds.elevation.sel(station_id="41043").item())  # not in the metadata file
    assert ds.anemometer_height.attrs["units"] == "m"


@pytest.mark.parametrize(
    "selection",
    [
        ["44013", " 41043 ", "44013"],
        xr.DataArray(["44013", "41043"]),
        xr.Dataset(coords={"station_id": ["44013", "41043"]}),
    ],
    ids=["list", "DataArray", "Dataset"],
)
def test_ways_to_name_stations(noaa, selection):
    data = xndbc.realtime(selection, progress=False)
    assert data.station_id.values.tolist() == ["44013", "41043"]


def test_historical_joins_years_and_stations(noaa):
    def serve(url):
        if url.endswith("/stdmet/"):
            names = ["44013h2020", "44013h2021", "41043h2020"]
            return "".join(f'<a href="{name}.txt.gz">file</a>' for name in names)
        if url.endswith("2021.txt.gz"):  # repeats a time of the 2020 file, and adds one
            return "#YY MM DD hh mm WTMP\n2020 01 01 00 00 42\n2021 01 01 00 00 5"
        return sample_text(url)

    noaa(serve)
    with pytest.warns(UserWarning, match="1 of 4"):  # 41043 has no 2021 file
        data = xndbc.historical(
            ["44013", "41043"], start_time="2020", end_time="2021", progress=False
        )
    assert data.station_id.values.tolist() == ["44013", "41043"]
    assert data.sizes["time"] == 4
    assert data.WTMP.sel(station_id="44013").values.tolist()[:1] == [12]  # earlier file kept
    assert np.isnan(data.WTMP.sel(station_id="41043", time="2021").item())
    assert data.WTMP.attrs["units"] == "degC"
    assert data.name.sel(station_id="44013").item() == "Boston buoy"
    assert data.latitude.sel(station_id="41043").item() == 21.0
    report = data.ndbc.report()
    assert report.year.values.tolist() == [2020, 2021, 2020, 2021]
    assert report.status.values.tolist() == ["success", "success", "success", "failed"]


def test_historical_returns_only_the_times_asked_for(noaa):
    data = xndbc.historical("44013", start_time="2020-01-01", end_time="2020-01-02", progress=False)
    assert data.sizes["time"] == 2  # the sample file also holds 2020-01-03
    with pytest.raises(ValueError, match="no historical"):
        xndbc.historical("44013", start_time="2020", end_time="2020", data_type="spec")


def test_missing_files_warn_or_raise(noaa):
    with pytest.warns(UserWarning, match="1 of 2"):
        data = xndbc.historical(
            ["44013", "absent"], start_time="2020", end_time="2020", progress=False
        )
    assert data.station_id.values.tolist() == ["44013"]
    with pytest.raises(xndbc.RetrievalError):
        xndbc.historical(
            ["44013", "absent"], start_time="2020", end_time="2020", errors="raise", progress=False
        )
    with pytest.raises(xndbc.RetrievalError) as failure:
        xndbc.historical("absent", start_time="2020", end_time="2020", progress=False)
    assert failure.value.report.status.item() == "failed"


def test_failed_downloads_and_unreadable_files_are_reported(noaa):
    def serve(url):
        if url.endswith("41043.txt"):
            raise TimeoutError("NOAA timed out")
        return "not observations" if url.endswith("46001.txt") else sample_text(url)

    noaa(serve)
    with pytest.warns(UserWarning, match="2 of 3"):
        data = xndbc.realtime(["44013", "41043", "46001"], progress=False)
    report = data.ndbc.report()
    assert report.status.values.tolist() == ["success", "failed", "failed"]
    assert "timed out" in report.error.values[1]
    assert "ValueError" in report.error.values[2]


def test_errors_in_the_code_are_not_hidden(noaa, monkeypatch):
    def broken(text, data_type, category):
        raise AttributeError("parser bug")

    monkeypatch.setattr(observations, "read_observations", broken)
    with pytest.raises(AttributeError, match="parser bug"):
        xndbc.realtime("44013", progress=False)


def test_realtime_addresses_and_netcdf_round_trip(noaa, tmp_path):
    data = xndbc.realtime("44013", progress=False)
    assert data.ndbc.report().url.item().endswith("/realtime2/44013.txt")
    data.to_netcdf(tmp_path / "data.nc", engine="scipy")
    with xr.open_dataset(tmp_path / "data.nc", engine="scipy") as restored:
        xr.testing.assert_equal(data, restored)
        pd.testing.assert_frame_equal(data.ndbc.report(), restored.ndbc.report())


def test_plot_stations(monkeypatch):
    # Skip the coastline download.
    monkeypatch.setattr(cartopy.mpl.geoaxes.GeoAxes, "coastlines", lambda *a, **k: None)
    ds = xr.Dataset(
        coords={
            "station_id": ["a", "b"],
            "latitude": ("station_id", [42.0, 43.0]),
            "longitude": ("station_id", [-70.0, -69.0]),
        },
    )
    ax = ds.ndbc.plot_stations()
    assert isinstance(ax, cartopy.mpl.geoaxes.GeoAxes)
    assert ax.collections[0].get_offsets().tolist() == [[-70.0, 42.0], [-69.0, 43.0]]
    plt.close("all")
