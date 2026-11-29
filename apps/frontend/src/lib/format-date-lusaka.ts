/**
 * Deterministic date formatting in Zambia time (CAT, UTC+2, no DST).
 * Avoids Intl/locale/ICU differences and server-vs-browser timezone drift that
 * cause React hydration mismatches with toLocaleDateString()/toLocaleString().
 */
const CAT_OFFSET_MS = 2 * 60 * 60 * 1000;

function parts(iso: string | null | undefined) {
  if (!iso) return null;
  const ms = new Date(iso).getTime();
  if (Number.isNaN(ms)) return null;
  const d = new Date(ms + CAT_OFFSET_MS);
  const p2 = (n: number) => String(n).padStart(2, "0");
  return {
    date: `${p2(d.getUTCDate())}/${p2(d.getUTCMonth() + 1)}/${d.getUTCFullYear()}`,
    time: `${p2(d.getUTCHours())}:${p2(d.getUTCMinutes())}`,
  };
}

/** "30/11/2026", or "—" when missing/invalid. */
export function formatDateLusaka(iso: string | null | undefined): string {
  return parts(iso)?.date ?? "—";
}

/** "30/11/2026, 14:30", or "—" when missing/invalid. */
export function formatDateTimeLusaka(iso: string | null | undefined): string {
  const p = parts(iso);
  return p ? `${p.date}, ${p.time}` : "—";
}
