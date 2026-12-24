/**
 * React Query hooks for all API endpoints.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
    deleteDocument,
    downloadDocument,
    getAuditLog,
    getDocumentStatus,
    getDocumentText,
    getHealth,
    getRiskScore,
    listDocuments,
    listSamples,
    loadSample,
    triggerRedaction,
    uploadDocument,
} from "@/lib/api";
import type { JobStatus, RedactionLevel, StatusResponse } from "@/types/api";
import { SETTLED_STATUSES } from "@/types/api";

/** Query keys */
export const queryKeys = {
    health: ["health"] as const,
    samples: ["samples"] as const,
    documents: ["documents"] as const,
    status: (docId: string) => ["status", docId] as const,
    text: (docId: string) => ["text", docId] as const,
    riskScore: (docId: string) => ["riskScore", docId] as const,
    auditLog: (docId: string) => ["auditLog", docId] as const,
};

/** Poll while the server is working; stop once it waits for the user, finished or failed. */
export function pollInterval(status: JobStatus | undefined): number | false {
    return status && !SETTLED_STATUSES.includes(status) ? 1500 : false;
}

/** Health check, which also says whether this is a samples-only demo. */
export function useHealth() {
    return useQuery({ queryKey: queryKeys.health, queryFn: getHealth, staleTime: 300_000 });
}

export function useSamples() {
    return useQuery({ queryKey: queryKeys.samples, queryFn: listSamples, staleTime: Infinity });
}

export function useDocuments() {
    return useQuery({
        queryKey: queryKeys.documents,
        queryFn: listDocuments,
        staleTime: 0,
        refetchInterval: (query) =>
            query.state.data?.some((doc) => pollInterval(doc.status)) ? 3000 : false,
    });
}

export function useUploadMutation() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (source: File | string) =>
            typeof source === "string" ? loadSample(source) : uploadDocument(source),
        onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.documents }),
    });
}

export function useDeleteMutation() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: deleteDocument,
        onSuccess: (_, docId) => {
            for (const key of ["status", "text", "riskScore", "auditLog"]) {
                queryClient.removeQueries({ queryKey: [key, docId] });
            }
            return queryClient.invalidateQueries({ queryKey: queryKeys.documents });
        },
    });
}

/** Document status, polled while the server is working. */
export function useDocumentStatus(docId: string) {
    return useQuery({
        queryKey: queryKeys.status(docId),
        queryFn: () => getDocumentStatus(docId),
        refetchInterval: (query) => pollInterval(query.state.data?.status),
        staleTime: 0,
    });
}

/**
 * Original and redacted text. Every fetch is written to the audit log, so it is fetched
 * once per stage and never polled.
 */
export function useDocumentText(docId: string, status: StatusResponse | undefined) {
    const detected = status?.risk_score != null;
    const ready = detected && !pollInterval(status.status);
    return useQuery({
        queryKey: [...queryKeys.text(docId), status?.updated_at],
        queryFn: () => getDocumentText(docId),
        enabled: ready,
        placeholderData: (previous) => previous,
        staleTime: Infinity,
        refetchOnWindowFocus: false,
        refetchOnReconnect: false,
        retry: false,
    });
}

/** Risk score, available once detection has finished. */
export function useRiskScore(docId: string, status: StatusResponse | undefined) {
    return useQuery({
        queryKey: queryKeys.riskScore(docId),
        queryFn: () => getRiskScore(docId),
        enabled: status?.risk_score != null,
        staleTime: Infinity,
    });
}

/** Audit log. Refreshes with each change of status or stored text. */
export function useAuditLog(docId: string, status: StatusResponse | undefined, version: number) {
    return useQuery({
        queryKey: [...queryKeys.auditLog(docId), status?.status, version],
        queryFn: () => getAuditLog(docId),
        enabled: !!status,
        placeholderData: (previous) => previous,
        staleTime: 0,
    });
}

/** Start redaction; polling resumes because the cached status becomes REDACTING. */
export function useRedactMutation(docId: string) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (level: RedactionLevel) =>
            triggerRedaction({ doc_id: docId, redaction_level: level }),
        onSuccess: () => {
            queryClient.setQueryData<StatusResponse>(
                queryKeys.status(docId),
                (old) => old && { ...old, status: "REDACTING", error: null }
            );
            return queryClient.invalidateQueries({ queryKey: queryKeys.status(docId) });
        },
    });
}

export function useDownloadMutation(docId: string) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (version: "original" | "redacted") => downloadDocument(docId, version),
        onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.auditLog(docId) }),
    });
}
