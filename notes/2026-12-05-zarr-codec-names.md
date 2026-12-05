# Zarr codec names: registered, `numcodecs.*`, `imagecodecs_*`, 2026-12-05

Follows the request for `numcodecs.zstd` + `imagecodecs_delta` (GHRSST MUR,
LEDGER 2026-12-05). Asks how far "more imagecodecs ids" goes, and what
standing each kind of name has. Sources checked 2026-12-05: GDAL master
`b43a766a`, zarr-extensions `844a8817` (2026-11-14), virtual-tiff `9d952019`
(2026-04-29), imagecodecs 2026.6.26. See also
[2026-11-03-zarr-codec-gaps.md](2026-11-03-zarr-codec-gaps.md).

## Three kinds of name

| Kind | Standing | Examples |
|---|---|---|
| Registered Zarr V3 names | zarr-extensions, "the normative source for registering names of Zarr v3 extensions"; 18 codecs | `zstd`, `gzip`, `blosc`, `jpeg`, `packbits`, `zfp`, `bitround`, `scale_offset`, `cast_value`; no delta or predictor |
| `numcodecs.<id>` | zarr-python's V3 wrappers (`zarr.codecs.numcodecs`); de facto through zarr-python, not registered | `numcodecs.zlib`, `numcodecs.shuffle` (GDAL >= 3.14, #15565), `numcodecs.zstd`, `numcodecs.pcodec` |
| `imagecodecs_<id>` | imagecodecs' numcodecs ids, 80 in 2026.6.26. Legitimate in V2 (numcodecs ids are V2's only registry); unregistered in V3. virtual-tiff warns they "are not in the Zarr version 3 specification and may not be supported by other zarr implementations" | `imagecodecs_delta`, `imagecodecs_lerc`, `imagecodecs_zstd` |

Registered list: `bitround blosc bytes cast_value conditional crc32c gzip jpeg
n5_default packbits reshape scale_offset sharding_indexed transpose vlen-bytes
vlen-utf8 zfp zstd`.

## The subset that matters: TIFF virtualisation

virtual-tiff (`src/virtual_tiff/constants.py` `COMPRESSORS`,
`src/virtual_tiff/imagecodecs.py`) writes 15 imagecodecs ids:

- predictors (array to array): `delta`, `floatpred`
- compressors: `deflate` (PixTIFF 50013), `jetraw`, `jpeg`, `jpeg8`,
  `jpeg2k`, `jpegxr`, `jpegxl`, `lerc`, `lzw`, `packbits`, `png`, `webp`,
  `zstd`
- TIFF deflate (8, 32946) is written as `numcodecs.zlib`, LZMA as
  `numcodecs.lzma`.

The other 65 imagecodecs ids (avif, heif, exr, dds, tga, meshopt, ...) have
no producer on this path. raad.virtualize writes `imagecodecs_delta` and
`numcodecs.zstd` (`py/render_icechunk.py` `v3_codecs()`).

## One bitstream, several names

- TIFF ZSTD (50000): `imagecodecs_zstd` (virtual-tiff, with the comment
  "numcodecs.zstd fails w/ unknown sizes"), `numcodecs.zstd`
  (raad.virtualize), `zstd` (registered).
- `jpeg` and `packbits` are registered, but virtual-tiff writes
  `imagecodecs_jpeg` and `imagecodecs_packbits`.

## GDAL today (master `b43a766a`)

- V2: an unknown compressor or filter id falls back to
  `CPLGetDecompressor(id)` (`zarr_v2_array.cpp:700`, `:1994`, `:2037`), so a
  decompressor registered under an imagecodecs id is enough. Precedent:
  `imagecodecs_tiff` (`zarr_compressors.cpp:99`, `zarr_v2_array.cpp:1987`),
  which decodes a whole TIFF through GTiff.
- V3: explicit dispatch, one class per name
  (`zarr_v3_codec_sequence.cpp`; anything else is "Unsupported codec",
  line 139).
- Named CPL decompressors: `blosc delta gzip lz4 lzma zlib zstd`; the Zarr
  driver adds `fixedscaleoffset imagecodecs_tiff quantize shuffle`. CPL
  `delta` is numcodecs delta (flattened), not TIFF PREDICTOR=2.
- Decoders for most TIFF compressions exist (LZW, PackBits, JPEG, LERC,
  WebP, JXL, JPEG2000, PNG), but inside GTiff/libtiff and the raster
  drivers, not as CPL decompressors.

So: aliases of zstd-like names are a few lines each; the predictors are
small new filters; the image codecs need each decoder exposed at the CPL
level first.

## Implications

- A bounded scope is "what TIFF virtualisers write", not "imagecodecs".
- Part of the naming is upstream of GDAL: producers could write registered
  names where they exist (`zstd`, `jpeg`, `packbits`), and delta and
  floatpred could be registered in zarr-extensions. Until then every reader
  accepts aliases.
- Open upstream threads: GDAL issue 13050 (`imagecodecs_lerc`, open since
  2025-09), 14833 (arrays with an unsupported codec left out of the
  listing).

## Not checked

- Whether the registered `jpeg` config can carry TIFF JPEG's shared
  JPEGTables, as `imagecodecs_jpeg` does.
- Whether GDAL's zstd decoder handles frames without a content size (the
  "unknown sizes" case). It decodes into a buffer sized from the chunk
  shape, so probably.

## Checks

```bash
# imagecodecs ids
python3 -I -c "from imagecodecs import numcodecs as n; print(sorted({getattr(getattr(n,a),'codec_id',None) for a in dir(n)} - {None}))"
# registered V3 codec names
gh api repos/zarr-developers/zarr-extensions/contents/codecs --jq '.[].name'
# virtual-tiff mapping
gh api repos/virtual-zarr/virtual-tiff/contents/src/virtual_tiff/constants.py --jq .content | base64 -d | sed -n '/COMPRESSORS/,/^}/p'
# GDAL named decompressors
git show origin/master:port/cpl_compressor.cpp | grep -o 'pszId = \*/ *"[a-z0-9_]*"'
```
