/** The signed-in session, kept in localStorage so it survives a reload. */

import { useSyncExternalStore } from "react";

const TOKEN_KEY = "morolo_token";
const USER_KEY = "morolo_user";
const CHANGED = "morolo-session";

export function getToken(): string | null {
    return typeof window === "undefined" ? null : localStorage.getItem(TOKEN_KEY);
}

export function saveSession(token: string, username: string): void {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USER_KEY, username);
    window.dispatchEvent(new Event(CHANGED));
}

export function clearSession(): void {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    window.dispatchEvent(new Event(CHANGED));
}

function subscribe(onChange: () => void): () => void {
    window.addEventListener(CHANGED, onChange);
    window.addEventListener("storage", onChange); // signed out in another tab
    return () => {
        window.removeEventListener(CHANGED, onChange);
        window.removeEventListener("storage", onChange);
    };
}

/** Username, `null` when signed out, or `undefined` while the page is still loading. */
export function useUsername(): string | null | undefined {
    return useSyncExternalStore<string | null | undefined>(
        subscribe,
        () => (getToken() ? (localStorage.getItem(USER_KEY) ?? "") : null),
        () => undefined
    );
}
