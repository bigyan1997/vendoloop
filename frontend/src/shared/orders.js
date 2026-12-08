// Order statuses as both sides show them. "Locked" means past the cutoff: quantities are
// fixed (the office can still change them, flagged).
export const ORDER_STATUS = {
  submitted: { label: 'Submitted', tone: 'brand' },
  locked: { label: 'Locked', tone: 'dark' },
  delivered: { label: 'Delivered', tone: 'success' },
  cancelled: { label: 'Cancelled', tone: 'neutral' },
}

export const isOpen = (order) => order.status === 'submitted' || order.status === 'locked'

// [[date, [orders]], ...] keeping the order they came in.
export function groupByDate(orders) {
  const groups = new Map()
  for (const order of orders) {
    if (!groups.has(order.delivery_date)) groups.set(order.delivery_date, [])
    groups.get(order.delivery_date).push(order)
  }
  return [...groups.entries()]
}

// Adds up money strings exactly, in cents ("12.50" + "3.05" = "15.55").
export function sumMoney(values) {
  const cents = values.reduce((sum, v) => sum + Math.round(Number(v) * 100), 0)
  return (cents / 100).toFixed(2)
}

export function productLine(line) {
  return `${line.product_name} · ${sizeText(line)}`
}

// A line's size plus the customer's choices: "800g, Thin 14mm".
export function sizeText(line) {
  return [line.variant_name, ...Object.values(line.options || {})].filter(Boolean).join(', ')
}
