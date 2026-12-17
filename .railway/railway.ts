import {
  bucket,
  defineRailway,
  postgres,
  project,
  service,
} from "railway/iac";

export default defineRailway(() => {
  const database = postgres("BeaconCheck PostgreSQL");
  const objects = bucket("BeaconCheck private scans", { region: "iad" });
  const api = service("BeaconCheck API", {
    build: "python -m pip install .",
    start: "/bin/sh -c 'exec uvicorn api.main:create_app --factory --host 0.0.0.0 --port \"$PORT\"'",
    healthcheck: "/health",
    healthcheckTimeout: 120,
    env: {
      APP_ENV: "production",
      BEACONCHECK_ENV: "production",
      TRAVERSE_ENV: "production",
      DATABASE_URL: database.env.DATABASE_URL,
      SESSION_SECRET: { generator: "${{secret(64)}}", isSealed: true },
      OBJECT_STORAGE_ENDPOINT: objects.env.ENDPOINT,
      OBJECT_STORAGE_BUCKET: objects.env.BUCKET,
      OBJECT_STORAGE_ACCESS_KEY_ID: objects.env.ACCESS_KEY_ID,
      OBJECT_STORAGE_SECRET_ACCESS_KEY: objects.env.SECRET_ACCESS_KEY,
      AWS_DEFAULT_REGION: objects.env.REGION,
    },
  });

  return project("BeaconCheck", {
    variables: {
      ignore: [
        "BeaconCheck API/FIREWORKS_API_KEY",
        "BeaconCheck API/FIREWORKS_MODEL",
        "BeaconCheck API/WEB_ORIGIN",
      ],
    },
    resources: [database, objects, api],
  });
});
