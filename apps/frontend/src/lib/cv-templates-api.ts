import { apiFetch, ApiError } from "./api";

export type CvTemplateId = "classic" | "modern" | "compact" | "executive" | "creative";

export interface CvTemplateMeta {
  id: CvTemplateId;
  display_name: string;
  preview_url: string;
  accent_color: string;
}

export interface CvTemplatePreferences {
  cv_template_preference: CvTemplateId;
  cv_show_photo: boolean;
  has_photo: boolean;
  photo_url?: string;
}

export const cvTemplatesApi = {
  list: () =>
    apiFetch<CvTemplateMeta[]>("/cv/templates"),

  getPreferences: (token: string) =>
    apiFetch<CvTemplatePreferences>("/me/cv-preferences", { token }),

  updatePreferences: (
    token: string,
    body: { cv_template_preference?: CvTemplateId; cv_show_photo?: boolean }
  ) =>
    apiFetch<CvTemplatePreferences>("/me/cv-preferences", {
      method: "PATCH",
      token,
      body,
    }),

  uploadPhoto: async (
    token: string,
    file: File
  ): Promise<{ success: boolean; storage_path: string }> => {
    const formData = new FormData();
    formData.append("file", file);

    const apiBase = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";
    const res = await fetch(`${apiBase}/me/cv/photo`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      body: formData,
    });

    if (!res.ok) {
      const body = (await res.json().catch(() => ({}))) as Record<string, unknown>;
      const detail = typeof body.detail === "string" ? body.detail : res.statusText;
      throw new ApiError(res.status, detail);
    }
    return res.json() as Promise<{ success: boolean; storage_path: string }>;
  },

  deletePhoto: (token: string) =>
    apiFetch<void>("/me/cv/photo", {
      method: "DELETE",
      token,
    }),

  previewHtml: (
    token: string,
    generationId: string,
    params?: { template_id?: CvTemplateId; show_photo?: boolean }
  ) => {
    const q = new URLSearchParams();
    if (params?.template_id) q.set("template_id", params.template_id);
    if (params?.show_photo !== undefined) q.set("show_photo", String(params.show_photo));
    const qs = q.toString();
    return apiFetch<string>(
      `/cv/generations/${generationId}/preview-html${qs ? `?${qs}` : ""}`,
      { token }
    );
  },

  previewHtmlUrl: (
    token: string,
    generationId: string,
    params?: { template_id?: CvTemplateId; show_photo?: boolean }
  ) => {
    const q = new URLSearchParams();
    q.set("token", token);
    if (params?.template_id) q.set("template_id", params.template_id);
    if (params?.show_photo !== undefined) q.set("show_photo", String(params.show_photo));
    const qs = q.toString();
    const apiBase = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";
    return `${apiBase}/cv/generations/${generationId}/preview-html${qs ? `?${qs}` : ""}`;
  },

  previewPdfUrl: (
    token: string,
    generationId: string,
    params?: { template_id?: CvTemplateId; show_photo?: boolean }
  ) => {
    const q = new URLSearchParams();
    q.set("token", token);
    if (params?.template_id) q.set("template_id", params.template_id);
    if (params?.show_photo !== undefined) q.set("show_photo", String(params.show_photo));
    const qs = q.toString();
    const apiBase = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";
    return `${apiBase}/cv/generations/${generationId}/preview-pdf${qs ? `?${qs}` : ""}`;
  },
};
