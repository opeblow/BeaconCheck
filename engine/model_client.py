"""Narrow vision-model boundary used by the extraction pipeline."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Protocol
from urllib.request import Request, urlopen


class ModelClient(Protocol):
    def vision_read(self, image: bytes, *, prompt: str, schema: dict) -> str: ...


def read_env_file(path: Path = Path(".env")) -> dict[str, str]:
    values: dict[str, str] = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip("\"'")
    return values


class FireworksModelClient:
    """Fireworks chat-completions adapter. Credentials are resolved on call."""

    endpoint = "https://api.fireworks.ai/inference/v1/chat/completions"

    def __init__(self, model: str | None = None, env_path: Path = Path(".env")):
        self.model = model
        self.env_path = env_path

    def vision_read(self, image: bytes, *, prompt: str, schema: dict) -> str:
        env = read_env_file(self.env_path)
        key = os.environ.get("FIREWORKS_API_KEY") or env.get("FIREWORKS_API_KEY")
        model = self.model or os.environ.get("FIREWORKS_MODEL") or env.get("FIREWORKS_MODEL")
        if not key:
            raise RuntimeError(
                "FIREWORKS_API_KEY is missing; add it to .env to enable live model access."
            )
        if not model:
            raise RuntimeError(
                "FIREWORKS_MODEL is missing; set it in .env to enable live model access."
            )
        payload = {
            "model": model,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": prompt + "\nRequired JSON schema: " + json.dumps(schema),
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": "data:image/png;base64,"
                                + base64.b64encode(image).decode("ascii")
                            },
                        },
                    ],
                }
            ],
        }
        request = Request(
            self.endpoint,
            json.dumps(payload).encode(),
            {
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
        )
        with urlopen(request, timeout=45) as response:
            body = json.loads(response.read())
        return body["choices"][0]["message"]["content"]
