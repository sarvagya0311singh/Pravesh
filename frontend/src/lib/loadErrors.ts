/** True for the errors browsers raise when a lazily loaded page's file can't be fetched
 * (offline, or an old tab after a new version replaced the files). */
export function isLoadError(error: unknown): boolean {
  const message = error instanceof Error ? `${error.name} ${error.message}` : String(error)
  return /dynamically imported module|Importing a module script failed|error loading dynamically imported|Loading chunk|ChunkLoadError/i.test(
    message,
  )
}

/** What the error screen may show in development (never rendered in production). */
export function errorDetail(error: unknown): string {
  if (error instanceof Error) return error.stack ?? `${error.name}: ${error.message}`
  return String(error)
}
