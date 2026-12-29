import api, { ensureCsrfCookie } from './api.js'

export async function fetchCurrentUser() {
  const { data } = await api.get('/auth/me/')
  return data
}

export async function loginWithSession(username, password) {
  await ensureCsrfCookie()
  const { data } = await api.post('/auth/login/', { username, password })
  return data
}

export async function logoutSession() {
  await ensureCsrfCookie()
  await api.post('/auth/logout/')
}

export async function changeOwnPassword(currentPassword, newPassword) {
  await ensureCsrfCookie()
  const { data } = await api.post('/auth/change-password/', {
    current_password: currentPassword,
    new_password: newPassword,
  })
  return data
}
