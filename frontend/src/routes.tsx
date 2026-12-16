import type { RouteObject } from 'react-router'

import { RequireAuth, RequireRole } from '@/components/auth/guards'
import { AccountPage } from '@/pages/AccountPage'
import { HealthPage } from '@/pages/HealthPage'
import { HomePage } from '@/pages/HomePage'
import { LoginPage } from '@/pages/LoginPage'
import { EventEditorPage } from '@/pages/organiser/EventEditorPage'
import { EventsListPage } from '@/pages/organiser/EventsListPage'
import { NewEventPage } from '@/pages/organiser/NewEventPage'
import { RegisterPage } from '@/pages/RegisterPage'

export const routes: RouteObject[] = [
  { path: '/', element: <HomePage /> },
  { path: '/login', element: <LoginPage /> },
  { path: '/register', element: <RegisterPage /> },
  { path: '/health', element: <HealthPage /> },
  { element: <RequireAuth />, children: [{ path: '/account', element: <AccountPage /> }] },
  {
    element: <RequireRole roles={['organiser', 'admin']} />,
    children: [
      { path: '/organiser', element: <EventsListPage /> },
      { path: '/organiser/events/new', element: <NewEventPage /> },
      { path: '/organiser/events/:eventId', element: <EventEditorPage /> },
    ],
  },
]
