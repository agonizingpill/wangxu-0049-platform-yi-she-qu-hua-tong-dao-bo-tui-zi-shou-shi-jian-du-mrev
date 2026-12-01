"""Represent recorded synthetic control gestures and qualified output measurements."""
from hashlib import sha256
import json
from pydantic import BaseModel,Field
from core.errors import DomainError
from domain.channel_book import Ref

FIELDS=("travel","gesture_ms","holds","approach")
COLUMNS=("code",*FIELDS,"gain_db","delay_ms")


class Gesture(BaseModel):
    travel:float=Field(ge=0,le=1)
    gesture_ms:int=Field(ge=100,le=2000)
    holds:int=Field(ge=0,le=8)
    approach:float=Field(ge=-1,le=1)


class TrainingInput(Gesture):
    code:Ref
    gain_db:float=Field(ge=-30,le=25)
    delay_ms:float=Field(ge=0,le=2000)


def insert(conn,table,form):
    return conn.execute(f"INSERT INTO {table} VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *",
                        (form.code,*(getattr(form,key) for key in FIELDS),form.gain_db,form.delay_ms)).fetchone()


def _other_table(conn,table,code):
    return conn.execute(f"SELECT 1 FROM {table} WHERE code=%s",(code,)).fetchone() is not None


def add(conn,form):
    """Record a new expert gesture in the training history, never in the blind set."""
    if _other_table(conn,"blind_gestures",form.code):
        raise DomainError(409,"A blind-test sample cannot later become a training gesture")
    return insert(conn,"known_gestures",form)


def add_blind(conn,form):
    """Record an untouched blind-test sample; it may never enter the training history."""
    if _other_table(conn,"known_gestures",form.code):
        raise DomainError(409,"A training gesture cannot be reused as a blind-test sample")
    return insert(conn,"blind_gestures",form)


def rows(conn):
    return conn.execute("SELECT * FROM known_gestures ORDER BY code").fetchall()


def blind_rows(conn):
    return conn.execute("SELECT * FROM blind_gestures ORDER BY code").fetchall()


def snapshot(records):
    """Plain JSON-compatible copies stable enough to freeze into a model version."""
    return [{column:record[column] for column in COLUMNS} for record in records]


def digest(records):
    return sha256(json.dumps(snapshot(records),sort_keys=True).encode()).hexdigest()

