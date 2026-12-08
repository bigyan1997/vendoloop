// Small helpers shared by the catalogue's panels. Prices here are only an ESTIMATE for the
// page (quantity breaks included); the cart asks the server (orders/quote) for the real
// prices and checks everything again when the order is placed.

// { variantId: { product, variant, category } } from the browse data. A product listed in
// several categories (extra categories) keeps the first one.
export function variantIndex(categories) {
  const index = {}
  for (const category of categories) {
    for (const product of category.products) {
      for (const variant of product.variants) index[variant.id] ??= { product, variant, category }
    }
  }
  return index
}

// The price each for a quantity: the best quantity break reached, else the normal price.
export function unitPrice(variant, qty) {
  let price = Number(variant.price)
  for (const b of variant.breaks) {
    if (qty >= b.min_qty && Number(b.price) < price) price = Number(b.price)
  }
  return price
}

// A cart line's key: the size's id, plus the customer's choices when the product has
// options ("12" or '12:[["Cut","Thin 14mm"]]'). Same product, different choice = another line.
export function lineKey(variantId, options) {
  const pairs = Object.entries(options || {}).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
  return pairs.length ? `${variantId}:${JSON.stringify(pairs)}` : String(variantId)
}

// lineKey() the other way round. Anything odd gives null (the cart drops it).
export function parseKey(key) {
  const text = String(key)
  const at = text.indexOf(':')
  const id = at < 0 ? text : text.slice(0, at)
  if (!/^\d+$/.test(id)) return null
  if (at < 0) return { variant: Number(id), options: {} }
  try {
    const pairs = JSON.parse(text.slice(at + 1))
    if (!Array.isArray(pairs) || !pairs.every((p) => Array.isArray(p) && p.length === 2 && p.every((s) => typeof s === 'string'))) return null
    return { variant: Number(id), options: Object.fromEntries(pairs) }
  } catch {
    return null
  }
}

// {"Cut": "Thin 14mm", "Bread": "White"} -> "Thin 14mm, White"
export function optionsText(options) {
  return Object.values(options || {}).join(', ')
}

// Are these choices still right for the product (every option chosen, each one offered)?
export function choicesValid(product, options) {
  const defs = product.options || []
  const chosen = options || {}
  if (Object.keys(chosen).length !== defs.length) return false
  return defs.every((o) => o.choices.includes(chosen[o.name]))
}

// The first option still to choose, or null when all are chosen.
export function missingOption(product, chosen) {
  return (product.options || []).find((o) => !chosen?.[o.name]) || null
}

// The cart's lines that are still on the menu, with an estimated total ex GST.
// Each line: { id (the cart key), variantId, options, qty, total, product, variant, category }.
export function estimateCart(items, index) {
  const lines = []
  let subtotal = 0
  for (const [key, qty] of Object.entries(items)) {
    const parsed = parseKey(key)
    const found = parsed && index[parsed.variant]
    if (!found || !choicesValid(found.product, parsed.options)) continue
    const total = Math.round(unitPrice(found.variant, qty) * qty * 100) / 100
    subtotal += total
    lines.push({ id: key, variantId: parsed.variant, options: parsed.options, qty, total, ...found })
  }
  return { lines, subtotal: Math.round(subtotal * 100) / 100 }
}

// The next delivery day that most products can still make (its order-by time is ahead).
export function nextDelivery(dates, now = Date.now()) {
  return dates.find((d) => new Date(d.order_by).getTime() > now) || null
}

// The notice most products need. Products that need more get a tag, so it stands out.
export function usualNotice(categories) {
  const counts = {}
  for (const { variant: v } of Object.values(variantIndex(categories))) counts[v.notice_days] = (counts[v.notice_days] || 0) + 1
  const [best] = Object.entries(counts).sort((a, b) => b[1] - a[1])
  return best ? Number(best[0]) : 0
}

// "Sourdough loaf" -> "SL": the picture for products without a photo.
export function initials(name) {
  return name
    .split(/\s+/)
    .filter((w) => /^[A-Za-z0-9]/.test(w))
    .slice(0, 2)
    .map((w) => w[0].toUpperCase())
    .join('')
}

export const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
