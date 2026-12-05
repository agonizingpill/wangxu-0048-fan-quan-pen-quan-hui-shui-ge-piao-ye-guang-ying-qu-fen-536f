"""Expose the per-shift dry survey list, its photographs and its estimate."""
from fastapi import APIRouter,Depends
from core.access import allow
from core.db import transaction
from domain import dry_survey

router=APIRouter(tags=["Shadow leaf survey"])


@router.post("/circuits/{code}/dry-surveys",status_code=201)
def open_shift(code:str,form:dry_survey.SurveyInput,actor=Depends(allow("operator","admin"))):
    with transaction() as conn:
        return dry_survey.open_survey(conn,code,form,actor["username"])


@router.get("/dry-surveys/{survey_code}")
def list_shift(survey_code:str,_actor=Depends(allow())):
    with transaction() as conn:
        return dry_survey.survey(conn,survey_code)


@router.post("/dry-surveys/{survey_code}/photos",status_code=201)
def photograph(survey_code:str,form:dry_survey.PhotoInput,actor=Depends(allow("operator","admin"))):
    with transaction() as conn:
        return dry_survey.record_photo(conn,survey_code,form,actor["username"])


@router.get("/dry-surveys/{survey_code}/estimate")
def leaf_share(survey_code:str,_actor=Depends(allow())):
    with transaction() as conn:
        return dry_survey.estimate(conn,survey_code)
