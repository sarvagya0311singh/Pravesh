import { useEffect } from 'react'

/** Set the browser tab title ("Sufi Nights at the Fort · Pravesh"), D-031. */
export function useDocumentTitle(title: string | null | undefined) {
  useEffect(() => {
    document.title = title ? `${title} · Pravesh` : 'Pravesh'
  }, [title])
}
