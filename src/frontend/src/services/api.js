import axios from 'axios'

/**
 * Shared Axios instance.
 *
 * - `withCredentials` lets the browser attach the HttpOnly Django session cookie.
 * - `xsrfCookieName` / `xsrfHeaderName` echo Django's `csrftoken` cookie in
 *   the `X-CSRFToken` header for unsafe requests. No token is stored in localStorage.
 */
const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
  withCredentials: true,
  xsrfCookieName: 'csrftoken',
  xsrfHeaderName: 'X-CSRFToken',
  headers: { Accept: 'application/json' },
  timeout: 15000,
})

const UNSAFE_METHODS = new Set(['post', 'put', 'patch', 'delete'])

function readCookie(name) {
  if (typeof document === 'undefined' || !document.cookie) return null
  const match = document.cookie
    .split(';')
    .map((part) => part.trim())
    .find((part) => part.startsWith(`${name}=`))
  return match ? decodeURIComponent(match.slice(name.length + 1)) : null
}

api.interceptors.request.use((config) => {
  const method = (config.method || 'get').toLowerCase()
  if (UNSAFE_METHODS.has(method)) {
    const csrfToken = readCookie('csrftoken')
    if (csrfToken) {
      config.headers = config.headers || {}
      if (!config.headers['X-CSRFToken']) {
        config.headers['X-CSRFToken'] = csrfToken
      }
    }
  }
  return config
})

let passwordChangeRequiredHandler = null

export function setPasswordChangeRequiredHandler(handler) {
  passwordChangeRequiredHandler = handler
}

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error?.response?.status
    const code = error?.response?.data?.code
    if (status === 403 && code === 'password_change_required' && passwordChangeRequiredHandler) {
      passwordChangeRequiredHandler()
    }
    return Promise.reject(error)
  },
)

/** Fetch CSRF cookie before a state-changing request (e.g., login). */
export async function ensureCsrfCookie() {
  await api.get('/auth/csrf/')
}

export async function fetchHealth() {
  const { data } = await api.get('/health/')
  return data
}

/** Extract field-level validation errors from a DRF error response. */
export function getFieldErrors(error) {
  const data = error?.response?.data
  if (!data || typeof data !== 'object' || Array.isArray(data)) return {}
  const fields = {}
  Object.entries(data).forEach(([key, value]) => {
    if (key === 'detail' || key === 'code') return
    if (Array.isArray(value)) {
      fields[key] = value.map(String).join(' ')
    } else if (typeof value === 'string') {
      fields[key] = value
    }
  })
  return fields
}

/** Extract a concise, user-safe message from an Axios/DRF error. */
export function getApiErrorMessage(error, fallback = 'Something went wrong. Please try again.') {
  const data = error?.response?.data
  if (typeof data?.detail === 'string' && data.detail.trim()) {
    return data.detail
  }
  const fields = getFieldErrors(error)
  const firstEntry = Object.entries(fields)[0]
  if (firstEntry) {
    const [field, message] = firstEntry
    if (field === 'non_field_errors') return message
    return `${field.replaceAll('_', ' ')}: ${message}`
  }
  if (error?.message === 'Network Error') {
    return 'Unable to reach the server. Check your connection and try again.'
  }
  return fallback
}

function parseFilenameFromHeader(disposition, fallbackFilename) {
  if (!disposition) return fallbackFilename
  const utf8Match = disposition.match(/filename\*=UTF-8''([^;]+)/i)
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1])
    } catch {
      return fallbackFilename
    }
  }
  const plainMatch = disposition.match(/filename="?([^";]+)"?/i)
  return plainMatch?.[1] || fallbackFilename
}

/** Stream a privately stored document through the authenticated API endpoint. */
export async function downloadProtectedDocument(documentId, fallbackFilename = 'document.pdf') {
  const response = await api.get(`/documents/${documentId}/download/`, {
    responseType: 'blob',
  })
  const filename = parseFilenameFromHeader(
    response.headers?.['content-disposition'],
    fallbackFilename,
  )
  const blobUrl = window.URL.createObjectURL(response.data)
  const link = document.createElement('a')
  link.href = blobUrl
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.URL.revokeObjectURL(blobUrl)
  return filename
}

/** Clean empty values from query param objects before sending to DRF. */
export function cleanParams(params = {}) {
  const out = {}
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && String(value).trim() !== '') {
      out[key] = value
    }
  })
  return out
}

/**
 * Fetch all pages of a DRF paginated list endpoint up to `maxPages`.
 * Used for dropdown selectors and honest CSV reporting exports.
 */
export async function fetchAllPages(path, params = {}, { pageSize = 100, maxPages = 20 } = {}) {
  const results = []
  let page = 1
  let totalCount = 0
  let truncated = false

  while (page <= maxPages) {
    const { data } = await api.get(path, {
      params: { ...cleanParams(params), page, page_size: pageSize },
    })
    const batch = Array.isArray(data) ? data : data?.results || []
    results.push(...batch)
    totalCount = typeof data?.count === 'number' ? data.count : results.length
    if (Array.isArray(data) || !data?.next) {
      break
    }
    if (page === maxPages) {
      truncated = true
    }
    page += 1
  }

  return { results, count: totalCount, truncated }
}

export default api
