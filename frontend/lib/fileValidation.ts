/** Early checks in the browser. The server repeats them. */

const MB = 1024 * 1024;

const FILE_TYPES: Record<string, { maxSize: number; magic: number[] }> = {
    pdf: { maxSize: 10 * MB, magic: [0x25, 0x50, 0x44, 0x46] }, // %PDF
    docx: { maxSize: 10 * MB, magic: [0x50, 0x4b, 0x03, 0x04] }, // ZIP
    png: { maxSize: 5 * MB, magic: [0x89, 0x50, 0x4e, 0x47] },
    jpg: { maxSize: 5 * MB, magic: [0xff, 0xd8, 0xff] },
    jpeg: { maxSize: 5 * MB, magic: [0xff, 0xd8, 0xff] },
};

export const ALLOWED_EXTENSIONS = Object.keys(FILE_TYPES).map((ext) => `.${ext}`);

/** Reason the file cannot be uploaded, or null. */
export async function validateFile(file: File): Promise<string | null> {
    const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
    const type = Object.hasOwn(FILE_TYPES, ext) ? FILE_TYPES[ext] : undefined;
    if (!type) return `Unsupported file type. Allowed: ${ALLOWED_EXTENSIONS.join(", ")}`;
    if (file.size > type.maxSize) {
        return `File too large. Max size for ${ext}: ${type.maxSize / MB} MB`;
    }
    const bytes = new Uint8Array(await file.slice(0, 8).arrayBuffer());
    if (!type.magic.every((b, i) => bytes[i] === b)) {
        return `File content doesn't match extension. Expected a valid ${ext} file.`;
    }
    return null;
}
