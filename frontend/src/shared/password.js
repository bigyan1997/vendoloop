// Live checks for a new password, shown as ticks while someone types. The server still
// has the final say (accounts/password_validation.py and Django's validators); these
// only tell people early.

import { apiGet } from './api'

export const MIN_LENGTH = 10

// Words from someone's name and email that shouldn't be in their password.
function personalWords(personal) {
  return personal
    .filter(Boolean)
    .flatMap((text) => text.toLowerCase().split(/[^a-z0-9]+/))
    .filter((word) => word.length >= 3)
}

export function includesPersonal(password, personal = []) {
  const lower = password.toLowerCase()
  return personalWords(personal).some((word) => lower.includes(word))
}

// 0 = too short or unsafe, 1 weak, 2 okay, 3 strong, 4 very strong.
// Length counts most: a long, plain sentence beats a short jumble of symbols.
export function strength(password, { personal = [], leaked = false } = {}) {
  if (password.length < MIN_LENGTH || leaked || /^\d+$/.test(password)) return 0
  let score = password.length >= 20 ? 3 : password.length >= 14 ? 2 : 1
  const kinds = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((re) => re.test(password)).length
  if (kinds >= 3) score += 1
  // Few different characters ("aaaaaaaaaa", "abcabcabca"), or their own name in it.
  if (new Set(password).size < 6 || includesPersonal(password, personal)) score = 1
  return Math.min(score, 4)
}

export const STRENGTH_LABELS = ['Too weak', 'Weak', 'Okay', 'Strong', 'Very strong']

async function sha1Hex(text) {
  const bytes = await crypto.subtle.digest('SHA-1', new TextEncoder().encode(text))
  return Array.from(new Uint8Array(bytes), (b) => b.toString(16).padStart(2, '0')).join('').toUpperCase()
}

// Has this password appeared in a known data breach? Only the first 5 characters of its
// SHA-1 hash leave the browser; the server returns every leaked hash starting with them,
// and the comparison happens here. Returns true/false, or null if we couldn't check.
export async function isLeaked(password) {
  if (!globalThis.crypto?.subtle) return null
  try {
    const hash = await sha1Hex(password)
    const data = await apiGet(`accounts/password-check/${hash.slice(0, 5)}`)
    if (!data.available) return null
    return data.suffixes.includes(hash.slice(5))
  } catch {
    return null
  }
}
