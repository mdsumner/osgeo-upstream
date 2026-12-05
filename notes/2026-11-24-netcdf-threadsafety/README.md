# netCDF driver: netCDF-C calls made without hNCMutex (GDAL 15571), 2026-11-24

Upstream: [OSGeo/gdal#15571](https://github.com/OSGeo/gdal/issues/15571)
"netCDF driver is not thread safe" (macOS, GDAL 3.13.3 through the Rust
`gdal` crate; one dataset per thread; stderr shows "Error 2: No such file or
directory"; their attached C++ repro segfaults under TSAN with 2+ workers).

Tested on GDAL master `6d7a6388` (2026-11-22), built with TSAN (GCC 13.3,
`-O1 -g`, only the netCDF driver), Ubuntu 24.04: netCDF-C 4.9.2, HDF5
1.10.10 (built thread-safe).

**Tooling.** `nc_mt_repro.cpp`, `gen_nc_shim.py`, `tsan_summary.py`,
`run.sh` and `lock-experiment.patch` were written with tooling in this
tracker. They are reference material: upstream code, tests, commit messages
and issue or PR text are mine to write.

## Findings

1. **The upstream repro is not valid as a GDAL repro.** Its workers call
   netCDF-C directly (`CheckUpdates()`: `nc_open`, `nc_inq_varid`,
   `nc_get_att_text`, `nc_close`). The driver's `hNCMutex` is internal, so
   nothing orders those calls against GDAL's. `nc_mt_repro.cpp` keeps their
   file and operations but uses only the GDAL API in the workers.

2. **Six driver entry points call netCDF-C without `hNCMutex`.** Each one is
   reached through the public API, on a dataset owned by one thread. Found by
   `nc_shim`: it wraps every `nc_*` that libgdal imports and writes one shared
   global, so TSAN reports any two netCDF-C calls that no lock orders. The
   unlocked side is the one holding no mutex created in `frmts/netcdf`.

   | Entry point (master `6d7a6388`) | netCDF-C calls seen |
   |---|---|
   | `netCDFRasterBand::GetMetadata()` -> lazy `CreateMetadataFromOtherVars()` (`netcdfdataset.cpp:1953`) | `nc_inq_varndims`, `nc_inq_vartype`, `nc_get_vara_double` |
   | `netCDFRasterBand::SetMetadataItem()` (`netcdfdataset.cpp:1155`) | `nc_put_att_text`; from the source, also `nc_redef` via `SetDefineMode` on non-NC4 files (the repro file is NC4) |
   | `netCDFDataset::SetMetadataItem()` (`netcdfdataset.cpp:3002`) | `nc_put_att_text` (and `nc_redef`, as above) |
   | `netCDFVariable::GetSpatialRef()` (`netcdfmultidim.cpp:2689`) | `nc_inq_grpname_len`, `nc_inq_grpname_full`, `nc_inq_varname`, `nc_inq_varnatts`, `nc_inq_attname`, `nc_inq_att`, `nc_get_att_text`, `nc_get_att_double`, `nc_inq_varid` |
   | `netCDFVariable::SetUnit("")` (`netcdfmultidim.cpp:2667`) | `nc_del_att` |
   | `netCDFVariable::GetRawNoDataValue()` (`netcdfmultidim.cpp:3798`) | `nc_inq_var_fill` |

   The shim only sees paths the repro exercises; this is not a full audit.

3. **Visible effect: wrong metadata.** With raster reads and multidim reads
   in parallel (`OPS=rm`, 4 workers, 20 rounds), band 1's `NETCDF_DIM_time`
   comes back as `9.486060400151934e-322` instead of `0` (2 of 2 runs; `rmu`
   3 of 3). Pixels stay correct. The value is a small integer's bit pattern
   read as a double, i.e. the coordinate value was never written.

4. **Adding the lock fixes it.** `lock-experiment.patch` (diagnostic only)
   adds `CPLMutexHolderD(&hNCMutex)` to the six functions. Then `rm` passes
   3 of 3, `rmu` 2 of 2, the shim run gives 0 reports, and TSAN reports no
   lock-order inversion.

5. **Not a 3.13 regression in the driver.** All six functions take no lock in
   3.12.2, 3.13.3 and master, with identical bodies apart from
   `STARTS_WITH` -> `cpl::starts_with` in `netCDFDataset::SetMetadataItem`.
   The v3.12.2..v3.13.3 diff of `frmts/netcdf` changes no locking. What
   changed for the reporter is more likely their netCDF-C/HDF5 builds or
   timing.

6. **Separate bug, deterministic, single thread: `SetMetadataItem` reports
   the opposite result.** `if (!NCDFPutAttr(...)) return CE_Failure;` at
   `netcdfdataset.cpp:1182` (band) and `:3026` (dataset). `NCDFPutAttr`
   returns `CPLErr`, so a successful write returns `CE_Failure` and a failed
   one returns `CE_None`. In the repro every write is misreported (160 of 160).
   Line 9208 uses `!= CE_None` correctly. The check is the same in 3.8.0,
   3.10.0, 3.12.2 and 3.13.3. The autotests do not check this return value.

7. **Core: `GDALDriver::Open()` writes `pfnOpen` on every call.**
   `pfnOpen = GetOpenCallback();` (`gcore/gdaldriver.cpp:102`) races with
   reads at `gdal_driver.h:139` and `gdaldataset.cpp:4377`. It is the only
   TSAN warning left after the lock experiment. For built-in drivers it
   rewrites the same value. It applies to every driver, and has been there
   since 8ca529876b (2023-11-01, deferred plugin loading).

## Not reproduced

- "Error 2: No such file or directory". That is not the format of GDAL's
  default handler (`ERROR n:`) or of the driver's `NCDF_ERR`
  (`netcdf error #n`); probably the reporter's Rust handler.
- The SEGV in `H5CX_set_vol_wrap_ctx`. Ubuntu's HDF5 is thread-safe; the
  crash in HDF5's API context in their trace fits a HDF5 built without
  thread safety, but I have not checked their build.
- Side observation: HDF5-DIAG error stacks (e.g. missing
  `_QuantizeBitRoundNumberOfSignificantBits`) print from worker threads even
  with one worker. Probable cause (not checked): netCDF-C turns HDF5
  auto-printing off once, in the thread that initialises it, and thread-safe
  HDF5 keeps that setting per thread.

## Run it

```bash
# TSAN GDAL (any tree; here a worktree of upstream master at ~/gdal-tsan)
F="-fsanitize=thread -g -O1 -fno-omit-frame-pointer"
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=RelWithDebInfo \
  -DCMAKE_C_FLAGS="$F" -DCMAKE_CXX_FLAGS="$F" \
  -DCMAKE_C_FLAGS_RELWITHDEBINFO="-O1 -g" -DCMAKE_CXX_FLAGS_RELWITHDEBINFO="-O1 -g" \
  -DCMAKE_EXE_LINKER_FLAGS=-fsanitize=thread -DCMAKE_SHARED_LINKER_FLAGS=-fsanitize=thread \
  -DCMAKE_INSTALL_PREFIX=$HOME/gdal-tsan/install \
  -DGDAL_BUILD_OPTIONAL_DRIVERS=OFF -DOGR_BUILD_OPTIONAL_DRIVERS=OFF \
  -DGDAL_ENABLE_DRIVER_NETCDF=ON -DBUILD_PYTHON_BINDINGS=OFF \
  -DBUILD_JAVA_BINDINGS=OFF -DBUILD_CSHARP_BINDINGS=OFF -DBUILD_TESTING=OFF \
  -DCMAKE_UNITY_BUILD=ON
cmake --build build --parallel 30 && cmake --install build

# repro and shim (binaries in ~/gdal-tsan/repro)
./run.sh build
./run.sh run plain 1 5        # PASS, SetMetadataItem_CE_Failure_but_written=10
./run.sh run plain 4 20 rm    # FAIL; stderr: worker N: read a after closing b: got band1 t=9.486...e-322
./run.sh run shim 4 10 rmu 2> shim.err; ./tsan_summary.py shim.err
```

`run.sh` runs under `setarch -R`: GCC 13's TSAN fails on kernels with 32-bit
mmap ASLR ("unexpected memory mapping").
