"""Generate clearly labeled synthetic traverse-book pages for evaluation."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

SYNTHETIC_TRAVERSES = {
    "square_wcb": [
        {"bearing_dms": "0d00'00\"", "distance_m": 100.000},
        {"bearing_dms": "90d00'00\"", "distance_m": 100.000},
        {"bearing_dms": "180d00'00\"", "distance_m": 100.000},
        {"bearing_dms": "270d00'00\"", "distance_m": 100.000},
    ],
    "rectangle_quadrant": [
        {"bearing_dms": "N 0d00'00\" E", "distance_m": 100.000},
        {"bearing_dms": "N 90d00'00\" E", "distance_m": 100.000},
        {"bearing_dms": "S 0d00'00\" E", "distance_m": 99.000},
        {"bearing_dms": "N 90d00'00\" W", "distance_m": 101.000},
    ],
    "triangle_wcb": [
        {"bearing_dms": "0d00'00\"", "distance_m": 300.000},
        {"bearing_dms": "90d00'00\"", "distance_m": 400.000},
        {"bearing_dms": "233d07'48.3685\"", "distance_m": 500.000},
    ],
}
_VARIANTS = (("clean", 0.0, 0.0), ("rotated_noisy", 2.0, 8.0), ("low_contrast", -1.5, 3.0))


def _draw_page(legs: list[dict[str, object]]) -> np.ndarray:
    image = np.full((1100, 1600, 3), 250, dtype=np.uint8)
    ink = (36, 36, 36)
    cv2.putText(
        image,
        "SYNTHETIC EVALUATION PAGE - NOT A SURVEY PLAN",
        (90, 100),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.0,
        ink,
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        image,
        "BEARING AND DISTANCE TABLE  |  DISTANCES IN METRES",
        (90, 180),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        ink,
        2,
        cv2.LINE_AA,
    )
    columns = ((120, "LEG"), (400, "BEARING"), (1120, "DISTANCE (m)"))
    for x, label in columns:
        cv2.putText(image, label, (x, 280), cv2.FONT_HERSHEY_SIMPLEX, 0.75, ink, 2, cv2.LINE_AA)
    cv2.line(image, (90, 310), (1510, 310), ink, 2)
    for index, leg in enumerate(legs, start=1):
        y = 390 + (index - 1) * 135
        cv2.putText(
            image, f"{index:02d}", (120, y), cv2.FONT_HERSHEY_SIMPLEX, 0.9, ink, 2, cv2.LINE_AA
        )
        cv2.putText(
            image,
            str(leg["bearing_dms"]),
            (400, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            ink,
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            image,
            f"{float(leg['distance_m']):.3f}",
            (1120, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            ink,
            2,
            cv2.LINE_AA,
        )
        cv2.line(image, (90, y + 35), (1510, y + 35), (165, 165, 165), 1)
    return image


def _variant_image(image: np.ndarray, angle: float, noise_std: float, seed: int) -> np.ndarray:
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    transformed = cv2.warpAffine(image, matrix, (width, height), borderValue=(250, 250, 250))
    if noise_std:
        rng = np.random.default_rng(seed)
        noise = rng.normal(0.0, noise_std, transformed.shape)
        transformed = np.clip(transformed.astype(np.float32) + noise, 0, 255).astype(np.uint8)
    if abs(angle) > 1 and noise_std < 5:
        transformed = cv2.convertScaleAbs(transformed, alpha=0.78, beta=30)
    return transformed


def generate_synthetic_samples(output_root: str | Path) -> list[dict[str, object]]:
    """Render nine synthetic pages and matching hand-authored ground-truth JSON files."""
    output_root = Path(output_root)
    sample_dir, truth_dir = output_root / "samples", output_root / "truth"
    sample_dir.mkdir(parents=True, exist_ok=True)
    truth_dir.mkdir(parents=True, exist_ok=True)
    records = []
    for case_index, (case_name, legs) in enumerate(SYNTHETIC_TRAVERSES.items()):
        base = _draw_page(legs)
        for variant_index, (variant, angle, noise) in enumerate(_VARIANTS):
            sample_id = f"synthetic_{case_name}_{variant}"
            image_name, truth_name = f"{sample_id}.png", f"{sample_id}.json"
            rendered = _variant_image(
                base, angle, noise, seed=20261215 + case_index * 10 + variant_index
            )
            if not cv2.imwrite(str(sample_dir / image_name), rendered):
                raise OSError(f"Could not write synthetic evaluation image {image_name}.")
            truth = {
                "sample_id": sample_id,
                "synthetic": True,
                "variation": variant,
                "image": image_name,
                "legs": legs,
            }
            (truth_dir / truth_name).write_text(
                json.dumps(truth, indent=2) + "\n", encoding="utf-8"
            )
            records.append(
                {
                    "sample_id": sample_id,
                    "synthetic": True,
                    "image": image_name,
                    "truth": truth_name,
                }
            )
    return records


def main() -> int:
    root = Path(__file__).resolve().parent
    records = generate_synthetic_samples(root)
    print(f"Generated {len(records)} synthetic pages; none are real client or survey documents.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
