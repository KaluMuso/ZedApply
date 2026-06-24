"use client";

import { useEffect, useState } from "react";
import Image from "next/image";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { adminIngestApi, CompanyLogoUploadResponse } from "@/lib/admin-ingest-api";
import { companies, CompanyPublic } from "@/lib/companies-api";
import { CheckCircle2, ImageIcon, UploadCloud, XCircle } from "lucide-react";

interface CompanyLogoUploadCardProps {
  token: string;
}

export function CompanyLogoUploadCard({ token }: CompanyLogoUploadCardProps) {
  const [slug, setSlug] = useState("");
  const [search, setSearch] = useState("");
  const [suggestions, setSuggestions] = useState<CompanyPublic[]>([]);
  const [searching, setSearching] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CompanyLogoUploadResponse | null>(null);

  useEffect(() => {
    if (!search.trim() || search.length < 2) {
      setSuggestions([]);
      return;
    }
    const handle = setTimeout(async () => {
      setSearching(true);
      try {
        const res = await companies.list({ q: search.trim(), limit: 8 });
        setSuggestions(res.items);
      } catch {
        setSuggestions([]);
      } finally {
        setSearching(false);
      }
    }, 300);
    return () => clearTimeout(handle);
  }, [search]);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setError(null);
    setResult(null);
    if (previewUrl) URL.revokeObjectURL(previewUrl);

    if (!e.target.files?.length) {
      setFile(null);
      setPreviewUrl(null);
      return;
    }

    const selected = e.target.files[0];
    const allowed = ["image/jpeg", "image/png", "image/webp", "image/svg+xml"];
    if (!allowed.includes(selected.type)) {
      setError("Logo must be JPEG, PNG, WebP, or SVG.");
      setFile(null);
      setPreviewUrl(null);
      return;
    }
    if (selected.size > 2 * 1024 * 1024) {
      setError("Logo exceeds 2 MB limit.");
      setFile(null);
      setPreviewUrl(null);
      return;
    }

    setFile(selected);
    setPreviewUrl(URL.createObjectURL(selected));
  };

  const pickCompany = (company: CompanyPublic) => {
    setSlug(company.slug);
    setSearch(company.name);
    setSuggestions([]);
    setError(null);
    setResult(null);
  };

  const handleUpload = async () => {
    if (!slug.trim() || !file) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const res = await adminIngestApi.uploadCompanyLogo(token, slug.trim(), file);
      setResult(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="bg-card border border-border rounded-xl p-6 flex flex-col gap-4">
      <div className="flex flex-col">
        <h3 className="text-lg font-semibold">Company Logo</h3>
        <p className="text-sm text-muted-foreground mt-2">
          Upload a logo for an existing company (JPEG, PNG, WebP, or SVG, max 2 MB).
        </p>
      </div>

      <div className="flex flex-col gap-2 relative">
        <label className="text-sm font-medium">Search company</label>
        <Input
          placeholder="Type company name..."
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            if (!e.target.value) setSlug("");
          }}
          disabled={loading}
        />
        {searching && (
          <span className="text-xs text-muted-foreground">Searching...</span>
        )}
        {suggestions.length > 0 && (
          <ul className="absolute z-10 top-full mt-1 w-full bg-popover border border-border rounded-md shadow-md max-h-48 overflow-y-auto">
            {suggestions.map((company) => (
              <li key={company.id}>
                <button
                  type="button"
                  className="w-full text-left px-3 py-2 text-sm hover:bg-muted"
                  onClick={() => pickCompany(company)}
                >
                  <span className="font-medium">{company.name}</span>
                  <span className="text-muted-foreground ml-2 text-xs">{company.slug}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="flex flex-col gap-2">
        <label className="text-sm font-medium">
          Company slug <span className="text-destructive">*</span>
        </label>
        <Input
          placeholder="e.g. zambia-breweries"
          value={slug}
          onChange={(e) => setSlug(e.target.value)}
          disabled={loading}
        />
      </div>

      <div className="flex flex-col gap-2">
        <label className="text-sm font-medium">Logo file</label>
        <input
          type="file"
          accept="image/jpeg,image/png,image/webp,image/svg+xml"
          onChange={handleFileChange}
          disabled={loading}
          className="text-sm file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-sm file:font-semibold file:bg-primary file:text-primary-foreground hover:file:bg-primary/90"
        />
        {previewUrl && (
          <div className="mt-2 flex items-center gap-3">
            <div className="relative h-12 w-12 rounded-md border border-border overflow-hidden bg-muted flex items-center justify-center">
              <Image
                src={previewUrl}
                alt="Logo preview"
                fill
                className="object-contain p-1"
                unoptimized
              />
            </div>
            <span className="text-xs text-muted-foreground flex items-center gap-1">
              <ImageIcon className="w-3 h-3" /> Preview
            </span>
          </div>
        )}
        {error && (
          <div className="text-destructive text-sm font-medium flex items-center gap-2">
            <XCircle className="w-4 h-4" /> {error}
          </div>
        )}
      </div>

      <Button
        onClick={handleUpload}
        disabled={!slug.trim() || !file || loading}
        className="w-fit"
      >
        {loading ? (
          "Uploading..."
        ) : (
          <>
            <UploadCloud className="w-4 h-4 mr-2" /> Upload Logo
          </>
        )}
      </Button>

      {result && (
        <div className="mt-2 flex flex-col gap-3 border border-border rounded-lg p-4 bg-muted/40">
          <div className="text-sm font-medium text-emerald-700 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4" /> Logo uploaded
          </div>
          {result.logo_url && (
            <div className="flex items-center gap-3">
              <div className="relative h-14 w-14 rounded-md border border-border overflow-hidden bg-background">
                <Image
                  src={result.logo_url}
                  alt="Uploaded logo"
                  fill
                  className="object-contain p-1"
                  unoptimized
                />
              </div>
              <div className="text-xs text-muted-foreground break-all">
                <div>Path: {result.storage_path}</div>
                <div className="mt-1">URL: {result.logo_url}</div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
