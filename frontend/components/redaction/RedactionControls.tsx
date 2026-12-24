"use client";

import { useState } from "react";
import { toast } from "sonner";
import { Download, Shield } from "lucide-react";
import { errorMessage } from "@/lib/api";
import type { RedactionLevel, StatusResponse } from "@/types/api";
import { pollInterval, useDownloadMutation, useRedactMutation } from "@/lib/queries";
import { cn, label } from "@/lib/utils";

const REDACTION_OPTIONS: {
  value: RedactionLevel;
  label: string;
  description: string;
}[] = [
  {
    value: "LIGHT",
    label: "Light",
    description: "Preserve first & last 2 chars, mask middle (e.g. AB****4F)",
  },
  {
    value: "FULL",
    label: "Full",
    description: "Replace entire value with [REDACTED]",
  },
  {
    value: "SYNTHETIC",
    label: "Synthetic",
    description: "Replace with format-matching fake values",
  },
];

interface RedactionControlsProps {
  document: StatusResponse;
}

export function RedactionControls({ document }: RedactionControlsProps) {
  const [selectedLevel, setSelectedLevel] = useState<RedactionLevel>("FULL");
  const redactMutation = useRedactMutation(document.doc_id);
  const download = useDownloadMutation(document.doc_id);
  const isRedacting = redactMutation.isPending || document.status === "REDACTING";
  // A failed redaction can be tried again; a document that was never read cannot be redacted
  const isDisabled =
    isRedacting || document.risk_score === null || !!pollInterval(document.status);

  const handleRedact = () =>
    redactMutation.mutate(selectedLevel, {
      onError: (error) => toast.error(errorMessage(error)),
    });

  const handleDownload = (version: "original" | "redacted") =>
    download.mutate(version, { onError: (error) => toast.error(errorMessage(error)) });

  return (
    <div className="rounded-lg border bg-white p-4 space-y-4">
      <div className="flex items-center gap-2">
        <Shield className="w-4 h-4 text-blue-600" />
        <h3 className="text-sm font-semibold text-gray-700">Apply Redaction</h3>
      </div>

      {/* Redaction level selection */}
      <div className="space-y-2">
        {REDACTION_OPTIONS.map((option) => (
          <label
            key={option.value}
            className={cn(
              "flex items-start gap-3 p-3 rounded-lg border cursor-pointer transition-colors",
              selectedLevel === option.value
                ? "border-blue-500 bg-blue-50"
                : "border-gray-200 hover:bg-gray-50",
              isDisabled && "opacity-50 cursor-not-allowed"
            )}
          >
            <input
              type="radio"
              name="redaction_level"
              value={option.value}
              checked={selectedLevel === option.value}
              onChange={() => setSelectedLevel(option.value)}
              disabled={isDisabled}
              className="mt-0.5"
            />
            <div>
              <p className="text-sm font-medium text-gray-800">{option.label}</p>
              <p className="text-xs text-gray-500">{option.description}</p>
            </div>
          </label>
        ))}
      </div>

      {/* Apply button */}
      <button
        onClick={handleRedact}
        disabled={isDisabled}
        className={cn(
          "w-full py-2 px-4 rounded-lg text-sm font-medium transition-colors",
          isDisabled
            ? "bg-gray-100 text-gray-400 cursor-not-allowed"
            : "bg-blue-600 text-white hover:bg-blue-700"
        )}
      >
        {isRedacting ? "Redacting…" : "Apply Redaction"}
      </button>

      <div className="pt-2 border-t space-y-2">
        <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">Downloads</p>
        {document.status === "COMPLETED" && document.redacted_available && (
          <button
            onClick={() => handleDownload("redacted")}
            disabled={download.isPending}
            className="flex items-center gap-2 w-full py-2 px-3 rounded-lg border border-green-300 bg-green-50 text-green-700 text-sm hover:bg-green-100 transition-colors disabled:opacity-50"
          >
            <Download className="w-4 h-4" />
            Redacted PDF{document.redaction_level && ` (${label(document.redaction_level)})`}
          </button>
        )}
        <button
          onClick={() => handleDownload("original")}
          disabled={download.isPending}
          className="flex items-center gap-2 w-full py-2 px-3 rounded-lg border text-gray-600 text-sm hover:bg-gray-50 transition-colors disabled:opacity-50"
        >
          <Download className="w-4 h-4" />
          Original file
        </button>
        <p className="text-xs text-gray-500">
          The redacted PDF holds the text only, not the original layout. Read it before you share
          it: automatic detection can miss things.
        </p>
      </div>
    </div>
  );
}
