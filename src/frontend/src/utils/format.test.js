import { describe, expect, it } from 'vitest'

import { resolveNotificationLink } from './constants.js'
import { csvEscape, toAddisIsoString } from './format.js'

describe('utility helpers', () => {
  it('neutralizes CSV formula injection characters', () => {
    expect(csvEscape('=SUM(A1:A2)')).toBe('"\'=SUM(A1:A2)"')
    expect(csvEscape('+123')).toBe('"\'+123"')
    expect(csvEscape('-cmd')).toBe('"\'-cmd"')
    expect(csvEscape('@calc')).toBe('"\'@calc"')
    expect(csvEscape('hello "world"')).toBe('"hello ""world"""')
  })

  it('formats datetime-local strings in Africa/Addis_Ababa (+03:00)', () => {
    expect(toAddisIsoString('2027-01-20T09:30')).toBe('2027-01-20T09:30:00+03:00')
    expect(toAddisIsoString('2027-01-20T09:30:00Z')).toBe('2027-01-20T09:30:00Z')
  })

  it('maps notification categories and blocks external open redirects', () => {
    expect(resolveNotificationLink({ category: 'DEFENSE', link: '' })).toBe('/defenses')
    expect(resolveNotificationLink({ category: 'GRADE', link: '' })).toBe('/grades')
    expect(resolveNotificationLink({ category: 'CERTIFICATE', link: '' })).toBe('/grades')
    expect(resolveNotificationLink({ category: 'PLACEMENT', link: 'https://evil.example' })).toBe(
      '/placements',
    )
    expect(resolveNotificationLink({ category: 'PLACEMENT', link: '//evil.example' })).toBe(
      '/placements',
    )
    expect(resolveNotificationLink({ category: 'DEFENSE', link: '/placements/12' })).toBe(
      '/placements/12',
    )
  })
})
