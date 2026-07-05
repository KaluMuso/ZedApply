"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { profile as profileApi, type UserProfile } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { PreferencesTab } from "@/app/profile/_tabs/PreferencesTab";
import { SettingsSectionHeader } from "../_components/SettingsShell";
import { SettingsSectionSkeleton } from "../_components/SettingsSectionSkeleton";
import { SavedSearchesSection } from "./SavedSearchesSection";

export function JobPreferencesSection() {
  const { token } = useAuth();
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!token) return;
    profileApi
      .get(token)
      .then(setProfile)
      .finally(() => setLoading(false));
  }, [token]);

  if (loading) {
    return <SettingsSectionSkeleton />;
  }

  if (!profile) {
    return <p className="text-sm text-muted-foreground">Could not load preferences.</p>;
  }

  return (
    <div>
      <SettingsSectionHeader
        title="Job preferences"
        action={
          <span className="text-xs" style={{ color: "var(--muted)" }}>
            CV &amp; skills tools on{" "}
            <Link href="/profile" className="underline" style={{ color: "var(--green-700)" }}>
              Profile
            </Link>
          </span>
        }
      />
      <PreferencesTab profileData={profile} />
      <SavedSearchesSection />
    </div>
  );
}
