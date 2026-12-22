import { ApiError, apiFetch } from '@/lib/api'

export type Role = 'buyer' | 'organiser' | 'admin'

export interface User {
  id: string
  email: string
  name: string
  role: Role
  organiser_name: string | null
  email_verified: boolean
  has_password: boolean
}

export interface Providers {
  google: boolean
}

/** The logged-in user, or null when logged out (401). */
export async function fetchMe(signal?: AbortSignal): Promise<User | null> {
  try {
    return await apiFetch<User>('/api/auth/me', { signal })
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) return null
    throw err
  }
}

export const fetchProviders = (signal?: AbortSignal) =>
  apiFetch<Providers>('/api/auth/providers', { signal })

export const login = (body: { email: string; password: string }) =>
  apiFetch<User>('/api/auth/login', { method: 'POST', body })

export const register = (body: { name: string; email: string; password: string }) =>
  apiFetch<User>('/api/auth/register', { method: 'POST', body })

export const logout = () => apiFetch<void>('/api/auth/logout', { method: 'POST' })

export const becomeOrganiser = (body: { organiser_name: string }) =>
  apiFetch<User>('/api/me/organiser', { method: 'POST', body })

// --- Account settings (Milestone 11) -------------------------------------------------------

export const updateProfile = (body: { name?: string; organiser_name?: string }) =>
  apiFetch<User>('/api/me', { method: 'PATCH', body })

export const changePassword = (body: { current_password: string; new_password: string }) =>
  apiFetch<{ message: string }>('/api/me/password', { method: 'POST', body })

export function validateNewPassword(password: string): string | undefined {
  if (password.length < PASSWORD_MIN) return `Use at least ${PASSWORD_MIN} characters.`
  if (password.length > PASSWORD_MAX) return `Use at most ${PASSWORD_MAX} characters.`
  return undefined
}

export const GOOGLE_LOGIN_URL = '/api/auth/google/login'

export const ROLE_LABEL: Record<Role, string> = {
  buyer: 'Buyer',
  organiser: 'Organiser',
  admin: 'Admin',
}

/** Messages for /login?error=google&reason=… (set by the Google callback). */
export function googleErrorMessage(reason: string | null): string {
  switch (reason) {
    case 'cancelled':
      return 'Google sign-in was cancelled. Try again, or log in with your email.'
    case 'unverified_email':
      return "Your Google email isn't verified, so we couldn't link it to your account. Log in with your password instead."
    case 'inactive':
      return 'This account has been deactivated.'
    case 'disabled':
      return "Google sign-in isn't available right now. Log in with your email."
    default:
      return "Google sign-in didn't work. Try again, or log in with your email."
  }
}

export const PASSWORD_MIN = 8
export const PASSWORD_MAX = 128
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export function validateEmail(email: string): string | undefined {
  if (!email.trim()) return 'Enter your email.'
  if (!EMAIL_PATTERN.test(email.trim())) return 'Enter a valid email, like name@example.com.'
  return undefined
}

// --- Email verification and password reset (D-051) ---------------------------------------

export const verifyEmail = (token: string) =>
  apiFetch<User>('/api/auth/verify-email', { method: 'POST', body: { token } })

export const resendVerification = () =>
  apiFetch<{ message: string }>('/api/auth/verify-email/resend', { method: 'POST' })

export const requestPasswordReset = (email: string) =>
  apiFetch<{ message: string }>('/api/auth/password-reset', { method: 'POST', body: { email } })

export const resetPassword = (body: { token: string; password: string }) =>
  apiFetch<{ message: string }>('/api/auth/password-reset/confirm', { method: 'POST', body })

/** Shown after "Forgot password?" whatever the API knows, so it never reveals an account. */
export const RESET_REQUESTED =
  'If an account exists for that email, we’ve sent a link to reset the password. It works for 1 hour. Check your spam folder if it doesn’t arrive in a few minutes.'
