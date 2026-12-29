import { useCallback, useEffect, useState } from 'react'

import { fetchAllPages } from '../services/api.js'

export function usePlacementOptions(params = {}, enabled = true) {
  const [placements, setPlacements] = useState([])
  const [loading, setLoading] = useState(Boolean(enabled))
  const [refreshKey, setRefreshKey] = useState(0)
  const statusFilter = params.status || ''

  const reload = useCallback(() => {
    if (enabled) setLoading(true)
    setRefreshKey((k) => k + 1)
  }, [enabled])

  useEffect(() => {
    if (!enabled) return undefined
    let active = true
    fetchAllPages('/placements/', {
      status: statusFilter || undefined,
    })
      .then(({ results }) => {
        if (active) setPlacements(results)
      })
      .catch(() => {
        if (active) setPlacements([])
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [enabled, statusFilter, refreshKey])

  return { placements, loading, reload }
}
