import json
from concurrent.futures import TimeoutError

import cv2
import numpy as np
import pytest

from engine.extraction import SCHEMA, extract_traverse, layout_regions, preprocess, validate_upload
from engine.model_client import FireworksModelClient


def png_bytes():
    image = np.full((160, 320, 3), 255, np.uint8)
    cv2.putText(image, "N 45d00'00 E 125.25", (12, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2)
    ok, data = cv2.imencode(".png", image)
    assert ok
    return data.tobytes()


def response(bearing="N 45d00'00 E", distance=125.25):
    return json.dumps(
        {
            "legs": [
                {
                    "bearing_dms": bearing,
                    "distance_m": distance,
                    "bearing_bbox": [10, 60, 100, 25],
                    "distance_bbox": [140, 60, 60, 25],
                }
            ]
        }
    )


class ScriptedClient:
    def __init__(self, script):
        self.script = script
        self.calls = []

    def vision_read(self, image, *, prompt, schema):
        self.calls.append((prompt, schema))
        if "Re-read only" in prompt:
            value = self.script.get("reread", response())
        elif "Pass: table" in prompt:
            value = self.script.get("table", response())
        elif "Pass: rows" in prompt:
            value = self.script.get("rows", response())
        else:
            value = self.script.get("independent", response())
        if isinstance(value, BaseException):
            raise value
        return value


def test_upload_validation_preprocessing_layout_and_coordinate_mapping():
    raw = png_bytes()
    image = validate_upload(raw, "survey.png")
    prepared = preprocess(image)
    assert prepared.map_bbox([10, 20, 30, 40]) == [10, 20, 30, 40]
    assert layout_regions(image)
    with pytest.raises(ValueError):
        validate_upload(raw, "survey.pdf")
    with pytest.raises(ValueError):
        validate_upload(b"not an image", "survey.png")


def test_three_parallel_passes_consensus_and_boxes_for_each_field():
    client = ScriptedClient({})
    result = extract_traverse(png_bytes(), "survey.png", client)
    assert len([x for x in client.calls if "Pass:" in x[0]]) == 3
    assert all(schema == SCHEMA for _, schema in client.calls)
    leg = result["legs"][0]
    assert leg["bearing_dms"]["value"] == "N 45d00'00 E"
    assert leg["distance_m"]["value"] == 125.25
    assert leg["bearing_dms"]["bbox"] == [10, 60, 100, 25]
    assert leg["distance_m"]["bbox"] == [140, 60, 60, 25]
    assert not leg["bearing_dms"]["uncertain"]


def test_disagreement_stays_uncertain_after_targeted_reread():
    client = ScriptedClient(
        {
            "table": response(distance=125.25),
            "rows": response(distance=125.5),
            "independent": response(distance=125.25),
            "reread": response(distance=125.25),
        }
    )
    result = extract_traverse(png_bytes(), "survey.png", client)
    assert result["legs"][0]["distance_m"]["disagreement"]
    assert result["legs"][0]["distance_m"]["uncertain"]
    assert any("Re-read only leg 1, field distance_m" in p for p, _ in client.calls), client.calls


@pytest.mark.parametrize("bad", ["{bad", '{"legs":[{"bearing_dms":"x"}]}'])
def test_invalid_json_or_schema_is_reread_and_never_guessed(bad):
    client = ScriptedClient({"table": bad, "reread": bad})
    result = extract_traverse(png_bytes(), "survey.png", client)
    assert all(item["uncertain"] for item in result["legs"][0].values())
    assert all(item["uncertain"] for item in result["legs"][0].values())


@pytest.mark.parametrize("failure", [TimeoutError("timeout"), RuntimeError("rate_limit")])
def test_timeout_and_rate_limit_leave_cell_uncertain(failure):
    client = ScriptedClient(
        {"table": failure, "rows": failure, "independent": failure, "reread": failure}
    )
    result = extract_traverse(png_bytes(), "survey.png", client)
    assert all(item["uncertain"] for item in result["legs"][0].values())
    assert result["legs"][0]["bearing_dms"]["value"] is None


def test_constraint_violations_trigger_targeted_reread_and_validated_value():
    client = ScriptedClient(
        {
            "table": response(bearing="N 99d00'00 E", distance=-2),
            "rows": response(bearing="N 99d00'00 E", distance=-2),
            "independent": response(bearing="N 99d00'00 E", distance=-2),
            "reread": response(),
        }
    )
    result = extract_traverse(png_bytes(), "survey.png", client)
    assert any("Re-read only leg 1" in prompt for prompt, _ in client.calls)
    assert result["legs"][0]["bearing_dms"]["value"] == "N 45d00'00 E"
    assert result["legs"][0]["bearing_dms"]["uncertain"]


def test_missing_key_has_clear_error_and_does_not_make_a_request(tmp_path, monkeypatch):
    monkeypatch.delenv("FIREWORKS_API_KEY", raising=False)
    client = FireworksModelClient(env_path=tmp_path / ".env")
    with pytest.raises(RuntimeError, match="FIREWORKS_API_KEY is missing"):
        client.vision_read(b"x", prompt="read", schema=SCHEMA)
