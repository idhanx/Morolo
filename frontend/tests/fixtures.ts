import type { StatusResponse } from "@/types/api";

export const status = (changes: Partial<StatusResponse> = {}): StatusResponse => ({
    doc_id: "1",
    filename: "form.pdf",
    status: "PII_DETECTED",
    risk_score: 40,
    risk_band: "CRITICAL",
    pii_summary: { PAN: 1 },
    created_at: "2026-01-01T00:00:00",
    updated_at: "2026-01-01T00:00:00",
    om_entity_fqn: null,
    redacted_om_entity_fqn: null,
    redacted_available: false,
    redaction_level: null,
    scan_type: "TEXT",
    page_count: 1,
    error: null,
    ...changes,
});
