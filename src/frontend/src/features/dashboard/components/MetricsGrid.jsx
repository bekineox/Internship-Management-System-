import { StatCard } from '../../../components/index.js'

export default function MetricsGrid({ metrics }) {
  return (
    <section className="row g-3 mb-4" aria-label="Key metrics">
      {metrics.map((metric) => (
        <div key={metric.label} className="col-6 col-md-4 col-xl-3">
          <StatCard {...metric} />
        </div>
      ))}
    </section>
  )
}
