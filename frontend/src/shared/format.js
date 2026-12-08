// Display helpers. Money arrives from the API as strings ("4.50") and is only formatted here,
// never calculated with: prices are worked out on the server.

const AUD = new Intl.NumberFormat('en-AU', { style: 'currency', currency: 'AUD' })

// "4.5" -> "$4.50". Empty or invalid -> "".
export function money(value) {
  if (value === null || value === undefined || value === '') return ''
  const number = Number(value)
  return Number.isFinite(number) ? AUD.format(number) : ''
}

// "8.50" -> "8.5%"
export function percent(value) {
  return `${Number(value)}%`
}

// What someone typed in a price box -> "4.50", or null if it isn't a valid price.
// Accepts "$4.5", "4", " 4.50 ". Refuses negatives, letters and more than 2 decimal places.
export function parsePrice(text) {
  const clean = String(text).replace(/[$,\s]/g, '')
  if (!/^\d+(\.\d{1,2})?$/.test(clean)) return null
  return Number(clean).toFixed(2)
}

const MEASURES = new Set(['kg', 'g', 'l', 'ml'])

// "Each", "6 per box", "2.5 kg"
export function packText(variant) {
  const amount = Number(variant.pack_size)
  if (MEASURES.has(variant.unit)) return `${amount} ${variant.unit === 'l' ? 'L' : variant.unit}`
  if (variant.unit === 'each') return amount === 1 ? 'Each' : `${amount} each`
  if (variant.unit === 'dozen') return amount === 1 ? 'Dozen' : `${amount} dozen`
  return `${amount} per ${variant.unit}`
}

// "3 products added · 2 updated" from (n => n === 1 ? 'product' : 'products', [[3, 'added'], [2, 'updated']])
export function countLine(noun, parts) {
  const shown = parts.filter(([n]) => n)
  if (!shown.length) return 'No changes.'
  return shown.map(([n, word], i) => (i === 0 ? `${n} ${noun(n)} ${word}` : `${n} ${word}`)).join(' · ')
}

export const plural = (one, many) => (n) => (n === 1 ? one : many)

const SYDNEY_DATE = new Intl.DateTimeFormat('en-AU', { timeZone: 'Australia/Sydney', day: '2-digit', month: '2-digit', year: 'numeric' })
const SYDNEY_DATE_TIME = new Intl.DateTimeFormat('en-AU', {
  timeZone: 'Australia/Sydney',
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
})

// ISO timestamp -> "07/12/2026" in Sydney time. Empty -> "".
export function auDate(value) {
  return value ? SYDNEY_DATE.format(new Date(value)) : ''
}

// ISO timestamp -> "07/12/2026, 2:05 pm" in Sydney time.
export function auDateTime(value) {
  return value ? SYDNEY_DATE_TIME.format(new Date(value)) : ''
}

// Cutoff rule -> "1 day before at 2:00 pm"
export function cutoffText(days, time) {
  if (days === null || days === undefined || !time) return ''
  const [h, m] = time.split(':').map(Number)
  const clock = `${h % 12 || 12}:${String(m).padStart(2, '0')} ${h < 12 ? 'am' : 'pm'}`
  const when = days === 0 ? 'on the day' : `${days} ${days === 1 ? 'day' : 'days'} before`
  return `${when} at ${clock}`
}

// Today's date in Sydney as "2026-12-07" (what the API uses for delivery dates).
export function sydneyToday(offsetDays = 0) {
  const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Australia/Sydney' }).format(new Date())
  if (!offsetDays) return today
  const [y, m, d] = today.split('-').map(Number)
  return new Date(Date.UTC(y, m - 1, d + offsetDays)).toISOString().slice(0, 10)
}

// A delivery date ("2026-12-08") is a calendar day, not a moment: format it without any
// time-zone shift.
function calendarDay(iso, options) {
  const [y, m, d] = iso.split('-').map(Number)
  return new Intl.DateTimeFormat('en-AU', { timeZone: 'UTC', ...options }).format(new Date(Date.UTC(y, m - 1, d)))
}

// "2026-12-08" -> "Tue 08/12"
export function shortDay(iso) {
  return iso ? `${calendarDay(iso, { weekday: 'short' })} ${calendarDay(iso, { day: '2-digit', month: '2-digit' })}` : ''
}

// "2026-12-08" -> "Tuesday 08/12/2026"
export function longDay(iso) {
  return iso ? `${calendarDay(iso, { weekday: 'long' })} ${calendarDay(iso, { day: '2-digit', month: '2-digit', year: 'numeric' })}` : ''
}

// "2026-12-08" -> "08/12/2026"
export function auDay(iso) {
  return iso ? calendarDay(iso, { day: '2-digit', month: '2-digit', year: 'numeric' }) : ''
}

const SYDNEY_PARTS = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Australia/Sydney',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: 'numeric',
  minute: '2-digit',
  hourCycle: 'h23',
})

// A moment -> its Sydney calendar day ("2026-12-08") and clock ("2:00 pm").
function sydneyParts(value) {
  const parts = Object.fromEntries(SYDNEY_PARTS.formatToParts(new Date(value)).map((p) => [p.type, p.value]))
  const h = Number(parts.hour)
  return {
    day: `${parts.year}-${parts.month}-${parts.day}`,
    clock: `${h % 12 || 12}:${parts.minute} ${h < 12 ? 'am' : 'pm'}`,
    hour: h,
  }
}

// ISO timestamp -> "2:00 pm today", "2:00 pm tomorrow" or "2:00 pm Wed 09/12" (Sydney).
export function deadlineText(value) {
  const { day, clock } = sydneyParts(value)
  if (day === sydneyToday()) return `${clock} today`
  if (day === sydneyToday(1)) return `${clock} tomorrow`
  return `${clock} ${shortDay(day)}`
}

// "Good morning" / "Good afternoon" / "Good evening", by the time in Sydney.
export function greeting() {
  const { hour } = sydneyParts(Date.now())
  return hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening'
}
