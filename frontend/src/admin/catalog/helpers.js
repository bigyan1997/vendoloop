// Non-component helpers for the catalogue screens.

export const UNITS = [
  ['each', 'Each'],
  ['kg', 'Kilograms (kg)'],
  ['g', 'Grams (g)'],
  ['l', 'Litres (L)'],
  ['ml', 'Millilitres (mL)'],
  ['pack', 'Pack'],
  ['case', 'Case'],
  ['box', 'Box'],
  ['tray', 'Tray'],
  ['bag', 'Bag'],
  ['dozen', 'Dozen'],
].map(([value, label]) => ({ value, label }))

export const CUTOFF_SOURCE = {
  variant: 'its own cutoff',
  category: 'from its category',
  tenant: 'your default',
}

// The form state for an optional cutoff: {own, days, time}.
export function cutoffForm(item) {
  const own = item?.cutoff_days_before !== null && item?.cutoff_days_before !== undefined
  return {
    own,
    days: own ? String(item.cutoff_days_before) : '1',
    time: own && item.cutoff_time ? item.cutoff_time.slice(0, 5) : '14:00',
  }
}

// ...and back to the two API fields (both null = use the fallback).
export function cutoffPayload(cutoff) {
  return cutoff.own
    ? { cutoff_days_before: cutoff.days === '' ? '' : Number(cutoff.days), cutoff_time: cutoff.time }
    : { cutoff_days_before: null, cutoff_time: null }
}

// DRF nests errors for a list of variants: {variants: [{}, {sku: ["..."]}]}. -> [{}, {sku: "..."}]
export function nestedErrors(error, key) {
  const list = error?.data?.[key]
  if (!Array.isArray(list)) return []
  return list.map((item) =>
    item && typeof item === 'object'
      ? Object.fromEntries(Object.entries(item).map(([k, v]) => [k, Array.isArray(v) ? v[0] : String(v)]))
      : {},
  )
}

// Form state for a variant (strings for inputs). GST stays null until chosen.
export function variantForm(v) {
  return {
    sku: v?.sku || '',
    name: v?.name || '',
    unit: v?.unit || 'each',
    pack_size: v ? String(Number(v.pack_size)) : '1',
    base_price: v ? v.base_price : '',
    gst_applicable: v ? v.gst_applicable : null,
    is_active: v?.is_active ?? true,
    cutoff: cutoffForm(v),
  }
}

export function variantPayload(form) {
  const { cutoff, ...rest } = form
  return { ...rest, sku: rest.sku.trim(), base_price: String(rest.base_price).replace(/[$,\s]/g, ''), ...cutoffPayload(cutoff) }
}
