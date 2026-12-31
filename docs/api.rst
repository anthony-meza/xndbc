API reference
=============

For the complete workflow begin with
:doc:`/examples/getting_started`; see :doc:`/examples/historical_analysis` for the
download report and counting days with observations.

Stations and observations
-------------------------

.. automodule:: xndbc
   :members:
   :imported-members:

Dataset helpers
---------------

Importing ``xndbc`` adds ``ds.ndbc`` to every dataset. ``plot_stations()`` draws the
dataset returned by ``xndbc.stations()``. ``report()`` lists what happened to each
file requested for a downloaded dataset.

.. autoclass:: xndbc.accessor.NDBCAccessor
   :members:

.. _data-types-and-variables:

Data types and variables
------------------------

Use ``list_data_types()`` to see which data types xndbc can read.

.. code-block:: python

   import xndbc

   print(xndbc.list_data_types())
   stations = xndbc.stations("44013")

   data = xndbc.historical(stations, start_time="2020", end_time="2020")
   print(data.WTMP.attrs)

How to interpret the observations
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

NOAA marks a missing value with a number that depends on the column. A wind
direction of 99 degrees is valid, while a wind speed of 99 is missing. xndbc
replaces these codes with NaN. The code of every column, with its units, is
listed in ``src/xndbc/ndbc_variables.yaml``. Older column names are changed to
the current ones, so ``WD`` becomes ``WDIR`` and ``BAR`` becomes ``PRES``.

When a file lists a time twice, each variable keeps its first value that is
not missing. Station positions, elevation and anemometer height are those of the newest
deployment, which can differ from earlier years. NDBC's station metadata file
lists every deployment:
https://www.ndbc.noaa.gov/metadata/stationmetadata.xml

xndbc reads a file as NDBC documents it. A file with a value NDBC's pages do
not describe, such as an impossible date, is not repaired. It is reported as
failed in ``ds.ndbc.report()``.

Yearly historical files are downloaded once and kept on disk
(``xndbc.download_ndbc_file.SAVED_FILES_FOLDER``). Delete that folder to
download them again. Realtime files are downloaded on every call.

The historical wave data types ``swr1`` and ``swr2`` store Fourier magnitudes in
hundredths. xndbc multiplies these by 0.01 after masking missing values.
Realtime magnitudes already use dimensionless units.

ADCP data use ``depth_bin`` to identify bins. Use ``DEP`` for their
depths in metres. Expanded ``adcp2`` profiles also have an ``instrument``
dimension. Profile location and status are stored separately from the
measurements. The reader preserves the quality flags without applying
a quality filter.

See `NOAA's measurement descriptions <https://www.ndbc.noaa.gov/faq/measdes.shtml>`_
for units, conventions and flag definitions.
