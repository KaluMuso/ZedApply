/** Bounded fetch for Next.js SSG/ISR — avoids Vercel build hangs when API is slow/unreachable. */
const BUILD_FETCH_TIMEOUT_MS = 4000;

export async function fetchBuildSafeJson<T>(
  url: string,
  revalidate = 300,
): Promise<T | null> {
  try {
    const res = await fetch(url, {
      next: { revalidate },
      signal: AbortSignal.timeout(BUILD_FETCH_TIMEOUT_MS),
    });
    if (!res.ok) return null;
    return (await res.json()) as T;
  } catch {
    return null;
  }
}
