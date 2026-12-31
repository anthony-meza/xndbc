"""Small, explicitly requested checks against live NOAA services."""

import pytest

import xndbc

pytestmark = pytest.mark.integration


def test_live_discovery():
    stations = xndbc.stations(bounds={"north": 45, "south": 25, "west": -80, "east": -65})
    assert stations.sizes["station_id"] > 0
    assert ((stations.latitude >= 25) & (stations.latitude <= 45)).all()


def test_live_historical_and_realtime():
    historical = xndbc.observations(
        "44013", data_type="stdmet", start_time="2020", end_time="2020", progress=False
    )
    assert historical.sizes["time"] > 366
    assert historical.WTMP.attrs["units"] == "degC"
    realtime = xndbc.observations("44013", data_type="stdmet", mode="realtime", progress=False)
    assert realtime.sizes["time"] > 0
    assert realtime.ndbc.report().status.item() == "success"


@pytest.mark.parametrize(
    "data_type, station, year, dimension",
    [("adcp", "41051", 2013, "depth_bin"), ("swden", "41018", 1996, "frequency")],
)
def test_live_spectra_and_adcp(data_type, station, year, dimension):
    data = xndbc.observations(
        station, start_time=year, end_time=year, data_type=data_type, progress=False
    )
    assert data.sizes[dimension] > 1


def test_live_realtime_spectra():
    data = xndbc.observations("44013", mode="realtime", data_type="swden", progress=False)
    assert data.sizes["frequency"] > 1


@pytest.mark.parametrize("data_type", ["swr1", "swr2"])
def test_live_historical_fourier_magnitudes(data_type):
    data = xndbc.observations(
        "44013", start_time="2020", end_time="2020", data_type=data_type, progress=False
    )
    assert 1 < data[data_type.upper()].max() <= 100
    assert data[data_type.upper()].attrs["units"] == "%"


def test_live_adcp2():
    data = xndbc.observations(
        "41008", start_time="2010", end_time="2010", data_type="adcp2", progress=False
    )
    assert data.sizes["instrument"] >= 1
    assert data.sizes["depth_bin"] > 1
    assert data.FLAGS.dims == data.SPD.dims
