import axios from "axios"
import type { SuggestionListResponse } from "../types/api/suggestion"
import { axiosClient } from "./client"

const SUGGESTIONS_TIMEOUT = 60000

let cachedSuggestions: SuggestionListResponse | null = null

export async function getSuggestions(force = false) {
    if (!force && cachedSuggestions) {
        return cachedSuggestions
    }

    const response = await axiosClient.post<SuggestionListResponse>(
        "/emails/suggestions",
        null,
        { timeout: SUGGESTIONS_TIMEOUT },
    )
    cachedSuggestions = response.data
    return cachedSuggestions
}

export function getSuggestionErrorMessage(error: unknown) {
    if (axios.isAxiosError(error)) {
        const detail = error.response?.data?.detail
        if (typeof detail === "string" && detail.trim()) {
            return detail
        }
        if (error.code === "ECONNABORTED") {
            return "A análise dos e-mails demorou demais. Tente novamente."
        }
    }

    return "Não foi possível carregar as sugestões."
}
