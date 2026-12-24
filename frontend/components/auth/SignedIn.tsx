"use client";

import { useQueryClient } from "@tanstack/react-query";
import { LogOut } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { clearSession, useUsername } from "@/lib/session";

/** Page frame for signed-in users. Goes to the sign-in page when the session ends. */
export function SignedIn({ children }: { children: React.ReactNode }) {
  const username = useUsername();
  const router = useRouter();
  const queryClient = useQueryClient();

  useEffect(() => {
    if (username === null) {
      queryClient.clear(); // leave no document text in memory for the next user
      router.replace("/login");
    }
  }, [username, router, queryClient]);

  if (username == null) return null;

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="bg-white border-b">
        <div className="max-w-6xl mx-auto px-6 h-14 flex items-center justify-between">
          <Link href="/dashboard" className="font-semibold text-gray-900">
            Morolo
          </Link>
          <div className="flex items-center gap-4 text-sm text-gray-500 min-w-0">
            <span className="truncate">{username}</span>
            <button
              onClick={clearSession}
              className="inline-flex items-center gap-1.5 hover:text-gray-700 whitespace-nowrap"
            >
              <LogOut className="w-4 h-4" />
              Sign out
            </button>
          </div>
        </div>
      </header>
      {children}
    </div>
  );
}
