"use client";

import { DocumentList } from "@/components/documents/DocumentList";
import { SampleList } from "@/components/documents/SampleList";
import { UploadDropzone } from "@/components/upload/UploadDropzone";
import { useHealth } from "@/lib/queries";

export default function DashboardPage() {
  const { data: health } = useHealth();

  return (
    <main className="max-w-6xl mx-auto px-6 py-8 grid grid-cols-1 lg:grid-cols-2 gap-8">
      <div className="space-y-8 min-w-0">
        {health?.demo_mode ? (
          <p className="text-sm text-gray-600 bg-blue-50 rounded-lg px-4 py-3">
            Public demo: uploads are turned off. Try the sample documents below.
          </p>
        ) : (
          <section>
            <h1 className="text-xl font-bold text-gray-900 mb-4">Upload a document</h1>
            <UploadDropzone />
            <p className="mt-2 text-xs text-gray-500 text-center">
              Supported: PDF (≤10 MB), DOCX (≤10 MB), PNG/JPG (≤5 MB)
            </p>
          </section>
        )}
        <section>
          <h2 className="text-lg font-semibold text-gray-900">Try a sample</h2>
          <p className="text-sm text-gray-500 mb-3">All personal data in these files is invented.</p>
          <SampleList />
        </section>
      </div>
      <section className="min-w-0">
        <h2 className="text-lg font-semibold text-gray-900 mb-3">Your documents</h2>
        <DocumentList />
      </section>
    </main>
  );
}
