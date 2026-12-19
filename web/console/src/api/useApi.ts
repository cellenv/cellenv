import { useCallback, useEffect, useState } from 'react'

/** Minimal data hook: load, optionally poll. Swap for TanStack Query when the console grows. */
export function useApi<T>(load: () => Promise<T>, deps: unknown[] = [], pollMs?: number) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(() => load().then((d) => { setData(d); setError(null) }, (e: Error) => setError(e.message)), deps)
  useEffect(() => {
    run()
    if (!pollMs) return
    const t = setInterval(run, pollMs)
    return () => clearInterval(t)
  }, [run, pollMs])
  return { data, error, reload: run, setData }
}
