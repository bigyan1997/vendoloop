import { useEffect } from 'react'

// Sets the browser tab title for a page of Vendoloop's own website.
export default function usePageTitle(title) {
  useEffect(() => {
    document.title = title ? `${title} | Vendoloop` : 'Vendoloop | Wholesale ordering, on a loop'
  }, [title])
}
