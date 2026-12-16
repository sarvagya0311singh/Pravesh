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
import { EventEditorPage } from '@/pages/organiser/EventEditorPage'
import { EventsListPage } from '@/pages/organiser/EventsListPage'
import { NewEventPage } from '@/pages/organiser/NewEventPage'
import { RegisterPage } from '@/pages/RegisterPage'
import { ResetPasswordPage } from '@/pages/ResetPasswordPage'
import { VerifyEmailPage } from '@/pages/VerifyEmailPage'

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
    ],
  },
  {
    element: <RequireRole roles={['organiser', 'admin']} />,
    children: [
      { path: '/organiser', element: <EventsListPage /> },
      { path: '/organiser/events/new', element: <NewEventPage /> },
      { path: '/organiser/events/:eventId', element: <EventEditorPage /> },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
]
