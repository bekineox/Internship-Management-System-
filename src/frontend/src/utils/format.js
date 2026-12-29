const ADDIS_TIMEZONE = 'Africa/Addis_Ababa'

export function humanizeCode(value) {
  if (!value) return '—'
  return String(value)
    .replaceAll('_', ' ')
    .toLowerCase()
    .replace(/\b\w/g, (ch) => ch.toUpperCase())
}

export function formatDate(value) {
  if (!value) return '—'
  return String(value).slice(0, 10)
}

export function formatDateTime(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  try {
    return new Intl.DateTimeFormat('en-GB', {
      timeZone: ADDIS_TIMEZONE,
      year: 'numeric',
      month: 'short',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).format(date)
  } catch {
    return date.toISOString().replace('T', ' ').slice(0, 16)
  }
}

export function formatBytes(bytes) {
  const size = Number(bytes)
  if (!Number.isFinite(size) || size < 0) return '—'
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / (1024 * 1024)).toFixed(2)} MB`
}

export function formatDecimal(value, suffix = '') {
  if (value === null || value === undefined || value === '') return '—'
  const num = Number(value)
  if (Number.isNaN(num)) return `${value}${suffix}`
  return `${num.toFixed(num % 1 === 0 ? 1 : 2)}${suffix}`
}

/**
 * Convert an `<input type="datetime-local">` value entered in Africa/Addis_Ababa
 * (UTC+3, no DST) into an explicit ISO 8601 string with `+03:00` offset.
 */
export function toAddisIsoString(localValue) {
  if (!localValue) return ''
  const trimmed = String(localValue).trim()
  if (trimmed.endsWith('Z') || /[+-]\d{2}:\d{2}$/.test(trimmed)) return trimmed
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(trimmed)) {
    return `${trimmed}:00+03:00`
  }
  return trimmed
}

/** Today's Gregorian date in Africa/Addis_Ababa (YYYY-MM-DD). */
export function todayInAddis() {
  try {
    return new Intl.DateTimeFormat('en-CA', {
      timeZone: ADDIS_TIMEZONE,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).format(new Date())
  } catch {
    return new Date().toISOString().slice(0, 10)
  }
}

/** Neutralize spreadsheet formula injection and properly quote CSV fields. */
export function csvEscape(value) {
  if (value === null || value === undefined) return '""'
  let text = String(value)
  if (/^[=+\-@\t\r]/.test(text)) {
    text = `'${text}`
  }
  return `"${text.replaceAll('"', '""')}"`
}

export function downloadCsv(filename, headers, rows) {
  const headerLine = headers.map(csvEscape).join(',')
  const bodyLines = rows.map((row) => row.map(csvEscape).join(','))
  const content = [headerLine, ...bodyLines].join('\r\n')
  const blob = new Blob([content], { type: 'text/csv;charset=utf-8;' })
  const url = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.URL.revokeObjectURL(url)
}

export function placementLabel(placement) {
  if (!placement) return '—'
  const studentName = placement.student?.full_name || ''
  const company = placement.position?.company?.name || ''
  const title = placement.position?.title || ''
  const suffix = [company, title].filter(Boolean).join(' · ')
  return `#${placement.id}${studentName ? ` — ${studentName}` : ''}${suffix ? ` (${suffix})` : ''}`
}
