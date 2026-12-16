"""Zarr: AdviseRead() with NUM_THREADS=4 never returns when one chunk fails to decode.

Also hangs: FORMAT=ZARR_V3 (chunk a/c/0/0), and a plain a.Read() with
GDAL_NUM_THREADS=4 instead of AdviseRead(). Without threads, a.Read() raises
"Decompression of tile .../a/0.0 failed".
Checked 2026-12-15: 3.14.0beta1 Docker image; master be0778b171 (+ PR 15742).
"""
import tempfile

from osgeo import gdal

gdal.UseExceptions()

d = tempfile.mkdtemp() + "/z.zarr"
ds = gdal.GetDriverByName("Zarr").CreateMultiDimensional(d, options=["FORMAT=ZARR_V2"])
rg = ds.GetRootGroup()
dims = [rg.CreateDimension(n, None, None, 8) for n in ("y", "x")]
a = rg.CreateMDArray("a", dims, gdal.ExtendedDataType.Create(gdal.GDT_Float64), ["BLOCKSIZE=2,2", "COMPRESS=ZLIB"])
a.Write(b"\x01" * 512)
del a, rg, ds

with open(d + "/a/0.0", "wb") as f:  # 1 of the 16 chunks is not valid zlib
    f.write(b"garbage")

a = gdal.OpenEx(d, gdal.OF_MULTIDIM_RASTER).GetRootGroup().OpenMDArray("a")
a.AdviseRead(options=["NUM_THREADS=4"])  # never returns
print("returned")
