import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { useAuth } from '../../auth/useAuth.js'
import {
  EmptyState,
  ErrorAlert,
  LoadingState,
  PageHeader,
  Pagination,
  StatusBadge,
  SuccessAlert,
} from '../../components/UiPrimitives.jsx'
import { getApiErrorMessage } from '../../services/api.js'
import {
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from '../../services/imsApi.js'
import { NOTIFICATION_CATEGORIES, resolveNotificationLink } from '../../utils/constants.js'
import { formatDateTime, humanizeCode } from '../../utils/format.js'

export default function NotificationsPage() {
  const { setUnreadCount } = useAuth()
  const [items, setItems] = useState([])
  const [count, setCount] = useState(0)
  const [page, setPage] = useState(1)
  const [hasNext, setHasNext] = useState(false)
  const [hasPrev, setHasPrev] = useState(false)
  const [isReadFilter, setIsReadFilter] = useState('')
  const [categoryFilter, setCategoryFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [busyId, setBusyId] = useState(null)
  const [markingAll, setMarkingAll] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)

  const syncUnreadBadge = useCallback(async () => {
    try {
      const data = await listNotifications({ is_read: false, page_size: 1 })
      setUnreadCount(data.count || 0)
    } catch {
      // Non-critical badge update.
    }
  }, [setUnreadCount])

  const loadItems = useCallback(() => {
    setLoading(true)
    setRefreshKey((k) => k + 1)
  }, [])

  useEffect(() => {
    let active = true
    listNotifications({
      page,
      is_read: isReadFilter,
      category: categoryFilter,
    })
      .then((data) => {
        if (!active) return
        setError('')
        setItems(data.results || [])
        setCount(data.count || 0)
        setHasNext(Boolean(data.next))
        setHasPrev(Boolean(data.previous))
      })
      .catch((err) => {
        if (active) setError(getApiErrorMessage(err, 'Unable to load notifications.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [page, isReadFilter, categoryFilter, refreshKey])

  const handleMarkRead = async (notification) => {
    setBusyId(notification.id)
    setError('')
    setNotice('')
    try {
      await markNotificationRead(notification.id)
      await Promise.all([loadItems(), syncUnreadBadge()])
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to mark notification as read.'))
    } finally {
      setBusyId(null)
    }
  }

  const handleMarkAllRead = async () => {
    setMarkingAll(true)
    setError('')
    setNotice('')
    try {
      const res = await markAllNotificationsRead()
      setNotice(`Marked ${res.updated ?? 0} notification(s) as read.`)
      await Promise.all([loadItems(), syncUnreadBadge()])
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to mark all notifications as read.'))
    } finally {
      setMarkingAll(false)
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="Inbox"
        title="Notifications"
        subtitle="In-app workflow alerts for placements, logbooks, attendance, evaluations, reports, defenses, grades, and certificates."
        actions={
          <button
            type="button"
            className="btn btn-outline-primary btn-sm"
            onClick={handleMarkAllRead}
            disabled={markingAll}
          >
            {markingAll ? 'Updating…' : 'Mark all read'}
          </button>
        }
      />

      <div className="card shadow-sm mb-3">
        <div className="card-body py-3">
          <div className="row g-2 align-items-end">
            <div className="col-sm-4 col-md-3">
              <label htmlFor="notif-read-filter" className="form-label small mb-1">
                Read status
              </label>
              <select
                id="notif-read-filter"
                className="form-select form-select-sm"
                value={isReadFilter}
                onChange={(e) => {
                  setIsReadFilter(e.target.value)
                  setPage(1)
                }}
              >
                <option value="">All</option>
                <option value="false">Unread only</option>
                <option value="true">Read only</option>
              </select>
            </div>
            <div className="col-sm-5 col-md-4">
              <label htmlFor="notif-category-filter" className="form-label small mb-1">
                Category
              </label>
              <select
                id="notif-category-filter"
                className="form-select form-select-sm"
                value={categoryFilter}
                onChange={(e) => {
                  setCategoryFilter(e.target.value)
                  setPage(1)
                }}
              >
                <option value="">All categories</option>
                {NOTIFICATION_CATEGORIES.map((category) => (
                  <option key={category} value={category}>
                    {humanizeCode(category)}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>
      </div>

      <ErrorAlert message={error} onRetry={loadItems} onDismiss={() => setError('')} />
      <SuccessAlert message={notice} onDismiss={() => setNotice('')} />

      {loading ? (
        <LoadingState label="Loading notifications…" />
      ) : items.length === 0 ? (
        <EmptyState
          title="No notifications match these filters"
          description="New workflow events appear here automatically."
        />
      ) : (
        <div className="list-group shadow-sm">
          {items.map((item) => (
            <div
              key={item.id}
              className={`list-group-item p-3 ${
                item.is_read ? '' : 'notification-item--unread'
              }`}
            >
              <div className="d-flex flex-wrap justify-content-between align-items-start gap-2">
                <div className="flex-grow-1">
                  <div className="d-flex flex-wrap align-items-center gap-2 mb-1">
                    <StatusBadge
                      tone={item.is_read ? 'neutral' : 'info'}
                      label={humanizeCode(item.category)}
                    />
                    {!item.is_read && (
                      <span className="badge text-bg-success rounded-pill">Unread</span>
                    )}
                    <span className="small text-secondary">{formatDateTime(item.created_at)}</span>
                  </div>
                  <h2 className="h6 mb-1">{item.title}</h2>
                  <p className="small mb-2">{item.message}</p>
                  <div className="d-flex flex-wrap gap-2">
                    <Link
                      to={resolveNotificationLink(item)}
                      className="btn btn-outline-primary btn-sm"
                    >
                      Open related section
                    </Link>
                    {!item.is_read && (
                      <button
                        type="button"
                        className="btn btn-outline-secondary btn-sm"
                        onClick={() => handleMarkRead(item)}
                        disabled={busyId === item.id}
                      >
                        {busyId === item.id ? 'Saving…' : 'Mark read'}
                      </button>
                    )}
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      <Pagination
        page={page}
        count={count}
        hasNext={hasNext}
        hasPrev={hasPrev}
        onPageChange={setPage}
      />
    </div>
  )
}
