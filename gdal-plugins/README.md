# gdal-plugins

Home page for a small family of GDAL plugins. Each one lives in its own
repository, builds against an installed GDAL, and adds a few `gdal` commands or
a driver that any GDAL client can then use: the command line, Python, R.

| Plugin | What it is for | What it adds | Status |
|---|---|---|---|
| [gdal-burn](https://github.com/hypertidy/gdal-burn) | Sparse rasterization: polygons, lines and points onto a grid as tables of runs and boundary cells, with exact coverage fractions | `BURN` driver; `gdal driver burn create`, `convert`, `info`, `materialize`, `zonal` | working draft |
| [gdal-blockinfo](https://github.com/hypertidy/gdal-blockinfo) | The raw blocks of rasters and multidimensional arrays as a table of byte references: file, offset, size, codec | `gdal mdim block-info`, `gdal raster block-info` | early |
| [gdal-uvwarp](https://github.com/hypertidy/gdal-uvwarp) | Reprojecting vector fields (currents, winds, ice drift) and turning `u, v` to the target grid's axes | `gdal raster reproject-uv`, `gdal raster rotate-uv` | discussion piece |
| [gdal-ragged](https://github.com/hypertidy/gdal-ragged) | NASA ocean colour level 3 bins, where position is worked out from a bin number, as vector or raster | `L3BIN` driver | discussion piece, first pilot |

What they share is an interest in the forms raster data takes when it isn't a
plain grid of pixels: runs, byte ranges, vector components, numbered cells.

## Using them

They need GDAL 3.12 or later and a C++17 compiler. Each builds the same way;
see its README for what else it needs.

```sh
git clone https://github.com/hypertidy/gdal-burn
cmake -S gdal-burn -B gdal-burn/build -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build gdal-burn/build
```

To use several at once, put the built `gdal_*.so` files in one folder and point
GDAL at it, keeping GDAL's own plugin folder in the list:

```sh
export GDAL_DRIVER_PATH=/path/to/my-plugins:$(gdal-config --plugindir)
```

## Ideas and problems

- About one plugin: open an issue in its repository. gdal-ragged is
  [asking for ideas](https://github.com/hypertidy/gdal-ragged/issues/1) now.
- About the family, or a gap in GDAL itself:
  [open one here](https://github.com/mdsumner/osgeo-upstream/issues).

## Not part of GDAL

These are independent experiments by Michael Sumner, written with Claude (an
LLM). They are not OSGeo or GDAL projects. GDAL's policy on AI tools (RFC 111)
means that none of this code is submitted to GDAL as it stands; any upstream
work is written separately by a person.
