import { useEffect, useState, type ReactNode } from 'react'
import { Search } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'

import { FilterChip } from '@/components/buyer/Chip'
import { EventCard } from '@/components/buyer/EventCard'
import { SiteHeader } from '@/components/buyer/SiteHeader'
import { Button } from '@/components/ui/button'
import { useCatalogue, useCatalogueFilters } from '@/hooks/useCatalogue'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import type { CatalogueQuery } from '@/lib/catalogue'
import { dateRange, parseWhen, WHEN_LABEL, type When } from '@/lib/dateRanges'
import { CATEGORY_LABEL, type Category } from '@/lib/events'

const SEARCH_DELAY_MS = 300

function ChipRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div
      role="group"
      aria-label={label}
      className="relative -mx-5 flex [scrollbar-width:none] gap-2 overflow-x-auto px-5 lg:mx-0 lg:flex-wrap lg:px-0"
    >
      {children}
    </div>
  )
}

/** Static placeholders while the first page loads (no shimmer: DESIGN.md motion rules). */
function Placeholders() {
  return (
    <>
      <p role="status" className="sr-only">
        Loading events…
      </p>
      <ul aria-hidden className="grid grid-cols-1 gap-10 md:grid-cols-2 lg:grid-cols-3">
        {[0, 1, 2].map((i) => (
          <li key={i}>
            <div className="aspect-[16/9] rounded-lg bg-card" />
            <div className="mt-3 flex gap-3">
              <div className="h-[86px] w-16 rounded-lg bg-card" />
              <div className="flex-1 pt-1">
                <div className="h-6 w-3/4 rounded-xs bg-card" />
                <div className="mt-3 h-4 w-1/2 rounded-xs bg-card" />
              </div>
            </div>
          </li>
        ))}
      </ul>
    </>
  )
}

/** `/`: what's on. Filters live in the URL so a filtered list can be shared. */
export function DiscoverPage() {
  useDocumentTitle("What's on")
  const [params, setParams] = useSearchParams()
  const city = params.get('city') ?? ''
  const category = (params.get('category') ?? '') as Category | ''
  const when = parseWhen(params.get('when'))
  const q = params.get('q') ?? ''
  const [search, setSearch] = useState(q)

  function update(key: string, value: string) {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        if (value) next.set(key, value)
        else next.delete(key)
        return next
      },
      { replace: true },
    )
  }

  // Search as people type, after a short pause.
  useEffect(() => {
    if (search.trim() === q) return
    const timer = window.setTimeout(() => update('q', search.trim()), SEARCH_DELAY_MS)
    return () => window.clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- update is stable enough here
  }, [search, q])

  const query: CatalogueQuery = {
    city: city || undefined,
    category: category || undefined,
    q: q || undefined,
    ...dateRange(when),
  }
  const catalogue = useCatalogue(query)
  const filters = useCatalogueFilters()
  const events = catalogue.data?.pages.flatMap((p) => p.items) ?? []
  const filtered = Boolean(city || category || q || when !== 'any')

  function clearAll() {
    setSearch('')
    setParams(new URLSearchParams(), { replace: true })
  }

  return (
    <div className="min-h-dvh">
      <SiteHeader />
      <main className="mx-auto max-w-[640px] px-5 pt-8 pb-16 lg:max-w-[1120px]">
        <h1 className="text-[28px] leading-[1.2] font-semibold">What's on</h1>
        <p className="mt-1 text-text-secondary">Concerts, comedy, theatre and more near you.</p>

        <div className="mt-6 flex flex-col gap-1">
          <label className="relative block">
            <span className="sr-only">Search events or venues</span>
            <Search
              aria-hidden
              className="pointer-events-none absolute top-1/2 left-4 size-5 -translate-y-1/2 text-muted-foreground"
            />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search events or venues"
              maxLength={100}
              className="bg-raised h-12 w-full rounded-lg border border-border pr-4 pl-12 text-base text-foreground transition-[border-color,box-shadow] duration-(--pv-color-duration) ease-out-snap outline-none placeholder:text-muted-foreground focus-visible:border-gold focus-visible:ring-3 focus-visible:ring-gold/30 lg:max-w-[420px]"
            />
          </label>

          <ChipRow label="City">
            <FilterChip selected={!city} onClick={() => update('city', '')}>
              All cities
            </FilterChip>
            {(filters.data?.cities ?? []).map((c) => (
              <FilterChip
                key={c}
                selected={city.toLowerCase() === c.toLowerCase()}
                onClick={() => update('city', c)}
              >
                {c}
              </FilterChip>
            ))}
          </ChipRow>
          <ChipRow label="Category">
            <FilterChip selected={!category} onClick={() => update('category', '')}>
              All categories
            </FilterChip>
            {(filters.data?.categories ?? []).map((c) => (
              <FilterChip key={c} selected={category === c} onClick={() => update('category', c)}>
                {CATEGORY_LABEL[c]}
              </FilterChip>
            ))}
          </ChipRow>
          <ChipRow label="Date">
            {(Object.keys(WHEN_LABEL) as When[]).map((w) => (
              <FilterChip
                key={w}
                selected={when === w}
                onClick={() => update('when', w === 'any' ? '' : w)}
              >
                {WHEN_LABEL[w]}
              </FilterChip>
            ))}
          </ChipRow>
        </div>

        <section aria-label="Events" className="mt-6">
          {catalogue.isPending ? (
            <Placeholders />
          ) : catalogue.isError && events.length === 0 ? (
            <div role="alert" className="rounded-lg border border-border bg-card p-6">
              <p className="font-semibold">We couldn't load events</p>
              <p className="mt-1 text-sm text-muted-foreground">
                Check your connection, then try again.
              </p>
              <Button className="mt-4" onClick={() => void catalogue.refetch()}>
                Try again
              </Button>
            </div>
          ) : events.length === 0 ? (
            <div className="rounded-lg border border-border bg-card p-6">
              {filtered ? (
                <>
                  <p className="font-semibold">No events match these filters</p>
                  <p className="mt-1 text-sm text-muted-foreground">
                    Try another city or date, or search for something else.
                  </p>
                  <Button variant="secondary" className="mt-4" onClick={clearAll}>
                    Clear filters
                  </Button>
                </>
              ) : (
                <>
                  <p className="font-semibold">No events on sale yet</p>
                  <p className="mt-1 text-sm text-muted-foreground">
                    New shows are added all the time. Check back soon.
                  </p>
                </>
              )}
            </div>
          ) : (
            <>
              <ul className="grid grid-cols-1 gap-10 md:grid-cols-2 lg:grid-cols-3">
                {events.map((event) => (
                  <EventCard key={event.slug} event={event} />
                ))}
              </ul>
              {catalogue.hasNextPage && (
                <div className="mt-10 flex justify-center">
                  <Button
                    variant="secondary"
                    size="lg"
                    disabled={catalogue.isFetchingNextPage}
                    onClick={() => void catalogue.fetchNextPage()}
                  >
                    {catalogue.isFetchingNextPage ? 'Loading…' : 'Show more events'}
                  </Button>
                </div>
              )}
            </>
          )}
        </section>

        <footer className="mt-16 border-t border-border pt-4">
          <Link
            to="/health"
            className="inline-flex min-h-11 items-center text-sm text-muted-foreground hover:text-foreground"
          >
            System status
          </Link>
        </footer>
      </main>
    </div>
  )
}
