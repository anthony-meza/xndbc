"""File-format tests for the reader, on small NOAA-style samples. No network."""

from pathlib import Path

import numpy as np
import pytest
import xarray as xr

from xndbc.ndbc_files import read_observations

SAMPLES = Path(__file__).parent / "sample_data"
sample = lambda name: (SAMPLES / name).read_text()


def test_missing_codes_belong_to_their_column():
    data = read_observations(sample("stdmet.txt"), "stdmet", mode="historical")
    assert data.WDIR.values.tolist() == [350, 10, 99]  # 99 degrees is a valid direction
    assert np.isnan(data.WSPD.isel(time=-1))  # 99 m/s is the missing code
    assert data.MWD.isel(time=0).item() == 99
    assert np.isnan(data.MWD.isel(time=1))  # 999 is the missing code for directions
    assert data.WTMP.attrs == {"long_name": "Sea surface temperature", "units": "degC"}
    assert data.time.attrs["timezone"] == "UTC"


def test_two_digit_years_and_repeated_times():
    text = "YY MM DD hh WTMP\n98 01 01 00 999\n70 01 01 00 7\n98 01 01 00 9"
    data = read_observations(text, "stdmet", mode="historical")
    assert data.time.dt.year.values.tolist() == [1970, 1998]
    # The first 1998 row is missing, so the measured value of the second is kept.
    assert data.WTMP.values.tolist() == [7, 9]


def test_old_column_names_become_current_names():
    data = read_observations(
        "YY MM DD hh WD BAR\n96 01 01 00 180 1012", "stdmet", mode="historical"
    )
    assert data.WDIR.item() == 180
    assert data.PRES.item() == 1012
    # 42058s2005: the old name must still get the missing code of the current one.
    old = read_observations(
        "YYYY MM DD hh mm PRESS\n2005 06 01 00 00 9999.0", "supl", mode="historical"
    )
    assert np.isnan(old.PRES.item())


def test_formats_found_in_older_historical_files():
    # 46054a1994 writes the hour as HH
    profile = read_observations(
        "YYYY MM DD HH DEP01 DIR01 SPD01\n1994 04 01 01 26 999 12.5", "adcp", mode="historical"
    )
    assert str(profile.time.values[0]).startswith("1994-04-01T01")
    assert profile.SPD.item() == 12.5


def test_tide_column_added_during_a_year():
    text = "YYYY MM DD hh WTMP VIS TIDE\n2000 01 01 00 5.9 99.0\n2000 12 01 00 9.5 10.0 0.7"
    data = read_observations(text, "stdmet", mode="historical")
    np.testing.assert_allclose(data.WTMP, [5.9, 9.5])
    np.testing.assert_allclose(data.TIDE, [np.nan, 0.7])


def test_historical_and_realtime_spectra():
    historical = read_observations(sample("spectral.txt"), "swden", mode="historical")
    assert historical.frequency.values.tolist() == [0.03, 0.04]
    assert historical.frequency.attrs["units"] == "Hz"
    assert np.isnan(historical.SWDEN.isel(time=0, frequency=0))
    assert historical.SWDEN.isel(time=0, frequency=1).item() == 99
    # Realtime rows carry their own frequencies, which may differ between rows.
    realtime = read_observations(sample("realtime_spectral.txt"), "swden", mode="realtime")
    assert realtime.frequency.values.tolist() == [0.03, 0.04, 0.05]
    np.testing.assert_allclose(realtime.SWDEN.isel(time=1), [np.nan, 1.0, np.nan])
    np.testing.assert_allclose(realtime.SEP_FREQ, [np.nan, 0.1])


def test_historical_r1_is_in_percent():
    text = "YYYY MM DD hh mm .0200 .0325\n2020 01 01 00 00 41 999"
    historical = read_observations(text, "swr1", mode="historical").SWR1
    np.testing.assert_allclose(historical, [[41, np.nan]])
    assert historical.attrs["units"] == "%"

    text = "#YY MM DD hh mm r1_1 (freq_1)\n2020 01 01 00 00 0.41 (0.020) 999.0 (0.0325)"
    realtime = read_observations(text, "swr1", mode="realtime").SWR1
    np.testing.assert_allclose(realtime, [[0.41, np.nan]])
    assert realtime.attrs["units"] == "1"


