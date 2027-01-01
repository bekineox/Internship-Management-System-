import MetricsGrid from './MetricsGrid.jsx'
import PlacementsSnapshot from './PlacementsSnapshot.jsx'

export default function UilAdminDashboard({ metrics, placements }) {
  return (
    <>
      <MetricsGrid metrics={metrics} />
      <PlacementsSnapshot placements={placements} heading="Active official placements snapshot" />
    </>
  )
}
