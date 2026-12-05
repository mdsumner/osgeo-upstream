#!/usr/bin/env python3
"""Summarise nc_shim races from TSAN stderr logs.

For each report on the shim's global, takes the side(s) that held no mutex
created by netCDF driver code (hNCMutex), and prints, per distinct path:
the nc_* function, the driver function that called it, and the outermost
driver function (the entry point the application reached).

Usage: tsan_summary.py LOG [LOG...]
"""
import re
import sys
from collections import Counter

FRAME = re.compile(r"^\s+#\d+ (.+?) (\S+?):(\d+)(?::\d+)? \(")


def blocks(report):
    """Return [(held_mutex_ids, frames)] for the two access blocks."""
    out, cur = [], None
    for ln in report:
        m = re.match(r"\s+(?:Previous )?(?:[Rr]ead|[Ww]rite|[Aa]tomic \w+) of size \d+ at \S+ by (?:thread T\d+|main thread)(?: \(mutexes: ([^)]*)\))?:", ln)
        if m:
            cur = (set(re.findall(r"M\d+", m.group(1) or "")), [])
            out.append(cur)
            continue
        if cur is not None:
            f = FRAME.match(ln)
            if f:
                cur[1].append((f.group(1), f.group(2), int(f.group(3))))
            elif not ln.strip():
                cur = None
    return out


def nc_mutexes(report):
    """Mutex ids whose creation stack goes through frmts/netcdf."""
    ids, cur = set(), None
    for ln in report:
        m = re.match(r"\s+Mutex (M\d+) .*created at:", ln)
        if m:
            cur = m.group(1)
            continue
        if cur and "frmts/netcdf/" in ln:
            ids.add(cur)
        if not ln.strip():
            cur = None
    return ids


def short(func, path, line):
    func = re.sub(r"\(.*\)( const)?$", "", func)
    return f"{func} ({path.split('/gdal-tsan/')[-1]}:{line})"


paths, total = Counter(), 0
for log in sys.argv[1:]:
    report = []
    for ln in open(log, errors="replace"):
        if ln.startswith("WARNING: ThreadSanitizer"):
            report = []
        report.append(ln)
        if ln.startswith("SUMMARY: ThreadSanitizer") and "nc_shim.c" in ln:
            total += 1
            ncm = nc_mutexes(report)
            for held, frames in blocks(report):
                if held & ncm or not frames:
                    continue
                nc_fn = frames[0][0]
                drv = [f for f in frames[1:] if "frmts/netcdf/" in f[1]]
                if not drv:
                    continue
                paths[(nc_fn, short(*drv[0]), short(*drv[-1]))] += 1

print(f"{total} shim race reports; unlocked netCDF-C call paths:\n")
by_entry = {}
for (nc_fn, caller, entry), n in paths.items():
    by_entry.setdefault(entry, []).append((n, nc_fn, caller))
for entry in sorted(by_entry, key=lambda e: -sum(n for n, *_ in by_entry[e])):
    print(f"entry {entry}")
    for n, nc_fn, caller in sorted(by_entry[entry], reverse=True):
        print(f"  {n:4d}  {nc_fn:28s} from {caller}")
