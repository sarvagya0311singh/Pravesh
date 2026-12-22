import { Component, type ErrorInfo, type ReactNode } from 'react'

import { ErrorScreen } from '@/components/layout/ErrorScreen'
import { errorDetail, isLoadError } from '@/lib/loadErrors'

/** The last line of defence, around the whole app: a crash outside the router (or in the
 * router itself) still gets the friendly screen instead of a blank page. */
export class AppErrorBoundary extends Component<{ children: ReactNode }, { error: unknown }> {
  state: { error: unknown } = { error: null }

  static getDerivedStateFromError(error: unknown) {
    return { error }
  }

  componentDidCatch(error: unknown, info: ErrorInfo) {
    console.error('Pravesh crashed', error, info.componentStack)
  }

  render() {
    const { error } = this.state
    if (error === null) return this.props.children
    return <ErrorScreen kind={isLoadError(error) ? 'load' : 'crash'} detail={errorDetail(error)} />
  }
}
