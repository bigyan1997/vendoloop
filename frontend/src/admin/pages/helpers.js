import { useCallback } from 'react'
import { apiGet } from '../../shared/api'
import { useTenant } from '../../shared/tenant'

// After a page is saved, deleted or moved, refresh the site menu the rest of the app shows.
export function useRefreshMenu() {
  const { update } = useTenant()
  return useCallback(() => {
    apiGet('tenant-config')
      .then((config) => update({ menu: config.menu }))
      .catch(() => {}) // the menu just stays as it was until the next page load
  }, [update])
}

// "About Us & FAQs!" -> "about-us-faqs" (the server checks the same rule).
export function slugify(text) {
  return text
    .toLowerCase()
    .normalize('NFKD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60)
    .replace(/-+$/g, '')
}
