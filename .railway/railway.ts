import {
  bucket,
  defineRailway,
  postgres,
  project,
  service,
} from "railway/iac";

export default defineRailway(() => {
  const database = postgres("Traverse PostgreSQL");
  const objects = bucket("Traverse private scans", { region: "iad" });
  const api = service("Traverse API", {
    build: "python -m pip install .",
    start: "/bin/sh -c 'exec uvicorn api.main:create_app --factory --host 0.0.0.0 --port \"$PORT\"'",
    healthcheck: "/health",
    healthcheckTimeout: 120,
    env: {
      APP_ENV: "production",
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

  return project("Traverse", {
    variables: {
      ignore: [
        "Traverse API/FIREWORKS_API_KEY",
        "Traverse API/FIREWORKS_MODEL",
        "Traverse API/WEB_ORIGIN",
      ],
    },
    resources: [database, objects, api],
  });
});
