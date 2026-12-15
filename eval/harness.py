"""Fireworks vision-model evaluation against labeled synthetic or consented pages."""

from __future__ import annotations

import argparse
import base64
import json
import math
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from eval.generate_synthetic import generate_synthetic_samples

API_URL = "https://api.fireworks.ai/inference/v1/chat/completions"
DISTANCE_TOLERANCE_M = 0.001
MODEL_CANDIDATES = (
    {
        "id": "accounts/fireworks/models/deepseek-v4p1-flash-1214",
        "name": "DeepSeek V4.1 Flash 1214",
    },
    {"id": "accounts/fireworks/models/glm-5p3-flash", "name": "GLM 5.3 Flash"},
    {"id": "accounts/fireworks/models/minimax-m3p1-flash", "name": "MiniMax M3.1 Flash"},
)
SYSTEM_PROMPT = (
    "Read the bearing and distance rows from this synthetic or consented survey table. "
    "Transcribe only what is visible. Do not calculate, normalize, adjust, or infer values. "
    'Return one JSON object exactly shaped as {"legs":[{"bearing_dms":string,"distance_m":number}]}. '
    "Preserve the bearing text as printed. No Markdown fences or explanation."
)


@dataclass(frozen=True, slots=True)
class Grade:
    correct_by_field: dict[str, int]
    total_by_field: dict[str, int]
    wrong_values_unflagged: int


@dataclass(slots=True)
class ModelReport:
    model_id: str
    correct_by_field: dict[str, int] = field(
        default_factory=lambda: {"bearing_dms": 0, "distance_m": 0}
    )
    total_by_field: dict[str, int] = field(
        default_factory=lambda: {"bearing_dms": 0, "distance_m": 0}
    )
    wrong_values_unflagged: int = 0
    successful_calls: int = 0
    failed_calls: int = 0
    latency_samples_ms: list[float] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)

    @property
    def mean_latency_ms(self) -> float | None:
        return (
            sum(self.latency_samples_ms) / len(self.latency_samples_ms)
            if self.latency_samples_ms
            else None
        )


@dataclass(frozen=True, slots=True)
class Sample:
    sample_id: str
    image_path: Path
    truth: dict[str, Any]


class InferenceFailure(RuntimeError):
    def __init__(self, category: str):
        super().__init__(category)
        self.category = category


def parse_prediction(text: str) -> dict[str, Any]:
    """Parse the exact output schema; malformed or non-finite values are rejected."""
    try:
        value = json.loads(text)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("model output was not valid JSON") from exc
    if not isinstance(value, dict) or set(value) != {"legs"} or not isinstance(value["legs"], list):
        raise ValueError("model JSON did not match the required {legs:[...]} schema")
    for leg in value["legs"]:
        if not isinstance(leg, dict) or set(leg) != {"bearing_dms", "distance_m"}:
            raise ValueError("model JSON leg did not match the required field schema")
        distance = leg["distance_m"]
        if (
            not isinstance(leg["bearing_dms"], str)
            or not leg["bearing_dms"]
            or isinstance(distance, bool)
            or not isinstance(distance, (int, float))
            or not math.isfinite(distance)
            or distance <= 0
        ):
            raise ValueError("model JSON contained an invalid bearing or distance")
    return value


def grade_prediction(
    prediction: dict[str, Any],
    truth: dict[str, Any],
    *,
    distance_tolerance_m: float = DISTANCE_TOLERANCE_M,
) -> Grade:
    """Score expected fields and separately count incorrect predicted fields."""
    expected, predicted = truth["legs"], prediction["legs"]
    correct = {"bearing_dms": 0, "distance_m": 0}
    total = {"bearing_dms": len(expected), "distance_m": len(expected)}
    wrong_unflagged = 0
    for index, expected_leg in enumerate(expected):
        if index >= len(predicted):
            continue
        got = predicted[index]
        bearing_ok = got["bearing_dms"] == expected_leg["bearing_dms"]
        distance_ok = (
            abs(float(got["distance_m"]) - float(expected_leg["distance_m"]))
            <= distance_tolerance_m
        )
        correct["bearing_dms"] += int(bearing_ok)
        correct["distance_m"] += int(distance_ok)
        wrong_unflagged += int(not bearing_ok) + int(not distance_ok)
    for extra in predicted[len(expected) :]:
        wrong_unflagged += 2
    return Grade(correct, total, wrong_unflagged)


def build_request_payload(model_id: str, *, image_base64: str) -> dict[str, Any]:
    return {
        "model": model_id,
        "temperature": 0,
        "max_tokens": 2048,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Transcribe the table into the requested JSON."},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{image_base64}"},
                    },
                ],
            },
        ],
    }


def load_api_key(repo_root: Path | None = None) -> str | None:
    """Read a key from process env or ignored .env without printing it."""
    key = os.environ.get("FIREWORKS_API_KEY")
    if key:
        return key
    env_path = (repo_root or Path(__file__).resolve().parents[1]) / ".env"
    if not env_path.is_file():
        return None
    for line in env_path.read_text(encoding="utf-8-sig").splitlines():
        stripped = line.strip()
        if stripped.startswith("FIREWORKS_API_KEY="):
            value = stripped.split("=", 1)[1].strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            return value or None
    return None


