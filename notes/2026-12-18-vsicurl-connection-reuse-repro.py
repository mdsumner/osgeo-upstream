import time
from osgeo import gdal

gdal.UseExceptions()
gdal.SetConfigOption("AWS_NO_SIGN_REQUEST", "YES")
for key in ["XGKZN093W3GS3F3XBEMG", "TS0DG1PC5WNEEZFZH77G", "59WHDZFYZRFX7RG9Q87G"]:
    t0 = time.time()
    f = gdal.VSIFOpenL("/vsis3/icechunk-public-data/v1/era5_weatherbench2/chunks/" + key, "rb")
    gdal.VSIFReadL(1, 2352153, f)
    gdal.VSIFCloseL(f)
    print(f"{time.time() - t0:.2f} s")
