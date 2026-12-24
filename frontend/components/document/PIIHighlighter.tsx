"use client";

import type { PIIEntity } from "@/types/api";
import { PII_ENTITY_COLORS } from "@/types/api";
import { buildSegments } from "@/lib/highlight";
import { cn, label } from "@/lib/utils";

interface PIIHighlighterProps {
  text: string;
  entities: PIIEntity[];
}

export function PIIHighlighter({ text, entities }: PIIHighlighterProps) {
  const segments = buildSegments(text, entities);

  return (
    <div className="font-mono text-sm leading-relaxed whitespace-pre-wrap break-words">
      {segments.map((seg, i) =>
        seg.entity ? (
          <mark
            key={i}
            title={`${label(seg.entity.entity_type)} (${(seg.entity.confidence * 100).toFixed(0)}% confidence${seg.entity.subtype ? ` · ${seg.entity.subtype}` : ""})`}
            className={cn(
              "rounded px-0.5 cursor-help",
              PII_ENTITY_COLORS[seg.entity.entity_type] ?? "bg-gray-200"
            )}
          >
            {seg.text}
          </mark>
        ) : (
          <span key={i}>{seg.text}</span>
        )
      )}
    </div>
  );
}
