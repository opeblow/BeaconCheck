CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
    id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    mode TEXT NOT NULL CHECK (mode IN ('surveyor','verify')),
    status TEXT NOT NULL CHECK (status IN ('uploaded','extracting','review','computed','failed')),
    tolerance INTEGER NOT NULL DEFAULT 5000,
    tolerance_source TEXT NOT NULL,
    created_at TEXT NOT NULL,
    error TEXT
);
CREATE TABLE IF NOT EXISTS documents (
    id UUID PRIMARY KEY,
    job_id UUID NOT NULL UNIQUE REFERENCES jobs(id) ON DELETE CASCADE,
    storage_key TEXT NOT NULL,
    processed_key TEXT,
    page_count INTEGER NOT NULL DEFAULT 1,
    content_type TEXT,
    uploaded INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS extraction_passes (
    id UUID PRIMARY KEY,
    job_id UUID NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    model TEXT NOT NULL,
    params JSONB NOT NULL,
    raw_json TEXT,
    latency_ms REAL
);
CREATE TABLE IF NOT EXISTS fields (
    id UUID PRIMARY KEY,
    job_id UUID NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    path TEXT NOT NULL,
    consensus_value TEXT,
    candidates JSONB NOT NULL,
    uncertain INTEGER NOT NULL,
    bbox JSONB,
    confirmed_by_user INTEGER NOT NULL DEFAULT 0,
    UNIQUE(job_id, path)
);
CREATE TABLE IF NOT EXISTS legs (
    id UUID PRIMARY KEY,
    job_id UUID NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    seq INTEGER NOT NULL,
    from_station TEXT,
    to_station TEXT,
    bearing TEXT NOT NULL,
    distance REAL NOT NULL,
    UNIQUE(job_id, seq)
);
CREATE TABLE IF NOT EXISTS results (
    id UUID PRIMARY KEY,
    job_id UUID NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    misclosure_n REAL NOT NULL,
    misclosure_e REAL NOT NULL,
    precision_denominator REAL NOT NULL,
    area REAL NOT NULL,
    engine_version TEXT NOT NULL,
    payload JSONB NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS findings (
    id UUID PRIMARY KEY,
    job_id UUID NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    evidence JSONB NOT NULL
);
CREATE TABLE IF NOT EXISTS reports (
    id UUID PRIMARY KEY,
    job_id UUID NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    pdf_key TEXT NOT NULL,
    limits_statement_version TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_jobs_user_created ON jobs(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_fields_job ON fields(job_id);
CREATE INDEX IF NOT EXISTS idx_findings_job ON findings(job_id);
