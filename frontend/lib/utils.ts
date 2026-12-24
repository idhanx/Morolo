import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
    return twMerge(clsx(inputs));
}

/** "DRIVING_LICENSE" → "Driving license" */
export function label(value: string): string {
    if (["PAN", "PII"].includes(value)) return value;
    const words = value.replaceAll("_", " ").toLowerCase();
    return (words.charAt(0).toUpperCase() + words.slice(1)).replace(/\bpii\b/, "PII");
}

/** The API sends UTC times without a time zone. */
export function parseUtc(timestamp: string): Date {
    return new Date(/(Z|[+-]\d\d:\d\d)$/.test(timestamp) ? timestamp : `${timestamp}Z`);
}
