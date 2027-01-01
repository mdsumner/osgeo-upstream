# PROJ: triage of rust-proj-capability issue 19, 2027-01-01

Source: [rust-proj-capability#19](https://github.com/mdsumner/rust-proj-capability/issues/19), a list of
PROJ, EPSG and pyproj problems raised by LLM tools and posted by ttomasz, who had not yet verified
them. ttomasz is free to file any of these; check PROJ for new issues and PRs before filing one from here.

- Repro: [2027-01-01-proj-issue19-repro.sh](2027-01-01-proj-issue19-repro.sh) (about a second; items 1 and 2
  fetch grids).
- Run on PROJ 9.9.0 and on master 3fe83f7 (2027-01-01, EPSG v13.112). 9.8.1 baseline from the
  pyproj 3.8.0 wheel. Every item below is still present on master.
- "Fix tried" means a throwaway local build, not a patch to send. gie gave the same passes and failures
  as unpatched master (19 fail in this setup on every build, with grids from the CDN). ctest was not run.
- No tests exist for these cases yet. Nothing has been sent to PROJ.

## Candidates to file, in suggested order

| # | Problem | Size | Cause | Fix tried |
|---|---|---|---|---|
| 1 | LAT-NLD and MSL-NLD depth to ETRS89 only flips the sign. **Regression**, 9.8.1 was right | 40 m | see below | yes, works |
| 2 | `bipc` forward wrong where the cones meet | up to 351 km; 2039 of 4900 points over 1 m | `bipc.cpp`: `pow(al, n)` should be `pow(tan(al), n)`, as in the inverse | yes, 0 of 4900 |
| 3 | `igh`, `igh_o`, `imoll`, `imoll_o` cannot invert the south pole | error returned | `xy.y < -y90 + EPSLN` should be `- EPSLN` | yes, works |
| 4 | Vienna (EPSG:8881) and Poolbeg (EPSG:7962) heights to ETRS89 come back unchanged. **Regression** | 201 m, 53 m | search through a second height CRS does not try the national ETRS89 realizations (the issue's reading, not traced here) | no |
| 5 | Esri `Polar_Stereographic_Variant_B` read with standard parallel 0, silently | thousands of km | only Variant A in `esriparammappings.cpp` | no |
| 6 | `WKT2_*_SIMPLIFIED` reads back in the wrong units | 684 km (EPSG:2263), 579 km (EPSG:27572) | writer drops units equal to the axis unit; reader assumes metre and degree | no |
| 7 | `wintri` without `lat_1`: acos(2/pi) as an operation, 0 as a CRS | 606 km at (30, 50) | `paramsWink2` in `parammappings.cpp` has no default | no |
| 8 | `s2` forward accepts the far side of a face | antipode gets valid-looking coordinates | `ValidFaceXYZtoUV` used; the checked `FaceXYZtoUV` is never called from `s2_forward` | yes, works |
| 9 | "(Spherical)" laea through WKT1 comes back ellipsoidal | 4.2 km (EPSG:9311) | WKT1 has no spherical method name | no |
| 10 | `deformation` reverse iteration steps the wrong way | 0.07 to 0.12 mm at dt=60 | signs in `pj_deformation_reverse_shift` | yes, 0.000000 mm |

Notes:

- **1.** EPSG deprecated 10350 and 10351 (from ETRS89). The replacements 12217 (method 1121) and 12218
  (method 1122) start from ETRS89-NLD [AGRS2010]. The issue says only 1116 and 1121 were left; in
  v13.112 both kinds have live replacements, but 12218 is not reached from plain ETRS89. Adding
  "1116" and "1121" to the method list in `singleoperation.cpp` (1109 and 1127, the same kind, are
  already there) lets PROJ use 12217 and gives 30.393 again, to EPSG:4937 and EPSG:4979. It does not
  change item 4, so the two are separate reports.
- **3.** In the rust-proj-capability suite this accounts for 11 of igh's 15 inverse failures. The other 4
  are exactly at lon +-180 at the poles and remain. Open PR
  [OSGeo/PROJ#5003](https://github.com/OSGeo/PROJ/pull/5003) is about other domain checks.
- **6.** OGC 18-010r7 is said to contradict itself here (9.3.4 against annex B.6.3); read both before
  choosing writer or reader. The count of 1704 affected CRSs was not rechecked.
- **7.** No other projection in `proj -l` differs between the two routes with only `+R` given, at (30, 50).

## Add to an existing PROJ issue

- `+R_C` ignores `lat_0`: [OSGeo/PROJ#4947](https://github.com/OSGeo/PROJ/issues/4947), closed for lack of
  context, which was given afterwards. `+proj=merc +R_C +lat_0=30` gives 1109462.576 at lon 10;
  the conformal sphere at 30 deg gives 1111322.480.
- EPSG:10638 to 10644 "Mismatched units": same error as
  [OSGeo/PROJ#4956](https://github.com/OSGeo/PROJ/issues/4956). Open PR
  [#4995](https://github.com/OSGeo/PROJ/pull/4995) may fix it; not tried.

## Ask, or known

- `+R_A` with `+datum=WGS84` against `+ellps=WGS84` as an operation: 13.6 km. May be partly intended.
- `--s_epoch` overrides a coordinate's own epoch. The docs do not say which wins.
- `--t_epoch` is ignored between geocentric CRSs joined by one operation (EPSG:7789 to 8253).
- EPSG:9988 to 10176 is offered but fails (method 1065 not implemented).
- EPSG:31300 (Belge Lambert 72) is 745 m off. Known: the `conversion.cpp` docs say the formulas used
  are "incorrectly, the ones of the regular LCC_2SP method".
- CRS identification from PROJ's own WKT1: EPSG:2180 at 25 %, EPSG:4037 taken for EPSG:32635.

## For pyproj, not PROJ

- `Transformer.from_crs` segfaults when a CRS is missing from proj.db (confirmed, pyproj 3.8.0).
- `Proj("EPSG:3973")` and `Transformer` differ by 13.6 km, through `+R_A` with `+datum` (confirmed).

## Not verified

- EPSG section: 9104 in v13.113 (it still chains in v13.112; ttomasz has asked EPSG), Guidance Note
  7-2, the WKT archive, operation 1052, and most dataset items. For 6305 the issue's own arithmetic
  reproduces, but its inputs were not checked against EPSG. Seen in v13.112: the short Modified
  Krovak co-latitude (5219, 5511) and trailing spaces in the names of 10551 and 11047.
- PROJ: the WKT read-back table and the reverse NADCON5 figures.

## Before filing

PROJ's [AI tool policy](https://proj.org/community/ai_tool_policy.html) covers issues as well as code: declare
the tool use, and file only what has been read and understood. Small separate reports fit it best.
PR [#4944](https://github.com/OSGeo/PROJ/pull/4944), a large AI-assisted one over the same projections, was
closed over its author's identity, not on its content.
