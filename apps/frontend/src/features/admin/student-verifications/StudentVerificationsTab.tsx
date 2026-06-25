"use client";

import { useCallback, useEffect, useState } from "react";
import {
  adminStudentVerifications,
  type AdminStudentVerificationItem,
  type StudentVerificationStatus,
} from "@/lib/student-verification-api";
import { notify } from "@/lib/toast";

export function StudentVerificationsTab({ token }: { token: string }) {
  const [status, setStatus] = useState<StudentVerificationStatus>("pending");
  const [items, setItems] = useState<AdminStudentVerificationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const data = await adminStudentVerifications.list(token, status);
      setItems(data.items);
    } catch (err) {
      notify.error(err instanceof Error ? err.message : "Could not load queue");
    } finally {
      setLoading(false);
    }
  }, [token, status]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const approve = async (id: string) => {
    setBusyId(id);
    try {
      await adminStudentVerifications.approve(token, id);
      notify.success("Approved");
      void refresh();
    } catch (err) {
      notify.error(err instanceof Error ? err.message : "Approve failed");
    } finally {
      setBusyId(null);
    }
  };

  const reject = async (item: AdminStudentVerificationItem) => {
    const reason = window.prompt("Rejection reason shown to the student:");
    if (!reason?.trim()) return;
    setBusyId(item.id);
    try {
      await adminStudentVerifications.reject(token, item.id, reason.trim());
      notify.success("Rejected");
      void refresh();
    } catch (err) {
      notify.error(err instanceof Error ? err.message : "Reject failed");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-semibold">Student verification queue</h2>
        <select
          className="rounded-md border px-2 py-1 text-sm"
          value={status}
          onChange={(e) => setStatus(e.target.value as StudentVerificationStatus)}
        >
          <option value="pending">Pending</option>
          <option value="approved">Approved</option>
          <option value="rejected">Rejected</option>
        </select>
      </div>

      {loading ? (
        <p className="text-sm text-muted-foreground">Loading queueΓÇª</p>
      ) : items.length === 0 ? (
        <p className="text-sm text-muted-foreground">No {status} submissions.</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full text-sm text-left">
            <thead className="border-b bg-muted/30">
              <tr>
                <th className="p-3">Student</th>
                <th className="p-3">Institution</th>
                <th className="p-3">Course</th>
                <th className="p-3">Grad year</th>
                <th className="p-3">ID photo</th>
                <th className="p-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {items.map((item) => (
                <tr key={item.id}>
                  <td className="p-3">
                    <div className="font-medium">{item.user_full_name || "Unknown"}</div>
                    <div className="text-xs text-muted-foreground">{item.user_email || item.user_phone}</div>
                  </td>
                  <td className="p-3">{item.institution_name || "ΓÇö"}</td>
                  <td className="p-3">{item.course_of_study || "ΓÇö"}</td>
                  <td className="p-3">{item.expected_graduation_year ?? "ΓÇö"}</td>
                  <td className="p-3">
                    {item.photo_signed_url ? (
                      <a
                        href={item.photo_signed_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="underline text-xs"
                      >
                        View ID
                      </a>
                    ) : (
                      "ΓÇö"
                    )}
                  </td>
                  <td className="p-3 text-right space-x-2">
                    {status === "pending" ? (
                      <>
                        <button
                          type="button"
                          className="btn btn-sm btn-primary"
                          disabled={busyId === item.id}
                          onClick={() => void approve(item.id)}
                        >
                          Approve
                        </button>
                        <button
                          type="button"
                          className="btn btn-sm btn-outline"
                          disabled={busyId === item.id}
                          onClick={() => void reject(item)}
                        >
                          Reject
                        </button>
                      </>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}