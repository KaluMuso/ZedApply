"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { CsvImportResponse } from "@/lib/admin-ingest-api";
import { AlertCircle, CheckCircle2, UploadCloud, XCircle } from "lucide-react";

interface CsvUploadCardProps {
  title: string;
  endpoint: string; // purely informative for this generic component, actual call is done via onUpload
  schemaHint: React.ReactNode;
  onUpload: (file: File) => Promise<CsvImportResponse>;
  onSuccess?: (result: CsvImportResponse) => void;
}

export function CsvUploadCard({ title, schemaHint, onUpload, onSuccess }: CsvUploadCardProps) {
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CsvImportResponse | null>(null);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setError(null);
    setResult(null);
    if (e.target.files && e.target.files.length > 0) {
      const selectedFile = e.target.files[0];
      if (selectedFile.size > 5 * 1024 * 1024) {
        setError("File size exceeds 5MB limit.");
        setFile(null);
      } else {
        setFile(selectedFile);
      }
    }
  };

  const handleUpload = async () => {
    if (!file) return;
    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const res = await onUpload(file);
      setResult(res);
      if (onSuccess) {
        onSuccess(res);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="bg-card border border-border rounded-xl p-6 flex flex-col gap-4">
      <div className="flex flex-col">
        <h3 className="text-lg font-semibold">{title}</h3>
        <div className="text-sm text-muted-foreground mt-2">{schemaHint}</div>
      </div>

      <div className="flex flex-col gap-2">
        <input
          type="file"
          accept=".csv"
          onChange={handleFileChange}
          disabled={loading}
          className="text-sm file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-sm file:font-semibold file:bg-primary file:text-primary-foreground hover:file:bg-primary/90"
        />
        {error && <div className="text-destructive text-sm font-medium flex items-center gap-2"><XCircle className="w-4 h-4" /> {error}</div>}
      </div>

      <Button onClick={handleUpload} disabled={!file || loading} className="w-fit">
        {loading ? "Uploading..." : <><UploadCloud className="w-4 h-4 mr-2" /> Upload CSV</>}
      </Button>

      {result && (
        <div className="mt-4 flex flex-col gap-4">
          <div className="grid grid-cols-4 gap-4">
            <div className="bg-muted p-4 rounded-lg flex flex-col items-center">
              <span className="text-2xl font-bold text-emerald-600">{result.inserted}</span>
              <span className="text-xs text-muted-foreground uppercase tracking-wider">Inserted</span>
            </div>
            <div className="bg-muted p-4 rounded-lg flex flex-col items-center">
              <span className="text-2xl font-bold text-blue-600">{result.updated}</span>
              <span className="text-xs text-muted-foreground uppercase tracking-wider">Updated</span>
            </div>
            <div className="bg-muted p-4 rounded-lg flex flex-col items-center">
              <span className="text-2xl font-bold text-amber-600">{result.skipped}</span>
              <span className="text-xs text-muted-foreground uppercase tracking-wider">Skipped</span>
            </div>
            <div className="bg-muted p-4 rounded-lg flex flex-col items-center">
              <span className="text-2xl font-bold text-destructive">{result.errors.length}</span>
              <span className="text-xs text-muted-foreground uppercase tracking-wider">Errors</span>
            </div>
          </div>
          
          {result.errors.length > 0 && (
            <div className="border border-destructive/20 rounded-lg overflow-hidden">
              <table className="w-full text-sm text-left">
                <thead className="bg-destructive/10 text-destructive">
                  <tr>
                    <th className="px-4 py-2 font-medium">Row</th>
                    <th className="px-4 py-2 font-medium">Item</th>
                    <th className="px-4 py-2 font-medium">Error</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {result.errors.map((err, i) => (
                    <tr key={i} className="hover:bg-muted/50">
                      <td className="px-4 py-2 text-muted-foreground">#{err.index}</td>
                      <td className="px-4 py-2 font-medium">{err.name || err.title || "-"}</td>
                      <td className="px-4 py-2 text-destructive">{err.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
