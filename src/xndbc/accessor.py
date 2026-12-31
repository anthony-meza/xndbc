"""The ``ds.ndbc`` tools: the station map and the download report."""

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import pandas as pd
import xarray as xr


@xr.register_dataset_accessor("ndbc")
class NDBCAccessor:
    """Tools reached as ``ds.ndbc`` on any dataset with stations or observations."""

    def __init__(self, ds):
        self.ds = ds
        self.files = None  # filled in by observations()

    def report(self) -> pd.DataFrame:
        """Return what happened to each file requested for this dataset.

        Returns
        -------
        pandas.DataFrame
            One row per requested file with ``station_id``, ``year`` (historical
            files only), ``url``, ``data_type``, ``mode`` ("historical" or
            "realtime"), ``status`` ("success", "no link" when NDBC has no file, or
            "failed") and ``error``. Only the dataset returned by
            ``observations()`` has a report, not selections made from it.
        """
        if self.files is None:
            raise ValueError("Only the dataset returned by xndbc.observations() has a report")
        return self.files

    def plot_stations(self, ax=None):
        """Plot the station positions on a map with coastlines.

        Parameters
        ----------
        ax : cartopy.mpl.geoaxes.GeoAxes, optional
            Map to draw on. None makes a new longitude-latitude map.

        Returns
        -------
        cartopy.mpl.geoaxes.GeoAxes
            The map, ready for a title, an extent, gridlines or station labels.

        Examples
        --------
        >>> ax = xndbc.stations().ndbc.plot_stations()
        >>> ax.set_title("NDBC stations")
        """
        if ax is None:
            ax = plt.axes(projection=ccrs.PlateCarree())
        ax.coastlines()
        ax.scatter(self.ds.longitude, self.ds.latitude, transform=ccrs.PlateCarree())
        return ax
