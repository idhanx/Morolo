"use client";

import { useCallback, useState } from "react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { Upload } from "lucide-react";
import { errorMessage } from "@/lib/api";
import { ALLOWED_EXTENSIONS, validateFile } from "@/lib/fileValidation";
import { useUploadMutation } from "@/lib/queries";
import { cn } from "@/lib/utils";

export function UploadDropzone() {
  const router = useRouter();
  const [isDragging, setIsDragging] = useState(false);
  const uploadMutation = useUploadMutation();

  const handleFile = useCallback(
    async (file: File) => {
      const error = await validateFile(file);
      if (error) {
        toast.error(error);
        return;
      }

      try {
        const result = await uploadMutation.mutateAsync(file);
        toast.success(`"${file.name}" uploaded`);
        router.push(`/dashboard/${result.doc_id}`);
      } catch (err) {
        toast.error(errorMessage(err));
      }
    },
    [uploadMutation, router]
  );

  const onDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setIsDragging(false);
      const file = e.dataTransfer.files[0];
      if (file) handleFile(file);
    },
    [handleFile]
  );

  const onInputChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const file = e.target.files?.[0];
      e.target.value = ""; // let the same file be chosen again after an error
      if (file) handleFile(file);
    },
    [handleFile]
  );

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setIsDragging(true);
      }}
      onDragLeave={() => setIsDragging(false)}
      onDrop={onDrop}
      className={cn(
        "relative flex flex-col items-center justify-center w-full h-64 border-2 border-dashed rounded-xl cursor-pointer transition-colors",
        isDragging
          ? "border-blue-500 bg-blue-50"
          : "border-gray-300 bg-gray-50 hover:bg-gray-100",
        uploadMutation.isPending && "opacity-60 pointer-events-none"
      )}
    >
      <input
        type="file"
        aria-label="Choose a document"
        accept={ALLOWED_EXTENSIONS.join(",")}
        onChange={onInputChange}
        className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
        disabled={uploadMutation.isPending}
      />

      <div className="flex flex-col items-center gap-3 pointer-events-none">
        {uploadMutation.isPending ? (
          <>
            <div className="w-10 h-10 border-4 border-blue-500 border-t-transparent rounded-full animate-spin" />
            <p className="text-sm text-gray-600">Uploading and processing…</p>
          </>
        ) : (
          <>
            <Upload className="w-10 h-10 text-gray-400" />
            <div className="text-center">
              <p className="text-sm font-medium text-gray-700">
                Drop a file here, or click to browse
              </p>
              <p className="text-xs text-gray-500 mt-1">
                PDF, DOCX, PNG, JPG — up to 10 MB (images 5 MB)
              </p>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
