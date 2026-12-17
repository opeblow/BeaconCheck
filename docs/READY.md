# Phase 8 readiness checklist

This walks the submission checklist in PRD Section 15. Repository completion does not mean an external account, real-model result, or human submission has been completed.

## 1. Done and verified from the repo.

- **PRD Section 15.1, Nexus identity and usage:** Not verified from repo. This session used the API-hosted Codex workspace; launcher identity and Nexus dashboard usage were not exposed. Earlier work may have been outside Nexus and is described that way in `README.md`.
- **15.2, start date and disclosure:** Git history starts 2026-12-15, after the PRD's Dec 14 threshold. README distinguishes prior phases from this week's work and makes no Nexus claim.
- **15.3, public GitHub repository:** The repository contains setup/dependency/model instructions, engine tests, evaluation instructions and the web app. Public visibility and logged-out access cannot be verified locally.
- **15.4, reachable deployed application:** Deployment files and exact steps are prepared in `DEPLOY.md`. No app has been deployed.
- **15.5, demo:** Not recorded; only the owner can record the required demo.
- **15.6, Nexus Analytics and Savings evidence:** Not captured; only the owner can capture and redact screenshots and link them to confirmed Nexus usage.
- **15.7, track and model category:** The project plan is Indie and open-weight only. A model has not been selected because no Fireworks key or live evaluation is available; confirm the actual submission options when submitting.
- **15.8, timestamped final submission copy:** Not created; it must be saved by the owner after submission.
- **15.9, deadline:** The PRD specifies Dec 20, 11:59 PM Pacific / Dec 21, 8:59 AM Lagos and recommends submitting several hours earlier. Check the official HackerSquad page for any changes.
- **15.10, logged-out links:** Not tested because there is no public repository URL or deployed app URL yet.
- Repository gates already run are listed in `BUILD_LOG.md`; the report PDF pages were rendered and visually inspected in `docs/phase6-report-preview/`. The live provider and real-Postgres gates remain explicitly unverified.

## 2. Blocked, with the single exact action I take for each:

- **Nexus coupon and usage proof (15.1):** connect the agent through Nexus and confirm dashboard usage. Earlier phases are not represented as Nexus-built; this session also has no Nexus usage evidence.
- **Fireworks evaluation:** add `FIREWORKS_API_KEY` and `FIREWORKS_MODEL` to `.env`, then run `python scripts/live_eval.py`. This evaluates the nine synthetic pages by default; no live call is made before that command.
- **Real sample pages and ground truth:** place source page images in `eval/samples/` as PNG or JPEG and one matching JSON truth file per page in `eval/truth/`; use the field names and structure shown in `eval/README.md`. Use authorized, redacted pages and record their source/permission.
- **Hand-solved fixtures:** Three analytical hand-solved fixtures (`closed-square-100m.json`, `quadrant-rectangle-80x50m.json`, `bowditch-rectangle-misclosure.json`) are included in `tests/fixtures/` and verified via `python scripts/check_fixtures.py` and `pytest`. To add additional consented field-book cases, place one JSON case per fixture in `tests/fixtures/` using the exact schema in `tests/fixtures/README.md`, then run `python scripts/check_fixtures.py`. Never adjust expected fixture values to match a failing engine result.
- **Deployment accounts and public submission links (15.3, 15.4, 15.10):** create/connect GitHub, Railway and Vercel accounts and follow `DEPLOY.md`; then check the public repo, deployed URL and links in a logged-out browser. Provide a disposable Postgres URL and run the migration test in `DEPLOY.md` before claiming Postgres verified.

## 3. What only I can do: record the demo, Nexus Analytics and Savings screenshots, HackerSquad submission, measured manual-versus-BeaconCheck timing.

- Record the demo myself within the official time limit. It should show a real input, review and corrections, computed result, and a verify example using the wrong area/tolerance context. Do not use AI video or AI voice. Include the measured-versus-not-measured evaluation status and timing only after measuring them.
- Capture and redact Nexus Analytics and Savings screenshots and add the note that links them to verified Nexus usage.
- Submit the HackerSquad entry before its deadline, choose the permitted track and model category, save a timestamped copy of the final submission, and test all links while logged out.
- Measure manual-versus-BeaconCheck time on the same real sample and report the method and result.
