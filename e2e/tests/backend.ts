/** Backend commands for the tests, run against the end-to-end database (stack/cli.sh). */
import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const CLI = fileURLToPath(new URL('../stack/cli.sh', import.meta.url))

/** Promote an existing user to admin with the real CLI (`make create-admin`). */
export function promoteToAdmin(email: string): void {
  execFileSync(
    CLI,
    ['python', '-m', 'app.modules.identity.cli', 'create-admin', '--email', email],
    {
      stdio: 'pipe',
    },
  )
}
