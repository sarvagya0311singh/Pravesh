import { useEffect, useRef, useState } from 'react'
import { ArrowLeft, Share } from 'lucide-react'
import { useNavigate } from 'react-router'

import { Chip } from '@/components/buyer/Chip'
import { CATEGORY_LABEL, type Category } from '@/lib/events'
import { cn } from '@/lib/utils'

/** The one italic line in the marquee, by category (DESIGN.md "Poster italic"). */
const POSTER_LINE: Record<Category, string> = {
  concert: 'Live in concert',
  comedy: 'An evening of comedy',
  theatre: 'On stage',
  workshop: 'A hands-on workshop',
  sports: 'Live sport',
  festival: 'A festival',
  conference: 'A day of talks',
  other: 'Live',
}

/** A short title stays at the full poster size; longer ones step down to fit two lines. */
function titleSize(title: string): string {
  if (title.length <= 18) return 'text-[40px] md:text-[56px]'
  if (title.length <= 32) return 'text-[32px] md:text-[44px]'
  return 'text-[26px] md:text-[36px]'
}

/** The first sentence of the description, for the one-line tagline. */
function tagline(description: string): string {
  const first = description.split('\n').find((line) => line.trim()) ?? ''
  const sentence = /^.*?[.!?](?=\s|$)/.exec(first)?.[0] ?? first
  return sentence.trim()
}

const BULBS = 31 // 21 show on the 300px frame, all 31 on the wider desktop frame

/** A row of marquee bulbs centred on one border; odd and even bulbs twinkle in turn. */
function BulbRow({ edge }: { edge: 'top' | 'bottom' }) {
  return (
    <div
      aria-hidden
      className={cn(
        'absolute inset-x-[10px] flex justify-between',
        edge === 'top' ? '-top-[4.5px]' : '-bottom-[4.5px]',
      )}
    >
      {Array.from({ length: BULBS }, (_, i) => (
        <span
          key={i}
          className={cn(
            'size-[7px] animate-twinkle rounded-full bg-bulb shadow-[0_0_6px_1px_color-mix(in_srgb,var(--pv-bulb)_60%,transparent)]',
            i % 2 === 1 && '[animation-delay:calc(var(--pv-twinkle-duration)/-2)]',
            i >= 21 && 'max-md:hidden',
          )}
        />
      ))}
    </div>
  )
}

/** Two flat gold beams from the top corners toward the marquee (no gradients). */
function Spotlights() {
  return (
    <svg
      aria-hidden
      viewBox="0 0 390 316"
      preserveAspectRatio="none"
      className="absolute inset-0 size-full blur-[2px]"
    >
      <polygon points="0,0 64,0 236,250 152,262" className="fill-gold/8" />
      <polygon points="390,0 326,0 154,250 238,262" className="fill-gold/7" />
    </svg>
  )
}

/** The velvet curtain strip with its 3px gold stage edge. Fold lines are flat stripes. */
function Curtain() {
  return (
    <div
      aria-hidden
      className="absolute inset-x-0 bottom-0 h-[52px] border-t-[3px] border-gold bg-curtain bg-[repeating-linear-gradient(90deg,transparent_0_26px,color-mix(in_srgb,var(--pv-curtain),black_28%)_26px_34px)]"
    />
  )
}

const roundButton =
  'press grid size-11 place-items-center rounded-full border border-border bg-background/55 text-foreground hover:bg-background/80'

function ShareButton({ title, path }: { title: string; path: string }) {
  const [message, setMessage] = useState<string | null>(null)
  const timer = useRef<number | undefined>(undefined)
  useEffect(() => () => window.clearTimeout(timer.current), [])

  function flash(text: string) {
    setMessage(text)
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => setMessage(null), 2000)
  }

  async function share() {
    const url = new URL(path, window.location.origin).toString()
    if (typeof navigator.share === 'function') {
      try {
        await navigator.share({ title, url })
      } catch {
        // Closing the share sheet is not an error worth showing.
      }
      return
    }
    try {
      await navigator.clipboard.writeText(url)
      flash('Link copied')
    } catch {
      flash("Couldn't copy the link")
    }
  }

  return (
    <div className="relative">
      <button
        type="button"
        aria-label="Share event"
        className={roundButton}
        onClick={() => void share()}
      >
        <Share className="size-5" />
      </button>
      <p
        role="status"
        className={cn(
          'absolute top-full right-0 mt-2 rounded-full border border-border bg-card px-3 py-1 text-[13px] font-medium whitespace-nowrap text-foreground transition-opacity duration-150 ease-out-snap',
          message ? 'opacity-100' : 'pointer-events-none opacity-0',
        )}
      >
        {message}
      </p>
    </div>
  )
}

/**
 * The event hero (DESIGN.md "Event hero"): the marquee over the door, the one loud element.
 * With a cover image the photo fills the stage, darkened so the frame and title stay
 * readable; without one the drawn stage (spotlights) is used.
 */
export function EventHero({
  title,
  category,
  venueName,
  description,
  coverUrl,
  sharePath,
  className,
}: {
  title: string
  category: Category
  venueName: string
  description: string
  coverUrl: string | null
  sharePath: string
  className?: string
}) {
  const navigate = useNavigate()
  const line = tagline(description)

  function goBack() {
    // React Router keeps its own history index; with nothing behind us, go to Discover.
    const idx = (window.history.state as { idx?: number } | null)?.idx ?? 0
    if (idx > 0) void navigate(-1)
    else void navigate('/')
  }

  return (
    <section
      aria-label="Event poster"
      className={cn('relative overflow-hidden bg-hero pt-16 pb-[68px] lg:rounded-lg', className)}
    >
      {coverUrl ? (
        <>
          <img
            src={coverUrl}
            alt=""
            className="absolute inset-0 size-full object-cover"
            decoding="async"
          />
          <div aria-hidden className="absolute inset-0 bg-background/60" />
        </>
      ) : (
        <Spotlights />
      )}
      <Curtain />

      {/* The marquee repeats the title and venue shown below it, so screen readers skip it. */}
      <div
        aria-hidden
        className="relative mx-auto w-[300px] rounded-sm border-2 border-gold bg-background/70 px-5 py-6 text-center md:w-[440px]"
      >
        <BulbRow edge="top" />
        {venueName && (
          <p className="text-xs leading-[1.35] font-medium text-text-secondary">
            {venueName} presents
          </p>
        )}
        <p className="mt-1 font-display text-lg leading-[1.3] font-medium text-foreground italic">
          {POSTER_LINE[category]}
        </p>
        <p
          className={cn(
            'mt-2 line-clamp-2 font-display leading-[1.05] font-bold tracking-[-0.01em] text-balance text-bulb [text-shadow:0_0_18px_color-mix(in_srgb,var(--pv-bulb)_35%,transparent)]',
            titleSize(title),
          )}
        >
          {title}
        </p>
        {line && <p className="mt-2 truncate text-sm leading-[1.45] text-text-secondary">{line}</p>}
        <BulbRow edge="bottom" />
      </div>

      <div className="absolute inset-x-3 top-[max(12px,env(safe-area-inset-top))] flex justify-between">
        <button type="button" aria-label="Go back" className={roundButton} onClick={goBack}>
          <ArrowLeft className="size-5" />
        </button>
        <ShareButton title={title} path={sharePath} />
      </div>

      <Chip className="absolute bottom-3 left-3">{CATEGORY_LABEL[category]}</Chip>
    </section>
  )
}
