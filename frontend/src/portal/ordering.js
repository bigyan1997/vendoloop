// Small helpers shared by the catalogue's panels. Prices here are only an ESTIMATE for the
// page (quantity breaks included); the cart asks the server (orders/quote) for the real
// prices and checks everything again when the order is placed.

// { variantId: { product, variant, category } } from the browse data.
export function variantIndex(categories) {
  const index = {}
  for (const category of categories) {
    for (const product of category.products) {
      for (const variant of product.variants) index[variant.id] = { product, variant, category }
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

// The cart's lines that are still on the menu, with an estimated total ex GST.
export function estimateCart(items, index) {
  const lines = []
  let subtotal = 0
  for (const [id, qty] of Object.entries(items)) {
    const found = index[id]
    if (!found) continue
    const total = Math.round(unitPrice(found.variant, qty) * qty * 100) / 100
    subtotal += total
    lines.push({ id: Number(id), qty, total, ...found })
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
  for (const c of categories) for (const p of c.products) for (const v of p.variants) counts[v.notice_days] = (counts[v.notice_days] || 0) + 1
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
