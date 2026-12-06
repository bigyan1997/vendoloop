// Small wrapper around fetch for our API. All calls go to /api/v1/... on the same host.
export async function apiGet(path) {
  const response = await fetch(`/api/v1/${path}`, {
    headers: { Accept: 'application/json' },
    credentials: 'same-origin',
  })
  if (!response.ok) {
    throw new Error(`GET ${path} failed with ${response.status}`)
  }
  return response.json()
}
