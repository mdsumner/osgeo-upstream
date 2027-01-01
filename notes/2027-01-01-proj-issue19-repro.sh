#!/usr/bin/env bash
# Repros for 2027-01-01-proj-issue19-triage.md. Read-only; uses the PROJ tools on PATH.
#   bash 2027-01-01-proj-issue19-repro.sh
# Items 1 and 2 fetch grids from cdn.proj.org (PROJ_NETWORK=ON). A few seconds.
# To use a build: PATH=$P/bin:$PATH LD_LIBRARY_PATH=$P/lib PROJ_DATA=$P/share/proj bash ...
export PROJ_NETWORK=ON
RAD="+proj=pipeline +step +proj=unitconvert +xy_in=deg +xy_out=rad +step"
h() { printf '\n## %s\n' "$*"; }
cs() { local pt=$1; shift; echo "$pt" | cs2cs -f %.3f "$@"; }
proj 2>&1 | head -1

h "1 Dutch LAT-NLD depth to ETRS89 (9.8.1: height 30.393)"
cs "53.5 4 10" EPSG:9289 EPSG:4937
h "2 Vienna (9.8.1: 210.867) and Poolbeg (9.8.1: 63.417) heights to ETRS89"
cs "48.2 16.37 10" EPSG:4258+8881 EPSG:4937
cs "53.35 -6.25 10" EPSG:4258+7962 EPSG:4937
h "3 bipc round trip (want -80 10)"
echo "-80 10" | proj +proj=bipc +ns +R=6370997 | invproj -f %.6f +proj=bipc +ns +R=6370997
h "4 south pole round trip (want 20 -90); moll is the control"
for p in igh igh_o imoll imoll_o moll; do
  echo "$p: $(echo "20 -90 0 0" | cct -d 12 $RAD +proj=$p +R=6371000 | cct -d 6 -I $RAD +proj=$p +R=6371000 2>&1 | head -1)"
done
h "5 Esri Polar_Stereographic_Variant_B (want the first line twice)"
cs "-75 10" EPSG:4326 EPSG:9354
cs "-75 10" EPSG:4326 'PROJCS["WGS_1984_IBCSO_Polar_Stereographic",GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],PROJECTION["Polar_Stereographic_Variant_B"],PARAMETER["False_Easting",0.0],PARAMETER["False_Northing",0.0],PARAMETER["Longitude_Of_Origin",0.0],PARAMETER["Standard_Parallel_1",-65.0],UNIT["Meter",1.0]]'
h "6 simplified WKT2 (want each pair equal; EPSG:2263 is in US survey feet)"
cs "40.7 -74" EPSG:4269 EPSG:2263
cs "40.7 -74" EPSG:4269 "$(projinfo EPSG:2263 -o WKT2:2019_SIMPLIFIED --single-line -q)"
cs "46.8 2.337" EPSG:4275 EPSG:27572
cs "46.8 2.337" EPSG:4275 "$(projinfo EPSG:27572 -o WKT2:2019_SIMPLIFIED --single-line -q)"
h "7 wintri default lat_1: operation, then CRS"
echo "30 50 0 0" | cct -d 3 $RAD +proj=wintri +R=6371000
cs "30 50" +proj=longlat +R=6371000 +type=crs +to +proj=wintri +R=6371000 +type=crs
h "8 s2: a point and its antipode (the second should be refused)"
printf '10 20\n-170 -20\n' | proj -f %.4f +proj=s2 +lat_0=0 +lon_0=0 +ellps=WGS84
h "9 spherical laea through WKT1 (want both equal)"
cs "40 -80" EPSG:4267 EPSG:9311
cs "40 -80" EPSG:4267 "$(projinfo EPSG:9311 -o WKT1_GDAL --single-line -q)"
h "10 +R_C ignores lat_0 (want 1111322.480)"
echo "10 0" | proj -f %.3f +proj=merc +R_C +lat_0=30 +ellps=WGS84
h "11 t_epoch dropped between geocentric CRSs (the two lines should differ)"
cs "-713345.36 -4045608.96 4862789.04" --s_epoch 2010 --t_epoch 2002 EPSG:7789 EPSG:8253
cs "-713345.36 -4045608.96 4862789.04" --s_epoch 2010 EPSG:7789 EPSG:8253
h "12 ITRF2020 to IGS20 is offered but fails"
projinfo -s EPSG:9988 -t EPSG:10176 --summary
echo "3500000 1000000 5200000 2020" | cs2cs -f %.4f EPSG:9988 EPSG:10176
