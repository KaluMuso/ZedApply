"use client";

import { useEffect, useState, useRef } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { cvTemplatesApi, type CvTemplateId } from "@/lib/cv-templates-api";
import { cv as cvApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Icon } from "@/components/ui/Icon";
import { notify } from "@/lib/toast";

const TEMPLATES: { id: CvTemplateId; name: string; tag: string }[] = [
  { id: "classic", name: "Classic", tag: "Traditional serif, clean lines" },
  { id: "modern", name: "Modern", tag: "Two-column, left sidebar, accent color" },
  { id: "compact", name: "Compact", tag: "Single-column, tight and dense format" },
  { id: "executive", name: "Executive", tag: "Lora serif, generous margins, role headline" },
  { id: "creative", name: "Creative", tag: "Reverse two-column, right sidebar, bold accents" },
];

const TEMPLATE_DESCRIPTIONS: Record<CvTemplateId, { desc: string; details: string[] }> = {
  classic: {
    desc: "Traditional serif layout, single column, conservative spacing, no color accents.",
    details: ["Georgia Serif", "Centered headers", "References support", "Great for banking/law"],
  },
  modern: {
    desc: "Sleek sans-serif, two-column layout (sidebar left for contact+skills, main right), vibrant accents.",
    details: ["Inter Sans-serif", "Accent colors", "Left-side profile photo", "Great for tech/marketing"],
  },
  compact: {
    desc: "High-density sans-serif single column. Tight margins and spacing to fit senior careers on one page.",
    details: ["Inter Sans-serif", "Space-between rows", "Compact fonts", "Great for engineering/finance"],
  },
  executive: {
    desc: "Premium serif font, generous margins, large name, and italic role headline underneath.",
    details: ["Lora Serif", "Wide margins", "Spacious layout", "Great for directors/consultants"],
  },
  creative: {
    desc: "Reverse two-column (sidebar right) with teal accents, page blocks, and left-bordered experience tags.",
    details: ["Inter Sans-serif", "Teal backgrounds", "Right-side photo support", "Great for design/media"],
  },
};

