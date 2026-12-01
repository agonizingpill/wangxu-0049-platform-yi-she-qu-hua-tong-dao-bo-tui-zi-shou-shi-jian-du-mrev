"""Attach a fitted gesture target to one allocation without granting quota."""
from psycopg.types.json import Jsonb

from core.errors import DomainError
from core.jobs import enqueue
from domain.allocations import allocation
from domain.gesture_history import rows
from domain import model_versions


def queue(conn,code,form):
    allocation(conn,code)
    version=model_versions.ensure_baseline(conn,rows(conn))
    job=enqueue(conn,"estimate_fader",
                {"code":code,"form":form.model_dump(),"model_version":version["id"]})
    return {**job,"model_version":version["id"]}


def fit_row(conn,code,fit_id):
    row=conn.execute("SELECT * FROM gesture_fits WHERE allocation_code=%s AND id=%s",(code,fit_id)).fetchone()
    if not row:
        raise DomainError(404,"Gesture fit does not belong to this performer allocation")
    return row


def calculate(conn,payload):
    version=model_versions.by_id(conn,payload["model_version"])
    gain,delay=model_versions.estimate(version["metrics"],payload["form"])
    return conn.execute("INSERT INTO gesture_fits(allocation_code,requested,suggested_gain_db,"
                        "suggested_delay_ms,training_digest,metrics,model_version) "
                        "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *",
                        (payload["code"],Jsonb(payload["form"]),gain,delay,version["training_digest"],
                         Jsonb(version["metrics"]),version["id"])).fetchone()
