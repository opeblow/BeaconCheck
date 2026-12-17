"""Check runtime configuration, dependency reachability, and local test gates."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
failures = 0


def report(label: str, passed: bool, detail: str) -> None:
    global failures
    print(f"{'PASS' if passed else 'FAIL'} {label}: {detail}")
    failures += int(not passed)


def load_local_env() -> None:
    sys.path.insert(0, str(ROOT))
    from engine.model_client import read_env_file

    for key, value in read_env_file(ROOT / ".env").items():
        os.environ.setdefault(key, value)


def start_playwright_servers() -> list[subprocess.Popen]:
    test_env = dict(os.environ)
    test_env.update(
        {
            "APP_ENV": "development",
            "TRAVERSE_ENV": "development",
            "DATABASE_URL": "sqlite:///api/e2e-preflight.sqlite3",
            "SESSION_SECRET": "development-only-preflight-session-secret",
            "NEXT_PUBLIC_API_URL": "http://127.0.0.1:8000",
            "NEXT_PUBLIC_APP_ENV": "development",
            "NEXT_PUBLIC_TRAVERSE_ENV": "development",
        }
    )
    processes = [
        subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "api.main:create_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
            ],
            cwd=ROOT,
            env=test_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ),
        subprocess.Popen(
            ["node", "node_modules/next/dist/bin/next", "dev", "--hostname", "127.0.0.1"],
            cwd=ROOT / "web",
            env=test_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ),
    ]
    try:
        deadline = time.monotonic() + 90
        ready = {8000: False, 3000: False}
        while time.monotonic() < deadline and not all(ready.values()):
            for port, is_ready in ready.items():
                if is_ready:
                    continue
                try:
                    path = "/health" if port == 8000 else "/"
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=2):
                        ready[port] = True
                except (OSError, urllib.error.URLError):
                    if any(process.poll() is not None for process in processes):
                        raise RuntimeError(
                            "a local Playwright test server exited before becoming ready"
                        )
            time.sleep(0.25)
        if not all(ready.values()):
            raise RuntimeError(
                "local Playwright test servers did not become ready within 90 seconds"
            )
        return processes
    except Exception:
        stop_playwright_servers(processes)
        raise


def stop_playwright_servers(processes: list[subprocess.Popen]) -> None:
    for process in reversed(processes):
        if process.poll() is None:
            process.terminate()
    for process in reversed(processes):
        if process.poll() is None:
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                if os.name == "nt":
                    subprocess.run(
                        ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                        check=False,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                else:
                    process.kill()
                process.wait(timeout=5)


def main() -> int:
    load_local_env()
    from api.database import Database, configured_database_url
    from api.storage import LocalObjectStorage

    app_env = os.getenv("APP_ENV", "production").lower()
    traverse_env = os.getenv("BEACONCHECK_ENV", os.getenv("TRAVERSE_ENV", "production")).lower()
    report(
        "fixture flag",
        not (app_env == "production" and traverse_env == "development"),
        f"APP_ENV={app_env}, BEACONCHECK_ENV={traverse_env}",
    )
    report(
        "Fireworks API key",
        bool(os.getenv("FIREWORKS_API_KEY")),
        "configured" if os.getenv("FIREWORKS_API_KEY") else "missing (key value never printed)",
    )
    report(
        "Fireworks model",
        bool(os.getenv("FIREWORKS_MODEL")),
        os.getenv("FIREWORKS_MODEL", "missing"),
    )

    try:
        db = Database(configured_database_url())
        db.execute("SELECT 1 AS ok")
        report("database reachability", True, "SELECT 1 succeeded")
    except Exception as exc:  # noqa: BLE001 - report reachability failure for any adapter error
        report("database reachability", False, type(exc).__name__)

    try:
        if app_env == "production":
            import boto3

            endpoint = os.environ["OBJECT_STORAGE_ENDPOINT"]
            bucket = os.environ["OBJECT_STORAGE_BUCKET"]
            client = boto3.client(
                "s3",
                endpoint_url=endpoint,
                aws_access_key_id=os.environ["OBJECT_STORAGE_ACCESS_KEY_ID"],
                aws_secret_access_key=os.environ["OBJECT_STORAGE_SECRET_ACCESS_KEY"],
                region_name=os.getenv("AWS_DEFAULT_REGION", "auto"),
            )
            client.head_bucket(Bucket=bucket)
            report("object storage reachability", True, "S3-compatible HEAD bucket succeeded")
        else:
            with tempfile.TemporaryDirectory(prefix="beaconcheck-preflight-") as temp:
                storage = LocalObjectStorage(Path(temp))
                storage.put("preflight/check", b"ok")
                reachable = storage.get("preflight/check") == b"ok"
                storage.delete("preflight/check")
                report("object storage reachability", reachable, "local filesystem put/get/delete")
    except Exception as exc:  # noqa: BLE001 - report reachability failure for any adapter error
        report("object storage reachability", False, type(exc).__name__)

    fixtures = sorted((ROOT / "tests" / "fixtures").glob("*.json"))
    if fixtures:
        check = subprocess.run([sys.executable, "scripts/check_fixtures.py"], cwd=ROOT, check=False)
        report("hand-solved fixtures", check.returncode == 0, f"exit code {check.returncode}")
    else:
        print("BLOCKED hand-solved fixtures: none supplied; see tests/fixtures/README.md.")

    python_tests = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--basetemp=.test-tmp"],
        cwd=ROOT,
        check=False,
    )
    report("Python tests", python_tests.returncode == 0, f"exit code {python_tests.returncode}")
    web_npm = "npm.cmd" if os.name == "nt" else "npm"
    web_env = dict(os.environ)
    web_env.pop("CI", None)
    playwright_servers = []
    try:
        playwright_servers = start_playwright_servers()
        web_tests = subprocess.run([web_npm, "test"], cwd=ROOT / "web", env=web_env, check=False)
        report("Playwright tests", web_tests.returncode == 0, f"exit code {web_tests.returncode}")
    except (OSError, RuntimeError) as exc:
        report(
            "Playwright tests",
            False,
            f"could not start the isolated local servers: {type(exc).__name__}",
        )
    finally:
        stop_playwright_servers(playwright_servers)

    if failures:
        print(f"PREFLIGHT FAIL: {failures} check(s) failed.")
        return 1
    print("PREFLIGHT PASS: required environment and local test gates are ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
