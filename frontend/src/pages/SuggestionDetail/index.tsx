import { useEffect, useState } from "react"
import { useNavigate, useParams } from "react-router-dom"
import StatusBadge from "../../components/StatusBadge"
import { getSuggestionErrorMessage, getSuggestions } from "../../services/suggestions"
import {
    getApplicationWorkModelLabel,
    isApplicationWorkModel,
} from "../../types/api/application"
import type { ApplicationSuggestion } from "../../types/api/suggestion"
import { formatApplicationDate, formatCurrency } from "../../utils/formatters"
import "../ApplicationDetail/styles.css"
import "../Suggestions/styles.css"
import "./styles.css"

function displayText(value: string | null | undefined) {
    const text = value?.trim()
    return text ? text : null
}

function salaryText(value: ApplicationSuggestion["salary_expectations"]) {
    if (value == null || value === "") {
        return null
    }
    const amount = typeof value === "number" ? value : Number(value)
    if (!Number.isFinite(amount) || amount <= 0) {
        return null
    }
    return formatCurrency(amount)
}

const SuggestionDetailPage = () => {
    const navigate = useNavigate()
    const { uid } = useParams<{ uid: string }>()
    const [suggestion, setSuggestion] = useState<ApplicationSuggestion | null>(null)
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState<string | null>(null)

    useEffect(() => {
        if (!uid) {
            navigate("/suggestions", { replace: true })
            return
        }

        let cancelled = false
        setLoading(true)
        setError(null)

        getSuggestions(false)
            .then((data) => {
                if (cancelled) return
                const found = data.suggestions.find((item) => item.email_uid === uid) ?? null
                setSuggestion(found)
                if (!found) {
                    setError("Sugestão não encontrada.")
                }
            })
            .catch((err: unknown) => {
                if (cancelled) return
                setSuggestion(null)
                setError(getSuggestionErrorMessage(err))
            })
            .finally(() => {
                if (!cancelled) setLoading(false)
            })

        return () => {
            cancelled = true
        }
    }, [navigate, uid])

    const registerSuggestion = () => {
        if (!suggestion) return
        navigate("/application/create", { state: { suggestion } })
    }

    const fields = suggestion
        ? [
            { label: "Título da vaga", value: displayText(suggestion.job_title) },
            { label: "Empresa", value: displayText(suggestion.company_name) },
            { label: "Origem", value: displayText(suggestion.source) },
            { label: "Plataforma", value: displayText(suggestion.application_platform) },
            { label: "Local", value: displayText(suggestion.location) },
            {
                label: "Regime de trabalho",
                value: suggestion.work_model && isApplicationWorkModel(suggestion.work_model)
                    ? getApplicationWorkModelLabel(suggestion.work_model)
                    : null,
            },
            {
                label: "Data da candidatura",
                value: suggestion.applied_at ? formatApplicationDate(suggestion.applied_at) : null,
            },
            { label: "Pretensão salarial", value: salaryText(suggestion.salary_expectations) },
            { label: "Notas", value: displayText(suggestion.notes), wide: true },
        ]
        : []

    const subtitle = suggestion
        ? `${suggestion.job_title}${suggestion.company_name ? ` · ${suggestion.company_name}` : ""}`
        : "Veja os dados identificados no e-mail."

    return (
        <main className="content application-detail suggestion-detail">
            <div className="application-detail-card">
                <header className="application-detail-header">
                    <div className="application-detail-header-copy">
                        <h1>Detalhe da sugestão</h1>
                        <p>{subtitle}</p>
                    </div>
                    <span className="suggestion-badge">Sugestão</span>
                </header>

                {loading ? (
                    <p className="application-detail-status" role="status">
                        Carregando sugestão...
                    </p>
                ) : null}

                {error ? (
                    <div className="application-detail-error" role="alert">
                        {error}
                    </div>
                ) : null}

                {suggestion ? (
                    <div className="application-detail-fields">
                        <div className="application-detail-field">
                            <span className="suggestion-detail-label">Status sugerido</span>
                            <div className="suggestion-value">
                                <StatusBadge status={suggestion.status} />
                            </div>
                        </div>
                        {fields.map((field) => (
                            <div
                                key={field.label}
                                className={
                                    field.wide
                                        ? "application-detail-field application-detail-field-wide"
                                        : "application-detail-field"
                                }
                            >
                                <span className="suggestion-detail-label">{field.label}</span>
                                <p className={field.value ? "suggestion-value" : "suggestion-value is-missing"}>
                                    {field.value ?? "Não identificado"}
                                </p>
                            </div>
                        ))}
                        <div className="application-detail-field application-detail-field-wide">
                            <span className="suggestion-detail-label">Link da vaga</span>
                            {suggestion.job_url ? (
                                <p className="suggestion-value">
                                    <a href={suggestion.job_url} target="_blank" rel="noreferrer">
                                        {suggestion.job_url}
                                    </a>
                                </p>
                            ) : (
                                <p className="suggestion-value is-missing">Não identificado</p>
                            )}
                        </div>
                    </div>
                ) : null}

                <div className="application-detail-actions">
                    <button
                        type="button"
                        className="btn btn-secondary"
                        onClick={() => navigate("/suggestions")}
                    >
                        Voltar
                    </button>
                    <button
                        type="button"
                        className="btn btn-primary"
                        onClick={registerSuggestion}
                        disabled={!suggestion}
                    >
                        Cadastrar candidatura
                    </button>
                </div>
            </div>
        </main>
    )
}

export default SuggestionDetailPage
