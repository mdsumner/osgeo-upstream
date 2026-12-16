"""Icechunk driver: vcc:// chunk location in a file:// container fails.

Expected [0, 1, 2, 3] (icechunk-python reads that from the same repo).
GDAL with PR 15742 (22c25a3760): "Cannot open vcc://local/data.bin".
Needs icechunk-python >= 2.3 (named virtual chunk containers).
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
    icechunk.VirtualChunkContainer(prefix, icechunk.local_filesystem_store(d), name="local")
)
repo = icechunk.Repository.create(icechunk.local_filesystem_storage(f"{d}/repo"), config=config)
with repo.transaction("main", message="one vcc:// virtual chunk") as store:
    zarr.group(store).create("a", shape=(4,), chunks=(4,), dtype="uint8", compressors=None)
    store.set_virtual_ref("/a/c/0", "vcc://local/data.bin", offset=0, length=4)

gdal.SetConfigOption("ICECHUNK_ALLOW_LOCAL_CHUNK_LOCATION", "YES")
ds = gdal.OpenEx(f"{d}/repo", gdal.OF_MULTIDIM_RASTER)
print(list(ds.GetRootGroup().OpenMDArray("a").Read()))
