import MetricsGrid from './MetricsGrid.jsx'
import PlacementsSnapshot from './PlacementsSnapshot.jsx'

export default function CoordinatorDashboard({ metrics, placements }) {
  return (
    <>
      <MetricsGrid metrics={metrics} />
      <PlacementsSnapshot placements={placements} heading="Active official placements snapshot" />
    </>
  )
}
