import { apiFetch } from "@/lib/api";

export type StudentVerificationStatus = "pending" | "approved" | "rejected";

export type StudentProfile = {
  is_student: boolean;
  student_verification_status: StudentVerificationStatus | null;
  student_onboarding_completed: boolean;
  university_id: string | null;
  university: {
    id: string;
    name: string;
    slug: string;
    short_name: string | null;
  } | null;
  study_field: string | null;
  year_of_study: number | null;
  expected_graduation_date: string | null;
};

export type StudentVerificationRecord = {
  id: string;
  institution_name: string | null;
  university_id: string | null;
  course_of_study: string | null;
  expected_graduation_year: number | null;
  status: StudentVerificationStatus;
  rejection_reason: string | null;
  photo_signed_url: string | null;
  created_at: string;
  reviewed_at: string | null;
};

export type StudentVerificationStatusResponse = {
  is_student: boolean;
  student_verification_status: StudentVerificationStatus | null;
  latest: StudentVerificationRecord | null;
};

export type StudentProfileUpdate = {
  is_student: boolean;
  student_onboarding_completed?: boolean;
  university_id?: string | null;
  study_field?: string | null;
  year_of_study?: number | null;
  expected_graduation_date?: string | null;
};

export type AdminStudentVerificationItem = {
  id: string;
  user_id: string;
  user_email: string | null;
  user_full_name: string | null;
  user_phone: string | null;
  institution_name: string | null;
  university_id: string | null;
  course_of_study: string | null;
  expected_graduation_year: number | null;
  status: StudentVerificationStatus;
  photo_signed_url: string | null;
  created_at: string;
};

const API_BASE = (
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "https://api.zedapply.com"
).replace(/\/api\/v1$/, "");

export const studentProfile = {
  get: (token: string) =>
    apiFetch<StudentProfile>("/me/student-profile", { token }),
  update: (token: string, body: StudentProfileUpdate) =>
    apiFetch<StudentProfile>("/me/student-profile", {
      method: "PATCH",
      token,
      body: JSON.stringify(body),
    }),
};

export const studentVerification = {
  getStatus: (token: string) =>
    apiFetch<StudentVerificationStatusResponse>("/me/student-verification", { token }),
  cancelPending: (token: string) =>
    apiFetch<void>("/me/student-verification", { method: "DELETE", token }),
  submit: async (
    token: string,
    metadata: {
      university_id: string;
      institution_name?: string;
      course_of_study?: string;
      expected_graduation_year?: number;
    },
    photo: File,
  ) => {
    const form = new FormData();
    form.append("metadata", JSON.stringify(metadata));
    form.append("photo", photo);
    const res = await fetch(`${API_BASE}/api/v1/me/student-verification`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      body: form,
    });
    if (!res.ok) {
      let detail = "Could not submit verification.";
      try {
        const body = (await res.json()) as { detail?: string };
        if (body.detail) detail = body.detail;
      } catch {
        /* ignore */
      }
      throw new Error(detail);
    }
    return (await res.json()) as StudentVerificationRecord;
  },
};

export const adminStudentVerifications = {
  list: (token: string, status: StudentVerificationStatus = "pending", offset = 0) =>
    apiFetch<{ items: AdminStudentVerificationItem[]; next_offset: number | null; total: number | null }>(
      `/admin/student-verifications?status=${status}&offset=${offset}`,
      { token },
    ),
  approve: (token: string, id: string) =>
    apiFetch<StudentVerificationRecord>(
      `/admin/student-verifications/${encodeURIComponent(id)}/approve`,
      { method: "POST", token, body: "{}" },
    ),
  reject: (token: string, id: string, rejection_reason: string) =>
    apiFetch<StudentVerificationRecord>(
      `/admin/student-verifications/${encodeURIComponent(id)}/reject`,
      {
        method: "POST",
        token,
        body: JSON.stringify({ rejection_reason }),
      },
    ),
};
