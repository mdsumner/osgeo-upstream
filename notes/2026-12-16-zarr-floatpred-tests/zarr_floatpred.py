#!/usr/bin/env pytest
# Candidate tests for imagecodecs_floatpred in autotest/gdrivers/zarr_driver.py
# (fixtures in data/zarr/v2 and data/zarr/v3 next to this file).

import array
import json

import pytest

from osgeo import gdal

FLOATPRED_VALUES = [1.5, 2.25, -3.0, 0.5, 7.0, 100.25]  # exact in f2, f4 and f8


@pytest.mark.parametrize("fmt", ["v2", "v3"])
@pytest.mark.parametrize("dtype", ["f2", "f4", "f8"])
def test_zarr_read_imagecodecs_floatpred(fmt, dtype):

    if False:
        import imagecodecs.numcodecs
        import imagecodecs.zarr
        import zarr

        imagecodecs.zarr.register_codecs()

        if fmt == "v2":
            # V2 filter, as tifffile writes in kerchunk references
            kwargs = {
                "zarr_format": 2,
                "filters": [imagecodecs.numcodecs.Floatpred(shape=[2, 3], dtype=dtype)],
            }
        else:
            # V3 array-to-bytes codec (no "bytes" codec)
            kwargs = {"zarr_format": 3, "serializer": imagecodecs.zarr.Floatpred()}
        z = zarr.create_array(
            store=f"data/zarr/{fmt}/imagecodecs_floatpred_{dtype}.zarr",
            shape=[2, 3],
            chunks=[2, 3],
            dtype=dtype,
            compressors=None,
            overwrite=True,
            **kwargs,
        )
        z[:] = [FLOATPRED_VALUES[0:3], FLOATPRED_VALUES[3:6]]

    filename = f"data/zarr/{fmt}/imagecodecs_floatpred_{dtype}.zarr"
    ds = gdal.Open(filename, gdal.OF_MULTIDIM_RASTER)
    rg = ds.GetRootGroup()
    assert rg
    ar = rg.OpenMDArray(rg.GetMDArrayNames()[0])
    assert ar
    assert ar.Read(
        buffer_datatype=gdal.ExtendedDataType.Create(gdal.GDT_Float64)
    ) == array.array("d", FLOATPRED_VALUES)


@pytest.mark.parametrize("fmt", ["v2", "v3"])
@pytest.mark.parametrize("dtype", ["<f2", "<f4", "<f8"])
def test_zarr_read_imagecodecs_floatpred_tiff_strip(tmp_vsimem, fmt, dtype):
    """A PREDICTOR=3 strip written by libtiff, as the only chunk of an array
    with the metadata tifffile (V2) and virtual-tiff (V3) write for it."""

    datatype = {
        "<f2": gdal.GDT_Float16,
        "<f4": gdal.GDT_Float32,
        "<f8": gdal.GDT_Float64,
    }[dtype]
    tif = str(tmp_vsimem / "fp.tif")
    with gdal.GetDriverByName("GTiff").Create(
        tif, 3, 2, 1, datatype, ["COMPRESS=DEFLATE", "PREDICTOR=3"]
    ) as ds:
        ds.GetRasterBand(1).WriteRaster(
            0,
            0,
            3,
            2,
            array.array("d", FLOATPRED_VALUES).tobytes(),
            buf_type=gdal.GDT_Float64,
        )
    with gdal.Open(tif) as ds:
        band = ds.GetRasterBand(1)
        offset = int(band.GetMetadataItem("BLOCK_OFFSET_0_0", "TIFF"))
        size = int(band.GetMetadataItem("BLOCK_SIZE_0_0", "TIFF"))
    with gdal.VSIFile(tif, "rb") as f:
        f.seek(offset)
        chunk = f.read(size)

    floatpred = {"shape": [2, 3], "dtype": dtype, "axis": -1, "dist": 1}
    if fmt == "v2":
        files = {
            ".zarray": {
                "zarr_format": 2,
                "shape": [2, 3],
                "chunks": [2, 3],
                "dtype": dtype,
                "order": "C",
                "fill_value": 0.0,
                "compressor": {"id": "zlib"},
                "filters": [{"id": "imagecodecs_floatpred", **floatpred}],
            },
            "0.0": chunk,
        }
    else:
        # array-to-array codec followed by "bytes"
        files = {
            "zarr.json": {
                "zarr_format": 3,
                "node_type": "array",
                "shape": [2, 3],
                "data_type": {"<f2": "float16", "<f4": "float32", "<f8": "float64"}[
                    dtype
                ],
                "fill_value": 0.0,
                "chunk_grid": {
                    "name": "regular",
                    "configuration": {"chunk_shape": [2, 3]},
                },
                "chunk_key_encoding": {
                    "name": "default",
                    "configuration": {"separator": "/"},
                },
                "codecs": [
                    {"name": "imagecodecs_floatpred", "configuration": floatpred},
                    {"name": "bytes", "configuration": {"endian": "little"}},
                    {"name": "numcodecs.zlib", "configuration": {}},
                ],
            },
            "c/0/0": chunk,
        }
    store = tmp_vsimem / "fp.zarr"
    for key, value in files.items():
        gdal.MkdirRecursive(str((store / key).parent), 0o755)
        with gdal.VSIFile(str(store / key), "wb") as f:
            f.write(value if isinstance(value, bytes) else json.dumps(value).encode())

    ds = gdal.OpenEx(str(store), gdal.OF_MULTIDIM_RASTER)
    rg = ds.GetRootGroup()
    ar = rg.OpenMDArray(rg.GetMDArrayNames()[0])
    assert ar.Read(
        buffer_datatype=gdal.ExtendedDataType.Create(gdal.GDT_Float64)
    ) == array.array("d", FLOATPRED_VALUES)
