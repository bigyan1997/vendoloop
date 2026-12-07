import { useCallback, useEffect, useState } from 'react'
import { apiGet } from './api'

// Loads one GET endpoint. status: 'loading' | 'ready' | 'error' ('idle' when path is null:
// nothing to load yet, e.g. a "new" form).
// reload() fetches again (after a save) while keeping the current data on screen;
// setData() updates the copy on screen straight away.
// TODO(orders): swap for React Query when caching between pages starts to matter.
export default function useApi(path) {
  const [state, setState] = useState({ path: null, status: 'loading', data: null, error: null })
  const [version, setVersion] = useState(0)

  useEffect(() => {
    if (!path) return
    let cancelled = false
    apiGet(path)
      .then((data) => !cancelled && setState({ path, status: 'ready', data, error: null }))
      .catch((error) => !cancelled && setState({ path, status: 'error', data: null, error }))
    return () => {
      cancelled = true
    }
  }, [path, version])

  const reload = useCallback(() => setVersion((v) => v + 1), [])
  const setData = useCallback(
    (update) =>
      setState((s) => ({ ...s, data: typeof update === 'function' ? update(s.data) : update })),
    [],
  )

  // A new path shows "loading" until its own answer arrives, never the old path's data.
  const current = !path
    ? { status: 'idle', data: null, error: null }
    : state.path === path
      ? state
      : { status: 'loading', data: null, error: null }
  return { status: current.status, data: current.data, error: current.error, reload, setData }
}
