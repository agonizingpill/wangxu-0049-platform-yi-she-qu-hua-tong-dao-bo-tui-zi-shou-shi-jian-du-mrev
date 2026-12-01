CREATE TABLE blind_gestures(code text PRIMARY KEY, travel float NOT NULL, gesture_ms int NOT NULL, holds int NOT NULL,
    approach float NOT NULL, gain_db float NOT NULL, delay_ms float NOT NULL);

CREATE TABLE gesture_model_versions(
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    status text NOT NULL CHECK(status IN ('active', 'superseded')),
    base_version bigint REFERENCES gesture_model_versions(id),
    changed_codes text[] NOT NULL DEFAULT '{}',
    corrections jsonb NOT NULL DEFAULT '[]'::jsonb CHECK(jsonb_typeof(corrections)='array'),
    training_digest text NOT NULL CHECK(length(training_digest)=64),
    training_rows jsonb NOT NULL CHECK(jsonb_typeof(training_rows)='array'),
    metrics jsonb NOT NULL CHECK(jsonb_typeof(metrics)='object'),
    note text,
    created_by text REFERENCES users(username),
    created_at timestamptz NOT NULL DEFAULT now(),
    activated_at timestamptz);

-- Only one model serves fader estimates at a time.
CREATE UNIQUE INDEX gesture_model_versions_one_active ON gesture_model_versions(status) WHERE status='active';

ALTER TABLE gesture_fits ADD COLUMN model_version bigint REFERENCES gesture_model_versions(id);
CREATE INDEX gesture_fits_model_version ON gesture_fits(model_version);

ALTER TABLE jobs ADD COLUMN retry_of bigint REFERENCES jobs(id);
