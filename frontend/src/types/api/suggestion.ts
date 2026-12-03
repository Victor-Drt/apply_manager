import type { ApplicationStatus, ApplicationWorkModels } from "./application"

interface ApplicationSuggestion {
    email_uid: string
    job_title: string
    company_name: string | null
    source: string | null
    application_platform: string | null
    job_url: string | null
    work_model: ApplicationWorkModels | null
    location: string | null
    status: ApplicationStatus
    applied_at: string | null
    notes: string | null
    salary_expectations: number | string | null
}

interface SuggestionListResponse {
    total_emails: number
    total_suggestions: number
    suggestions: ApplicationSuggestion[]
}

export type { ApplicationSuggestion, SuggestionListResponse }
