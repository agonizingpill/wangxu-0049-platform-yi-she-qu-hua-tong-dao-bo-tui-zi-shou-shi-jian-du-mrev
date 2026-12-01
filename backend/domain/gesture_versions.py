"""Correct expert gesture readings and publish blind-test-gated model versions."""
from pydantic import Field
from psycopg.types.json import Jsonb

from core.errors import DomainError
from domain.gesture_history import (
    COLUMNS, TrainingInput, blind_rows, digest, rows, snapshot,
)
from domain import model_versions

GATE = ("Blind-test gain and delay RMSE must both stay at or below the current model "
        "before this version may be enabled")


class Correction(TrainingInput):
    note: str = Field(default="", max_length=240)


def baseline(conn):
    return model_versions.baseline(conn)


def _enabled_since(conn, version_id):
    written = conn.execute(
        "SELECT changed_codes FROM gesture_model_versions WHERE id>%s", (version_id,)).fetchall()
    return {code for row in written for code in (row["changed_codes"] or [])}


def _everything_enabled(conn):
    written = conn.execute("SELECT changed_codes FROM gesture_model_versions").fetchall()
    return {code for row in written for code in (row["changed_codes"] or [])}


def _incoming(conn, corrections):
    """Validate the batch and compare it with the stored training history."""
    targets = [item.code for item in corrections]
    if len(set(targets)) != len(targets):
        raise DomainError(409, "Each correction must target a different expert gesture")
    stored = {row["code"]: row for row in conn.execute(
        "SELECT * FROM known_gestures WHERE code=ANY(%s)", (targets,)).fetchall()}
    missing = [target for target in targets if target not in stored]
    if missing:
        raise DomainError(404, f"Unknown expert gesture: {missing[0]}")
    proposed, changed = [], []
    for item, target in zip(corrections, targets):
        values = {key: getattr(item, key) for key in COLUMNS}
        values["code"] = target
        proposed.append(values)
        if any(stored[target][key] != values[key] for key in COLUMNS if key != "code"):
            changed.append(target)
    return proposed, changed


def _conflicts(conn, requested, base_version):
    """Rows another batch enabled after the draft; those go back to the supervisor.

    Without a pinned draft version we cannot tell a concurrent batch from a
    later one, so any row an enabled batch already corrected counts as taken.
    """
    targets = {item.code for item in requested}
    if base_version is None:
        return sorted(targets & _everything_enabled(conn))
    model_versions.by_id(conn, base_version)
    return sorted(targets & _enabled_since(conn, base_version))


def review(conn, requested, base_version=None):
    """Say how a batch would land without touching the stored history."""
    _, changed = _incoming(conn, requested)
    conflicts = _conflicts(conn, requested, base_version)
    active = baseline(conn)
    if conflicts:
        decision = "return-to-supervisor"
    elif not changed:
        decision = "unchanged"
    else:
        decision = "eligible"
    return {"changed_codes": changed, "conflicts": conflicts,
            "active_version": active["id"] if active else None, "decision": decision}


def submit(conn, requested, actor, base_version=None, note=""):
    """Apply one batch together and make it current only if the blind test passes."""
    conn.execute("SELECT pg_advisory_xact_lock(884303)")
    proposed, changed = _incoming(conn, requested)
    conflicts = _conflicts(conn, requested, base_version)
    if conflicts:
        raise DomainError(
            409, f"Another correction already enabled {', '.join(conflicts)}; "
                 "return the batch to the supervisor")
    active = baseline(conn)
    if not changed:
        return {"status": "unchanged", "version": model_versions.public(active)}
    sample = blind_rows(conn)
    if len(sample) < 20:
        raise DomainError(409, "Twenty blind-test samples are required before a model can be enabled")
    if active is None:
        active = model_versions.ensure_baseline(conn, rows(conn), actor)
    candidate_rows = _with_corrections(conn, proposed)
    frozen = model_versions.build(candidate_rows)
    candidate = model_versions.error(frozen["metrics"], sample)
    previous = model_versions.error(active["metrics"], sample)
    metrics = {"blind_rows": len(sample), "training_rows": len(candidate_rows),
               "candidate_rmse": candidate, "current_rmse": previous}
    if not model_versions.no_worse(candidate, previous):
        raise DomainError(
            409, f"{GATE}; candidate RMSE {candidate} against current {previous}")
    rebased = base_version is not None and base_version != active["id"]
    conn.execute("UPDATE gesture_model_versions SET status='superseded' WHERE status='active'")
    version = conn.execute(
        "INSERT INTO gesture_model_versions"
        "(status,base_version,changed_codes,corrections,training_digest,training_rows,metrics,note,"
        "created_by,activated_at) VALUES ('active',%s,%s,%s,%s,%s,%s,%s,%s,now()) RETURNING *",
        (active["id"], changed, Jsonb([item.model_dump() for item in requested]),
         digest(candidate_rows), Jsonb(snapshot(candidate_rows)),
         Jsonb({**frozen["metrics"], **metrics}), note or None, actor)).fetchone()
    _apply(conn, proposed)
    return {"status": "active", "version": model_versions.public(version),
            "changed_codes": changed, "metrics": metrics, "rebased": rebased}


def _with_corrections(conn, proposed):
    """The history as it would read with this batch applied, still unwritten."""
    replacements = {row["code"]: row for row in proposed}
    return [replacements.get(row["code"], row) for row in rows(conn)]


def _apply(conn, proposed):
    for values in proposed:
        conn.execute(
            "UPDATE known_gestures SET travel=%s,gesture_ms=%s,holds=%s,approach=%s,gain_db=%s,delay_ms=%s "
            "WHERE code=%s",
            (values["travel"], values["gesture_ms"], values["holds"], values["approach"],
             values["gain_db"], values["delay_ms"], values["code"]))
