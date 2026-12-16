"""Icechunk driver gap C: file:// virtual chunk locations fail.

icechunk-python writes one virtual chunk at a file:// location; GDAL fails
"Cannot open file:///.../data.bin" even with ICECHUNK_ALLOW_LOCAL_CHUNK_LOCATION=YES.
icechunk-python 2.1.0 reads [0, 1, 2, 3] from the same repo.
Checked 2026-12-15 on 3.14.0beta1 (repo written outside, read in the Docker
image with the directory mounted at the same path).
"""
import tempfile

import icechunk
import zarr
from osgeo import gdal

gdal.UseExceptions()

d = tempfile.mkdtemp()
with open(f"{d}/data.bin", "wb") as f:
    f.write(bytes(range(4)))
prefix = f"file://{d}/"

config = icechunk.RepositoryConfig.default()
config.set_virtual_chunk_container(
    icechunk.VirtualChunkContainer(prefix, icechunk.local_filesystem_store(d))
)
repo = icechunk.Repository.create(icechunk.local_filesystem_storage(f"{d}/repo"), config=config)
with repo.transaction("main", message="one file:// virtual chunk") as store:
    zarr.group(store).create("a", shape=(4,), chunks=(4,), dtype="uint8", compressors=None)
    store.set_virtual_ref("/a/c/0", prefix + "data.bin", offset=0, length=4)

gdal.SetConfigOption("ICECHUNK_ALLOW_LOCAL_CHUNK_LOCATION", "YES")
ds = gdal.OpenEx(f"{d}/repo", gdal.OF_MULTIDIM_RASTER)
print(list(ds.GetRootGroup().OpenMDArray("a").Read()))
