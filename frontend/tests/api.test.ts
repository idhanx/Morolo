import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, errorMessage, listDocuments, login, triggerRedaction } from "@/lib/api";
import { getToken, saveSession } from "@/lib/session";

const fetchMock = vi.fn<typeof fetch>();

const reply = (status: number, body: unknown) => new Response(JSON.stringify(body), { status });

const sentHeader = (name: string) =>
    new Headers(fetchMock.mock.calls[0][1]?.headers).get(name);

beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
});

describe("API client", () => {
    it("sends the access token", async () => {
        saveSession("abc", "me");
        fetchMock.mockResolvedValue(reply(200, []));
        await listDocuments();
        expect(sentHeader("Authorization")).toBe("Bearer abc");
    });

    it("sends no Authorization header when signed out", async () => {
        fetchMock.mockResolvedValue(reply(200, []));
        await listDocuments();
        expect(sentHeader("Authorization")).toBeNull();
    });

    it("ends the session when the token is refused", async () => {
        saveSession("expired", "me");
        fetchMock.mockResolvedValue(reply(401, { detail: "Sign in required" }));
        await expect(listDocuments()).rejects.toMatchObject({ status: 401 });
        expect(getToken()).toBeNull();
    });

    it("keeps a newer session when an old request is refused late", async () => {
        saveSession("old", "me");
        fetchMock.mockImplementation(async () => {
            saveSession("new", "me");
            return reply(401, { detail: "Sign in required" });
        });
        await expect(listDocuments()).rejects.toThrow();
        expect(getToken()).toBe("new");
    });

    it("keeps the session on other errors and shows the server's message", async () => {
        saveSession("abc", "me");
        fetchMock.mockResolvedValue(reply(409, { detail: "Document cannot be redacted" }));
        const error = await triggerRedaction({ doc_id: "1", redaction_level: "FULL" }).catch(
            (e) => e
        );
        expect(errorMessage(error)).toBe("Document cannot be redacted");
        expect(getToken()).toBe("abc");
    });

    it("explains validation errors", async () => {
        const detail = [{ loc: ["body", "password"], msg: "String is too short" }];
        fetchMock.mockResolvedValue(reply(422, { detail }));
        await expect(login("me", "x")).rejects.toThrow("password: String is too short");
    });

    it("reports a server that cannot be reached", async () => {
        fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
        await expect(listDocuments()).rejects.toEqual(
            new ApiError(0, "The Morolo server cannot be reached.")
        );
    });
});
