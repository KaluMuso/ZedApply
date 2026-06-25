"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth";
import {
  savedSearches,
  type SavedSearch,
  type SavedSearchFilters,
} from "@/lib/api";
import { notify } from "@/lib/toast";
import { SettingsCard, SettingsSectionHeader } from "../_components/SettingsShell";

function jobsUrlFromFilters(filters: SavedSearchFilters): string {
  const sp = new URLSearchParams();
  if (filters.search) sp.set("q", filters.search);
  if (filters.location) sp.set("location", filters.location);
  if (filters.skills?.length) sp.set("skills", filters.skills.join(","));
  if (filters.employment_type) sp.set("employment_type", filters.employment_type);
  if (filters.work_arrangement) sp.set("work_arrangement", filters.work_arrangement);
  if (filters.sort && filters.sort !== "recent") sp.set("sort", filters.sort);
  if (filters.has_salary) sp.set("has_salary", "true");
  const qs = sp.toString();
  return qs ? `/jobs?${qs}` : "/jobs";
}

function filterSummary(filters: SavedSearchFilters): string {
  const parts: string[] = [];
  if (filters.search) parts.push(`"${filters.search}"`);
  if (filters.location) parts.push(filters.location);
  if (filters.skills?.length) parts.push(filters.skills.join(", "));
  if (filters.employment_type) parts.push(filters.employment_type.replace("_", " "));
  if (filters.work_arrangement) parts.push(filters.work_arrangement);
  return parts.length > 0 ? parts.join(" ┬╖ ") : "All jobs";
}

export function SavedSearchesSection() {
  const { token } = useAuth();
  const [items, setItems] = useState<SavedSearch[]>([]);
  const [loading, setLoading] = useState(true);
  const [removingId, setRemovingId] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    try {
      const data = await savedSearches.list(token);
      setItems(data.items);
    } catch {
      notify.error("Could not load saved searches");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const onRemove = async (search: SavedSearch) => {
    if (!token) return;
    if (!window.confirm(`Remove "${search.name}"?`)) return;
    setRemovingId(search.id);
    try {
      await savedSearches.remove(token, search.id);
      setItems((prev) => prev.filter((item) => item.id !== search.id));
      notify.custom.success("Saved search removed");
    } catch (err) {
      notify.error((err as Error).message ?? "Could not remove search");
    } finally {
      setRemovingId(null);
    }
  };

  return (
    <div className="mt-10">
      <SettingsSectionHeader
        title="Saved searches"
        action={
          <Link href="/jobs" className="text-xs underline" style={{ color: "var(--green-700)" }}>
            Browse jobs
          </Link>
        }
      />
      <SettingsCard>
        {loading ? (
          <p className="text-sm text-muted-foreground">Loading saved searchesΓÇª</p>
        ) : items.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No saved searches yet. Use &ldquo;Save search&rdquo; on the{" "}
            <Link href="/jobs" className="underline">
              jobs page
            </Link>{" "}
            to bookmark filters you use often.
          </p>
        ) : (
          <ul className="divide-y" style={{ borderColor: "var(--line)" }}>
            {items.map((search) => (
              <li
                key={search.id}
                className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 py-4 first:pt-0 last:pb-0"
              >
                <div className="min-w-0">
                  <div className="text-sm font-medium">{search.name}</div>
                  <div className="text-xs text-muted-foreground mt-0.5 truncate">
                    {filterSummary(search.filters)}
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <Link
                    href={jobsUrlFromFilters(search.filters)}
                    className="btn btn-outline btn-sm"
                  >
                    Run search
                  </Link>
                  <button
                    type="button"
                    className="btn btn-outline btn-sm"
                    disabled={removingId === search.id}
                    onClick={() => void onRemove(search)}
                  >
                    {removingId === search.id ? "RemovingΓÇª" : "Remove"}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </SettingsCard>
    </div>
  );
}