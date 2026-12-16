"""Run one capped Fireworks evaluation using the configured model and key."""

from __future__ import annotations

import argparse
import math
import os
import sys
from pathlib import Path

from engine.model_client import read_env_file
from eval.generate_synthetic import generate_synthetic_samples
from eval.harness import load_api_key, load_samples, render_accuracy_table, run_model

ROOT = Path(__file__).resolve().parents[1]
HARD_CALL_CAP = 100
DEFAULT_CALLS = 9


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-calls", type=int, default=DEFAULT_CALLS)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print budget and requirements without contacting Fireworks",
    )
    parser.add_argument(
        "--estimated-usd-per-call",
        type=float,
        default=None,
        help="Optional current per-request estimate from your Fireworks model pricing page",
    )
    args = parser.parse_args(argv)
    if not 1 <= args.max_calls <= HARD_CALL_CAP:
        print(f"FAIL: --max-calls must be from 1 to the hard cap of {HARD_CALL_CAP}.")
        return 2
    env_file = read_env_file(ROOT / ".env")
    key = load_api_key(ROOT)
    model = os.environ.get("FIREWORKS_MODEL") or env_file.get("FIREWORKS_MODEL")
    raw_rate = args.estimated_usd_per_call
    if raw_rate is None:
        configured = os.environ.get("FIREWORKS_ESTIMATED_USD_PER_CALL") or env_file.get(
            "FIREWORKS_ESTIMATED_USD_PER_CALL"
        )
        try:
            raw_rate = float(configured) if configured else None
        except ValueError:
            print("FAIL: FIREWORKS_ESTIMATED_USD_PER_CALL must be a non-negative number.")
            return 2
    if raw_rate is not None and (not math.isfinite(raw_rate) or raw_rate < 0):
        print("FAIL: estimated cost per call must be a finite non-negative number.")
        return 2
    if not model:
        prefix = "INFO" if args.dry_run else "FAIL"
        print(f"{prefix}: FIREWORKS_MODEL is missing. Set it in .env before a live evaluation.")
    sample_dir, truth_dir = ROOT / "eval" / "samples", ROOT / "eval" / "truth"
    if not any(truth_dir.glob("*.json")):
        generate_synthetic_samples(ROOT / "eval")
    samples = load_samples(sample_dir, truth_dir)
    planned = min(args.max_calls, len(samples))
    print(f"Model configured: {model or 'not set'}")
    print(f"Synthetic samples available: {len(samples)}")
    print(f"Planned provider requests: {planned} (hard cap {HARD_CALL_CAP})")
    if raw_rate is None:
        print("Estimated cost: unavailable; supply the current model's estimated USD per call.")
    else:
        print(
            f"Estimated cost: ${planned * raw_rate:.4f} USD ({planned} x ${raw_rate:.6f}/call estimate)"
        )
    if args.dry_run:
        print("PASS: dry run only; zero provider requests were made.")
        if not key:
            print(
                "Live evaluation remains blocked: FIREWORKS_API_KEY is missing from environment and .env."
            )
        return 0
    if not key:
        print(
            "FAIL: FIREWORKS_API_KEY is missing from environment and .env; no provider requests were made."
        )
        return 2
    if not model:
        print("FAIL: FIREWORKS_MODEL is missing; no provider requests were made.")
        return 2
    report = run_model(model, samples[:planned], key)
    print(render_accuracy_table([report]))
    for failure in report.failures:
        print(f"request failure: {failure}")
    print(f"Evaluation summary: {report.successful_calls} succeeded, {report.failed_calls} failed.")
    print("Accuracy and latency above are live measurements for this run only.")
    return 0 if report.failed_calls == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
