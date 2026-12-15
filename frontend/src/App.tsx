import { createBrowserRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'

import { HealthPage } from '@/pages/HealthPage'

const router = createBrowserRouter([{ path: '/', element: <HealthPage /> }])

export default function App() {
  return <RouterProvider router={router} />
}