def test_wave_summaries_write_minus_99_for_a_missing_direction():
    text = "#YY MM DD hh mm WVHT MWD\n2026 12 01 00 00 1.2 -99\n2026 12 01 01 00 1.3 99"
    data = read_observations(text, "spec", mode="realtime")
    np.testing.assert_allclose(data.MWD, [np.nan, 99])


def test_adcp_with_header_for_first_bin_only():
    data = read_observations(sample("adcp.txt"), "adcp", mode="historical")
    assert dict(data.sizes) == {"time": 2, "depth_bin": 2}
    assert data.DEP.isel(time=0).values.tolist() == [1.5, 2.5]
    assert data.SPD.isel(time=0).values.tolist() == [99, 10]
    assert np.isnan(data.SPD.isel(time=1, depth_bin=1))  # the second row stops after bin 1
    assert data.SPD.attrs["units"] == "cm s-1"


def test_adcp2(tmp_path):
    # First bin of 41008b2010, plus a second instrument at the same time.
    text = """#YY MM DD hh mm I Bin Depth Dir Speed ErrVL VerVL %Good3 %Good4 %GoodE EI1 EI2 EI3 EI4 CM1 CM2 CM3 CM4 Flags
#yr mo dy hr mn - - m degT cm/s cm/s cm/s % % % - - - - - - - - -
2010 06 29 00 00 1 0 LATITUDE: 31.40 LONGITUDE:-80.87 PROFILE_STATUS: 2
2010 06 29 00 00 1 1 2.1 318 21.0 -19.0 -3.1 3 88 8 58 56 58 59 126 116 128 120 292333333
2010 06 29 00 00 2 0 LATITUDE: 31.41 LONGITUDE: -80.87 PROFILE_STATUS: 1
2010 06 29 00 00 2 1 5.1 99 9.0 -12.0 -2.1 4 87 8 65 56 58 59 126 116 128 120 012333333"""
    data = read_observations(text, "adcp2", mode="historical")
    assert data.SPD.sel(instrument=1, depth_bin=1).item() == 21
    assert data.FLAGS.sel(instrument=2, depth_bin=1).item() == "012333333"  # leading zero kept
    assert data.PROFILE_LATITUDE.dims == ("time", "instrument")
    assert data.PROFILE_LATITUDE.sel(instrument=2).item() == 31.41
    assert data.PROFILE_LONGITUDE.sel(instrument=1).item() == -80.87
    data.to_netcdf(tmp_path / "profiles.nc", engine="scipy")
    with xr.open_dataset(tmp_path / "profiles.nc", engine="scipy") as restored:
        xr.testing.assert_equal(data, restored)


def test_text_columns_and_a_column_not_in_the_variable_table():
    text = "#YY MM DD hh mm WVHT SwD STEEPNESS OTHER\n#yr mo dy hr mn m - - kg\n2020 01 01 00 00 1 SE MM 99"
    data = read_observations(text, "spec", mode="realtime")
    assert data.SWD.item() == "SE"
    assert data.STEEPNESS.item() == ""
    assert data.OTHER.item() == 99
    assert data.OTHER.attrs == {}  # units come from ndbc.yaml only


@pytest.mark.parametrize(
    "text, data_type",
    [
        ("", "stdmet"),
        ("<html>Error</html>", "stdmet"),
        ("#YY MM DD hh WSPD\n2020 01 01 00 junk", "stdmet"),
        ("#YY MM DD hh mm\n2020 01 01 00 00 0.1 2 (0.03) junk", "swden"),
    ],
    ids=["empty", "html", "word in number column", "broken pair"],
)
def test_malformed_files_raise(text, data_type):
    with pytest.raises(ValueError):
        read_observations(
            text, data_type, mode="realtime" if data_type == "swden" else "historical"
        )