def load_samples(sample_dir: Path, truth_dir: Path) -> list[Sample]:
    samples = []
    for truth_path in sorted(truth_dir.glob("*.json")):
        truth = json.loads(truth_path.read_text(encoding="utf-8-sig"))
        if not isinstance(truth, dict) or not isinstance(truth.get("sample_id"), str):
            raise TypeError(f"Invalid ground-truth record: {truth_path.name}")
        image_name = truth.get("image")
        if not isinstance(image_name, str) or Path(image_name).name != image_name:
            raise ValueError(f"Unsafe or missing image filename in {truth_path.name}")
        image_path = sample_dir / image_name
        if not image_path.is_file():
            raise FileNotFoundError(f"Image missing for {truth_path.name}: {image_name}")
        parse_prediction(json.dumps({"legs": truth.get("legs")}))
        samples.append(Sample(truth["sample_id"], image_path, truth))
    if not samples:
        raise ValueError(f"No ground-truth JSON files found in {truth_dir}.")
    return samples


def call_fireworks(
    model_id: str, image_bytes: bytes, api_key: str, *, timeout_s: float = 90.0
) -> str:
    encoded = base64.b64encode(image_bytes).decode("ascii")
    payload = build_request_payload(model_id, image_base64=encoded)
    request = Request(
        API_URL,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urlopen(request, timeout=timeout_s) as response:
            data = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise InferenceFailure(f"http_{exc.code}") from None
    except (TimeoutError, URLError) as exc:
        category = "timeout" if isinstance(exc, TimeoutError) else "network_error"
        raise InferenceFailure(category) from None
    except json.JSONDecodeError as exc:
        raise InferenceFailure("provider_invalid_json") from exc
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise InferenceFailure("provider_response_schema") from exc
    if not isinstance(content, str):
        raise InferenceFailure("provider_empty_content")
    return content


def run_model(
    model_id: str, samples: list[Sample], api_key: str, requester=call_fireworks
) -> ModelReport:
    report = ModelReport(model_id)
    for sample in samples:
        expected_count = len(sample.truth["legs"])
        report.total_by_field["bearing_dms"] += expected_count
        report.total_by_field["distance_m"] += expected_count
        started = time.perf_counter()
        try:
            raw = requester(model_id, sample.image_path.read_bytes(), api_key)
            prediction = parse_prediction(raw)
            grade = grade_prediction(prediction, sample.truth)
            for name in report.correct_by_field:
                report.correct_by_field[name] += grade.correct_by_field[name]
            report.wrong_values_unflagged += grade.wrong_values_unflagged
            report.successful_calls += 1
        except InferenceFailure as exc:
            report.failed_calls += 1
            report.failures.append(f"{sample.sample_id}: {exc.category}")
        except ValueError as exc:
            report.failed_calls += 1
            report.failures.append(f"{sample.sample_id}: invalid_json_or_schema ({exc})")
        except OSError as exc:
            report.failed_calls += 1
            report.failures.append(f"{sample.sample_id}: image_read_error ({type(exc).__name__})")
        finally:
            report.latency_samples_ms.append((time.perf_counter() - started) * 1000.0)
    return report


def _percent(correct: int, total: int) -> str:
    return f"{100.0 * correct / total:.1f}%" if total else "not measured"


def render_accuracy_table(reports: list[ModelReport]) -> str:
    headers = (
        "model",
        "bearing exact",
        "distance +/-0.001 m",
        "wrong values unflagged",
        "mean latency",
        "calls",
    )
    rows = []
    for report in reports:
        rows.append(
            (
                report.model_id,
                _percent(
                    report.correct_by_field["bearing_dms"], report.total_by_field["bearing_dms"]
                ),
                _percent(
                    report.correct_by_field["distance_m"], report.total_by_field["distance_m"]
                ),
                str(report.wrong_values_unflagged),
                f"{report.mean_latency_ms:.0f} ms"
                if report.mean_latency_ms is not None
                else "not measured",
                f"{report.successful_calls}/{report.successful_calls + report.failed_calls}",
            )
        )
    if not rows:
        rows = [
            (candidate["id"], "not measured", "not measured", "not measured", "not measured", "0/0")
            for candidate in MODEL_CANDIDATES
        ]
    widths = [max(len(str(row[i])) for row in [headers, *rows]) for i in range(len(headers))]
    line = " | ".join(headers[i].ljust(widths[i]) for i in range(len(headers)))
    divider = "-+-".join("-" * width for width in widths)
    body = [" | ".join(str(row[i]).ljust(widths[i]) for i in range(len(headers))) for row in rows]
    return "\n".join([line, divider, *body])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--model",
        action="append",
        dest="models",
        help="Fireworks model ID; repeat to compare candidates",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate/load pages and print a not-measured table without API calls",
    )
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parent
    sample_dir, truth_dir = root / "samples", root / "truth"
    if not any(truth_dir.glob("*.json")):
        records = generate_synthetic_samples(root)
        print(f"Generated {len(records)} synthetic pages.")
    samples = load_samples(sample_dir, truth_dir)
    model_ids = args.models or [candidate["id"] for candidate in MODEL_CANDIDATES]
    if args.dry_run:
        print(
            "Synthetic evaluation data loaded; model accuracy and latency: not measured (dry run)."
        )
        print(render_accuracy_table([]))
        return 0
    api_key = load_api_key()
    if not api_key:
        print(
            "FIREWORKS_API_KEY is missing. Add it to the ignored local .env; no model requests were made."
        )
        print(render_accuracy_table([]))
        return 2
    reports = [run_model(model_id, samples, api_key) for model_id in model_ids]
    print(f"Samples: {len(samples)}; all generated samples are labeled synthetic.")
    print(render_accuracy_table(reports))
    for report in reports:
        for failure in report.failures:
            print(f"request failure: model={report.model_id} {failure}")
    return 0 if all(report.failed_calls == 0 for report in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
