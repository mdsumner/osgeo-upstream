"""Zarr: V2 filter imagecodecs_floatpred (TIFF PREDICTOR=3) is not handled.

GDAL writes a 3x2 Float32 GeoTIFF with PREDICTOR=3; tifffile writes kerchunk
references to its one strip (filter imagecodecs_floatpred). The GTiff driver
reads the values; the Zarr driver lists the array, then fails
"Filter imagecodecs_floatpred not handled". zarr-python 3.4.2 with
imagecodecs 2026.11.11 reads the same references correctly.
Needs tifffile and zarr (tifffile's aszarr imports zarr; imagecodecs is not needed).
"""
import tempfile

import numpy as np
import tifffile
from osgeo import gdal

gdal.UseExceptions()

d = tempfile.mkdtemp()
ds = gdal.GetDriverByName("GTiff").Create(f"{d}/fp.tif", 3, 2, 1, gdal.GDT_Float32,
                                          ["COMPRESS=DEFLATE", "PREDICTOR=3"])
ds.GetRasterBand(1).WriteArray(np.array([[1.5, 2.25, -3.0], [0.001, 7.0, 100.25]]))
ds.Close()

with tifffile.imread(f"{d}/fp.tif", aszarr=True) as store:
    store.write_fsspec(f"{d}/refs.json", url=d + "/", groupname="fp")

print(gdal.Open(f"{d}/fp.tif").ReadAsArray().tolist())
rg = gdal.OpenEx(f"{d}/refs.json", gdal.OF_MULTIDIM_RASTER).GetRootGroup()
print(rg.GetMDArrayNames())
print(rg.OpenMDArray("fp").ReadAsArray().tolist())
