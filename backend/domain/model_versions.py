"""Freeze model coefficients so later history or corrections cannot alter an estimate."""
from psycopg.types.json import Jsonb

from core.errors import DomainError
from domain.gesture_history import FIELDS, digest, snapshot
from domain import ridge_model

TOLERANCE=1e-9


def build(trained):
    """Fit once and store raw-feature coefficients plus the training error they produced."""
    pre,model=ridge_model.train(trained)
    coefficients=(model.coef_/pre.scale_).tolist()
    intercept=(model.intercept_-(model.coef_*pre.mean_/pre.scale_).sum(axis=1)).tolist()
    return {
        "rows":snapshot(trained),
        "metrics":{
            "rows":len(trained),
            "rmse":ridge_model.rmse(pre,model,trained),
            "coefficients":coefficients,
            "intercept":intercept,
        },
    }


def estimate(metrics,form):
    """Apply frozen coefficients to one gesture."""
    inputs=[float(form[key]) for key in FIELDS]
    gain,delay=(metrics["intercept"][i]+sum(
        weight*value for weight,value in zip(metrics["coefficients"][i],inputs)) for i in range(2))
    return float(gain),max(0.,float(delay))


def error(metrics,rows):
    """Gain and delay RMSE of frozen coefficients over one shared blind sample set."""
    if not rows:
        raise DomainError(409,"Blind-test samples are required before a model can be enabled")
    squares=[[0.0,0.0] for _ in rows]
    for index,row in enumerate(rows):
        gain,delay=estimate(metrics,row)
        squares[index][0]=(gain-row["gain_db"])**2
        squares[index][1]=(delay-row["delay_ms"])**2
    return [float(sum(column)/len(rows))**.5 for column in zip(*squares)]


def no_worse(candidate,previous):
    """A model may only be enabled when neither RMSE grew."""
    return all(candidate[i]<=previous[i]+TOLERANCE for i in range(2))


def baseline(conn):
    """The version currently serving fader estimates, if any."""
    return conn.execute("SELECT * FROM gesture_model_versions WHERE status='active'").fetchone()


def by_id(conn,version_id):
    row=conn.execute("SELECT * FROM gesture_model_versions WHERE id=%s",(version_id,)).fetchone()
    if row is None:
        raise DomainError(404,"Gesture model version not found")
    return row


def public(version):
    """The version as callers may see it, without the frozen training rows."""
    if version is None:
        return None
    return {key:version[key] for key in (
        "id","status","base_version","changed_codes","metrics","note","created_by",
        "created_at","activated_at")}


def listing(conn):
    return [public(row) for row in conn.execute(
        "SELECT id,status,base_version,changed_codes,metrics,note,created_by,created_at,activated_at "
        "FROM gesture_model_versions ORDER BY id DESC").fetchall()]


def ensure_baseline(conn,trained,actor=None):
    """Freeze the untouched model as the original version before any correction lands."""
    row=baseline(conn)
    if row is not None:
        return row
    if len(trained)<20:
        raise DomainError(409,"Twenty supervisor-approved expert gestures are required")
    conn.execute("SELECT pg_advisory_xact_lock(884302)")
    row=baseline(conn)
    if row is not None:
        return row
    frozen=build(trained)
    conn.execute(
        "INSERT INTO gesture_model_versions"
        "(status,changed_codes,training_digest,training_rows,metrics,note,created_by,activated_at) "
        "VALUES ('active','{}',%s,%s,%s,%s,%s,now())",
        (digest(trained),Jsonb(frozen["rows"]),Jsonb(frozen["metrics"]),"Original supervised model",actor))
    row=baseline(conn)
    if row is None:
        raise DomainError(409,"The original gesture model could not be frozen")
    return row
