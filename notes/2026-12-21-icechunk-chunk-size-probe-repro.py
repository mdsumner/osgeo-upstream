import json
from osgeo import gdal

gdal.UseExceptions()
gdal.SetConfigOption("AWS_NO_SIGN_REQUEST", "YES")
gdal.SetConfigOption("CPL_VSIL_NETWORK_STATS_ENABLED", "YES")
ds = gdal.OpenEx("ICECHUNK:/vsis3/icechunk-public-data/v1/era5_weatherbench2/repo?branch=main", gdal.OF_MULTIDIM_RASTER)
a = ds.GetRootGroup().OpenMDArrayFromFullname("/1x721x1440/2m_temperature")
for t in (312509, 312510):
    a.ReadAsArray(array_start_idx=[t, 0, 0], count=[1, 1, 1])
for name, v in json.loads(gdal.NetworkStatsGetAsSerializedJSON())["handlers"]["vsis3"]["files"].items():
    if "/chunks/" in name:
        print(name.rsplit("/", 1)[1], {k: a["methods"]["GET"] for k, a in v["actions"].items()})
