"""Validated scan preprocessing and conservative multi-pass field extraction."""

from __future__ import annotations

import json
import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Any
from urllib.error import URLError

import cv2
import numpy as np

from engine.geodesy import parse_bearing
from engine.model_client import ModelClient

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
MAX_LEGS = 200
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["legs"],
    "properties": {
        "legs": {
            "type": "array",
            "maxItems": MAX_LEGS,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["bearing_dms", "distance_m", "bearing_bbox", "distance_bbox"],
                "properties": {
                    "bearing_dms": {"type": "string", "minLength": 1},
                    "distance_m": {"type": "number"},
                    "bearing_bbox": {
                        "type": "array",
                        "items": {"type": "number"},
                        "minItems": 4,
                        "maxItems": 4,
                    },
                    "distance_bbox": {
                        "type": "array",
                        "items": {"type": "number"},
                        "minItems": 4,
                        "maxItems": 4,
                    },
                },
            },
        }
    },
}


@dataclass(frozen=True)
class PreparedImage:
    image: bytes
    original_size: tuple[int, int]
    processed_size: tuple[int, int]
    matrix: np.ndarray

    def map_bbox(self, bbox: list[float]) -> list[float]:
        x, y, w, h = bbox
        points = np.array([[x, y, 1], [x + w, y + h, 1]], dtype=float).T
        mapped = self.matrix @ points
        x1, y1 = mapped[:2, 0]
        x2, y2 = mapped[:2, 1]
        ow, oh = self.original_size
        x1, x2 = sorted((max(0.0, min(ow, x1)), max(0.0, min(ow, x2))))
        y1, y2 = sorted((max(0.0, min(oh, y1)), max(0.0, min(oh, y2))))
        return [float(x1), float(y1), float(x2 - x1), float(y2 - y1)]


def validate_upload(data: bytes, filename: str) -> np.ndarray:
    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("Upload must be non-empty and no larger than 20 MiB.")
    if filename.lower().rsplit(".", 1)[-1] not in {"png", "jpg", "jpeg", "tif", "tiff", "bmp"}:
        raise ValueError("Unsupported image type; use PNG, JPEG, TIFF, or BMP.")
    image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Upload is not a readable image.")
    h, w = image.shape[:2]
    if w < 64 or h < 64 or w * h > MAX_IMAGE_PIXELS:
        raise ValueError("Image dimensions must be at least 64x64 and at most 40 megapixels.")
    return image


def preprocess(image: np.ndarray) -> PreparedImage:
    h, w = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    denoised = cv2.medianBlur(gray, 3)
    binary = cv2.adaptiveThreshold(
        denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 11
    )
    encoded_ok, encoded = cv2.imencode(".png", binary)
    if not encoded_ok:
        raise ValueError("Could not encode preprocessed image.")
    return PreparedImage(encoded.tobytes(), (w, h), (w, h), np.eye(3))


