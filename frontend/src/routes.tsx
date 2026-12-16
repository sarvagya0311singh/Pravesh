import type { RouteObject } from 'react-router'

import { RequireAuth, RequireRole } from '@/components/auth/guards'
import { AccountPage } from '@/pages/AccountPage'
import { HealthPage } from '@/pages/HealthPage'
import { CheckoutPage } from '@/pages/buyer/CheckoutPage'
import { DiscoverPage } from '@/pages/buyer/DiscoverPage'
import { EventPage } from '@/pages/buyer/EventPage'
import { NotFoundPage } from '@/pages/buyer/NotFoundPage'
import { LoginPage } from '@/pages/LoginPage'
import { EventEditorPage } from '@/pages/organiser/EventEditorPage'
import { EventsListPage } from '@/pages/organiser/EventsListPage'
import { NewEventPage } from '@/pages/organiser/NewEventPage'
import { RegisterPage } from '@/pages/RegisterPage'

export const routes: RouteObject[] = [
  { path: '/', element: <DiscoverPage /> },
  { path: '/e/:slug', element: <EventPage /> },
  { path: '/login', element: <LoginPage /> },
  { path: '/register', element: <RegisterPage /> },
  { path: '/health', element: <HealthPage /> },
  {
    element: <RequireAuth />,
    children: [
      { path: '/account', element: <AccountPage /> },
      { path: '/checkout', element: <CheckoutPage /> },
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
