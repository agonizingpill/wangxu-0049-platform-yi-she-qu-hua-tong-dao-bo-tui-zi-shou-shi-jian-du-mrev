from fastapi import APIRouter, Depends
from psycopg.types.json import Jsonb

from core.access import allow
from core.db import transaction
from core.errors import DomainError

router = APIRouter(tags=["Worker"])
JOB_FIELDS = ("id, kind, status, result, error, retry_of, created_at, completed_at, "
              "COALESCE(result->>'model_version', payload->>'model_version')::bigint AS model_version")


def enqueue(conn, kind: str, payload: dict) -> dict:
    return conn.execute(
        "INSERT INTO jobs (kind,payload) VALUES (%s,%s) RETURNING id, kind, status",
        (kind, Jsonb(payload)),
    ).fetchone()


def _visible(conn, job_id):
    row = conn.execute(
        f"SELECT {JOB_FIELDS} FROM jobs WHERE id=%s", (job_id,)
    ).fetchone()
    if row is None:
        raise DomainError(404, "Job not found")
    return row


def retry(conn, job_id):
    """Requeue a failed estimate carrying the payload, so the original model, it had."""
    failed = conn.execute(
        f"SELECT {JOB_FIELDS}, payload FROM jobs WHERE id=%s FOR UPDATE", (job_id,)
    ).fetchone()
    if failed is None:
        raise DomainError(404, "Job not found")
    if failed["status"] != "failed":
        raise DomainError(409, "Only a failed estimate can be retried")
    again = conn.execute(
        f"SELECT {JOB_FIELDS} FROM jobs WHERE retry_of=%s AND status IN ('queued','succeeded') "
        "ORDER BY id LIMIT 1", (job_id,)
    ).fetchone()
    if again is not None:
        return again
    return conn.execute(
        f"INSERT INTO jobs (kind,payload,retry_of) VALUES (%s,%s,%s) RETURNING {JOB_FIELDS}",
        (failed["kind"], Jsonb(failed["payload"]), job_id),
    ).fetchone()


@router.get("/jobs/{job_id}")
def detail(job_id: int, _user=Depends(allow())):
    with transaction() as conn:
        return _visible(conn, job_id)


@router.post("/jobs/{job_id}/retry", status_code=202)
def again(job_id: int, _user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return retry(conn, job_id)
