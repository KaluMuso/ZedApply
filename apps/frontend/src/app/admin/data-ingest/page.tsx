"use client";

import dynamic from "next/dynamic";
import { useAuth } from "@/lib/auth";
import { AdminTabLoader } from "../_components/AdminTabLoader";

const DataIngestTab = dynamic(
  () => import("../_tabs/DataIngestTab").then((m) => ({ default: m.DataIngestTab })),
  { loading: () => <AdminTabLoader /> }
);

export default function DataIngestPage() {
  const { token } = useAuth();
  if (!token) return null;
  return <DataIngestTab token={token} />;
}
