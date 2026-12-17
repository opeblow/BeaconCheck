# Deployment runbook

This runbook deploys the BeaconCheck Next.js app to Vercel and the FastAPI service to Railway. Railway hosts the PostgreSQL database and an S3-compatible Bucket. Do not run the production API with `BEACONCHECK_ENV=development` or `TRAVERSE_ENV=development`. The production build and API reject that fixture flag.

## 1. Prepare the repository

Push this repository to a GitHub repository that the Vercel and Railway accounts can access. Create the Vercel, Railway and GitHub accounts first if needed. The Railway IaC file is `.railway/railway.ts`; current Railway IaC uses the Railway SDK and `railway config` commands. Review the plan before applying it because it creates billable resources. The API service source is connected to the GitHub repository in Railway's service settings; the IaC file configures its build, start, health check, and variables.

Install the Railway CLI and link the project from the repository root:

```powershell
npm install --global @railway/cli
railway login
railway link
npm install
railway config init
railway config plan
railway config apply
```

The plan creates PostgreSQL, a Bucket, and the API service settings. In Railway, connect the API service to this GitHub repository and choose the repository root as its source. Deploy it. Add a public domain under the API service's Networking settings. The configured health check is `GET /health`.

## 2. API environment variables

Railway injects `PORT`. The remaining API variables are:

| Variable | Value and source |
|---|---|
| `APP_ENV` | `production`; set by `.railway/railway.ts`. |
| `BEACONCHECK_ENV` | `production`; set by `.railway/railway.ts`. Never set to `development` in a production service. |
| `TRAVERSE_ENV` | `production`; legacy alias set by `.railway/railway.ts`. Never set to `development` in a production service. |
| `DATABASE_URL` | Railway reference to the PostgreSQL service connection URL. Do not replace with a local SQLite path. |
| `SESSION_SECRET` | Random secret generated and sealed by `.railway/railway.ts`. Do not reuse or print it. |
| `OBJECT_STORAGE_ENDPOINT` | Railway Bucket's S3 endpoint. |
| `OBJECT_STORAGE_BUCKET` | Railway Bucket name. |
| `OBJECT_STORAGE_ACCESS_KEY_ID` | Access key generated for the Railway Bucket. |
| `OBJECT_STORAGE_SECRET_ACCESS_KEY` | Secret access key generated for the Railway Bucket. Never commit it. |
| `AWS_DEFAULT_REGION` | Bucket's region (or `auto` if shown by Railway). |
| `WEB_ORIGIN` | Exact deployed Vercel origin, e.g. `https://your-project.vercel.app`; set after Vercel deploy. |
| `FIREWORKS_API_KEY` | Optional until live evaluation; create it in Fireworks and store it as a Railway secret. API starts without it and reports model access unavailable. |
| `FIREWORKS_MODEL` | Optional until live evaluation; model identifier from the Fireworks account. Evaluate it before production extraction. |

Check `https://YOUR-API-DOMAIN/health`. With no Fireworks key the health response must report model access unavailable; extraction returns a specific unavailable error and does not use fixture output.

## 3. Deploy the web app to Vercel

Import the GitHub repository in Vercel. Set the project root directory to `web`; `web/vercel.json` contains the Next.js framework configuration. Add these environment variables to Preview and Production as appropriate:

| Variable | Value and source |
|---|---|
| `BEACONCHECK_ENV` | `production`. |
| `TRAVERSE_ENV` | `production`. |
| `NEXT_PUBLIC_API_URL` | Public Railway API origin, without a trailing slash. |
| `NEXT_PUBLIC_APP_ENV` | `production`. |
| `NEXT_PUBLIC_BEACONCHECK_ENV` | `production`. |
| `NEXT_PUBLIC_TRAVERSE_ENV` | `production`. |

Deploy. Copy the exact Vercel production origin into the Railway API's `WEB_ORIGIN` variable and redeploy the API. If the API origin or web origin changes, update the corresponding variable and redeploy both services. Verify the app loads while signed out, then verify `GET /health` again.

## 4. Post-deploy smoke test

The smoke script signs up a temporary account, uploads the synthetic square page and its known truth, runs extraction, checks the returned coordinates, confirms the fields, computes the result, and deletes the temporary account and its data. It requires a working real Fireworks model; it refuses to accept development fixture output. Run from the repository root in PowerShell:

```powershell
$env:BEACONCHECK_API_URL = "https://YOUR-API-DOMAIN"
python scripts/post_deploy_smoke.py
Remove-Item Env:BEACONCHECK_API_URL
```

If the smoke test fails, keep the deployment unverified and use the returned request/job identifier and Railway logs to diagnose it. Do not include secrets in logs or support messages.

## 5. Run Postgres migration verification

Postgres migrations have not been exercised in this environment. Use a disposable PostgreSQL database with permission to create and drop a temporary schema. Set its URL locally, run the isolated migration test, then remove the environment variable:

```powershell
$env:DATABASE_URL = "postgresql://USER:PASSWORD@HOST:5432/DATABASE?sslmode=require"
.\.venv\Scripts\python.exe -m pytest tests\test_migrations.py::test_postgres_migrations_apply_idempotently_in_isolated_schema -q --basetemp=.test-tmp
Remove-Item Env:DATABASE_URL
```

The test creates a unique schema, applies migrations twice, checks the resulting schema, and drops that schema. It skips with a clear message when `DATABASE_URL` is not a PostgreSQL URL. No Postgres compatibility claim should be made until this test passes against a real Postgres service.

## Provider references

- [Railway infrastructure as code](https://docs.railway.com/infrastructure-as-code) and [CLI](https://docs.railway.com/cli)
- [Railway S3-compatible buckets](https://docs.railway.com/storage-buckets) and [health checks](https://docs.railway.com/deployments/healthchecks)
- [Vercel project configuration](https://vercel.com/docs/project-configuration/project-settings) and [environment variables](https://vercel.com/docs/environment-variables)
