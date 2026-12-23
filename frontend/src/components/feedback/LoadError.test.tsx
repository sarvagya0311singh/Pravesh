import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { LoadError } from '@/components/feedback/LoadError'
import { ApiError, ApiUnreachableError } from '@/lib/api'

test('says what happened, and Try again is busy until the retry settles', async () => {
  const user = userEvent.setup()
  let settle = () => {}
  const onRetry = vi.fn(() => new Promise<void>((resolve) => (settle = resolve)))
  render(
    <LoadError
      title="We couldn't load events"
      error={new ApiUnreachableError()}
      onRetry={onRetry}
    />,
  )
  expect(screen.getByRole('alert')).toHaveTextContent(
    "We couldn't load eventsCheck your connection, then try again.",
  )

  const button = screen.getByRole('button', { name: 'Try again' })
  await user.click(button)
  expect(button).toHaveAccessibleName('Trying again…')
  expect(button).toHaveAttribute('aria-disabled', 'true')
  expect(button).toHaveFocus() // still focused: not disabled, so focus isn't lost
  await user.click(button) // ignored while busy
  expect(onRetry).toHaveBeenCalledTimes(1)

  settle()
  expect(await screen.findByRole('button', { name: 'Try again' })).toHaveFocus()
})

test('no Try again where it cannot help (403, 404): the message and a way back', () => {
  render(
    <LoadError
      title="We couldn't load this event"
      error={new ApiError(403, 'This event belongs to another organiser.')}
      onRetry={vi.fn()}
      back={<a href="/organiser">Back to your events</a>}
    />,
  )
  expect(screen.getByRole('alert')).toHaveTextContent('This event belongs to another organiser.')
  expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Back to your events' })).toBeInTheDocument()
})

test('a server error shows its own message and offers Try again', () => {
  render(
    <LoadError
      quiet
      title="We couldn't load the dashboard"
      error={new ApiError(503, 'Something went wrong on our side. Try again in a moment.')}
      onRetry={vi.fn()}
    />,
  )
  expect(screen.getByRole('alert')).toHaveTextContent('Something went wrong on our side.')
  expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
})
