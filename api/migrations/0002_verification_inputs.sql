ALTER TABLE jobs
    ADD COLUMN verification_inputs JSONB NOT NULL DEFAULT '{}'::jsonb;
