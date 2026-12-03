from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, model_validator

from app.models.applications import ApplicationStatus, WorkModel


class ApplicationSuggestion(BaseModel):
    email_uid: str
    job_title: str
    company_name: str | None = None
    source: str | None = None
    application_platform: str | None = None
    job_url: str | None = None
    work_model: WorkModel | None = None
    location: str | None = None
    status: ApplicationStatus = ApplicationStatus.APPLIED
    applied_at: datetime | None = None
    notes: str | None = None
    salary_expectations: Decimal | None = None

    model_config = ConfigDict(use_enum_values=True)

    @model_validator(mode="after")
    def exigir_identificacao_minima(self) -> "ApplicationSuggestion":
        if not self.job_title.strip():
            raise ValueError("A sugestão precisa de título da vaga.")
        if not any(
            valor and valor.strip()
            for valor in (
                self.company_name,
                self.application_platform,
                self.source,
            )
        ):
            raise ValueError(
                "A sugestão precisa da empresa ou da plataforma de origem."
            )
        return self


class SuggestionListResponse(BaseModel):
    total_emails: int
    total_suggestions: int
    suggestions: list[ApplicationSuggestion]
