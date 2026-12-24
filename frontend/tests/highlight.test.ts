import { describe, expect, it } from "vitest";
import { buildSegments } from "@/lib/highlight";
import type { PIIEntity } from "@/types/api";

const entity = (start_offset: number, end_offset: number, entity_type = "PAN"): PIIEntity => ({
    entity_type,
    start_offset,
    end_offset,
    confidence: 0.9,
    subtype: null,
});

const highlighted = (text: string, entities: PIIEntity[]) =>
    buildSegments(text, entities)
        .filter((s) => s.entity)
        .map((s) => s.text);

describe("buildSegments", () => {
    it("returns the whole text when nothing was found", () => {
        expect(buildSegments("hello", [])).toEqual([{ text: "hello" }]);
    });

    it("sorts detections and keeps the text between them", () => {
        const segments = buildSegments("a PAN b KEY c", [entity(8, 11), entity(2, 5)]);
        expect(segments.map((s) => s.text)).toEqual(["a ", "PAN", " b ", "KEY", " c"]);
    });

    it.each([
        ["partly overlapping", [entity(0, 5), entity(3, 8)]],
        ["nested", [entity(0, 8), entity(2, 4)]],
        ["identical", [entity(1, 4), entity(1, 4)]],
        ["past the end", [entity(6, 99)]],
    ])("never repeats or loses text: %s", (_, entities) => {
        const segments = buildSegments("abcdefghij", entities);
        expect(segments.map((s) => s.text).join("")).toBe("abcdefghij");
        expect(segments.every((s) => s.text.length > 0)).toBe(true);
    });

    it("counts characters the way the server does", () => {
        expect(highlighted("😀😀 ABCPE1234F ok", [entity(3, 13)])).toEqual(["ABCPE1234F"]);
    });
});
