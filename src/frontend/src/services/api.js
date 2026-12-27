import axios from 'axios'

/**
 * Shared Axios instance.
 *
 * - `withCredentials` lets the browser attach the HttpOnly Django session cookie.
 * - `xsrfCookieName` / `xsrfHeaderName` make Axios echo Django's `csrftoken` cookie in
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

/** Fetch CSRF cookie before a state-changing request (e.g., login). Used from Milestone 2. */
export async function ensureCsrfCookie() {
  await api.get('/auth/csrf/')
}

export async function fetchHealth() {
  const { data } = await api.get('/health/')
  return data
}

export default api
