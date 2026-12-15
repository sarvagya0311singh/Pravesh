import { Link } from 'react-router'

/** The Pravesh name as a home link (Playfair, quiet: the poster stays the loud element). */
export function Wordmark() {
  return (
    <Link
      to="/"
      className="inline-flex min-h-11 items-center font-display text-xl font-bold text-foreground"
    >
      Pravesh
    </Link>
  )
}
