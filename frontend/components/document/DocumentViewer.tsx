"use client";

import type { PIIEntity } from "@/types/api";
import { PII_ENTITY_COLORS } from "@/types/api";
import { cn, label } from "@/lib/utils";
import { PIIHighlighter } from "./PIIHighlighter";

interface DocumentViewerProps {
  original?: string;
  redacted?: string | null;
  entities: PIIEntity[];
  isLoading?: boolean;
  error?: string | null;
}

/** Before and after, side by side. */
export function DocumentViewer({
  original,
  redacted,
  entities,
  isLoading,
  error,
}: DocumentViewerProps) {
  if (isLoading) {
    return (
      <div className="rounded-lg border bg-white p-4 space-y-2">
        <div className="h-4 bg-gray-200 rounded animate-pulse w-1/3" />
        <div className="h-4 bg-gray-200 rounded animate-pulse w-full" />
        <div className="h-4 bg-gray-200 rounded animate-pulse w-5/6" />
        <div className="h-4 bg-gray-200 rounded animate-pulse w-2/3" />
      </div>
    );
  }

  return (
    <div className="rounded-lg border bg-white overflow-hidden">
      <div className="grid grid-cols-1 md:grid-cols-2 divide-y md:divide-y-0 md:divide-x">
        <Pane title="Original" note={`${entities.length} found`}>
          {original !== undefined ? (
            <PIIHighlighter text={original} entities={entities} />
          ) : (
            <Placeholder>{error ?? "Text will appear here after detection completes."}</Placeholder>
          )}
        </Pane>
        <Pane title="Redacted">
          {redacted ? (
            <div className="font-mono text-sm leading-relaxed whitespace-pre-wrap break-words">
              {redacted}
            </div>
          ) : (
            <Placeholder>Apply a redaction to see the result here.</Placeholder>
          )}
        </Pane>
      </div>

      {/* Legend */}
      {entities.length > 0 && (
        <div className="px-4 py-2 border-t bg-gray-50 flex flex-wrap gap-2">
          {Array.from(new Set(entities.map((e) => e.entity_type))).map((type) => (
            <span
              key={type}
              className={cn(
                "text-xs px-2 py-0.5 rounded-full font-medium",
                PII_ENTITY_COLORS[type] ?? "bg-gray-200"
              )}
            >
              {label(type)}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

function Pane({
  title,
  note,
  children,
}: {
  title: string;
  note?: string;
  children: React.ReactNode;
}) {
  return (
    <section aria-label={title} className="min-w-0">
      <div className="flex items-center justify-between px-4 py-2 border-b bg-gray-50">
        <h2 className="text-sm font-medium text-gray-700">{title}</h2>
        {note && <span className="text-xs text-gray-500">{note}</span>}
      </div>
      <div className="p-4 max-h-[32rem] overflow-y-auto">{children}</div>
    </section>
  );
}

function Placeholder({ children }: { children: React.ReactNode }) {
  return <p className="text-sm text-gray-500 italic">{children}</p>;
}
