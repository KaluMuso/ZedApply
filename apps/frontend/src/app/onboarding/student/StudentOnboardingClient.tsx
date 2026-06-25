"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { UniversityCombobox } from "@/components/student/UniversityCombobox";
import {
  studentProfile,
  studentVerification,
  type StudentProfile,
} from "@/lib/student-verification-api";
import type { University } from "@/lib/universities-api";
import { notify } from "@/lib/toast";

type Step = "gate" | "details" | "verify" | "done";

export function StudentOnboardingClient() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { token, isAuthenticated, isLoading } = useAuth();
  const [step, setStep] = useState<Step>("gate");
  const [busy, setBusy] = useState(false);
  const [university, setUniversity] = useState<University | null>(null);
  const [studyField, setStudyField] = useState("");
  const [yearOfStudy, setYearOfStudy] = useState("");
  const [graduationDate, setGraduationDate] = useState("");
  const [photo, setPhoto] = useState<File | null>(null);
  const [profile, setProfile] = useState<StudentProfile | null>(null);

  const safeNext = useMemo(() => {
    const raw = searchParams?.get("next") || "/matches";
    return raw.startsWith("/") && !raw.startsWith("//") ? raw : "/matches";
  }, [searchParams]);

  const finish = useCallback(() => {
    router.replace(safeNext);
  }, [router, safeNext]);

  const loadProfile = useCallback(async () => {
    if (!token) return;
    const data = await studentProfile.get(token);
    setProfile(data);
    if (data.student_onboarding_completed) {
      finish();
      return;
    }
    if (data.university) {
      setUniversity({
        id: data.university.id,
        name: data.university.name,
        slug: data.university.slug,
        short_name: data.university.short_name,
        type: "public",
        province: null,
        city: null,
        website: null,
      });
    }
    if (data.study_field) setStudyField(data.study_field);
    if (data.year_of_study) setYearOfStudy(String(data.year_of_study));
    if (data.expected_graduation_date) setGraduationDate(data.expected_graduation_date);
  }, [token, finish]);

  useEffect(() => {
    if (!token) return;
    void loadProfile().catch(() => undefined);
  }, [token, loadProfile]);

  if (isLoading) {
    return <p className="text-sm text-muted-foreground">LoadingΓÇª</p>;
  }

  if (!isAuthenticated || !token) {
    return (
      <p className="text-sm">
        Please{" "}
        <Link href={`/auth?next=/onboarding/student`} className="underline">
          sign in
        </Link>{" "}
        to continue.
      </p>
    );
  }

  const saveNotStudent = async () => {
    setBusy(true);
    try {
      await studentProfile.update(token, {
        is_student: false,
        student_onboarding_completed: true,
      });
      finish();
    } catch (err) {
      notify.error(err instanceof Error ? err.message : "Could not save your choice");
    } finally {
      setBusy(false);
    }
  };

  const saveStudentDetails = async () => {
    if (!university) {
      notify.error("Pick your university from the list");
      return;
    }
    if (!studyField.trim()) {
      notify.error("Enter your course or field of study");
      return;
    }
    setBusy(true);
    try {
      const updated = await studentProfile.update(token, {
        is_student: true,
        student_onboarding_completed: true,
        university_id: university.id,
        study_field: studyField.trim(),
        year_of_study: yearOfStudy ? Number.parseInt(yearOfStudy, 10) : null,
        expected_graduation_date: graduationDate || null,
      });
      setProfile(updated);
      setStep("verify");
    } catch (err) {
      notify.error(err instanceof Error ? err.message : "Could not save student profile");
    } finally {
      setBusy(false);
    }
  };

  const submitVerification = async () => {
    if (!university) return;
    if (!photo) {
      notify.error("Upload a photo of your student ID");
      return;
    }
    setBusy(true);
    try {
      await studentVerification.submit(
        token,
        {
          university_id: university.id,
          course_of_study: studyField.trim(),
          expected_graduation_year: graduationDate
            ? Number.parseInt(graduationDate.slice(0, 4), 10)
            : undefined,
        },
        photo,
      );
      notify.custom.success("Verification submitted ΓÇö we will review within 2 business days");
      setStep("done");
    } catch (err) {
      notify.error(err instanceof Error ? err.message : "Could not submit verification");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="max-w-lg mx-auto card p-6 md:p-8">
      <div className="eyebrow mb-2">Student onboarding</div>
      <h1 className="font-display text-2xl mb-2">Are you currently a student?</h1>
      <p className="text-sm text-muted-foreground mb-6">
        Students get internship-focused matching and can verify for future perks. You can skip
        verification and still browse{" "}
        <Link href="/internships" className="underline">
          internships
        </Link>
        .
      </p>

      {step === "gate" ? (
        <div className="flex flex-col sm:flex-row gap-3">
          <button
            type="button"
            className="btn btn-primary flex-1"
            disabled={busy}
            onClick={() => setStep("details")}
          >
            Yes, I am a student
          </button>
          <button
            type="button"
            className="btn btn-outline flex-1"
            disabled={busy}
            onClick={() => void saveNotStudent()}
          >
            No, continue to jobs
          </button>
        </div>
      ) : null}

      {step === "details" ? (
        <div className="space-y-4">
          <UniversityCombobox value={university?.id ?? null} onChange={setUniversity} />
          <div>
            <label className="text-sm font-medium" htmlFor="study-field">
              Course / field of study
            </label>
            <input
              id="study-field"
              className="mt-1 w-full rounded-md border px-3 py-2 text-sm"
              value={studyField}
              onChange={(e) => setStudyField(e.target.value)}
              placeholder="e.g. Computer Science"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-sm font-medium" htmlFor="year-of-study">
                Year of study
              </label>
              <input
                id="year-of-study"
                type="number"
                min={1}
                max={8}
                className="mt-1 w-full rounded-md border px-3 py-2 text-sm"
                value={yearOfStudy}
                onChange={(e) => setYearOfStudy(e.target.value)}
              />
            </div>
            <div>
              <label className="text-sm font-medium" htmlFor="grad-date">
                Expected graduation
              </label>
              <input
                id="grad-date"
                type="date"
                className="mt-1 w-full rounded-md border px-3 py-2 text-sm"
                value={graduationDate}
                onChange={(e) => setGraduationDate(e.target.value)}
              />
            </div>
          </div>
          <div className="flex flex-wrap gap-3 pt-2">
            <button
              type="button"
              className="btn btn-primary"
              disabled={busy}
              onClick={() => void saveStudentDetails()}
            >
              Continue
            </button>
            <button type="button" className="btn btn-outline" onClick={() => setStep("gate")}>
              Back
            </button>
          </div>
        </div>
      ) : null}

      {step === "verify" ? (
        <div className="space-y-4">
          <p className="text-sm text-muted-foreground">
            Optional: upload a clear photo of your student ID so we can verify your status.
            {profile?.student_verification_status === "pending"
              ? " You already have a pending submission."
              : null}
          </p>
          <input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            onChange={(e) => setPhoto(e.target.files?.[0] ?? null)}
          />
          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              className="btn btn-primary"
              disabled={busy}
              onClick={() => void submitVerification()}
            >
              Submit for review
            </button>
            <button type="button" className="btn btn-outline" disabled={busy} onClick={finish}>
              Skip for now
            </button>
          </div>
        </div>
      ) : null}

      {step === "done" ? (
        <div className="space-y-4">
          <p className="text-sm">
            Your student profile is saved. We will notify you when verification is reviewed.
          </p>
          <button type="button" className="btn btn-primary" onClick={finish}>
            Continue to matches
          </button>
        </div>
      ) : null}
    </div>
  );
}