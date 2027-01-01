import MetricsGrid from './MetricsGrid.jsx'
import PlacementsSnapshot from './PlacementsSnapshot.jsx'

export default function AdvisorDashboard({ metrics, placements }) {
  return (
    <>
      <MetricsGrid metrics={metrics} />
      <PlacementsSnapshot placements={placements} heading="Your scoped placements" />
    </>
  )
}
