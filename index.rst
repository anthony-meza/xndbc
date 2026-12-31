:html_theme.sidebar_secondary.remove:

Buoy observations, in xarray
============================

Find NOAA National Data Buoy Center stations, download weather, waves, and
currents, and work with ordinary ``xarray.Dataset`` objects. xndbc preserves
observation timestamps, units, and download reports so you can choose how to
analyze your data.

Sea surface temperature trends, 1995–2024
------------------------------------------

Download 30 years of observations at 11 buoys and fit a trend at each site.

.. code-block:: python

   import cartopy.crs as ccrs
   import cartopy.feature as cfeature
   import matplotlib.pyplot as plt
   import xndbc

   buoys = [
       "46041", "46050", "46022", "46026", "46011", "46025",
       "42002", "44007", "41009", "44025", "44013",
   ]
   data = xndbc.observations(
       buoys, data_type="stdmet", start_time="1995", end_time="2024", errors="raise"
   )

   daily = data.WTMP.resample(time="D").mean()
   months = daily.resample(time="MS")
   sst = months.mean().where(months.count() >= 20)

   # Compare each month with its own 1995–2024 average.
   season = sst.groupby("time.month")
   anomaly = season - season.mean("time")
   year = sst.time.dt.year + (sst.time.dt.month - 1) / 12
   fit = anomaly.assign_coords(time=year).polyfit("time", 1)
   trend = 10 * fit.polyfit_coefficients.sel(degree=1)

   projection = ccrs.PlateCarree()
   fig, ax = plt.subplots(figsize=(10, 4), subplot_kw={"projection": projection})
   ax.set_extent([-130, -65, 22, 51], crs=projection)
   ax.add_feature(cfeature.LAND, facecolor="0.92")
   ax.coastlines(color="0.4")
   points = ax.scatter(data.longitude, data.latitude, c=trend, cmap="RdBu_r",
                       vmin=-0.9, vmax=0.9, s=95, edgecolors="0.2", zorder=3)
   fig.colorbar(points, ax=ax, label="°C per decade")
   ax.set_title("Sea surface temperature trends at NOAA buoys, 1995–2024")
   plt.show()

.. image:: docs/images/temperature_trends.png
   :alt: Water temperature trends at 11 buoys from 1995 to 2024. The three northeastern US buoys warmed fastest, by about 0.6 to 0.8 degrees Celsius per decade.
   :width: 100%

From 1995 to 2024, the fitted trend was **+0.83°C per decade off Boston**
and **+0.20°C per decade off San Francisco**. Each dot represents one buoy
record at its current station position. Red indicates warming and blue
indicates cooling.

Each monthly mean includes at least 20 days of observations. We subtract
each buoy's average for that calendar month, then fit a line directly to
the monthly anomalies. Each buoy contributes 278–339 months. The fits
do not account for changes in instrument or buoy location.

.. grid:: 1 2 2 4
   :gutter: 3

   .. grid-item-card:: Quickstart
      :link: examples/getting_started
      :link-type: doc

      Choose stations and download your first observations.

   .. grid-item-card:: Installation
      :link: docs/installation
      :link-type: doc

      Install xndbc and set up your notebook environment.

   .. grid-item-card:: API reference
      :link: docs/api
      :link-type: doc

      Look up functions, arguments, and dataset helpers.

   .. grid-item-card:: Examples
      :link: docs/examples
      :link-type: doc

      Read worked examples with code, tables, and plots.

Install
-------

Use Python 3.12 or newer:

.. code-block:: bash

   pip install "xndbc @ git+https://github.com/anthony-meza/xndbc.git@main"

Plotting, maps, and ``xarray[complete]`` are included.
See :doc:`docs/installation` for environment setup.

.. toctree::
   :hidden:
   :maxdepth: 2

   docs/installation
   API reference <docs/api>
   Examples <docs/examples>
   Development <docs/notes>
