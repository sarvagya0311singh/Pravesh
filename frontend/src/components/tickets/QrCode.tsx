import { encode } from 'uqr'
import { useMemo } from 'react'

/**
 * A QR code drawn as one SVG path, black on white with a 4-module quiet zone, so phone
 * cameras and door scanners read it even in a dark venue. Rendered in the browser from the
 * signed token (D-049); the token never leaves the page.
 */
export function QrCode({ value, label }: { value: string; label: string }) {
  const { size, path } = useMemo(() => {
    const qr = encode(value, { ecc: 'M', border: 4 })
    let d = ''
    qr.data.forEach((row, y) =>
      row.forEach((dark, x) => {
        if (dark) d += `M${x} ${y}h1v1h-1z`
      }),
    )
    return { size: qr.size, path: d }
  }, [value])

  return (
    <svg
      role="img"
      aria-label={label}
      viewBox={`0 0 ${size} ${size}`}
      shapeRendering="crispEdges"
      className="block aspect-square w-full"
    >
      <rect width={size} height={size} fill="var(--pv-qr-paper)" />
      <path d={path} fill="var(--pv-qr-ink)" />
    </svg>
  )
}
