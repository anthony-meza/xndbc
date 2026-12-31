# xndbc

[![Documentation](https://readthedocs.org/projects/xndbc/badge/?version=latest)](https://xndbc.readthedocs.io/en/latest/)

**NOAA's National Data Buoy Center observations, in xarray.** Choose stations, download historical or
realtime observations, and analyze weather, waves, and currents with ordinary
`xarray.Dataset` objects.

[Documentation](https://xndbc.readthedocs.io/en/latest/) ·
[Notebook documentation](https://xndbc.readthedocs.io/en/latest/docs/examples.html) ·
[API reference](https://xndbc.readthedocs.io/en/latest/docs/api.html)

## Install

Python 3.12 or newer is required; 3.12–3.14 is tested.

```bash
pip install "xndbc @ git+https://github.com/anthony-meza/xndbc.git@main"
```

Plotting, maps, and `xarray[complete]` are included.

## Choose stations and download observations

Select a region near Massachusetts, download a year of observations, and plot
daily water temperature:

```python
import xndbc

region = {"north": 43, "south": 42, "west": -71, "east": -70}
stations = xndbc.stations(bounds=region)
data = xndbc.observations(stations, data_type="stdmet", start_time="2020", end_time="2020")

daily = data.WTMP.resample(time="D").mean(keep_attrs=True)
daily.plot.line(x="time", hue="station_id")
```

`stations()` returns IDs, locations, and metadata. `observations()` returns
observations. Both return xarray datasets you can inspect and select.
Downloads preserve original UTC timestamps and missing measurements; you choose
how to average. Units and descriptions live in variable attributes.

## Already know the station—or want realtime observations?

```python
data = xndbc.observations("44013", data_type="stdmet", start_time="2020", end_time="2020")
recent = xndbc.observations(stations, data_type="stdmet", mode="realtime")
```

`data_type` says which observations you want: `stdmet` is standard meteorological
data, and `xndbc.list_data_types()` lists the rest. Stations can be a station
dataset, an ID string, or a list of IDs. NDBC keeps about 45 days of realtime
observations. `start_time` and `end_time` are optional in that mode.

Many buoys report every 10 minutes. For less data, `resample="1h"` keeps the first
value of each hour.

## Examples

- [Getting started](examples/getting_started.ipynb): every station in a region, in one call
- [Winds](examples/winds.ipynb), [waves](examples/waves.ipynb) and [currents](examples/currents.ipynb)

## Contribute

From a local checkout:

```bash
conda env create -f docs/environment.yml
conda activate xndbc-dev
pytest -q
```

Edit the tutorials in `examples/` and the API descriptions in Python docstrings.
CI runs the notebooks against NOAA when building the website.
See [development notes](docs/notes.rst) for a local preview.

Issues and pull requests with reproducible examples are welcome. Keep discussions
respectful and constructive. Created by Anthony Meza; [MIT licensed](LICENSE).
