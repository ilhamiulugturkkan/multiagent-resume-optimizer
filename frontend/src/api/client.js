// Calls to the FastAPI backend, each with the signed-in user's Clerk token.
import { useAuth } from "@clerk/react";
import { useCallback } from "react";
const BASE = (import.meta.env.VITE_API_URL ?? "http://localhost:8000").replace(/\/$/, "");
export class ApiError extends Error {
    status;
    requestId;
    constructor(status, message, requestId = null) {
        super(message);
        this.status = status;
        this.requestId = requestId;
    }
}
export function useApi() {
    const { getToken } = useAuth();
    const request = useCallback(async (path, init = {}) => {
        const token = await getToken(); // short-lived; Clerk refreshes it, so ask every time
        if (!token)
            throw new ApiError(401, "Please sign in again.");
        let res;
        try {
            res = await fetch(`${BASE}${path}`, {
                ...init,
                headers: { ...init.headers, Authorization: `Bearer ${token}` },
            });
        }
        catch {
            throw new ApiError(0, "Can't reach the server. Is the API running?");
        }
        if (!res.ok) {
            const body = await res.json().catch(() => null);
            const detail = typeof body?.detail === "string" ? body.detail : `Request failed (${res.status}).`;
            throw new ApiError(res.status, detail, res.headers.get("X-Request-ID"));
        }
        return res;
    }, [getToken]);
    const getJson = useCallback(async (path) => (await request(path)).json(), [request]);
    return { request, getJson };
}
