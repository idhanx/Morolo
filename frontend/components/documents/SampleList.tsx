"use client";

import { FileText } from "lucide-react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { errorMessage } from "@/lib/api";
import { useSamples, useUploadMutation } from "@/lib/queries";

/** Built-in synthetic documents, for trying Morolo without a file of your own. */
export function SampleList() {
  const router = useRouter();
  const { data: samples, isError } = useSamples();
  const load = useUploadMutation();

  if (isError) return <p className="text-sm text-gray-500">Samples could not be loaded.</p>;

  return (
    <ul className="space-y-2">
      {samples?.map((sample) => (
        <li key={sample.name}>
          <button
            disabled={load.isPending}
            onClick={() =>
              load.mutate(sample.name, {
                onSuccess: (doc) => router.push(`/dashboard/${doc.doc_id}`),
                onError: (error) => toast.error(errorMessage(error)),
              })
            }
            className="w-full flex items-start gap-3 text-left p-3 rounded-lg border bg-white hover:bg-gray-50 transition-colors disabled:opacity-50"
          >
            <FileText className="w-4 h-4 mt-0.5 text-gray-400 shrink-0" />
            <span className="min-w-0">
              <span className="block text-sm font-medium text-gray-800">{sample.name}</span>
              <span className="block text-xs text-gray-500">
                {load.isPending && load.variables === sample.name
                  ? "Processing…"
                  : sample.description}
              </span>
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
