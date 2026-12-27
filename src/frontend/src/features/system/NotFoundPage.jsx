import { Link } from 'react-router-dom'

export default function NotFoundPage() {
  return (
    <section className="py-5 text-center" aria-labelledby="not-found-heading">
      <p className="eyebrow mb-2">404</p>
      <h1 id="not-found-heading" className="h3 mb-3">
        Page not found
      </h1>
      <p className="text-secondary mb-4">
        The page you requested does not exist or is no longer available.
      </p>
      <Link to="/" className="btn btn-primary">
        Return to home
      </Link>
    </section>
  )
}
