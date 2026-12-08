import { useMemo } from 'react'
import { inTreeOrder } from '../../shared/categories'
import { percent } from '../../shared/format'
import useApi from '../../shared/useApi'

// Every live variant, flattened from catalog/products, with its product and category names.
export function useVariants() {
  const products = useApi('catalog/products')
  const categories = useApi('catalog/categories')
  const variants = useMemo(() => {
    if (products.status !== 'ready' || categories.status !== 'ready') return []
    const categoryName = Object.fromEntries(inTreeOrder(categories.data).map((c) => [c.id, c.path]))
    return products.data.flatMap((product) =>
      product.variants
        .filter((v) => !v.archived_at)
        .map((v) => ({
          ...v,
          product_id: product.id,
          product_name: product.name,
          product_options: product.options || [],
          category: product.category,
          category_name: categoryName[product.category] || '',
        })),
    )
  }, [products.status, products.data, categories.status, categories.data])
  const statuses = [products.status, categories.status]
  const status = statuses.includes('error') ? 'error' : statuses.every((s) => s === 'ready') ? 'ready' : 'loading'
  return { status, variants, categories: categories.data || [], error: products.error || categories.error }
}

export function matchesSearch(variant, term) {
  if (!term) return true
  const t = term.toLowerCase()
  return (
    variant.product_name.toLowerCase().includes(t) ||
    variant.name.toLowerCase().includes(t) ||
    variant.sku.toLowerCase().includes(t)
  )
}

// "−12%" against the base price, or "" when equal or no price.
export function versusBase(price, base) {
  const p = Number(price)
  const b = Number(base)
  if (!price || !b || p === b) return ''
  const change = Math.round(((p - b) / b) * 1000) / 10
  return `${change > 0 ? '+' : '−'}${Math.abs(change)}%`
}

// The four places a price can come from, in the order get_price() checks them.
export const SOURCES = [
  { key: 'override', title: 'Price for this customer', text: 'Set on this page. Beats everything else.' },
  { key: 'price_list', title: 'Price list', text: 'The customer’s list, at the biggest quantity break reached.' },
  { key: 'group', title: 'Group discount', text: 'The group’s % off the base price.' },
  { key: 'base', title: 'Base price', text: 'From the product, when nothing above applies.' },
]

export function listOptions(lists, current) {
  const options = [{ value: '', label: 'No price list' }, ...lists.map((l) => ({ value: String(l.id), label: l.name }))]
  // An archived list can't be chosen again, but a customer still on one should show it.
  if (current && !lists.some((l) => l.id === current.id)) {
    options.push({ value: String(current.id), label: `${current.name} (archived)` })
  }
  return options
}

export function groupOptions(groups) {
  return [
    { value: '', label: 'No group' },
    ...groups.map((g) => ({ value: String(g.id), label: `${g.name} (${percent(g.discount_percent)} off)` })),
  ]
}
