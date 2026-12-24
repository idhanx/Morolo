import type { PIIEntity } from "@/types/api";

export interface Segment {
    text: string;
    entity?: PIIEntity;
}

/** Split text into plain and highlighted parts. Joined together they always equal the text. */
export function buildSegments(text: string, entities: PIIEntity[]): Segment[] {
    // The server counts Unicode characters, JavaScript counts UTF-16 units
    const chars = Array.from(text);
    const slice = (from: number, to?: number) => chars.slice(from, to).join("");
    const sorted = [...entities].sort((a, b) => a.start_offset - b.start_offset);
    const segments: Segment[] = [];
    let cursor = 0;

    for (const entity of sorted) {
        const start = Math.max(entity.start_offset, cursor);
        const end = Math.min(entity.end_offset, chars.length);
        if (start >= end) continue; // inside an earlier highlight
        if (start > cursor) segments.push({ text: slice(cursor, start) });
        segments.push({ text: slice(start, end), entity });
        cursor = end;
    }
    if (cursor < chars.length) segments.push({ text: slice(cursor) });
    return segments;
}
