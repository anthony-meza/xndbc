"""Tests of the public workflow, with sample files served in place of NOAA."""

from importlib import import_module
from pathlib import Path

import cartopy.mpl.geoaxes
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pytest
import xarray as xr

import xndbc
from xndbc import ndbc_files
from xndbc.stations import read_station_metadata, read_station_table

matplotlib.use("Agg")  # draw without opening a window

SAMPLES = Path(__file__).parent / "sample_data"
BOSTON = {"north": 43, "south": 42, "west": -71, "east": -70}


def sample_text(url):
    if url.endswith("station_table.txt"):
        return (SAMPLES / "stations.txt").read_text()
    if url.endswith("station_owners.txt"):
        return "# Station Owners\n# CODE | NAME | COUNTRY\nNDBC |National Data Buoy Center|US\n"
    if url.endswith("stationmetadata.xml"):
        return (SAMPLES / "stationmetadata.xml").read_text()
    if url.endswith("/stdmet/"):
        return '<a href="44013h2020.txt.gz">file</a><a href="41043h2020.txt.gz">file</a>'
    if url.endswith("/realtime2/"):
        return '<a href="44013.txt">file</a><a href="41043.txt">file</a><a href="46001.txt">file</a>'
    return (SAMPLES / "stdmet.txt").read_text()


