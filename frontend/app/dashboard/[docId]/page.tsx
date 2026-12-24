"use client";

import { use } from "react";
import Link from "next/link";
import { ArrowLeft, ExternalLink } from "lucide-react";
import { StatusIndicator } from "@/components/shared/StatusIndicator";
import { DocumentViewer } from "@/components/document/DocumentViewer";
import { RiskScoreCard } from "@/components/risk/RiskScoreCard";
import { RedactionControls } from "@/components/redaction/RedactionControls";
import { LineageGraph } from "@/components/lineage/LineageGraph";
import { ActivityTimeline } from "@/components/activity/ActivityTimeline";
import { errorMessage } from "@/lib/api";
import { useAuditLog, useDocumentStatus, useDocumentText, useRiskScore } from "@/lib/queries";

// OpenMetadata is optional; without an address there is nothing to link to
const OM_UI_URL = process.env.NEXT_PUBLIC_OM_UI_URL?.replace(/\/$/, "");

interface PageProps {
  params: Promise<{ docId: string }>;
}

export default function DocumentDetailPage({ params }: PageProps) {
  const { docId } = use(params);

  const { data: status, isLoading: statusLoading, error: statusError } = useDocumentStatus(docId);
  const text = useDocumentText(docId, status);
  const { data: riskScore, isLoading: riskLoading } = useRiskScore(docId, status);
  const { data: auditLogs, isLoading: auditLoading } = useAuditLog(
    docId,
    status,
    text.dataUpdatedAt
  );

  if (statusError && !status) {
    return (
      <main className="max-w-6xl mx-auto px-6 py-8 space-y-4">
        <p role="alert" className="text-sm text-red-600">
          {errorMessage(statusError)}
        </p>
        <Link href="/dashboard" className="text-sm text-blue-600 hover:underline">
          Back to your documents
        </Link>
      </main>
    );
  }

  return (
    <main>
      <div className="max-w-6xl mx-auto px-6 py-8 space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-700"
            >
              <ArrowLeft className="w-4 h-4" />
              All documents
            </Link>
            <span className="text-gray-300">|</span>
            <h1 className="text-lg font-semibold text-gray-900 truncate max-w-xs">
              {status?.filename ?? docId}
            </h1>
          </div>

          {/* OM deep-link */}
          {OM_UI_URL && status?.om_entity_fqn && (
            <a
              href={`${OM_UI_URL}/container/${encodeURIComponent(status.om_entity_fqn)}`}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 text-sm text-blue-600 hover:underline"
            >
              <ExternalLink className="w-4 h-4" />
              View in OpenMetadata
            </a>
          )}
        </div>

        {/* Status stepper */}
        <div className="bg-white rounded-xl border p-6">
          {statusLoading ? (
            <div className="h-12 bg-gray-100 rounded animate-pulse" />
          ) : status ? (
            <StatusIndicator status={status.status} error={status.error} />
          ) : null}
        </div>

        {/* Main content grid */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left: Document viewer */}
          <div className="lg:col-span-2 space-y-4">
            <DocumentViewer
              original={text.data?.original}
              redacted={text.data?.redacted}
              entities={text.data?.entities ?? []}
              isLoading={statusLoading || text.isLoading}
              error={text.error && errorMessage(text.error)}
            />
          </div>

          {/* Right: Risk + Redaction + Activity */}
          <div className="space-y-4">
            <RiskScoreCard data={riskScore} isLoading={riskLoading} />

            {status && <RedactionControls document={status} />}

            {/* Activity timeline */}
            <div className="bg-white rounded-lg border p-4">
              <h3 className="text-sm font-semibold text-gray-700 mb-3">Activity</h3>
              <ActivityTimeline
                logs={auditLogs ?? []}
                isLoading={auditLoading}
              />
            </div>
          </div>
        </div>

        {/* Lineage */}
        {OM_UI_URL && (status?.om_entity_fqn || status?.redacted_om_entity_fqn) && (
          <LineageGraph
            originalFqn={status.om_entity_fqn}
            redactedFqn={status.redacted_om_entity_fqn}
            omUiUrl={OM_UI_URL}
          />
        )}
      </div>
    </main>
  );
}