import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import NotificationsPage from './NotificationsPage.jsx'
import * as imsApi from '../../services/imsApi.js'
import { renderWithAuth, USERS } from '../../test/testUtils.jsx'

vi.mock('../../services/imsApi.js', () => ({
  listNotifications: vi.fn(),
  markNotificationRead: vi.fn(),
  markAllNotificationsRead: vi.fn(),
}))

describe('NotificationsPage', () => {
  it('renders notifications with mapped links and marks one or all read', async () => {
    imsApi.listNotifications.mockResolvedValue({
      count: 1,
      next: null,
      previous: null,
      results: [
        {
          id: 90,
          category: 'DEFENSE',
          title: 'Defense scheduled',
          message: 'Your defense is set for 2027-02-02.',
          link: '',
          is_read: false,
          created_at: '2027-01-20T09:00:00Z',
        },
      ],
    })
    imsApi.markNotificationRead.mockResolvedValue({ id: 90, is_read: true })
    imsApi.markAllNotificationsRead.mockResolvedValue({ updated: 1 })

    const { authValue } = renderWithAuth(<NotificationsPage />, {
      user: USERS.student,
      route: '/notifications',
    })

    expect(await screen.findByText('Defense scheduled')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open related section' })).toHaveAttribute(
      'href',
      '/defenses',
    )

    await userEvent.click(screen.getByRole('button', { name: 'Mark read' }))
    expect(imsApi.markNotificationRead).toHaveBeenCalledWith(90)

    await userEvent.click(screen.getByRole('button', { name: 'Mark all read' }))
    expect(imsApi.markAllNotificationsRead).toHaveBeenCalledTimes(1)
    expect(await screen.findByText('Marked 1 notification(s) as read.')).toBeInTheDocument()
    expect(authValue.setUnreadCount).toHaveBeenCalled()
  })
})
