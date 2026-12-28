import { lazy, Suspense, type ComponentType } from 'react'
import type { RouteObject } from 'react-router'

import { RequireAuth, RequireRole } from '@/components/auth/guards'
import { AppShell } from '@/components/feedback/WakeNotice'
import { PageLoading } from '@/components/layout/PageLoading'
import { RouteError } from '@/components/layout/RouteError'
import { AccountPage } from '@/pages/AccountPage'
import { HealthPage } from '@/pages/HealthPage'
import { CheckoutPage } from '@/pages/buyer/CheckoutPage'
import { DiscoverPage } from '@/pages/buyer/DiscoverPage'
import { EventPage } from '@/pages/buyer/EventPage'
import { MyTicketsPage } from '@/pages/buyer/MyTicketsPage'
import { NotFoundPage } from '@/pages/buyer/NotFoundPage'
import { TicketPage } from '@/pages/buyer/TicketPage'
import { ForgotPasswordPage } from '@/pages/ForgotPasswordPage'
import { LoginPage } from '@/pages/LoginPage'
import { RegisterPage } from '@/pages/RegisterPage'
import { ResetPasswordPage } from '@/pages/ResetPasswordPage'
import { VerifyEmailPage } from '@/pages/VerifyEmailPage'

/** A page downloaded only when it is opened (Milestone 11): buyers never fetch the organiser,
 * admin or scanner code. The installed scanner still opens offline, because the service
 * worker precaches every file of the build, these included. */
function lazyPage(load: () => Promise<ComponentType>) {
  const Page = lazy(async () => ({ default: await load() }))
  return (
    <Suspense fallback={<PageLoading />}>
      <Page />
    </Suspense>
  )
}

const loadScanEvents = () => import('@/pages/scanner/ScanEventsPage').then((m) => m.ScanEventsPage)
const loadScanner = () => import('@/pages/scanner/ScannerPage').then((m) => m.ScannerPage)
const loadStaffAccept = () =>
  import('@/pages/scanner/StaffAcceptPage').then((m) => m.StaffAcceptPage)
const loadEventsList = () =>
  import('@/pages/organiser/EventsListPage').then((m) => m.EventsListPage)
const loadNewEvent = () => import('@/pages/organiser/NewEventPage').then((m) => m.NewEventPage)
const loadEventEditor = () =>
  import('@/pages/organiser/EventEditorPage').then((m) => m.EventEditorPage)
const loadEventDashboard = () =>
  import('@/pages/organiser/EventDashboardPage').then((m) => m.EventDashboardPage)
const loadAttendees = () => import('@/pages/organiser/AttendeesPage').then((m) => m.AttendeesPage)
const loadAdmin = () => import('@/pages/admin/AdminPage').then((m) => m.AdminPage)

const pages: RouteObject[] = [
  { path: '/', element: <DiscoverPage /> },
  { path: '/e/:slug', element: <EventPage /> },
  { path: '/login', element: <LoginPage /> },
  { path: '/register', element: <RegisterPage /> },
  { path: '/forgot-password', element: <ForgotPasswordPage /> },
  { path: '/reset-password', element: <ResetPasswordPage /> },
  { path: '/verify-email', element: <VerifyEmailPage /> },
  { path: '/health', element: <HealthPage /> },
  {
    element: <RequireAuth />,
    children: [
      { path: '/account', element: <AccountPage /> },
      { path: '/checkout', element: <CheckoutPage /> },
      { path: '/tickets', element: <MyTicketsPage /> },
      { path: '/tickets/:ticketId', element: <TicketPage /> },
      // Check-in (D-056): anyone may open these; the API decides which events they can scan.
      { path: '/scan', element: lazyPage(loadScanEvents) },
      { path: '/scan/:eventId', element: lazyPage(loadScanner) },
      { path: '/staff/accept', element: lazyPage(loadStaffAccept) },
    ],
  },
  {
    element: <RequireRole roles={['organiser', 'admin']} />,
    children: [
      { path: '/organiser', element: lazyPage(loadEventsList) },
      { path: '/organiser/events/new', element: lazyPage(loadNewEvent) },
      { path: '/organiser/events/:eventId', element: lazyPage(loadEventEditor) },
      { path: '/organiser/events/:eventId/dashboard', element: lazyPage(loadEventDashboard) },
      { path: '/organiser/events/:eventId/attendees', element: lazyPage(loadAttendees) },
    ],
  },
  {
    element: <RequireRole roles={['admin']} />,
    children: [{ path: '/admin', element: lazyPage(loadAdmin) }],
  },
  { path: '*', element: <NotFoundPage /> },
]

/** Every page sits under one error boundary: a crash or a page that fails to download shows
 * the friendly error screen (Milestone 11). */
export const routes: RouteObject[] = [
  { element: <AppShell />, errorElement: <RouteError />, children: pages },
]
