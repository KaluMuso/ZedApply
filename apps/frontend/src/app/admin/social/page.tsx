"use client";

import dynamic from "next/dynamic";
import { useAuth } from "@/lib/auth";
import { AdminTabLoader } from "../_components/AdminTabLoader";

const SocialTab = dynamic(
  () => import("./SocialTab").then((m) => ({ default: m.SocialTab })),
  { loading: () => <AdminTabLoader /> }
);

export default function AdminSocialPage() {
  const { token } = useAuth();
  if (!token) return null;
  return <SocialTab token={token} />;
}
