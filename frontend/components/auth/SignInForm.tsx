"use client";

import { useMutation } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { errorMessage, guest, login, register } from "@/lib/api";
import { useHealth } from "@/lib/queries";
import { saveSession, useUsername } from "@/lib/session";

const BUTTON =
  "w-full py-2 px-4 rounded-lg text-sm font-medium bg-blue-600 text-white hover:bg-blue-700 transition-colors disabled:bg-gray-100 disabled:text-gray-400 disabled:cursor-not-allowed";
const INPUT =
  "mt-1 w-full rounded-lg border border-gray-300 px-3 py-2 text-sm text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500";

export function SignInForm() {
  const router = useRouter();
  const signedInAs = useUsername();
  const health = useHealth();
  const [isNew, setIsNew] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  const signIn = useMutation({
    mutationFn: (mode: "login" | "register" | "guest") => {
      if (mode === "guest") return guest();
      return (mode === "login" ? login : register)(username.trim(), password);
    },
    onSuccess: (data) => saveSession(data.access_token, data.username),
  });

  useEffect(() => {
    if (signedInAs != null) router.replace("/dashboard");
  }, [signedInAs, router]);

  if (health.isPending) {
    return (
      <p className="text-sm text-gray-500 text-center">
        Connecting to the server. A sleeping demo can take a minute to start.
      </p>
    );
  }

  const error = signIn.isError
    ? errorMessage(signIn.error)
    : health.isError
      ? "The Morolo server cannot be reached."
      : null;
  const alert = error && (
    <p role="alert" className="text-sm text-red-600 bg-red-50 rounded-md px-3 py-2">
      {error}
    </p>
  );

  if (health.data?.demo_mode) {
    return (
      <div className="space-y-4">
        <p className="text-sm text-gray-600">
          This is a public demo. It works with built-in sample documents that contain invented
          data; uploads are turned off.
        </p>
        {alert}
        <button
          className={BUTTON}
          disabled={signIn.isPending}
          onClick={() => signIn.mutate("guest")}
        >
          Continue as guest
        </button>
      </div>
    );
  }

  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        signIn.mutate(isNew ? "register" : "login");
      }}
    >
      <label className="block text-sm font-medium text-gray-700">
        Username
        <input
          className={INPUT}
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          autoComplete="username"
          autoCapitalize="none"
          minLength={isNew ? 3 : undefined}
          maxLength={64}
          required
        />
      </label>
      <label className="block text-sm font-medium text-gray-700">
        Password
        <input
          className={INPUT}
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete={isNew ? "new-password" : "current-password"}
          minLength={isNew ? 10 : undefined}
          maxLength={128}
          required
        />
      </label>
      {isNew && <p className="text-xs text-gray-500">Use at least 10 characters.</p>}
      {alert}
      <button type="submit" className={BUTTON} disabled={signIn.isPending}>
        {isNew ? "Create account" : "Sign in"}
      </button>
      <button
        type="button"
        className="w-full text-sm text-blue-600 hover:underline"
        onClick={() => {
          setIsNew(!isNew);
          signIn.reset();
        }}
      >
        {isNew ? "I already have an account" : "Create an account"}
      </button>
    </form>
  );
}
