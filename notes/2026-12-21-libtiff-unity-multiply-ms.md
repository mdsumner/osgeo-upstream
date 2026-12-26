# Internal libtiff fails to build with CMAKE_UNITY_BUILD=ON: duplicate static multiply_ms, 2026-12-21

Found in my local GDAL build (`cfg` + `bld` aliases: `-DCMAKE_UNITY_BUILD=ON
-DGDAL_USE_TIFF_INTERNAL=ON -DGDAL_USE_GEOTIFF_INTERNAL=ON`, gcc, Ubuntu). Local HEAD
`7da4a1c4d3`. OSGeo/gdal master fetched the same day has no fix.

**Kind:** build bug. Workaround exists.

## Error

```
frmts/gtiff/libtiff/gdal_libtiff_symbol_rename.h:177:21: error: redefinition of 'gdal_multiply_ms'
  177 | #define multiply_ms gdal_multiply_ms
frmts/gtiff/libtiff/tif_luv.c:2507:17: note: in expansion of macro 'multiply_ms'
...previous definition... frmts/gtiff/libtiff/tif_pixarlog.c:1139:17
gmake[2]: *** [frmts/gtiff/libtiff/CMakeFiles/libtiff.dir/build.make:90: .../Unity/unity_4_c.c.o] Error 1
```

## Cause

- `tif_luv.c` and `tif_pixarlog.c` each define `static tmsize_t multiply_ms(TIFF *, const char *,
  tmsize_t, tmsize_t)`, a wrapper around `_TIFFMultiplySSize()`. Both copies have been there
  since before the 2021 move to the top level (`git log -S multiply_ms`), so the clash was
  always latent.
- With unity builds, CMake compiles the sources in batches of 8 (`CMAKE_UNITY_BUILD_BATCH_SIZE`
  default), each batch as one translation unit. Two file-static functions with the same name
  in one batch are a redefinition.
- `671597d043` (2026-12-19, "GTiff/internal libtiff/LIBERTIFF: add read-only support for
  JPEG2000-in-TIFF") added `tif_jpeg2000.c` mid-list in `frmts/gtiff/libtiff/CMakeLists.txt`.
  Before that, `tif_pixarlog.c` was .c file 32, the last slot of batch 3, and `tif_luv.c` was
  35 (batch 4). Afterwards they are 33 and 36, both in batch 4. Generated
  `build/.../Unity/unity_4_c.c` holds pixarlog, tile, extension, luv, predict, version, lerc,
  hash_set.
- The optional sources (`tif_jpeg.c`, `tif_ojpeg.c`, `tif_jpeg_12.c`) are appended by
  `target_sources()` after the main list, so they don't move the early batches.
- `gdal_libtiff_symbol_rename.h` lists `#define multiply_ms gdal_multiply_ms` twice (lines
  176-177). That's harmless because the redefinition is identical, but it shows the generator
  saw the symbol in two objects.

## Why CI doesn't catch it

From the workflow files: the jobs with unity on (alpine `build.sh`, Windows conda in
`windows_build.yml:383`, `ci/travis/osx`) use system or conda libtiff (alpine installs
`tiff-dev`). The jobs that use internal libtiff (coverage, asan, ubuntu_26.04, armhf, s390x)
don't set `CMAKE_UNITY_BUILD`, so it defaults to off.

## Checks

- I added `set_property(TARGET libtiff PROPERTY UNITY_BUILD OFF)` after
  `set_target_properties(libtiff PROPERTIES CXX_STANDARD 11)` in
  `frmts/gtiff/libtiff/CMakeLists.txt`. With it, libtiff built and the full build finished
  (exit 0). I reverted it, so the checkout is clean.
- GDAL already does the same for its other bundled C libraries:
  `frmts/png/libpng/CMakeLists.txt:26`, `frmts/zlib/CMakeLists.txt:35`,
  `frmts/jpeg/libjpeg/CMakeLists.txt:64`. libtiff is the one without it.

## Workaround

Configure with `-DCMAKE_UNITY_BUILD=OFF` (the new `cfgnu` alias; `cfg` now takes extra cmake
args). The cost is a full non-unity rebuild.

## Possible upstream asks (decide; text to be written by me)

- GDAL: the one-line `UNITY_BUILD OFF` for the `libtiff` target, matching libpng, zlib and
  libjpeg. It holds up against future libtiff resyncs and file-order changes. Cost: libtiff is
  compiled file by file in unity builds.
- Or rename one of the two helpers upstream in libtiff (gitlab.com/libtiff/libtiff, e.g. a
  codec prefix like the other file-statics), or use `_TIFFMultiplySSize()` directly. GDAL
  would then pick it up on the next resync. This fixes the name clash but not the general
  fragility.
- Optionally, a CI job with unity on and internal libtiff/libgeotiff.
