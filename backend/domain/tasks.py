"""Dispatch the console's fitted two-output predictions."""
from core.errors import DomainError
from domain.gesture_fits import calculate


def run(conn,kind,payload):
    if kind=="estimate_fader":
        return calculate(conn,payload)
    raise DomainError(422,"Unknown console prediction task")
