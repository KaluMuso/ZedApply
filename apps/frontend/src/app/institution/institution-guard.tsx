"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { institution } from "@/lib/api";
import { InstitutionShell } from "./_components/InstitutionShell";

export function InstitutionGuard({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { token, isAuthenticated, isLoading: authLoading } = useAuth();
  const [ok, setOk] = useState(false);
  const [notMember, setNotMember] = useState(false);

  useEffect(() => {
    if (authLoading) return;
    if (!isAuthenticated || !token) {
      router.replace("/auth?next=/institution/dashboard");
      return;
    }
    institution
      .me(token)
      .then(() => setOk(true))
      .catch(() => setNotMember(true));
  }, [authLoading, isAuthenticated, token, router]);

  if (notMember) {
    return (
      <div className="max-w-xl mx-auto px-4 py-12 space-y-3">
        <h1 className="text-lg font-semibold">Institution access required</h1>
        <p className="text-sm text-muted-foreground">
          Your account is not linked to a training institution. Institution
          portals are set up by the ZedApply team. Contact us to be added as an
          institution admin.
        </p>
        <div className="flex gap-4 text-sm">
          <Link href="/contact" className="text-primary underline-offset-2 hover:underline">
            Contact ZedApply
          </Link>
          <Link href="/matches" className="text-primary underline-offset-2 hover:underline">
            Back to my matches
          </Link>
        </div>
      </div>
    );
  }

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
