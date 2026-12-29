import api, { cleanParams } from './api.js'

// Users & master references --------------------------------------------------

export async function listUsers(params = {}) {
  const { data } = await api.get('/users/', { params: cleanParams(params) })
  return data
}

export async function listStudents(params = {}) {
  const { data } = await api.get('/students/', { params: cleanParams(params) })
  return data
}

export async function listApplications(params = {}) {
  const { data } = await api.get('/applications/', { params: cleanParams(params) })
  return data
}

export async function listPositions(params = {}) {
  const { data } = await api.get('/positions/', { params: cleanParams(params) })
  return data
}

// Placements & advisor assignments (M4–M7) -----------------------------------

export async function listPlacements(params = {}) {
  const { data } = await api.get('/placements/', { params: cleanParams(params) })
  return data
}

export async function getPlacement(placementId) {
  const { data } = await api.get(`/placements/${placementId}/`)
  return data
}

export async function getAdvisorAssignments(placementId, params = {}) {
  const { data } = await api.get(`/placements/${placementId}/advisor-assignments/`, {
    params: cleanParams(params),
  })
  return data
}

export async function assignAdvisor(placementId, payload) {
  const { data } = await api.post(`/placements/${placementId}/advisor/`, payload)
  return data
}

export async function setReportDeadline(placementId, reportDeadline) {
  const { data } = await api.patch(`/placements/${placementId}/report-deadline/`, {
    report_deadline: reportDeadline,
  })
  return data
}

export async function endorsePlacement(placementId) {
  const { data } = await api.post(`/placements/${placementId}/endorse/`)
  return data
}

export async function cancelPlacement(placementId, reason) {
  const { data } = await api.post(`/placements/${placementId}/cancel/`, { reason })
  return data
}

// Logbooks & attendance (M5) -------------------------------------------------

export async function listLogEntries(params = {}) {
  const { data } = await api.get('/log-entries/', { params: cleanParams(params) })
  return data
}

export async function createLogEntry(payload) {
  const { data } = await api.post('/log-entries/', payload)
  return data
}

export async function updateLogEntry(entryId, payload) {
  const { data } = await api.patch(`/log-entries/${entryId}/`, payload)
  return data
}

export async function addLogEntryFeedback(entryId, comment) {
  const { data } = await api.post(`/log-entries/${entryId}/feedback/`, { comment })
  return data
}

export async function listAttendance(params = {}) {
  const { data } = await api.get('/attendance/', { params: cleanParams(params) })
  return data
}

export async function createAttendance(payload) {
  const { data } = await api.post('/attendance/', payload)
  return data
}

export async function updateAttendance(attendanceId, payload) {
  const { data } = await api.patch(`/attendance/${attendanceId}/`, payload)
  return data
}

export async function classifyAttendance(attendanceId, payload) {
  const { data } = await api.post(`/attendance/${attendanceId}/classify/`, payload)
  return data
}

export async function getSupervisorLogSummary(params = {}) {
  const { data } = await api.get('/supervisor/log-summary/', { params: cleanParams(params) })
  return data
}

// Evaluations & criteria (M5–M6) ---------------------------------------------

export async function listMidtermEvaluations(params = {}) {
  const { data } = await api.get('/midterm-evaluations/', { params: cleanParams(params) })
  return data
}

export async function createMidtermEvaluation(payload) {
  const { data } = await api.post('/midterm-evaluations/', payload)
  return data
}

export async function listEvaluationCriteria(params = {}) {
  const { data } = await api.get('/evaluation-criteria/', { params: cleanParams(params) })
  return data
}

export async function createEvaluationCriterion(payload) {
  const { data } = await api.post('/evaluation-criteria/', payload)
  return data
}

export async function updateEvaluationCriterion(criterionId, payload) {
  const { data } = await api.patch(`/evaluation-criteria/${criterionId}/`, payload)
  return data
}

export async function listSupervisorEvaluations(params = {}) {
  const { data } = await api.get('/supervisor-evaluations/', { params: cleanParams(params) })
  return data
}