@pytest.fixture
def noaa(monkeypatch):
    """Serve sample files, and let a test replace the server with its own function."""
    kept_for_the_session = [
        read_station_table,
        read_station_metadata,
        import_module("xndbc.observations")._list_files,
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
    assert data_types.historical["stdmet"] and data_types.realtime["stdmet"]
    assert not data_types.historical["spec"]
    assert not data_types.realtime["adcp2"]


def test_stations_by_id_and_region(noaa):
    assert xndbc.stations(bounds=BOSTON).station_id.values.tolist() == ["44013"]
    across_dateline = {"north": 40, "south": 20, "west": 170, "east": -170}
    assert set(xndbc.stations(bounds=across_dateline).station_id.values) == {"46001", "46002"}
    assert xndbc.stations(["44013", "41043"], bounds=BOSTON).station_id.item() == "44013"
    assert xndbc.stations("absent").sizes["station_id"] == 0
    boston = xndbc.stations(" 44013 ")
    assert boston.notes.item() == "Boston harbor"  # HTML tags removed
    assert boston.owner.item() == "National Data Buoy Center"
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
    data = xndbc.observations(selection, data_type="stdmet", mode="realtime", progress=False)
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
    with pytest.warns(UserWarning, match="No NDBC link found for 41043 in 2021"):  # 41043 has no 2021 file
        data = xndbc.observations(
            ["44013", "41043"],
            data_type="stdmet",
            start_time="2020",
            end_time="2021",
            progress=False,
        )
    assert data.station_id.values.tolist() == ["44013", "41043"]
    assert data.sizes["time"] == 4
    assert data.WTMP.sel(station_id="44013").values.tolist()[:1] == [12]  # earlier file kept
    assert np.isnan(data.WTMP.sel(station_id="41043", time="2021").item())
    assert data.WTMP.attrs["units"] == "degC"
    assert data.name.sel(station_id="44013").item() == "Boston buoy"
    assert data.latitude.sel(station_id="41043").item() == 21.0
    assert data.data_found.sel(station_id="44013").all()
    last = data.sel(station_id="41043", time="2021")
    assert not last.data_found.item() and last.data_link.item() == ""
    assert data.data_link.sel(station_id="44013").values[-1].endswith("44013h2021.txt.gz")
    report = data.ndbc.report()
    assert report.year.values.tolist() == [2020, 2021, 2020, 2021]
    assert report.status.values.tolist() == ["success", "success", "success", "no link"]


def test_historical_returns_only_the_times_asked_for(noaa):
    data = xndbc.observations(
        "44013", data_type="stdmet", start_time="2020-01-01", end_time="2020-01-02", progress=False
    )
    assert data.sizes["time"] == 2  # the sample file also holds 2020-01-03
    with pytest.raises(ValueError, match="no historical"):
        xndbc.observations("44013", start_time="2020", end_time="2020", data_type="spec")
    with pytest.raises(ValueError, match="no realtime"):
        xndbc.observations("44013", data_type="adcp2", mode="realtime")
    with pytest.raises(ValueError, match="need a start_time"):
        xndbc.observations("44013", data_type="stdmet")
    with pytest.raises(TypeError, match="data_type"):
        xndbc.observations("44013", start_time="2020", end_time="2020")


def test_realtime_returns_only_the_times_asked_for(noaa):
    days = lambda **times: xndbc.observations(
        "44013", data_type="stdmet", mode="realtime", progress=False, **times
    ).time.dt.day.values.tolist()
    assert days() == [1, 1, 3]
    assert days(start_time="2020-01-02") == [3]
    assert days(end_time="2020-01-01") == [1, 1]
    assert days(start_time="2020-01-01", end_time="2020-01-02") == [1, 1]


def test_resample_keeps_the_first_value_of_each_interval(noaa):
    data = xndbc.observations(
        "44013", data_type="stdmet", mode="realtime", resample="1h", progress=False
    )
    assert data.time.dt.day.values.tolist() == [1, 3]  # 00:00 and 00:10 on the 1st become one
    assert data.WTMP.isel(time=0).item() == 12
    assert data.WDIR.isel(time=0).item() == 350


def test_missing_files_warn_or_raise(noaa):
    with pytest.warns(UserWarning, match="No NDBC link found for 1 of 2 stations"):
        data = xndbc.observations(
            ["44013", "absent"],
            data_type="stdmet",
            start_time="2020",
            end_time="2020",
            progress=False,
        )
    assert data.station_id.values.tolist() == ["44013"]
    with pytest.raises(xndbc.RetrievalError):
        xndbc.observations(
            ["44013", "absent"],
            data_type="stdmet",
            start_time="2020",
            end_time="2020",
            errors="raise",
            progress=False,
        )
    with pytest.raises(xndbc.RetrievalError) as failure:
        xndbc.observations(
            "absent", data_type="stdmet", start_time="2020", end_time="2020", progress=False
        )
    assert failure.value.report.status.item() == "no link"


def test_failed_downloads_and_unreadable_files_are_reported(noaa):
    def serve(url):
        if url.endswith("41043.txt"):
            raise TimeoutError("NOAA timed out")
        return "not observations" if url.endswith("46001.txt") else sample_text(url)

    noaa(serve)
    with pytest.warns(UserWarning, match="2 of 3 files could not be read"):
        data = xndbc.observations(
            ["44013", "41043", "46001"], data_type="stdmet", mode="realtime", progress=False
        )
    report = data.ndbc.report()
    assert report.status.values.tolist() == ["success", "failed", "failed"]
    assert "timed out" in report.error.values[1]
    assert "ValueError" in report.error.values[2]


def test_errors_in_the_code_are_not_hidden(noaa, monkeypatch):
    def broken(text, data_type, mode, resample):
        raise AttributeError("parser bug")

    monkeypatch.setattr(import_module("xndbc.observations"), "read_observations", broken)
    with pytest.raises(AttributeError, match="parser bug"):
        xndbc.observations("44013", data_type="stdmet", mode="realtime", progress=False)


def test_realtime_addresses_and_netcdf_round_trip(noaa, tmp_path):
    data = xndbc.observations("44013", data_type="stdmet", mode="realtime", progress=False)
    assert data.ndbc.report().url.item().endswith("/realtime2/44013.txt")
    data.to_netcdf(tmp_path / "data.nc", engine="scipy")
    with xr.open_dataset(tmp_path / "data.nc", engine="scipy") as restored:
        xr.testing.assert_equal(data, restored)
    assert set(data.attrs) == {"source", "retrieved_at"}
    with pytest.raises(ValueError, match="has a report"):
        data.isel(time=0).ndbc.report()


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
