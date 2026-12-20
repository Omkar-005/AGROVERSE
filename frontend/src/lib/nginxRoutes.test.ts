// @vitest-environment node
/** An app route under /admin/ would be swallowed by Django's admin on a reload unless nginx says no. */
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const read = (p: string) => readFileSync(resolve(__dirname, p), 'utf8')

describe('nginx and the app routes under /admin/', () => {
  const routes = [...read('../routes/index.tsx').matchAll(/path:\s*'(\/admin\/[^']*)'/g)].map((m) => m[1])
  const conf = read('../../nginx.conf')

  it('finds the admin app routes and serves each from the app, not from Django', () => {
    expect(routes.length).toBeGreaterThan(0) // presence: there is something to check
    expect(conf).toMatch(/location \/admin\/ \{/) // and Django admin is still proxied
    for (const path of routes) {
      const block = conf.match(new RegExp(`location = ${path.replace(/[/]/g, '\\/')} \\{([^}]*)\\}`))
      expect(block, `no exact nginx location for ${path}`).toBeTruthy()
      expect(block![1]).toMatch(/try_files \/index\.html/)
      expect(block![1]).not.toMatch(/proxy_pass/)
    }
  })
})
