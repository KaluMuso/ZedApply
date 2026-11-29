"use client";

import { useEffect, useState } from "react";

/**
 * False during SSR and the first client render, true afterwards. Gate anything
 * that depends on "now" or the browser timezone behind this so the hydrated
 * markup matches the server HTML (avoids React hydration errors #418/#422).
 */
export function useMounted(): boolean {
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  return mounted;
}