export async function getSupervisorEvaluation(evaluationId) {
  const { data } = await api.get(`/supervisor-evaluations/${evaluationId}/`)
  return data
}

export async function createSupervisorEvaluation(payload) {
  const { data } = await api.post('/supervisor-evaluations/', payload)
  return data
}

export async function updateSupervisorEvaluation(evaluationId, payload) {
  const { data } = await api.patch(`/supervisor-evaluations/${evaluationId}/`, payload)
  return data
}

export async function submitSupervisorEvaluation(evaluationId) {
  const { data } = await api.post(`/supervisor-evaluations/${evaluationId}/submit/`)
  return data
}

// Final reports (M6) ---------------------------------------------------------

export async function listFinalReports(params = {}) {
  const { data } = await api.get('/final-reports/', { params: cleanParams(params) })
  return data
}

export async function uploadFinalReport(placementId, file) {
  const formData = new FormData()
  formData.append('file', file)
  const { data } = await api.post(`/placements/${placementId}/final-report/`, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

export async function acknowledgeLateReport(reportId, note = '') {
  const { data } = await api.post(`/final-reports/${reportId}/acknowledge-late/`, { note })
  return data
}

// Defenses (M7) --------------------------------------------------------------

export async function listDefenses(params = {}) {
  const { data } = await api.get('/defenses/', { params: cleanParams(params) })
  return data
}

export async function scheduleDefense(placementId, payload) {
  const { data } = await api.post(`/placements/${placementId}/defenses/`, payload)
  return data
}

export async function completeDefense(defenseId, payload) {
  const { data } = await api.post(`/defenses/${defenseId}/complete/`, payload)
  return data
}

export async function cancelDefense(defenseId, reason = '') {
  const { data } = await api.post(`/defenses/${defenseId}/cancel/`, { reason })
  return data
}

// Final grading & certificates (M7) ------------------------------------------

export async function listFinalGrades(params = {}) {
  const { data } = await api.get('/final-grades/', { params: cleanParams(params) })
  return data
}

export async function getFinalGrade(placementId) {
  const { data } = await api.get(`/final-grades/${placementId}/`)
  return data
}

export async function enterProvisionalGrade(placementId, payload) {
  const { data } = await api.post(`/placements/${placementId}/final-grade/provisional/`, payload)
  return data
}

export async function proposeFinalGrade(placementId, payload) {
  const { data } = await api.post(`/placements/${placementId}/final-grade/propose/`, payload)
  return data
}

export async function finalizeGrade(placementId) {
  const { data } = await api.post(`/placements/${placementId}/final-grade/finalize/`)
  return data
}

// Company change requests (M7) -----------------------------------------------

export async function listChangeRequests(params = {}) {
  const { data } = await api.get('/change-requests/', { params: cleanParams(params) })
  return data
}

export async function submitChangeRequest(placementId, { requestedPosition, reason, file }) {
  const formData = new FormData()
  formData.append('requested_position', String(requestedPosition))
  formData.append('reason', reason)
  formData.append('file', file)
  const { data } = await api.post(`/placements/${placementId}/change-requests/`, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

export async function decideChangeRequestCoordinator(requestId, payload) {
  const { data } = await api.post(`/change-requests/${requestId}/coordinator-decision/`, payload)
  return data
}

export async function decideChangeRequestUil(requestId, payload) {
  const { data } = await api.post(`/change-requests/${requestId}/uil-decision/`, payload)
  return data
}

export async function withdrawChangeRequest(requestId) {
  const { data } = await api.post(`/change-requests/${requestId}/withdraw/`)
  return data
}

// Notifications --------------------------------------------------------------

export async function listNotifications(params = {}) {
  const { data } = await api.get('/notifications/', { params: cleanParams(params) })
  return data
}

export async function markNotificationRead(notificationId) {
  const { data } = await api.post(`/notifications/${notificationId}/read/`)
  return data
}

export async function markAllNotificationsRead() {
  const { data } = await api.post('/notifications/read-all/')
  return data
}