def layout_regions(image: np.ndarray) -> list[list[int]]:
    """Return page or text-row regions in processed-image coordinates."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(12, gray.shape[1] // 30), 3))
    rows = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
    contours = cv2.findContours(rows, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    boxes = sorted(
        (cv2.boundingRect(c) for c in contours if cv2.boundingRect(c)[2] > gray.shape[1] * 0.15),
        key=lambda b: b[1],
    )
    if not boxes:
        return [[0, 0, gray.shape[1], gray.shape[0]]]
    return [[int(x), int(y), int(w), int(h)] for x, y, w, h in boxes]


class ExtractionError(RuntimeError):
    pass


class ProviderRateLimitError(ExtractionError):
    pass


def _strict_parse(raw: str) -> list[dict[str, Any]]:
    try:
        value = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ExtractionError("invalid_json") from exc
    if (
        set(value) != {"legs"}
        or not isinstance(value["legs"], list)
        or len(value["legs"]) > MAX_LEGS
    ):
        raise ExtractionError("schema_violation")
    for leg in value["legs"]:
        if not isinstance(leg, dict) or set(leg) != {
            "bearing_dms",
            "distance_m",
            "bearing_bbox",
            "distance_bbox",
        }:
            raise ExtractionError("schema_violation")
        if not isinstance(leg["bearing_dms"], str) or not leg["bearing_dms"].strip():
            raise ExtractionError("schema_violation")
        d = leg["distance_m"]
        if isinstance(d, bool) or not isinstance(d, (int, float)) or not math.isfinite(d):
            raise ExtractionError("schema_violation")
        for name in ("bearing_bbox", "distance_bbox"):
            b = leg[name]
            if (
                not isinstance(b, list)
                or len(b) != 4
                or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in b)
                or b[2] <= 0
                or b[3] <= 0
            ):
                raise ExtractionError("schema_violation")
    return value["legs"]


def _valid_constraints(leg: dict[str, Any]) -> bool:
    try:
        parse_bearing(leg["bearing_dms"])
        return leg["distance_m"] > 0
    except (ValueError, TypeError):
        return False


def extract_traverse(
    data: bytes, filename: str, client: ModelClient, *, max_distance_m: float = 1_000_000
) -> dict[str, Any]:
    image = validate_upload(data, filename)
    prepared = preprocess(image)
    regions = layout_regions(
        cv2.imdecode(np.frombuffer(prepared.image, np.uint8), cv2.IMREAD_GRAYSCALE)
    )
    # The full page is included as a region for reading context; row regions aid localization.
    regions = [[0, 0, image.shape[1], image.shape[0]], *regions]
    passes = [("table", regions), ("rows", regions), ("independent", regions)]
    prompt = "Transcribe only visible survey bearing and distance cells. Every field needs a positive pixel bounding box [x,y,width,height]. Output strict JSON matching the supplied schema."
    results: list[list[dict[str, Any]] | Exception] = [RuntimeError("not run")] * 3
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {
            pool.submit(
                client.vision_read,
                prepared.image,
                prompt=prompt + f" Pass: {name}; regions: {regions}",
                schema=SCHEMA,
            ): i
            for i, (name, _) in enumerate(passes)
        }
        for future in as_completed(futures):
            i = futures[future]
            try:
                results[i] = _strict_parse(future.result())
            except (TimeoutError, RuntimeError, ValueError, TypeError, KeyError, URLError) as exc:
                results[i] = exc
    counts = [len(x) for x in results if isinstance(x, list)]
    leg_count = max(set(counts), key=counts.count) if counts else 1
    output = []
    for index in range(leg_count):
        fields = {}
        for field, bbox_name in (("bearing_dms", "bearing_bbox"), ("distance_m", "distance_bbox")):
            votes: dict[Any, list[list[float]]] = {}
            invalid = False
            target_bbox = None
            for run in results:
                if not isinstance(run, list) or index >= len(run):
                    invalid = True
                    continue
                cell = run[index]
                target_bbox = target_bbox or cell[bbox_name]
                value = cell[field]
                key = value.strip() if isinstance(value, str) else float(value)
                if (
                    field == "bearing_dms"
                    and not _valid_constraints({"bearing_dms": value, "distance_m": 1})
                ) or (field == "distance_m" and (value <= 0 or value > max_distance_m)):
                    invalid = True
                    continue
                votes.setdefault(key, []).append(cell[bbox_name])
            chosen = max(votes, key=lambda x: len(votes[x])) if votes else None
            uncertain = (
                invalid or len(votes) != 1 or (chosen is not None and len(votes[chosen]) < 3)
            )
            reread_failed = False
            # A cell reread targets only this field when consensus or constraints fail.
            if uncertain:
                try:
                    reread = _strict_parse(
                        client.vision_read(
                            prepared.image,
                            prompt=prompt
                            + f" Re-read only leg {index + 1}, field {field}; inspect bbox area around {target_bbox or 'uncertain'}.",
                            schema=SCHEMA,
                        )
                    )
                    if index < len(reread):
                        cell = reread[index]
                        candidate = (
                            cell[field].strip()
                            if isinstance(cell[field], str)
                            else float(cell[field])
                        )
                        candidate_ok = (
                            _valid_constraints(cell) and cell["distance_m"] <= max_distance_m
                        )
                        if candidate_ok and chosen is None:
                            chosen = candidate
                            votes.setdefault(chosen, []).append(cell[bbox_name])
                        elif candidate == chosen and candidate_ok:
                            votes[chosen].append(cell[bbox_name])
                except (TimeoutError, RuntimeError, ValueError, TypeError, KeyError, URLError):
                    reread_failed = True
            if chosen is not None:
                value = chosen
                bbox = votes[chosen][0]
            else:
                value, bbox = None, None
            fields[field] = {
                "value": value,
                "bbox": prepared.map_bbox(bbox) if bbox else None,
                "uncertain": uncertain or chosen is None,
                "disagreement": len(votes) > 1,
                "constraint_violation": invalid,
                "reread_failed": reread_failed,
            }
        output.append(fields)
    return {
        "legs": output,
        "model_access": "mock_or_configured_client",
        "tolerance": {
            "ratio": 5000,
            "source": "PRD Section 6 configurable default; not a legal-compliance claim",
        },
    }
