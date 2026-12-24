/**
 * Typed API client. Adds the access token and ends the session when it is refused.
 */

import { clearSession, getToken } from "@/lib/session";
import type {
    AuditLogResponse,
    DocumentSummary,
    DocumentText,
    Health,
    RedactRequest,
    RiskScoreResponse,
    Sample,
    StatusResponse,
    TokenResponse,
    UploadResponse,
} from "@/types/api";

const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
    constructor(
        public readonly status: number,
        message: string
    ) {
        super(message);
        this.name = "ApiError";
    }
}

/** Text for the user from any error. */
export function errorMessage(error: unknown): string {
    return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
}

async function readError(response: Response): Promise<string> {
    const body = await response.json().catch(() => null);
    const detail = body?.detail;
    if (typeof detail === "string") return detail;
    // Validation errors arrive as a list
    if (Array.isArray(detail) && detail[0]?.msg) {
        const field = detail[0].loc?.at(-1);
        const message = String(detail[0].msg).replace(/^Value error, /, "");
        return field ? `${field}: ${message}` : message;
    }
    if (response.status === 429) return "Too many requests. Please wait a minute and try again.";
    return `Request failed (${response.status})`;
}

async function request(path: string, init: RequestInit = {}, timeout = 30_000): Promise<Response> {
    const headers = new Headers(init.headers);
    const token = getToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);

    let response: Response;
    try {
        response = await fetch(API_URL + path, {
            ...init,
            headers,
            signal: AbortSignal.timeout(timeout),
        });
    } catch {
        throw new ApiError(0, "The Morolo server cannot be reached.");
    }
    if (!response.ok) {
        const error = new ApiError(response.status, await readError(response));
        // Ignore a late answer to an old token after signing in again
        if (response.status === 401 && token && token === getToken()) clearSession();
        throw error;
    }
    return response;
}

async function getJson<T>(path: string): Promise<T> {
    return (await request(path)).json();
}

async function postJson<T>(path: string, body?: unknown): Promise<T> {
    const response = await request(
        path,
        {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: body === undefined ? undefined : JSON.stringify(body),
        },
        120_000 // a demo server processes the document before it answers
    );
    return response.json();
}

export const login = (username: string, password: string) =>
    postJson<TokenResponse>("/auth/login", { username, password });

export const register = (username: string, password: string) =>
    postJson<TokenResponse>("/auth/register", { username, password });

export const guest = () => postJson<TokenResponse>("/auth/guest");

/** Health is useful even when a dependency is down (503), so it does not use `request`. */
export async function getHealth(): Promise<Health> {
    const response = await fetch(`${API_URL}/health`, { signal: AbortSignal.timeout(90_000) });
    return response.json();
}

export async function uploadDocument(file: File): Promise<UploadResponse> {
    const body = new FormData();
    body.append("file", file);
    return (await request("/upload", { method: "POST", body }, 120_000)).json();
}

export const listSamples = () => getJson<Sample[]>("/samples");

export const loadSample = (name: string) =>
    postJson<UploadResponse>(`/samples/${encodeURIComponent(name)}`);

export const listDocuments = () => getJson<DocumentSummary[]>("/documents");

export const getDocumentStatus = (docId: string) => getJson<StatusResponse>(`/status/${docId}`);

export const getDocumentText = (docId: string) =>
    getJson<DocumentText>(`/documents/${docId}/text`);

export const getRiskScore = (docId: string) => getJson<RiskScoreResponse>(`/risk-score/${docId}`);

export const getAuditLog = (docId: string) => getJson<AuditLogResponse[]>(`/audit/${docId}`);

export const triggerRedaction = (body: RedactRequest) => postJson<unknown>("/redact", body);

export async function deleteDocument(docId: string): Promise<void> {
    await request(`/documents/${docId}`, { method: "DELETE" });
}

/** Fetch a file with the access token and hand it to the browser. */
export async function downloadDocument(
    docId: string,
    version: "original" | "redacted"
): Promise<void> {
    const response = await request(`/documents/${docId}/download?version=${version}`);
    const disposition = response.headers.get("Content-Disposition") ?? "";
    const name = /filename="([^"]+)"/.exec(disposition)?.[1] ?? `${version}-document`;
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    link.click();
    URL.revokeObjectURL(url);
}
