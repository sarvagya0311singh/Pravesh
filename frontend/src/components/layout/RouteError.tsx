import { isRouteErrorResponse, useRouteError } from 'react-router'

import { ErrorScreen } from '@/components/layout/ErrorScreen'
import { NotFoundPage } from '@/pages/buyer/NotFoundPage'
import { errorDetail, isLoadError } from '@/lib/loadErrors'

/** The router's errorElement: anything a page throws while rendering or loading lands here. */
export function RouteError() {
  const error = useRouteError()
  if (isRouteErrorResponse(error) && error.status === 404) return <NotFoundPage />
  return <ErrorScreen kind={isLoadError(error) ? 'load' : 'crash'} detail={errorDetail(error)} />
}
