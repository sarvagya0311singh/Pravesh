import { buttonVariants } from '@/components/ui/button'
import { useProviders } from '@/hooks/useAuth'
import { GOOGLE_LOGIN_URL } from '@/lib/auth'
import { cn } from '@/lib/utils'

/** "Continue with Google", shown only when the API says Google sign-in is set up (D-023). */
export function GoogleButton() {
  const { data } = useProviders()
  if (!data?.google) return null

  return (
    <>
      <div className="my-5 flex items-center gap-3 text-[13px] text-muted-foreground">
        <span className="h-px flex-1 bg-border" />
        or
        <span className="h-px flex-1 bg-border" />
      </div>
      {/* A full page navigation: the API redirects to Google and back. */}
      <a
        href={GOOGLE_LOGIN_URL}
        className={cn(
          buttonVariants({ variant: 'outline', size: 'lg' }),
          'w-full border-border bg-transparent',
        )}
      >
        <svg aria-hidden viewBox="0 0 24 24" className="size-5">
          <path
            fill="#EA4335"
            d="M12 10.2v3.9h5.5c-.24 1.26-1.66 3.7-5.5 3.7-3.31 0-6-2.74-6-6.1S8.69 5.6 12 5.6c1.88 0 3.15.8 3.87 1.49l2.64-2.54C16.82 2.98 14.62 2 12 2 6.48 2 2 6.48 2 12s4.48 10 10 10c5.77 0 9.6-4.06 9.6-9.77 0-.66-.07-1.16-.16-1.66H12z"
          />
          <path
            fill="#4285F4"
            d="M21.6 12.23c0-.66-.07-1.16-.16-1.66H12v3.9h5.5c-.11.6-.5 1.54-1.33 2.27l3.08 2.39c1.8-1.66 2.35-4.1 2.35-6.9z"
          />
          <path
            fill="#FBBC05"
            d="M6.39 14.14A6.03 6.03 0 0 1 6 12c0-.75.14-1.47.38-2.14L3.2 7.4A9.96 9.96 0 0 0 2 12c0 1.66.4 3.22 1.2 4.6l3.19-2.46z"
          />
          <path
            fill="#34A853"
            d="M12 22c2.7 0 4.96-.89 6.61-2.42l-3.08-2.39c-.83.57-1.94.96-3.53.96-2.7 0-4.99-1.77-5.81-4.2L3.2 16.6C4.84 19.86 8.2 22 12 22z"
          />
        </svg>
        Continue with Google
      </a>
    </>
  )
}
