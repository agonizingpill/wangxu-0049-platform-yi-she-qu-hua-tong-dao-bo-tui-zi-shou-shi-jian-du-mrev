"""Expose supervised history, gated model versions and multi-output worker requests."""
from fastapi import APIRouter,Depends
from pydantic import BaseModel
from core.access import allow
from core.db import transaction
from domain.gesture_fits import fit_row,queue
from domain.gesture_history import Gesture,TrainingInput,add,add_blind
from domain.gesture_versions import Correction,review,submit
from domain.model_versions import by_id,listing,public

router=APIRouter(tags=["Gesture regression"])


class Corrections(BaseModel):
    corrections:list[Correction]
    base_version:int|None=None
    note:str=""


@router.post("/known-gestures",status_code=201)
def reference(body:TrainingInput,_actor=Depends(allow("admin"))):
    with transaction() as conn:
        return add(conn,body)


@router.post("/blind-gestures",status_code=201)
def blind(body:TrainingInput,_actor=Depends(allow("admin"))):
    with transaction() as conn:
        return add_blind(conn,body)


@router.post("/gesture-corrections/preview")
def preview(body:Corrections,_actor=Depends(allow("admin"))):
    with transaction() as conn:
        return review(conn,body.corrections,body.base_version)


@router.post("/gesture-corrections",status_code=201)
def correct(body:Corrections,actor=Depends(allow("admin"))):
    with transaction() as conn:
        return submit(conn,body.corrections,actor["username"],body.base_version,body.note)


@router.get("/gesture-models")
def versions(_actor=Depends(allow())):
    with transaction() as conn:
        return listing(conn)


@router.get("/gesture-models/{version_id}")
def version(version_id:int,_actor=Depends(allow())):
    with transaction() as conn:
        return public(by_id(conn,version_id))


@router.post("/allocations/{code}/fits",status_code=202)
def infer(code:str,body:Gesture,_actor=Depends(allow("operator","admin"))):
    with transaction() as conn:
        return {"job":queue(conn,code,body)}


@router.get("/allocations/{code}/fits/{fit_id}")
def result(code:str,fit_id:int,_actor=Depends(allow())):
    with transaction() as conn:
        return fit_row(conn,code,fit_id)
