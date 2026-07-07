"use client";

import dynamic from "next/dynamic";
import { useAuth } from "@/lib/auth";
import { AdminTabLoader } from "../_components/AdminTabLoader";

const SkillsReviewTab = dynamic(
  () => import("../_tabs/SkillsReviewTab").then((m) => ({ default: m.SkillsReviewTab })),
  { loading: () => <AdminTabLoader /> }
);

export default function AdminSkillsPage() {
  const { token } = useAuth();
  if (!token) return null;
  return <SkillsReviewTab token={token} />;
}
