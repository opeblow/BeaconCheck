# Geodesy sources and open decisions

## Precision tolerance

The engine default is configurable at 1:5000, following the PRD. The PRD cites a QGIS plugin for that value. A 1:3000 closing-error provision appears in Kogi State's *Survey Law* (Chapter S-17; KGSL No. 1 of 1991; Cap R10), subsidiary *Survey Regulations*, Part II, Regulation 3: [source PDF, page 16](https://ingranigeria.org/wp-content/uploads/filr/1209/SURVEY%20LAW.pdf#page=16). This is a jurisdiction-specific, unconfirmed candidate, not the product default or a nationwide Nigerian tolerance. See [tolerance notes](TOLERANCE_NOTES.md). Reports must state the active tolerance and its source, and must not claim statutory compliance based only on the comparison.

## EPSG identifiers

Each CRS is resolved through pyproj's local EPSG database before coordinate transformation. Verified names:

- EPSG:26331 — Minna / UTM zone 31N: https://epsg.io/26331
- EPSG:26332 — Minna / UTM zone 32N: https://epsg.io/26332
- EPSG:26391 — Minna / Nigeria West Belt: https://epsg.io/26391
- EPSG:26392 — Minna / Nigeria Mid Belt: https://epsg.io/26392
- EPSG:26393 — Minna / Nigeria East Belt: https://epsg.io/26393

The registry's area-of-use bounds for EPSG:26331 and EPSG:26332 are restricted to small southern/offshore extents. The coordinate plausibility result checks both the transformed point against the Nigeria ADM0 boundary and the CRS area-of-use bounds. A point outside either check is reported as inconsistent with the stated system; this is not a finding about ownership or authenticity.

## Nigeria ADM0 boundary

The country plausibility check uses the fixed 2022 geoBoundaries gbOpen Nigeria ADM0 boundary, sourced from GRID3 and licensed CC BY 4.0. Its metadata and attribution are recorded in [engine/data/README.md](../engine/data/README.md). It is a country-level plausibility boundary, not a cadastral or legal parcel boundary.
