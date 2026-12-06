// Talks to our API at /api/v1/... on the same host (Vite forwards it in dev, Vercel in prod).
//
// Security:
// - The access token lives only in this module's memory: never in localStorage or a normal
//   cookie, so an injected script can't read it from storage. A page reload forgets it, and
//   refreshSession() gets a new one using the httpOnly refresh cookie the browser holds.
// - Every request sends X-Requested-With, which the cookie endpoints require. Another
//   website can't add that header to a cross-site request, so it can't use our cookie.

let accessToken = null

export function setAccessToken(token) {
  accessToken = token
}

// An API error with the server's message (`detail`), its `code`, and per-field errors.
export class ApiError extends Error {
  constructor(status, data) {
    super(data?.detail || 'Something went wrong. Please try again.')
    this.status = status
    this.code = data?.code || null
    this.data = data || {}
  }

  // {field: "first message"} for form fields, e.g. {email: "Enter a valid email address."}
  fieldErrors() {
    const out = {}
    for (const [key, value] of Object.entries(this.data)) {
      if (Array.isArray(value) && typeof value[0] === 'string') out[key] = value[0]
    }
    return out
  }
}

async function send(method, path, body) {
  const headers = { Accept: 'application/json', 'X-Requested-With': 'XMLHttpRequest' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`
  return fetch(`/api/v1/${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: 'same-origin',
  })
}

async function parse(response) {
  if (response.status === 204) return null
  const data = await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(response.status, data)
  return data
}

// Only one refresh at a time: several requests failing together share it.
let refreshing = null

export function refreshSession() {
  refreshing ??= send('POST', 'accounts/token/refresh')
    .then(parse)
    .then((data) => {
      accessToken = data.access
      return true
    })
    .catch(() => {
      accessToken = null
      return false
    })
    .finally(() => {
      refreshing = null
    })
  return refreshing
}

// Calls the API. If the access token has expired (10 minutes), refreshes once and retries.
export async function api(method, path, body) {
  let response = await send(method, path, body)
  if (response.status === 401 && accessToken && !path.startsWith('accounts/')) {
    if (await refreshSession()) response = await send(method, path, body)
  }
  return parse(response)
}

export const apiGet = (path) => api('GET', path)
export const apiPost = (path, body) => api('POST', path, body)
