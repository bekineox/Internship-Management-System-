import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { AuthContext } from './authContext.js'
import { setPasswordChangeRequiredHandler } from '../services/api.js'
import {
  changeOwnPassword,
  fetchCurrentUser,
  loginWithSession,
  logoutSession,
} from '../services/authService.js'
import { listNotifications } from '../services/imsApi.js'

export function AuthProvider({ children }) {
  const navigate = useNavigate()
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [unreadCount, setUnreadCount] = useState(0)

  const refreshUnreadCount = useCallback(async (activeUser) => {
    const target = activeUser
    if (!target || target.must_change_password) {
      setUnreadCount(0)
      return
    }
    try {
      const data = await listNotifications({ is_read: false, page_size: 1 })
      setUnreadCount(typeof data?.count === 'number' ? data.count : 0)
    } catch {
      // Keep UI usable even if the badge count request transiently fails.
    }
  }, [])

  const refreshUser = useCallback(async () => {
    try {
      const current = await fetchCurrentUser()
      setUser(current)
      await refreshUnreadCount(current)
      return current
    } catch (error) {
      const status = error?.response?.status
      if (status === 401 || status === 403) {
        setUser(null)
        setUnreadCount(0)
        return null
      }
      setUser(null)
      setUnreadCount(0)
      return null
    }
  }, [refreshUnreadCount])

  useEffect(() => {
    let mounted = true
    fetchCurrentUser()
      .then((current) => {
        if (!mounted) return
        setUser(current)
        refreshUnreadCount(current)
      })
      .catch(() => {
        if (!mounted) return
        setUser(null)
        setUnreadCount(0)
      })
      .finally(() => {
        if (mounted) setLoading(false)
      })
    return () => {
      mounted = false
    }
  }, [refreshUnreadCount])

  useEffect(() => {
    setPasswordChangeRequiredHandler(() => {
      setUser((prev) => (prev ? { ...prev, must_change_password: true } : prev))
      navigate('/change-password', { replace: true })
    })
    return () => setPasswordChangeRequiredHandler(null)
  }, [navigate])

  const login = useCallback(
    async (username, password) => {
      const signedIn = await loginWithSession(username, password)
      setUser(signedIn)
      await refreshUnreadCount(signedIn)
      return signedIn
    },
    [refreshUnreadCount],
  )

  const logout = useCallback(async () => {
    try {
      await logoutSession()
    } finally {
      setUser(null)
      setUnreadCount(0)
    }
  }, [])

  const changePassword = useCallback(
    async (currentPassword, newPassword) => {
      const result = await changeOwnPassword(currentPassword, newPassword)
      await refreshUser()
      return result
    },
    [refreshUser],
  )

  const value = useMemo(
    () => ({
      user,
      loading,
      isAuthenticated: Boolean(user),
      unreadCount,
      setUnreadCount,
      login,
      logout,
      refreshUser,
      refreshUnreadCount: () => refreshUnreadCount(user),
      changePassword,
    }),
    [user, loading, unreadCount, login, logout, refreshUser, refreshUnreadCount, changePassword],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
