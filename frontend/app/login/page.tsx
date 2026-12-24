import type { Metadata } from "next";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { SignInForm } from "@/components/auth/SignInForm";

export const metadata: Metadata = { title: "Sign in — Morolo" };

export default function LoginPage() {
  return (
    <main className="min-h-screen bg-gray-50">
      <div className="max-w-sm mx-auto px-6 py-16">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-700 mb-8"
        >
          <ArrowLeft className="w-4 h-4" />
          Back to home
        </Link>
        <div className="bg-white rounded-xl border p-6">
          <h1 className="text-2xl font-bold text-gray-900 mb-6">Morolo</h1>
          <SignInForm />
        </div>
      </div>
    </main>
  );
}
