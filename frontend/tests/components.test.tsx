import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SignedIn } from "@/components/auth/SignedIn";
import { SignInForm } from "@/components/auth/SignInForm";
import { RedactionControls } from "@/components/redaction/RedactionControls";
import * as api from "@/lib/api";
import { getToken, saveSession } from "@/lib/session";
import type { StatusResponse } from "@/types/api";
import { status } from "./fixtures";

const router = vi.hoisted(() => ({ replace: vi.fn(), push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));
vi.mock("@/lib/api");

const show = (node: React.ReactNode) =>
    render(<QueryClientProvider client={new QueryClient()}>{node}</QueryClientProvider>);

const health = (demo_mode: boolean) =>
    vi.mocked(api.getHealth).mockResolvedValue({ status: "healthy", demo_mode, dependencies: {} });

beforeEach(() => {
    vi.resetAllMocks();
});

describe("sign-in", () => {
    const token = { access_token: "abc", token_type: "bearer", username: "me" };

    it("signs in and opens the dashboard", async () => {
        health(false);
        vi.mocked(api.login).mockResolvedValue(token);
        show(<SignInForm />);
        fireEvent.change(await screen.findByLabelText("Username"), { target: { value: "me" } });
        fireEvent.change(screen.getByLabelText("Password"), { target: { value: "secret" } });
        fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
        await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/dashboard"));
        expect(api.login).toHaveBeenCalledWith("me", "secret");
        expect(getToken()).toBe("abc");
        expect(screen.queryByText("Continue as guest")).not.toBeInTheDocument();
    });

    it("offers only guest access in demo mode", async () => {
        health(true);
        vi.mocked(api.guest).mockResolvedValue(token);
        show(<SignInForm />);
        fireEvent.click(await screen.findByRole("button", { name: "Continue as guest" }));
        await waitFor(() => expect(getToken()).toBe("abc"));
        expect(screen.queryByLabelText("Password")).not.toBeInTheDocument();
    });

    it("signing out hides the page and returns to sign-in", async () => {
        saveSession("abc", "me");
        show(<SignedIn>private</SignedIn>);
        fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
        await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login"));
        expect(screen.queryByText("private")).not.toBeInTheDocument();
        expect(getToken()).toBeNull();
    });
});

describe("redaction controls", () => {
    const controls = (changes: Partial<StatusResponse>) =>
        show(<RedactionControls document={status(changes)} />);
    const apply = () => screen.getByRole("button", { name: /Apply Redaction|Redacting/ });

    it("sends the chosen level", async () => {
        controls({});
        fireEvent.click(screen.getByRole("radio", { name: /Synthetic/ }));
        fireEvent.click(apply());
        await waitFor(() =>
            expect(api.triggerRedaction).toHaveBeenCalledWith({
                doc_id: "1",
                redaction_level: "SYNTHETIC",
            })
        );
    });

    it("is off while the server works", () => {
        controls({ status: "REDACTING" });
        expect(apply()).toBeDisabled();
    });

    it("is off when the file could not be read", () => {
        controls({ status: "FAILED", risk_score: null });
        expect(apply()).toBeDisabled();
    });

    it("allows another try after a failed redaction", () => {
        controls({ status: "FAILED" });
        expect(apply()).toBeEnabled();
        expect(screen.queryByText(/Redacted PDF/)).not.toBeInTheDocument();
    });

    it("downloads through the API", async () => {
        controls({ status: "COMPLETED", redacted_available: true, redaction_level: "FULL" });
        fireEvent.click(screen.getByRole("button", { name: "Redacted PDF (Full)" }));
        await waitFor(() => expect(api.downloadDocument).toHaveBeenCalledWith("1", "redacted"));
    });
});
