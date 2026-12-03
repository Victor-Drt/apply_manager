from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_current_user
from app.models.users import User
from app.schemas.emails import EmailSyncResponse
from app.schemas.suggestions import SuggestionListResponse
from app.services.emails import EmailCollectionError, coletar_emails
from app.services.suggestions import SuggestionError, gerar_sugestoes

router = APIRouter()


@router.post("/collect", response_model=EmailSyncResponse, status_code=200)
def collect_emails(
    _current_user: Annotated[User, Depends(get_current_user)],
    horas: Annotated[int | None, Query(ge=1, le=168)] = None,
) -> EmailSyncResponse:
    try:
        return coletar_emails(horas=horas)
    except EmailCollectionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post("/suggestions", response_model=SuggestionListResponse, status_code=200)
def suggest_applications(
    _current_user: Annotated[User, Depends(get_current_user)],
) -> SuggestionListResponse:
    try:
        return gerar_sugestoes()
    except SuggestionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
