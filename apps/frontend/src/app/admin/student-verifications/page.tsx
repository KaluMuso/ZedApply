"use client";

import { useAuth } from "@/lib/auth";
import { StudentVerificationsTab } from "@/features/admin/student-verifications/StudentVerificationsTab";

export default function AdminStudentVerificationsPage() {
  const { token } = useAuth();
  if (!token) return null;
  return <StudentVerificationsTab token={token} />;
}
