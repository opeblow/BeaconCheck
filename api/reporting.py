"""Reproducible PDF reports and computation sheets."""

from __future__ import annotations

import io
from html import escape
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def build_pdf(
    *,
    job_id: str,
    mode: str,
    payload: dict[str, Any],
    tolerance_source: str,
    fields: list[dict[str, Any]],
    legs: list[dict[str, Any]],
    findings: list[dict[str, Any]],
    source_image: bytes,
    limits_statement: str,
    computation_sheet: bool = False,
) -> bytes:
    if not isinstance(limits_statement, str) or not limits_statement.strip():
        raise ValueError("The required limits statement is missing; PDF generation was refused.")
    if not source_image:
        raise ValueError("A source image is required for a PDF report.")

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReportTitle", parent=styles["Title"], alignment=TA_CENTER))
    styles.add(
        ParagraphStyle(name="ReportCell", parent=styles["BodyText"], fontSize=7, leading=8.2)
    )
    styles.add(
        ParagraphStyle(
            name="SectionHead",
            parent=styles["Heading2"],
            fontSize=11,
            leading=13,
            spaceBefore=6,
            spaceAfter=3,
        )
    )
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=14 * mm,
        leftMargin=14 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title="BeaconCheck computation sheet" if computation_sheet else "BeaconCheck report",
        author="BeaconCheck",
    )
    story: list[Any] = [
        Paragraph("Limits and intended use", styles["Heading2"]),
        Paragraph(escape(limits_statement.strip()), styles["BodyText"]),
        Spacer(1, 4 * mm),
        Paragraph(
            "BeaconCheck computation sheet" if computation_sheet else "BeaconCheck report",
            styles["ReportTitle"],
        ),
        Paragraph(f"Job {escape(job_id)} · Mode {escape(mode)}", styles["BodyText"]),
        Paragraph(f"Engine version: {escape(str(payload['engine_version']))}", styles["BodyText"]),
        Spacer(1, 2 * mm),
    ]

    def table(rows: list[list[Any]], widths: list[float] | None = None) -> Table:
        wrapped = [
            [
                cell
                if isinstance(cell, Paragraph)
                else Paragraph(escape(str(cell)), styles["ReportCell"])
                for cell in row
            ]
            for row in rows
        ]
        result = Table(wrapped, colWidths=widths, repeatRows=1, hAlign="LEFT")
        result.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8e2d6")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#171614")),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#c9c2b6")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
                ]
            )
        )
        return result

    story += [
        Paragraph("Tolerance and source", styles["SectionHead"]),
        table(
            [
                ["Tolerance used", "Source"],
                [f"1:{float(payload['tolerance_denominator']):g}", tolerance_source],
            ],
            [45 * mm, 125 * mm],
        ),
        Paragraph("Confirmed survey inputs", styles["SectionHead"]),
    ]
    input_rows: list[list[Any]] = [["Leg", "Bearing", "Distance (m)"]]
    for i, leg in enumerate(legs, 1):
        input_rows.append([i, leg["bearing"], f"{float(leg['distance']):.12g}"])
    story.append(table(input_rows, [20 * mm, 65 * mm, 85 * mm]))

    if not computation_sheet:
        story += [Paragraph("Source image", styles["SectionHead"])]
        reader = ImageReader(io.BytesIO(source_image))
        image_width_px, image_height_px = reader.getSize()
        image_scale = min((150 * mm) / image_width_px, (72 * mm) / image_height_px)
        source = Image(
            io.BytesIO(source_image),
            width=image_width_px * image_scale,
            height=image_height_px * image_scale,
        )
        story.append(source)
        story += [Paragraph("Extracted values", styles["SectionHead"])]
        extracted_rows: list[list[Any]] = [
            ["Field", "Value", "Source box (x, y, w, h)", "Confirmed"]
        ]
        for field in fields:
            bbox = field.get("bbox")
            extracted_rows.append(
                [
                    field["path"],
                    field.get("consensus_value"),
                    "not available" if bbox is None else ", ".join(f"{float(v):.1f}" for v in bbox),
                    "yes" if field.get("confirmed_by_user") else "no",
                ]
            )
        story.append(table(extracted_rows, [42 * mm, 40 * mm, 55 * mm, 30 * mm]))

    story += [Paragraph("Computed values, formulas, and inputs", styles["SectionHead"])]
    rows: list[list[Any]] = [["Computed value", "Formula", "Inputs and result"]]
    rows += [
        [
            "Northing misclosure DeltaN",
            "sum(d_i * cos(alpha_i))",
            f"{len(legs)} confirmed bearings and distances -> {payload['misclosure_n_m']:.6f} m",
        ],
        [
            "Easting misclosure DeltaE",
            "sum(d_i * sin(alpha_i))",
            f"{len(legs)} confirmed bearings and distances -> {payload['misclosure_e_m']:.6f} m",
        ],
        [
            "Total traverse length",
            "sum(d_i)",
            f"All {len(legs)} confirmed distances -> {payload['total_length_m']:.6f} m",
        ],
        [
            "Linear misclosure",
            "sqrt(DeltaN^2 + DeltaE^2)",
            f"DeltaN={payload['misclosure_n_m']:.6f} m; DeltaE={payload['misclosure_e_m']:.6f} m -> {payload['linear_misclosure_m']:.6f} m",
        ],
        [
            "Precision denominator",
            "sum(d_i) / linear misclosure",
            f"total length={payload['total_length_m']:.6f} m; misclosure={payload['linear_misclosure_m']:.6f} m -> 1:{payload['precision_denominator']}",
        ],
        [
            "Bowditch correction per leg",
            "cN_i=-DeltaN*d_i/total; cE_i=-DeltaE*d_i/total",
            "Every confirmed leg distance and both closure components; see adjustment table.",
        ],
        [
            "Adjusted coordinates",
            "N_i=N_prev+d_i*cos(alpha_i)+cN_i; E_i=E_prev+d_i*sin(alpha_i)+cE_i",
            "Confirmed bearings, distances and Bowditch corrections; see coordinate table.",
        ],
        [
            "Adjusted traverse area",
            "0.5*abs(sum(E_i*N_next-E_next*N_i))",
            f"All adjusted coordinates below -> {payload['area_m2']:.6f} m2",
        ],
        [
            "Tolerance result",
            "precision denominator >= configured denominator",
            f"1:{payload['precision_denominator']} vs 1:{float(payload['tolerance_denominator']):g} -> {'meets configured tolerance' if payload['passes_tolerance'] else 'does not meet configured tolerance'}",
        ],
    ]
    story.append(table(rows, [43 * mm, 58 * mm, 66 * mm]))

    total = float(payload["total_length_m"])
    dn, de = float(payload["misclosure_n_m"]), float(payload["misclosure_e_m"])
    story += [Paragraph("Leg inputs and Bowditch corrections", styles["SectionHead"])]
    adjustment_rows: list[list[Any]] = [
        ["Leg", "Bearing", "Distance m", "C_delta_N m", "C_delta_E m"]
    ]
    for i, leg in enumerate(legs):
        distance = float(leg["distance"])
        adjustment_rows.append(
            [
                i + 1,
                leg["bearing"],
                f"{distance:.6f}",
                f"{-dn * distance / total:.6f}",
                f"{-de * distance / total:.6f}",
            ]
        )
    story.append(table(adjustment_rows, [15 * mm, 47 * mm, 32 * mm, 32 * mm, 32 * mm]))
    story += [Paragraph("Adjusted coordinates (metres)", styles["SectionHead"])]
    points = payload["adjusted_points_ne_m"]
    coordinate_rows: list[list[Any]] = [["Station", "Northing", "Easting"]]
    coordinate_rows += [
        [f"P{i + 1}", f"{north:.12f}", f"{east:.12f}"] for i, (north, east) in enumerate(points)
    ]
    story.append(table(coordinate_rows, [30 * mm, 70 * mm, 70 * mm]))

    if not computation_sheet and findings:
        story += [Paragraph("Findings", styles["SectionHead"])]
        story.append(
            table(
                [["Type", "Severity", "Finding"]]
                + [[item["kind"], item["severity"], item["message"]] for item in findings],
                [45 * mm, 25 * mm, 105 * mm],
            )
        )
    document.build(story)
    return buffer.getvalue()
