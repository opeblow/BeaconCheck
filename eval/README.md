# Vision extraction evaluation

The harness compares open-weight, image-capable models served by Fireworks against labeled pages. The current dataset consists only of synthetic pages generated from known traverse tables. Do not treat results on these pages as field performance.

## Run

```powershell
python -m eval.generate_synthetic
python -m eval.harness --dry-run
```

For live measurements, put `FIREWORKS_API_KEY` in the ignored repository `.env` file, then run:

```powershell
python -m eval.harness
```

To select a subset, pass `--model` once per model ID. The harness prints per-field accuracy, wrong predicted values, mean request latency, and successful/failed call counts. It prints provider failure categories without printing request credentials. A malformed response counts as a failed call and contributes no correct fields.

## Current dataset and measurement status

There are nine synthetic PNG pages and matching JSON truth files: three analytically defined tables with clean, rotated/noisy, and low-contrast renderings. The image labels say they are synthetic. Distances are scored correct within 0.001 m; bearing strings require exact transcription. Missing legs are incorrect expected fields, and extra legs count as wrong predicted fields.

Model accuracy and latency are **not measured** until live requests run with a configured API key. No candidate has been selected. The current candidate IDs are recorded in `harness.py`; verify current availability and capability in the Fireworks model library before relying on a later run. Real or consented sample pages and independently checked truth labels are needed to evaluate field performance.

## Reproducibility and limits

The synthetic generator creates its pages locally with OpenCV and records truth separately from the image. It uses no client plans or personal data. API latency includes network and provider time and is only descriptive for the specific run. This harness does not establish production accuracy, survey compliance, or the reliability of downstream extraction on handwriting or arbitrary scans.

## Adding authorized real or consented pages

Place each PNG/JPEG in `eval/samples/` and one matching JSON record in `eval/truth/`. Each record needs a unique `sample_id`, the safe image basename in `image`, and an ordered `legs` array with `bearing_dms` strings and positive `distance_m` numbers:

```json
{
  "sample_id": "consented-page-001",
  "synthetic": false,
  "variation": "handwritten",
  "image": "consented-page-001.jpg",
  "legs": [
    {"bearing_dms": "0d00'00\"", "distance_m": 100.0},
    {"bearing_dms": "90d00'00\"", "distance_m": 100.0}
  ]
}
```

Truth must be independently checked and match the expected visible rows. Keep the source and authorization record outside the public repository; commit only pages explicitly authorized for public release and remove identifying details.
