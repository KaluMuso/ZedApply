"use client";

import { useState } from "react";
import { useAuth } from "@/lib/auth";
import { savedSearches, type SavedSearchFilters } from "@/lib/api";
import { authPath } from "@/lib/auth-paths";
import { notify } from "@/lib/toast";

type Props = {
  filters: SavedSearchFilters;
  disabled?: boolean;
};

export function SaveSearchButton({ filters, disabled = false }: Props) {
  const { token, isAuthenticated } = useAuth();
  const [busy, setBusy] = useState(false);

  const onSave = async () => {
    if (!isAuthenticated || !token) {
      window.location.href = authPath("/jobs");
      return;
    }
    const name = window.prompt("Name this search (e.g. Lusaka accounting roles)");
    if (!name?.trim()) return;
    setBusy(true);
    try {
      await savedSearches.create(token, { name: name.trim(), filters });
      notify.custom.success("Search saved ΓÇö find it in Job preferences");
    } catch (err) {
      notify.error((err as Error).message ?? "Could not save search");
    } finally {
      setBusy(false);
    }
  };

  return (
    <button
      type="button"
      className="rounded-md border px-3 py-2 text-sm font-medium hover:bg-muted disabled:opacity-50"
      disabled={disabled || busy}
      onClick={() => void onSave()}
    >
      {busy ? "SavingΓÇª" : "Save search"}
    </button>
  );
}