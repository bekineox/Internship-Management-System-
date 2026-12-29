export const ROLES = {
  STUDENT: 'STUDENT',
  COORDINATOR: 'COORDINATOR',
  UIL_ADMIN: 'UIL_ADMIN',
  ADVISOR: 'ADVISOR',
  SUPERVISOR: 'SUPERVISOR',
}

export const ROLE_LABELS = {
  STUDENT: 'Student',
  COORDINATOR: 'Coordinator',
  UIL_ADMIN: 'UIL Admin',
  ADVISOR: 'Advisor',
  SUPERVISOR: 'Company Supervisor',
}

export const ALL_ROLES = Object.values(ROLES)

export const NON_SUPERVISOR_ROLES = [
  ROLES.STUDENT,
  ROLES.COORDINATOR,
  ROLES.UIL_ADMIN,
  ROLES.ADVISOR,
]

export const STAFF_ROLES = [
  ROLES.COORDINATOR,
  ROLES.UIL_ADMIN,
  ROLES.ADVISOR,
  ROLES.SUPERVISOR,
]

export const STATUS_TONES = {
  // Placements
  OFFICIAL: 'ok',
  COMPLETED: 'info',
  PENDING_ENDORSEMENT: 'warn',
  CANCELLED: 'danger',
  // Attendance
  PRESENT: 'ok',
  ABSENT_EXCUSED: 'warn',
  ABSENT_UNEXCUSED: 'danger',
  // Evaluations
  DRAFT: 'neutral',
  SUBMITTED: 'ok',
  // Defenses
  SCHEDULED: 'info',
  PASSED: 'ok',
  FAILED: 'danger',
  // Grades
  PROVISIONAL: 'warn',
  PROPOSED: 'info',
  FINALIZED: 'ok',
  // Change requests
  PENDING: 'warn',
  AWAITING_UIL: 'info',
  APPROVED: 'ok',
  REJECTED: 'danger',
  WITHDRAWN: 'neutral',
  // General
  ACTIVE: 'ok',
  RETIRED: 'neutral',
  ELIGIBLE: 'ok',
  INELIGIBLE: 'danger',
}

export const NOTIFICATION_CATEGORIES = [
  'APPLICATION',
  'PLACEMENT',
  'LOGBOOK',
  'ATTENDANCE',
  'EVALUATION',
  'REPORT',
  'DEFENSE',
  'GRADE',
  'CERTIFICATE',
  'ACCOUNT',
  'ELIGIBILITY',
]

export const CATEGORY_ROUTES = {
  PLACEMENT: '/placements',
  LOGBOOK: '/logbooks?tab=entries',
  ATTENDANCE: '/logbooks?tab=attendance',
  EVALUATION: '/evaluations',
  REPORT: '/reports',
  DEFENSE: '/defenses',
  GRADE: '/grades',
  CERTIFICATE: '/grades',
  APPLICATION: '/dashboard',
  ACCOUNT: '/dashboard',
  ELIGIBILITY: '/dashboard',
}

/** Accept only relative in-app paths for notification links (prevents open redirects). */
export function resolveNotificationLink(notification) {
  const raw = notification?.link
  if (typeof raw === 'string' && raw.startsWith('/') && !raw.startsWith('//')) {
    return raw
  }
  return CATEGORY_ROUTES[notification?.category] || '/notifications'
}
