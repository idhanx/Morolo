import type { Metadata } from "next";
import "./globals.css";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: "Morolo — find and redact personal data in documents",
  description:
    "Finds Aadhaar, PAN and driving licence numbers, names and contact details in PDFs, " +
    "Word files and scans, and produces a redacted copy.",
  icons: {
    icon: "/favicon.png",
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
