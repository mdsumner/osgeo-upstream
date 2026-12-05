#!/usr/bin/env bash
# Build nc_mt_repro (plain) and nc_mt_repro_shim (with the nc_* race shim)
# against a TSAN-instrumented GDAL install, then run one case.
#
#   PREFIX=~/gdal-tsan/install ./run.sh build
#   ./run.sh run  shim|plain  WORKERS ROUNDS OPS
#
# TSAN in GCC 13 fails on kernels with 32 bits of mmap ASLR ("unexpected
# memory mapping"), hence setarch -R.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
PREFIX=${PREFIX:-$HOME/gdal-tsan/install}
OUT=${OUT:-$HOME/gdal-tsan/repro}
CXXFLAGS="-std=c++20 -fsanitize=thread -g -O1 -fno-omit-frame-pointer"

case "${1:-}" in
build)
    mkdir -p "$OUT"
    python3 "$here/gen_nc_shim.py" "$PREFIX/lib/libgdal.so" "$OUT/nc_shim.c"
    gcc -fsanitize=thread -g -O1 -c "$OUT/nc_shim.c" -o "$OUT/nc_shim.o"
    common=(-I"$PREFIX/include" "$here/nc_mt_repro.cpp"
            -L"$PREFIX/lib" -Wl,-rpath,"$PREFIX/lib" -lgdal -lnetcdf)
    g++ $CXXFLAGS -o "$OUT/nc_mt_repro" "${common[@]}"
    # --export-dynamic puts the wrappers in the dynamic symbol table, so
    # libgdal's nc_* references bind to them.
    g++ $CXXFLAGS -rdynamic -o "$OUT/nc_mt_repro_shim" "$OUT/nc_shim.o" \
        "${common[@]}" -ldl
    ;;
run)
    variant=$2; shift 2
    bin="$OUT/nc_mt_repro"; [ "$variant" = shim ] && bin="$OUT/nc_mt_repro_shim"
    dir=$(mktemp -d "$OUT/run.XXXX"); rmdir "$dir"
    # suppress_equal_addresses=0: the shim's races all share one address.
    TSAN_OPTIONS="${TSAN_OPTIONS:-halt_on_error=0 suppress_equal_addresses=0 history_size=7 second_deadlock_stack=1}" \
        setarch "$(uname -m)" -R "$bin" "$dir" "$@"
    ;;
*)
    sed -n '2,9p' "$0"; exit 2 ;;
esac
