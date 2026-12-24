import { describe, expect, it } from "vitest";
import { validateFile } from "@/lib/fileValidation";

const file = (name: string, content: BlobPart = "%PDF-1.7") => new File([content], name);

describe("validateFile", () => {
    it.each(["a.pdf", "A.PDF"])("accepts %s", async (name) => {
        expect(await validateFile(file(name))).toBeNull();
    });

    it.each(["a.exe", "a.pdf.txt", "a.constructor", "a"])("refuses the type of %s", async (name) => {
        expect(await validateFile(file(name))).toMatch(/Unsupported/);
    });

    it("refuses content that does not match the extension", async () => {
        expect(await validateFile(file("a.png"))).toMatch(/doesn't match/);
        expect(await validateFile(file("a.pdf", ""))).toMatch(/doesn't match/);
    });

    it("refuses images over 5 MB", async () => {
        const big = file("a.png", new Uint8Array(5 * 1024 * 1024 + 1));
        expect(await validateFile(big)).toMatch(/too large.*5 MB/);
    });
});
