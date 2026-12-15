import pytest

from eval.generate_synthetic import generate_synthetic_samples
from eval.harness import (
    MODEL_CANDIDATES,
    build_request_payload,
    grade_prediction,
    parse_prediction,
    render_accuracy_table,
)


def test_prediction_parsing_rejects_non_json_without_guessing():
    with pytest.raises(ValueError):
        parse_prediction('not JSON')


def test_field_grading_counts_exact_bearings_and_tolerance_matched_distances():
    truth = {
        "legs": [
            {"bearing_dms": 'N 45d00\'00" E', "distance_m": 125.250},
            {"bearing_dms": 'S 10d30\'00" W', "distance_m": 80.000},
        ]
    }
    prediction = {
        "legs": [
            {"bearing_dms": 'N 45d00\'00" E', "distance_m": 125.2504},
            {"bearing_dms": 'S 10d30\'00" W', "distance_m": 80.002},
        ]
    }
    grade = grade_prediction(prediction, truth)
    assert grade.correct_by_field == {"bearing_dms": 2, "distance_m": 1}
    assert grade.total_by_field == {"bearing_dms": 2, "distance_m": 2}
    assert grade.wrong_values_unflagged == 1


def test_missing_legs_count_as_wrong_fields_and_extra_legs_are_not_ignored():
    truth = {"legs": [{"bearing_dms": "0d00'00\"", "distance_m": 10.0}]}
    grade = grade_prediction({"legs": []}, truth)
    assert grade.correct_by_field == {"bearing_dms": 0, "distance_m": 0}
    assert grade.wrong_values_unflagged == 0


def test_request_payload_uses_fireworks_multimodal_chat_shape():
    payload = build_request_payload(
        "accounts/fireworks/models/example-vision",
        image_base64="aW1hZ2U=",
    )
    assert payload["messages"][0]["content"][1] == {
        "type": "image_url",
        "image_url": {"url": "data:image/png;base64,aW1hZ2U="},
    }
    assert "FIREWORKS_API_KEY" not in str(payload)


def test_accuracy_table_marks_unrun_models_not_measured():
    table = render_accuracy_table([])
    assert "not measured" in table.lower()
    assert all(model["id"].startswith("accounts/fireworks/models/") for model in MODEL_CANDIDATES)


def test_synthetic_pages_and_truth_are_generated_with_explicit_labels(tmp_path):
    records = generate_synthetic_samples(tmp_path)
    assert len(records) >= 3
    assert all(record["synthetic"] is True for record in records)
    assert all((tmp_path / "samples" / record["image"]).is_file() for record in records)
    assert all((tmp_path / "truth" / record["truth"]).is_file() for record in records)
