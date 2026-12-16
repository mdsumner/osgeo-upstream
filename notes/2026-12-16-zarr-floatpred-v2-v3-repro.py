"""Zarr: imagecodecs_floatpred (TIFF PREDICTOR=3) not handled, as V2 filter or V3 codec.

GDAL writes a 3x2 Float32 GeoTIFF with PREDICTOR=3 (one strip). Two Zarr
stores use that strip as their only chunk, with the array metadata that
tifffile 2026.12.12 (V2, kerchunk refs) and virtual-tiff 0.5.0 (V3) write for
it. zarr-python 3.4.2 reads both stores as the GTiff driver does (V2 with
imagecodecs 2026.11.11 registered, V3 with virtual-tiff installed).
Needs only GDAL's Python bindings.
"""
import json
import os
import tempfile

import numpy as np
from osgeo import gdal

gdal.UseExceptions()

d = tempfile.mkdtemp()
ds = gdal.GetDriverByName("GTiff").Create(f"{d}/fp.tif", 3, 2, 1, gdal.GDT_Float32,
                                          ["COMPRESS=DEFLATE", "PREDICTOR=3"])
ds.GetRasterBand(1).WriteArray(np.array([[1.5, 2.25, -3.0], [0.001, 7.0, 100.25]]))
ds.Close()
ds = gdal.Open(f"{d}/fp.tif")
print("GTiff", ds.ReadAsArray().tolist())
band = ds.GetRasterBand(1)
with open(f"{d}/fp.tif", "rb") as f:
    f.seek(int(band.GetMetadataItem("BLOCK_OFFSET_0_0", "TIFF")))
    chunk = f.read(int(band.GetMetadataItem("BLOCK_SIZE_0_0", "TIFF")))

floatpred = {"shape": [2, 3], "dtype": "<f4", "axis": -1, "dist": 1}
stores = {
    "v2": {
        ".zgroup": {"zarr_format": 2},
        "fp/.zarray": {"zarr_format": 2, "shape": [2, 3], "chunks": [2, 3], "dtype": "<f4",
                       "order": "C", "fill_value": 0.0, "compressor": {"id": "zlib"},
                       "filters": [{"id": "imagecodecs_floatpred", **floatpred}]},
        "fp/0.0": chunk,
    },
    "v3": {
        "zarr.json": {"zarr_format": 3, "node_type": "group"},
        "fp/zarr.json": {"zarr_format": 3, "node_type": "array", "shape": [2, 3],
                         "data_type": "float32", "fill_value": 0.0,
                         "chunk_grid": {"name": "regular", "configuration": {"chunk_shape": [2, 3]}},
                         "chunk_key_encoding": {"name": "default", "configuration": {"separator": "/"}},
                         "codecs": [{"name": "imagecodecs_floatpred", "configuration": floatpred},
                                    {"name": "bytes", "configuration": {"endian": "little"}},
                                    {"name": "numcodecs.zlib", "configuration": {}}],
                         "dimension_names": ["y", "x"]},
        "fp/c/0/0": chunk,
    },
}
for version, files in stores.items():
    for key, value in files.items():
        os.makedirs(os.path.dirname(f"{d}/{version}/{key}"), exist_ok=True)
        with open(f"{d}/{version}/{key}", "wb") as f:
            f.write(value if isinstance(value, bytes) else json.dumps(value).encode())
    try:
        ar = gdal.OpenEx(f"{d}/{version}", gdal.OF_MULTIDIM_RASTER).GetRootGroup().OpenMDArray("fp")
        print(version, ar.ReadAsArray().tolist())
    except Exception as e:
        print(version, "ERROR", e)
