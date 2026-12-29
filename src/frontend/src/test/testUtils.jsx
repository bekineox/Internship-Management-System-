import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { vi } from 'vitest'

import { AuthContext } from '../auth/authContext.js'

export const USERS = {
  student: {
    id: 1,
    username: 'student1',
    full_name: 'Abebe Kebede',
    role: 'STUDENT',
    must_change_password: false,
    profile: { kind: 'student', id: 10, department_name: 'Computer Science' },
  },
  coordinator: {
    id: 2,
    username: 'coord1',
    full_name: 'Dr. Tigist Alemu',
    role: 'COORDINATOR',
    must_change_password: false,
    profile: { kind: 'coordinator', id: 20, department_name: 'Computer Science' },
  },
  advisor: {
    id: 3,
    username: 'adv1',
    full_name: 'Mr. Dawit Bekele',
    role: 'ADVISOR',
    must_change_password: false,
    profile: { kind: 'advisor', id: 30, department_name: 'Computer Science' },
  },
  supervisor: {
    id: 4,
    username: 'sup1',
    full_name: 'Ms. Sara Tesfaye',
    role: 'SUPERVISOR',
    must_change_password: false,
    profile: { kind: 'supervisor', id: 40, company_name: 'Blue Nile Tech' },
  },
  uil: {
    id: 5,
    username: 'uil1',
    full_name: 'UIL Director',
    role: 'UIL_ADMIN',
    must_change_password: false,
    profile: null,
  },
}

export function makePlacement(overrides = {}) {
  return {
    id: 101,
    application: 55,
    status: 'OFFICIAL',
    start_date: '2026-10-01',
    end_date: '2027-01-31',
    report_deadline: '2027-01-25',
    absence_failure_triggered: false,
    student: {
      id: 10,
      student_number: 'AMU/1001/15',
      full_name: 'Abebe Kebede',
      department: { id: 1, name: 'Computer Science', code: 'CS' },
      program: { id: 1, name: 'BSc CS', code: 'BSC-CS' },
    },
    position: {
      id: 7,
      title: 'Backend Intern',
      company: { id: 2, name: 'Blue Nile Tech', is_active: true },
    },
    advisor: {
      id: 1,
      advisor: 30,
      advisor_name: 'Mr. Dawit Bekele',
      advisor_department: 'Computer Science',
      is_active: true,
    },
    ...overrides,
  }
}

export function renderWithAuth(ui, { user = USERS.student, route = '/', authOverrides = {} } = {}) {
  const authValue = {
    user,
    loading: false,
    isAuthenticated: Boolean(user),
    unreadCount: 0,
    setUnreadCount: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
    refreshUser: vi.fn(),
    refreshUnreadCount: vi.fn(),
    changePassword: vi.fn(),
    ...authOverrides,
  }

  return {
    authValue,
    ...render(
      <MemoryRouter initialEntries={[route]}>
        <AuthContext.Provider value={authValue}>{ui}</AuthContext.Provider>
      </MemoryRouter>,
    ),
  }
}
