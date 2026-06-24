"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { institution } from "@/lib/api";
import { InstitutionShell } from "../_components/InstitutionShell";

export function InstitutionGuard({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { token, isAuthenticated, isLoading: authLoading } = useAuth();
  const [ok, setOk] = useState(false);

  useEffect(() => {
    if (authLoading) return;
    if (!isAuthenticated || !token) {
      router.replace("/auth?next=/institution/dashboard");
      return;
    }
    institution
      .me(token)
      .then(() => setOk(true))
      .catch(() => router.replace("/matches"));
  }, [authLoading, isAuthenticated, token, router]);

  if (authLoading || !ok) {
    return (
      <div className="max-w-4xl mx-auto px-4 py-12 text-sm text-muted-foreground">
        Loading institution workspace…
      </div>
    );
  }

  return (
    <div className="px-4 sm:px-6 py-8">
      <InstitutionShell>{children}</InstitutionShell>
    </div>
  );
}
