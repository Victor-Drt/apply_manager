import { useCallback, useEffect, useRef, useState } from "react"
import { useNavigate } from "react-router-dom"
import StatusBadge from "../../components/StatusBadge"
import { getSuggestionErrorMessage, getSuggestions } from "../../services/suggestions"
import type { ApplicationSuggestion } from "../../types/api/suggestion"
import { formatApplicationDate } from "../../utils/formatters"
import "./styles.css"

function getCompanyInitial(companyName: string | null, jobTitle: string) {
    const source = companyName?.trim() || jobTitle.trim()
    return source ? source.charAt(0).toUpperCase() : "?"
}

function originLabel(suggestion: ApplicationSuggestion) {
    return suggestion.application_platform || suggestion.source || ""
}

const SuggestionsPage = () => {
    const navigate = useNavigate()
    const [suggestions, setSuggestions] = useState<ApplicationSuggestion[]>([])
    const [totalEmails, setTotalEmails] = useState(0)
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState<string | null>(null)
    const requestId = useRef(0)

    const loadSuggestions = useCallback((force: boolean) => {
        const currentRequest = ++requestId.current
        setLoading(true)
        setError(null)

        getSuggestions(force)
            .then((data) => {
                if (currentRequest !== requestId.current) return
                setSuggestions(data.suggestions)
                setTotalEmails(data.total_emails)
            })
            .catch((err: unknown) => {
                if (currentRequest !== requestId.current) return
                setSuggestions([])
                setTotalEmails(0)
                setError(getSuggestionErrorMessage(err))
            })
            .finally(() => {
                if (currentRequest === requestId.current) setLoading(false)
            })
    }, [])

    useEffect(() => {
        loadSuggestions(false)
    }, [loadSuggestions])

    return (
        <main className="content suggestions">
            <section className="suggestions-card">
                <header className="suggestions-header">
                    <div>
                        <h1>Sugestões</h1>
                        <p>
                            Vagas identificadas nos e-mails. Elas ainda não fazem parte das candidaturas cadastradas.
                        </p>
                    </div>
                    <button
                        type="button"
                        className="btn btn-secondary"
                        onClick={() => loadSuggestions(true)}
                        disabled={loading}
                    >
                        {loading ? "Analisando..." : "Atualizar"}
                    </button>
                </header>

                {loading ? (
                    <p className="suggestions-status" role="status">
                        Analisando os e-mails e preparando as sugestões...
                    </p>
                ) : null}

                {!loading && error ? (
                    <div className="suggestions-error" role="alert">
                        <p>{error}</p>
                        <button
                            type="button"
                            className="btn btn-secondary"
                            onClick={() => loadSuggestions(true)}
                        >
                            Tentar novamente
                        </button>
                    </div>
                ) : null}

                {!loading && !error && suggestions.length === 0 ? (
                    <p className="suggestions-empty">
                        Nenhuma confirmação de candidatura foi identificada
                        {totalEmails > 0 ? ` em ${totalEmails} e-mails analisados` : ""}.
                    </p>
                ) : null}

                {!loading && !error && suggestions.length > 0 ? (
                    <ul className="suggestions-list">
                        {suggestions.map((suggestion) => {
                            const openSuggestion = () => navigate(`/suggestions/${suggestion.email_uid}`)
                            const appliedAt = formatApplicationDate(suggestion.applied_at)

                            return (
                                <li key={suggestion.email_uid}>
                                    <button
                                        type="button"
                                        className="suggestion-item"
                                        onClick={openSuggestion}
                                    >
                                        <span className="suggestion-item__icon" aria-hidden="true">
                                            {getCompanyInitial(suggestion.company_name, suggestion.job_title)}
                                        </span>
                                        <span className="suggestion-item__body">
                                            <span className="suggestion-item__title-row">
                                                <span className="suggestion-item__title">
                                                    {suggestion.job_title}
                                                </span>
                                                <span className="suggestion-badge">Sugestão</span>
                                            </span>
                                            <span className="suggestion-item__company">
                                                {suggestion.company_name || "Empresa não identificada"}
                                            </span>
                                            {originLabel(suggestion) ? (
                                                <span className="suggestion-item__origin">
                                                    {originLabel(suggestion)}
                                                </span>
                                            ) : null}
                                        </span>
                                        <span className="suggestion-item__meta">
                                            <StatusBadge status={suggestion.status} />
                                            {appliedAt ? (
                                                <time dateTime={suggestion.applied_at ?? undefined}>
                                                    {appliedAt}
                                                </time>
                                            ) : (
                                                <span>Data não identificada</span>
                                            )}
                                        </span>
                                    </button>
                                </li>
                            )
                        })}
                    </ul>
                ) : null}
            </section>
        </main>
    )
}

export default SuggestionsPage
