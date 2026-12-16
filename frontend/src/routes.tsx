import type { RouteObject } from 'react-router'

import { RequireAuth, RequireRole } from '@/components/auth/guards'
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
import { AdminPage } from '@/pages/admin/AdminPage'
import { AttendeesPage } from '@/pages/organiser/AttendeesPage'
import { EventDashboardPage } from '@/pages/organiser/EventDashboardPage'
import { EventEditorPage } from '@/pages/organiser/EventEditorPage'
import { EventsListPage } from '@/pages/organiser/EventsListPage'
import { NewEventPage } from '@/pages/organiser/NewEventPage'
import { RegisterPage } from '@/pages/RegisterPage'
import { ResetPasswordPage } from '@/pages/ResetPasswordPage'
import { VerifyEmailPage } from '@/pages/VerifyEmailPage'
import { ScanEventsPage } from '@/pages/scanner/ScanEventsPage'
import { ScannerPage } from '@/pages/scanner/ScannerPage'
import { StaffAcceptPage } from '@/pages/scanner/StaffAcceptPage'

export const routes: RouteObject[] = [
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
      { path: '/scan', element: <ScanEventsPage /> },
      { path: '/scan/:eventId', element: <ScannerPage /> },
      { path: '/staff/accept', element: <StaffAcceptPage /> },
    ],
  },
  {
    element: <RequireRole roles={['organiser', 'admin']} />,
    children: [
      { path: '/organiser', element: <EventsListPage /> },
      { path: '/organiser/events/new', element: <NewEventPage /> },
      { path: '/organiser/events/:eventId', element: <EventEditorPage /> },
      { path: '/organiser/events/:eventId/dashboard', element: <EventDashboardPage /> },
      { path: '/organiser/events/:eventId/attendees', element: <AttendeesPage /> },
    ],
  },
  {
    element: <RequireRole roles={['admin']} />,
    children: [{ path: '/admin', element: <AdminPage /> }],
  },
  { path: '*', element: <NotFoundPage /> },
]
