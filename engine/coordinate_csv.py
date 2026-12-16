"""Lossless CSV export and import for adjusted traverse coordinates."""

from __future__ import annotations

import csv
import io
import math

HEADER = ["station", "northing_m", "easting_m"]


def export_coordinates(points: list[tuple[float, float]] | tuple[tuple[float, float], ...]) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(HEADER)
    for index, (north, east) in enumerate(points, 1):
        writer.writerow([f"P{index}", repr(float(north)), repr(float(east))])
    return output.getvalue()


def import_coordinates(content: str) -> list[tuple[str, float, float]]:
    reader = csv.DictReader(io.StringIO(content, newline=""))
    if reader.fieldnames != HEADER:
        raise ValueError("CSV columns must be station,northing_m,easting_m in that order.")
    rows = []
    for index, row in enumerate(reader, 1):
        station = row.get("station", "")
        if station != f"P{index}":
            raise ValueError("Station labels must be sequential P1, P2, and so on.")
        try:
            north, east = float(row["northing_m"]), float(row["easting_m"])
        except (TypeError, ValueError) as exc:
            raise ValueError("Coordinate values must be finite numbers.") from exc
        if not all(map(math.isfinite, (north, east))):
            raise ValueError("Coordinate values must be finite numbers.")
        rows.append((station, north, east))
    if len(rows) < 2:
        raise ValueError("CSV must contain at least two coordinates.")
    return rows
