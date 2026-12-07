// Make a CSV file in the browser and download it. No library: CSV is simple.
//
// columns: [{ label: 'Business name', value: (row) => row.business_name }, ...]

// Cells starting with = + - @ (or a tab/return) can run as formulas when the file is opened in
// Excel ("CSV injection"). A leading ' makes them plain text. Numbers like -3.50 are left alone.
function safe(text) {
  if (/^[=+\-@\t\r]/.test(text) && !/^-?\d+(\.\d+)?$/.test(text)) return `'${text}`
  return text
}

function cell(value) {
  const text = safe(value === null || value === undefined ? '' : String(value))
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text
}

export function toCsv(columns, rows) {
  const lines = [columns.map((c) => cell(c.label)), ...rows.map((row) => columns.map((c) => cell(c.value(row))))]
  return lines.map((line) => line.join(',')).join('\r\n') + '\r\n'
}

export function downloadCsv(filename, columns, rows) {
  // The BOM makes Excel read accented names (Customer) correctly.
  const blob = new Blob(['﻿', toCsv(columns, rows)], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

// "vendoloop-cafes-2026-12-07.csv" (Sydney date)
export function datedName(prefix) {
  const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Australia/Sydney' }).format(new Date())
  return `${prefix}-${today}.csv`
}
