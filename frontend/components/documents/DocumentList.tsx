"use client";

import { Trash2 } from "lucide-react";
import Link from "next/link";
import { toast } from "sonner";
import { errorMessage } from "@/lib/api";
import { useDeleteMutation, useDocuments } from "@/lib/queries";
import { cn, label, parseUtc } from "@/lib/utils";
import { type DocumentSummary, RISK_BAND_COLORS } from "@/types/api";

export function DocumentList() {
  const { data: documents, isPending, error } = useDocuments();
  const remove = useDeleteMutation();

  if (isPending) return <div className="h-24 bg-gray-100 rounded-lg animate-pulse" />;
  if (error) return <p className="text-sm text-red-600">{errorMessage(error)}</p>;
  if (!documents.length) {
    return <p className="text-sm text-gray-500">No documents yet. Add one to get started.</p>;
  }

  const confirmDelete = (doc: DocumentSummary) => {
    if (!window.confirm(`Delete "${doc.filename}" and everything found in it? This is permanent.`)) {
      return;
    }
    remove.mutate(doc.id, {
      onSuccess: () => toast.success("Document deleted"),
      onError: (e) => toast.error(errorMessage(e)),
    });
  };

  return (
    <ul className="rounded-lg border bg-white divide-y">
      {documents.map((doc) => (
        <li key={doc.id} className="flex items-center gap-3 px-4 py-3">
          <Link href={`/dashboard/${doc.id}`} className="flex-1 min-w-0 group">
            <span className="block text-sm font-medium text-gray-800 truncate group-hover:underline">
              {doc.filename}
            </span>
            <span className="block text-xs text-gray-500">
              {label(doc.status)} · {parseUtc(doc.created_at).toLocaleString()}
            </span>
          </Link>
          {doc.risk_band && (
            <span
              className={cn(
                "text-xs font-semibold px-2 py-1 rounded-full",
                RISK_BAND_COLORS[doc.risk_band]
              )}
            >
              {doc.risk_band}
            </span>
          )}
          <button
            aria-label={`Delete ${doc.filename}`}
            disabled={remove.isPending}
            onClick={() => confirmDelete(doc)}
            className="p-1.5 text-gray-400 hover:text-red-600 disabled:opacity-50"
          >
            <Trash2 className="w-4 h-4" />
          </button>
        </li>
      ))}
    </ul>
  );
}