export default function CvStylePageClient() {
  const router = useRouter();
  const { token, isAuthenticated, isLoading: authLoading } = useAuth();

  const [templatePref, setTemplatePref] = useState<CvTemplateId>("classic");
  const [showPhoto, setShowPhoto] = useState<boolean>(false);
  const [hasPhoto, setHasPhoto] = useState<boolean>(false);
  const [photoUrl, setPhotoUrl] = useState<string | undefined>(undefined);
  const [latestGenerationId, setLatestGenerationId] = useState<string | null>(null);

  const [pageLoading, setPageLoading] = useState<boolean>(true);
  const [isSaving, setIsSaving] = useState<boolean>(false);
  const [isUploading, setIsUploading] = useState<boolean>(false);
  const [isDeletingPhoto, setIsDeletingPhoto] = useState<boolean>(false);
  const [dragActive, setDragActive] = useState<boolean>(false);

  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (authLoading) return;
    if (!isAuthenticated || !token) {
      router.push("/auth?next=/profile/cv-style");
      return;
    }

    setPageLoading(true);
    Promise.all([
      cvTemplatesApi.getPreferences(token),
      cvApi.listGenerations(token).catch(() => ({ generations: [] })),
    ])
      .then(([prefs, genRes]) => {
        setTemplatePref(prefs.cv_template_preference);
        setShowPhoto(prefs.cv_show_photo);
        setHasPhoto(prefs.has_photo);
        setPhotoUrl(prefs.photo_url);
        if (genRes.generations && genRes.generations.length > 0) {
          setLatestGenerationId(genRes.generations[0].id);
        }
      })
      .catch((err) => {
        console.error("Failed to load CV preferences", err);
        notify.error("Could not load CV style preferences.");
      })
      .finally(() => setPageLoading(false));
  }, [token, isAuthenticated, authLoading, router]);

  const handlePhotoUpload = async (file: File) => {
    if (!token) return;
    if (file.size > 5 * 1024 * 1024) {
      notify.error("Photo exceeds 5 MB limit.");
      return;
    }
    const validTypes = ["image/jpeg", "image/jpg", "image/png", "image/webp"];
    if (!validTypes.includes(file.type)) {
      notify.error("Invalid file format. Please upload JPEG, PNG, or WebP.");
      return;
    }

    setIsUploading(true);
    try {
      const res = await cvTemplatesApi.uploadPhoto(token, file);
      if (res.success) {
        notify.success("Photo uploaded successfully.");
        const prefs = await cvTemplatesApi.getPreferences(token);
        setHasPhoto(prefs.has_photo);
        setPhotoUrl(prefs.photo_url);
      }
    } catch (err) {
      console.error(err);
      notify.error((err instanceof Error && err.message) || "Failed to upload photo.");
    } finally {
      setIsUploading(false);
    }
  };

  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dragenter" || e.type === "dragover") {
      setDragActive(true);
    } else if (e.type === "dragleave") {
      setDragActive(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      handlePhotoUpload(e.dataTransfer.files[0]);
    }
  };

  const handlePhotoDelete = async () => {
    if (!token) return;
    if (!confirm("Are you sure you want to remove your photo?")) return;
    setIsDeletingPhoto(true);
    try {
      await cvTemplatesApi.deletePhoto(token);
      notify.success("Photo removed successfully.");
      setHasPhoto(false);
      setPhotoUrl(undefined);
    } catch (err) {
      console.error(err);
      notify.error((err instanceof Error && err.message) || "Failed to delete photo.");
    } finally {
      setIsDeletingPhoto(false);
    }
  };

  const handleSavePreferences = async () => {
    if (!token) return;
    setIsSaving(true);
    try {
      const res = await cvTemplatesApi.updatePreferences(token, {
        cv_template_preference: templatePref,
        cv_show_photo: showPhoto,
      });
      notify.success("CV style preferences saved.");
      setTemplatePref(res.cv_template_preference);
      setShowPhoto(res.cv_show_photo);
      setHasPhoto(res.has_photo);
      setPhotoUrl(res.photo_url);
    } catch (err) {
      console.error(err);
      notify.error((err instanceof Error && err.message) || "Failed to save preferences.");
    } finally {
      setIsSaving(false);
    }
  };

  const handlePreviewHtml = () => {
    if (!latestGenerationId || !token) return;
    const url = cvTemplatesApi.previewHtmlUrl(token, latestGenerationId, {
      template_id: templatePref,
      show_photo: showPhoto,
    });
    window.open(url, "_blank");
  };

  const handlePreviewPdf = () => {
    if (!latestGenerationId || !token) return;
    const url = cvTemplatesApi.previewPdfUrl(token, latestGenerationId, {
      template_id: templatePref,
      show_photo: showPhoto,
    });
    window.open(url, "_blank");
  };

  const renderTemplateMockup = (id: CvTemplateId) => {
    switch (id) {
      case "classic":
        return (
          <svg className="w-full h-full text-gray-800 p-2" viewBox="0 0 100 140" fill="currentColor">
            <rect x="30" y="10" width="40" height="4" fill="var(--ink)" rx="1" />
            <rect x="25" y="17" width="50" height="2" fill="var(--muted)" rx="0.5" />
            <rect x="10" y="27" width="80" height="2" fill="var(--ink)" />
            <rect x="10" y="32" width="20" height="3" fill="var(--muted)" />
            <rect x="10" y="38" width="80" height="2" fill="var(--line)" />
            <rect x="10" y="43" width="50" height="2" fill="var(--line)" />
            <rect x="10" y="48" width="80" height="2" fill="var(--ink)" />
            <rect x="10" y="53" width="30" height="3" fill="var(--muted)" />
            <rect x="10" y="59" width="80" height="2" fill="var(--line)" />
            <rect x="10" y="125" width="80" height="2" fill="var(--ink)" />
          </svg>
        );
      case "modern":
        return (
          <svg className="w-full h-full text-gray-800" viewBox="0 0 100 140" fill="currentColor">
            <rect x="0" y="0" width="33" height="140" fill="var(--line)" />
            <circle cx="16.5" cy="20" r="8" fill="var(--muted)" />
            <rect x="4" y="33" width="25" height="4" fill="#0f6bff" rx="1" />
            <rect x="4" y="42" width="25" height="2" fill="var(--muted)" />
            <rect x="4" y="47" width="25" height="2" fill="var(--muted)" />
            <rect x="38" y="10" width="55" height="6" fill="var(--ink)" rx="1" />
            <rect x="38" y="22" width="55" height="2" fill="var(--line)" />
            <rect x="38" y="27" width="55" height="2" fill="var(--line)" />
            <rect x="38" y="35" width="25" height="4" fill="#0f6bff" rx="1" />
            <rect x="38" y="42" width="55" height="2" fill="var(--line)" />
            <rect x="38" y="47" width="45" height="2" fill="var(--line)" />
          </svg>
        );
      case "compact":
        return (
          <svg className="w-full h-full text-gray-800 p-2" viewBox="0 0 100 140" fill="currentColor">
            <rect x="8" y="8" width="35" height="4" fill="var(--ink)" rx="1" />
            <rect x="8" y="14" width="70" height="2" fill="var(--muted)" />
            <rect x="8" y="22" width="84" height="2" fill="var(--ink)" />
            <rect x="8" y="27" width="30" height="3" fill="var(--ink)" />
            <rect x="8" y="32" width="84" height="1.5" fill="var(--line)" />
            <rect x="8" y="35" width="84" height="1.5" fill="var(--line)" />
            <rect x="8" y="40" width="84" height="2" fill="var(--ink)" />
            <rect x="8" y="45" width="25" height="3" fill="var(--ink)" />
            <rect x="8" y="50" width="84" height="1.5" fill="var(--line)" />
          </svg>
        );
      case "executive":
        return (
          <svg className="w-full h-full text-gray-800 p-2" viewBox="0 0 100 140" fill="currentColor">
            <rect x="25" y="12" width="50" height="5" fill="#1e3a8a" rx="1" />
            <rect x="35" y="20" width="30" height="2.5" fill="var(--muted)" rx="0.5" />
            <rect x="15" y="26" width="70" height="2" fill="var(--line)" />
            <rect x="15" y="34" width="70" height="2" fill="#1e3a8a" />
            <rect x="15" y="40" width="20" height="3" fill="#1e3a8a" />
            <rect x="15" y="48" width="70" height="2" fill="var(--line)" />
            <rect x="15" y="55" width="70" height="2" fill="var(--line)" />
          </svg>
        );
      case "creative":
        return (
          <svg className="w-full h-full text-gray-800" viewBox="0 0 100 140" fill="currentColor">
            <rect x="65" y="0" width="35" height="140" fill="#f0fdfa" />
            <rect x="65" y="0" width="35" height="35" fill="#14b8a6" />
            <circle cx="82.5" cy="17.5" r="8" fill="#ffffff" />
            <rect x="6" y="10" width="40" height="5" fill="var(--ink)" rx="1" />
            <rect x="6" y="18" width="50" height="2" fill="var(--muted)" />
            <rect x="6" y="28" width="2" height="6" fill="#14b8a6" />
            <rect x="10" y="29" width="30" height="4" fill="var(--ink)" rx="0.5" />
            <line x1="8" y1="38" x2="8" y2="70" stroke="#14b8a6" strokeWidth="1" />
            <rect x="12" y="40" width="45" height="2" fill="var(--line)" />
            <rect x="12" y="45" width="45" height="2" fill="var(--line)" />
          </svg>
        );
      default:
        return null;
    }
  };

  if (pageLoading || authLoading) {
    return (
      <div className="max-w-[1280px] mx-auto px-6 py-8 md:py-12">
        <div className="flex items-center gap-2 mb-6">
          <div className="skeleton h-5 w-24" />
        </div>
        <div className="skeleton h-12 w-64 mb-8" />
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
          <div className="lg:col-span-2 space-y-6">
            <div className="skeleton h-48 w-full rounded-lg" />
            <div className="skeleton h-48 w-full rounded-lg" />
          </div>
          <div className="skeleton h-96 w-full rounded-lg" />
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-[1280px] mx-auto px-6 py-8 md:py-12">
      <div className="flex items-center gap-2 mb-6 text-sm text-muted">
        <Link href="/profile" className="flex items-center gap-1.5 hover:text-ink transition-colors">
          <Icon name="arrowLeft" size={14} />
          Back to Profile
        </Link>
      </div>

      <div className="mb-8">
        <h1 className="font-display text-3xl font-bold tracking-tight text-foreground mb-2">
          CV Style &amp; Photo Settings
        </h1>
        <p style={{ color: "var(--muted)" }}>
          Pick your CV layout and upload a professional photo. Adjust settings anytime to tailor for different applications.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Left Side: Template Grid */}
        <div className="lg:col-span-2 space-y-6">
          <div className="card p-6">
            <h2 className="text-xl font-bold font-display mb-4">Select a CV Template</h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {TEMPLATES.map((tpl) => {
                const isSelected = templatePref === tpl.id;
                const descInfo = TEMPLATE_DESCRIPTIONS[tpl.id];
                return (
                  <button
                    key={tpl.id}
                    onClick={() => setTemplatePref(tpl.id)}
                    className={`flex flex-col text-left border rounded-xl overflow-hidden transition-all duration-200 hover:shadow-md ${
                      isSelected
                        ? "border-green-600 bg-green-50/10 dark:bg-green-950/10 ring-2 ring-green-600"
                        : "border-line hover:border-muted"
                    }`}
                  >
                    <div className="w-full bg-white h-44 border-b border-line flex items-center justify-center p-2 relative overflow-hidden">
                      {renderTemplateMockup(tpl.id)}
                    </div>
                    <div className="p-4 flex flex-col justify-between flex-1">
                      <div>
                        <div className="flex items-center justify-between mb-1">
                          <span className="font-bold text-base text-foreground">{tpl.name}</span>
                          {isSelected && (
                            <span className="text-green-600 dark:text-green-400 bg-green-100 dark:bg-green-900/30 p-0.5 rounded-full">
                              <Icon name="check" size={14} strokeWidth={2.5} />
                            </span>
                          )}
                        </div>
                        <p className="text-xs text-muted leading-relaxed mb-3">{descInfo.desc}</p>
                      </div>
                      <div className="flex flex-wrap gap-1 mt-auto">
                        {descInfo.details.map((detail, idx) => (
                          <span
                            key={idx}
                            className="text-[10px] px-1.5 py-0.5 rounded bg-muted/50 text-muted"
                          >
                            {detail}
                          </span>
                        ))}
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Right Side: Photo & Actions */}
        <div className="space-y-6">
          {/* Photo Section */}
          <div className="card p-6">
            <h2 className="text-xl font-bold font-display mb-4">Profile Photo</h2>
            <p className="text-xs text-muted leading-relaxed mb-4">
              Photos are optional. In Zambia, some roles/industries prefer CVs with photos, while others recommend omitting them. Upload a photo below and toggle it off/on as needed.
            </p>

            <div className="space-y-4">
              {/* Photo Upload Zone */}
              <div
                className={`border-2 border-dashed rounded-xl p-4 text-center transition-all ${
                  dragActive ? "border-green-600 bg-green-50/10" : "border-line"
                } ${isUploading ? "opacity-50 pointer-events-none" : ""}`}
                onDragEnter={handleDrag}
                onDragOver={handleDrag}
                onDragLeave={handleDrag}
                onDrop={handleDrop}
              >
                {photoUrl ? (
                  <div className="flex flex-col items-center gap-3">
                    <div className="relative w-24 h-24 rounded-full overflow-hidden border border-line shadow-sm">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={photoUrl} alt="CV profile" className="w-full h-full object-cover" />
                    </div>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => fileInputRef.current?.click()}
                        disabled={isUploading}
                        className="btn btn-outline btn-xs"
                      >
                        Change
                      </button>
                      <button
                        type="button"
                        onClick={handlePhotoDelete}
                        disabled={isDeletingPhoto}
                        className="btn btn-ghost text-red-600 hover:bg-red-50 hover:text-red-700 dark:hover:bg-red-950/20 btn-xs flex items-center gap-1"
                      >
                        <Icon name="x" size={12} />
                        Remove
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="flex flex-col items-center justify-center py-2 cursor-pointer" onClick={() => fileInputRef.current?.click()}>
                    <Icon name="upload" size={24} className="text-muted mb-2" />
                    <span className="text-xs font-semibold text-foreground">
                      {isUploading ? "Uploading..." : "Upload photo"}
                    </span>
                    <span className="text-[10px] text-muted mt-1">
                      Drag &amp; drop or click to browse
                    </span>
                    <span className="text-[9px] text-muted/80 mt-0.5">
                      JPEG, PNG, or WebP. Max 5 MB.
                    </span>
                  </div>
                )}

                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  className="hidden"
                  onChange={(e) => {
                    if (e.target.files && e.target.files[0]) {
                      handlePhotoUpload(e.target.files[0]);
                    }
                  }}
                />
              </div>

              {/* Show Photo Toggle Switch */}
              <div className="flex items-center justify-between p-3 border border-line rounded-xl bg-muted/10">
                <div className="flex flex-col pr-2">
                  <span className="text-sm font-semibold text-foreground">Show photo on CV</span>
                  <span className="text-[10px] text-muted">Toggle visibility in template</span>
                </div>
                <label className="relative inline-flex items-center cursor-pointer">
                  <input
                    type="checkbox"
                    checked={showPhoto}
                    disabled={!hasPhoto}
                    onChange={(e) => {
                      if (!hasPhoto) {
                        notify.info("Please upload a photo first.");
                        return;
                      }
                      setShowPhoto(e.target.checked);
                    }}
                    className="sr-only peer"
                  />
                  <div className={`w-9 h-5 bg-muted rounded-full peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-green-500/20 dark:peer-focus:ring-green-500/10 peer peer-checked:after:translate-x-full after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-4 after:w-4 after:transition-all ${
                    hasPhoto ? "peer-checked:bg-green-600" : "opacity-50 cursor-not-allowed"
                  }`}></div>
                </label>
              </div>
            </div>
          </div>

          {/* Action Card */}
          <div className="card p-6 space-y-4">
            <button
              onClick={handleSavePreferences}
              disabled={isSaving}
              className="btn btn-green w-full justify-center py-2.5 font-semibold text-sm flex items-center gap-2"
            >
              {isSaving && (
                <svg className="animate-spin h-4 w-4 text-white" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                </svg>
              )}
              Save Preferences
            </button>

            {latestGenerationId ? (
              <div className="space-y-2 pt-2 border-t border-line">
                <div className="text-[10px] eyebrow text-muted">Preview Current CV</div>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    onClick={handlePreviewHtml}
                    className="btn btn-outline btn-sm justify-center gap-1.5 text-xs py-2"
                  >
                    <Icon name="eye" size={13} />
                    Live Web
                  </button>
                  <button
                    onClick={handlePreviewPdf}
                    className="btn btn-outline btn-sm justify-center gap-1.5 text-xs py-2"
                  >
                    <Icon name="download" size={13} />
                    PDF A4
                  </button>
                </div>
              </div>
            ) : (
              <div className="text-xs text-center p-3 border border-dashed border-line rounded-lg text-muted">
                Create a tailored CV in the Generator tab to unlock HTML &amp; PDF previews.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
