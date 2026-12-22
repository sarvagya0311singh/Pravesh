import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { vi } from 'vitest'

import { holdersLine } from '@/lib/events'

import { ChangeNoticeDialog } from './ChangeNoticeDialog'

const PREVIEW = {
  recipients: 42,
  changes: [{ field: 'city', label: 'City', old: 'Mumbai', new: 'Pune' }],
}

test('the holder count reads naturally', () => {
  expect(holdersLine(42)).toBe('42 ticket holders will be emailed about this change.')
  expect(holdersLine(1)).toBe('1 ticket holder will be emailed about this change.')
  expect(holdersLine(1200)).toBe('1,200 ticket holders will be emailed about this change.')
})

test('it shows the server count and the change, and confirms or backs out', async () => {
  const onConfirm = vi.fn()
  const onCancel = vi.fn()
  const { rerender } = render(
    <ChangeNoticeDialog preview={PREVIEW} onConfirm={onConfirm} onCancel={onCancel} />,
  )
  expect(screen.getByText('42 ticket holders will be emailed about this change.')).toBeVisible()
  expect(screen.getByText('Mumbai')).toBeVisible()
  expect(screen.getByText('Pune')).toBeVisible()

  await userEvent.click(screen.getByRole('button', { name: 'Save and email them' }))
  expect(onConfirm).toHaveBeenCalledOnce()

  rerender(<ChangeNoticeDialog preview={PREVIEW} onConfirm={onConfirm} onCancel={onCancel} />)
  await userEvent.click(screen.getByRole('button', { name: 'Keep editing' }))
  expect(onCancel).toHaveBeenCalled()
})

test('nothing is shown without a preview', () => {
  render(<ChangeNoticeDialog preview={null} onConfirm={vi.fn()} onCancel={vi.fn()} />)
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
})
