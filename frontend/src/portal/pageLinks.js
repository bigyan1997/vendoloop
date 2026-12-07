// Where links on a wholesaler's own pages may go. The server (pages/content.py) enforces the
// same rules; these copies let the editor refuse a bad link straight away, and let the page
// skip any link that somehow isn't allowed.

// Buttons only go to places on the wholesaler's own site.
export const BUTTON_LINKS = [
  { value: 'apply', label: 'Apply for a trade account', to: '/welcome#apply' },
  { value: 'login', label: 'Customer login', to: '/login' },
  { value: 'home', label: 'Home page', to: '/welcome' },
]

const SITE_PATHS = ['/welcome', '/welcome#apply', '/login']
const PAGE_PATH = /^\/pages\/[a-z0-9]+(?:-[a-z0-9]+)*$/
const EMAIL = /^[^@\s/<>"']+@[^@\s/<>"']+\.[^@\s/<>"']+$/
const PHONE = /^\+?[0-9][0-9 ()-]{2,24}$/

export function buttonTo(link) {
  return BUTTON_LINKS.find((b) => b.value === link)?.to || (PAGE_PATH.test(link) ? link : '/welcome')
}

// Is this a page on the wholesaler's own site (shown with a router <Link>)?
export function isSitePath(href) {
  return SITE_PATHS.includes(href) || PAGE_PATH.test(href)
}

// Text links: https:// websites, email, phone, or a place on the site. Nothing else
// (no javascript:, data:, http:, or //other-site).
export function allowedHref(href) {
  if (typeof href !== 'string' || !href || href.length > 2000 || hasControlCharacters(href)) return false
  if (isSitePath(href)) return true
  const lower = href.toLowerCase()
  if (lower.startsWith('https://')) {
    if (/\s/.test(href)) return false
    try {
      const url = new URL(href)
      return url.hostname.includes('.') && !url.username && !url.password
    } catch {
      return false
    }
  }
  if (lower.startsWith('mailto:')) return EMAIL.test(href.slice(7))
  if (lower.startsWith('tel:')) return PHONE.test(href.slice(4))
  return false
}

function hasControlCharacters(text) {
  return [...text].some((c) => c.charCodeAt(0) < 32 || c.charCodeAt(0) === 127)
}

// What someone typed in the link box -> a link address, or '' if we can't make sense of it.
// "orders@x.com.au" -> mailto:, "02 9123 4567" -> tel:, "instagram.com/x" -> https://
export function normaliseHref(input) {
  const text = input.trim()
  if (!text) return ''
  if (allowedHref(text)) return text
  if (EMAIL.test(text)) return `mailto:${text}`
  if (PHONE.test(text)) return `tel:${text}`
  if (/^[a-z]+:/i.test(text) || text.startsWith('/')) return '' // another kind of link: refuse
  const web = `https://${text}`
  return allowedHref(web) ? web : ''
}
