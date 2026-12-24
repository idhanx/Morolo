import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import * as api from "@/lib/api";
import { pollInterval, useDocumentStatus, useDocumentText, useRedactMutation } from "@/lib/queries";
import { status } from "./fixtures";

vi.mock("@/lib/api");

function wrapper({ children }: { children: React.ReactNode }) {
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

let client: QueryClient;
beforeEach(() => {
    vi.resetAllMocks();
    client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

it.each(["PENDING", "EXTRACTING", "PII_DETECTING", "REDACTING"] as const)(
    "polls while %s",
    (value) => expect(pollInterval(value)).toBeGreaterThan(0)
);

it.each(["PII_DETECTED", "COMPLETED", "FAILED", undefined] as const)(
    "does not poll when %s",
    (value) => expect(pollInterval(value)).toBe(false)
);

it("resumes polling after a redaction starts", async () => {
    vi.mocked(api.getDocumentStatus)
        .mockResolvedValueOnce(status({ status: "PII_DETECTED" }))
        .mockResolvedValueOnce(status({ status: "REDACTING" }))
        .mockResolvedValue(status({ status: "COMPLETED" }));
    vi.mocked(api.triggerRedaction).mockResolvedValue({});
    const { result } = renderHook(
        () => ({ doc: useDocumentStatus("1"), redact: useRedactMutation("1") }),
        { wrapper }
    );
    await waitFor(() => expect(result.current.doc.data?.status).toBe("PII_DETECTED"));
    result.current.redact.mutate("FULL");
    await waitFor(() => expect(result.current.doc.data?.status).toBe("COMPLETED"), {
        timeout: 4000,
    });
    expect(api.getDocumentStatus).toHaveBeenCalledTimes(3);
});

it("fetches the audited text once per stage", async () => {
    const text = { original: "a", redacted: null, entities: [] };
    vi.mocked(api.getDocumentText).mockResolvedValue(text);
    const { result, rerender } = renderHook(({ doc }) => useDocumentText("1", doc), {
        wrapper,
        initialProps: { doc: status({ status: "PII_DETECTING", risk_score: null }) },
    });
    expect(api.getDocumentText).not.toHaveBeenCalled();
    rerender({ doc: status({ status: "PII_DETECTED" }) });
    await waitFor(() => expect(result.current.data).toEqual(text));
    rerender({ doc: status({ status: "PII_DETECTED" }) });
    rerender({ doc: status({ status: "REDACTING", updated_at: "2026-01-01T00:00:01" }) });
    expect(result.current.data).toEqual(text); // still shown while redacting
    expect(api.getDocumentText).toHaveBeenCalledTimes(1);
    rerender({ doc: status({ status: "COMPLETED", updated_at: "2026-01-01T00:00:02" }) });
    await waitFor(() => expect(api.getDocumentText).toHaveBeenCalledTimes(2));
});
