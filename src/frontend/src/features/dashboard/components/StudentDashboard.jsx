import MetricsGrid from './MetricsGrid.jsx'
import PlacementsSnapshot from './PlacementsSnapshot.jsx'
import StudentProgressCard from './StudentProgressCard.jsx'

export default function StudentDashboard({ metrics, placements, studentHighlights }) {
  return (
    <>
      <MetricsGrid metrics={metrics} />
      <StudentProgressCard highlights={studentHighlights} />
      <PlacementsSnapshot placements={placements} heading="Your scoped placements" />
    </>
  )
}
