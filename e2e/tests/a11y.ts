/**
 * Automated accessibility checks (Milestone 12): axe-core on the page as it is right now.
 * The test fails on "serious" and "critical" problems; minor and moderate ones are listed
 * in the output but don't fail it. The rule set is WCAG 2.2 A and AA.
 */
import AxeBuilder from '@axe-core/playwright'
import { expect, type Page } from '@playwright/test'

const FAILING = new Set(['serious', 'critical'])

export async function expectAccessible(page: Page, screen: string): Promise<void> {
  // Let entrance transitions finish, so colour contrast is measured on the final colours.
  await page.waitForTimeout(400)
  const { violations } = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
    .analyze()
  const lines = violations.map(
    (v) =>
      `  [${v.impact}] ${v.id}: ${v.help}\n` +
      v.nodes
        .slice(0, 5)
        .map(
          (n) => `      ${n.target.join(' ')}: ${n.failureSummary?.split('\n')[1]?.trim() ?? ''}`,
        )
        .join('\n'),
  )
  if (lines.length) console.log(`axe on ${screen}:\n${lines.join('\n')}`)
  const failing = violations.filter((v) => FAILING.has(v.impact ?? ''))
  expect(
    failing.map((v) => `${v.id} (${v.nodes.length})`),
    `serious or critical accessibility problems on ${screen}`,
  ).toEqual([])
}
