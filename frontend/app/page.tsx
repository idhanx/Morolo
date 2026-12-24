import Link from "next/link";
import { Shield, Search, GitBranch, FileText, ArrowRight } from "lucide-react";

const features = [
  {
    icon: <Search className="w-6 h-6 text-blue-600" />,
    title: "PII Detection",
    description:
      "Detects Aadhaar, PAN, Driving License, email, phone, and names in PDFs, DOCX, and scanned images using Microsoft Presidio.",
  },
  {
    icon: <Shield className="w-6 h-6 text-green-600" />,
    title: "Three Levels of Redaction",
    description:
      "Light (mask middle), Full ([REDACTED]), or Synthetic (format-matching fake values). The result is scanned again before it is released.",
  },
  {
    icon: <GitBranch className="w-6 h-6 text-purple-600" />,
    title: "OpenMetadata Integration",
    description:
      "Optional. Registers each document with classification tags, its risk score, and lineage from the original to the redacted version.",
  },
  {
    icon: <FileText className="w-6 h-6 text-orange-600" />,
    title: "Risk Scoring",
    description:
      "A weighted score per PII type sorts documents into LOW, MEDIUM, HIGH and CRITICAL, with an audit log of every action.",
  },
];

export default function LandingPage() {
  return (
    <main className="min-h-screen bg-gradient-to-b from-gray-50 to-white">
      {/* Hero */}
      <section className="max-w-4xl mx-auto px-6 pt-20 pb-16 text-center">
        <h1 className="text-5xl font-bold text-gray-900 mb-4 leading-tight">
          Find and redact personal data
          <br />
          <span className="text-blue-600">in Indian documents</span>
        </h1>

        <p className="text-xl text-gray-600 mb-8 max-w-2xl mx-auto">
          Data catalogues cover tables, not the PDFs and scans full of Aadhaar and PAN numbers
          beside them. Morolo finds that data, scores the risk, and makes a redacted copy.
        </p>

        <Link
          href="/dashboard"
          className="inline-flex items-center gap-2 bg-blue-600 text-white px-6 py-3 rounded-lg font-medium hover:bg-blue-700 transition-colors text-lg"
        >
          Start Analyzing
          <ArrowRight className="w-5 h-5" />
        </Link>
        <p className="text-sm text-gray-500 mt-6 max-w-xl mx-auto">
          Morolo assists a person; it does not replace one. Automatic detection can miss things,
          so check each redacted copy before you share it.
        </p>
      </section>

      {/* Features */}
      <section className="max-w-4xl mx-auto px-6 pb-20">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {features.map((feature) => (
            <div
              key={feature.title}
              className="bg-white rounded-xl border p-6 hover:shadow-md transition-shadow"
            >
              <div className="mb-3">{feature.icon}</div>
              <h3 className="font-semibold text-gray-900 mb-2">{feature.title}</h3>
              <p className="text-sm text-gray-600">{feature.description}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t py-6 text-center text-sm text-gray-500">
        Morolo · Code Coalescence 2025 (CC10) · OpenMetadata Hackathon
      </footer>
    </main>
  );
}
