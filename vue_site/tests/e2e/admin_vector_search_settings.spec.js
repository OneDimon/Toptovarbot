const { test, expect } = require('@playwright/test')
const { injectTelegramWebApp } = require('./helpers')

const initData = new URLSearchParams({
  user: JSON.stringify({ id: 990000000001, first_name: 'AdminQA' }),
  auth_date: '1700000000',
  hash: 'fixture-validated-by-the-api-stub'
}).toString()

const profile = {
  user_id: 990000000001,
  name: 'AdminQA',
  city: 'Москва',
  role: 'buyer',
  rights: 'admin',
  offerta: true,
  tfone: '+12025550123',
  onboarding_required: false
}

async function stubApi(page, { isAdmin = true, writes = [] } = {}) {
  let settings = { similarity_threshold: 0.6, match_limit: 50 }
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    const method = request.method()
    const activeProfile = { ...profile, rights: isAdmin ? 'admin' : 'user' }
    if (path === '/api/v1/auth/telegram-webapp' && method === 'POST') return route.fulfill({ json: { user: activeProfile, onboarding_required: false } })
    if ((path === '/api/v1/auth/me' || path === '/api/v1/me') && method === 'GET') return route.fulfill({ json: activeProfile })
    if (path === '/api/v1/me/roles' && method === 'GET') return route.fulfill({ json: { buyer: { ready: true, missing: [], city: 'Москва' }, seller: { ready: false, missing: [] }, loader: { ready: false, missing: [] } } })
    if (path === '/api/v1/admin/location-checks' && method === 'GET') return route.fulfill({ status: isAdmin ? 200 : 403, json: isAdmin ? [] : { error: { message: 'Доступ только для администраторов.' } } })
    if (path === '/api/v1/admin/vector-search-settings') {
      if (!isAdmin) return route.fulfill({ status: 403, json: { error: { message: 'Доступ только для администраторов.' } } })
      if (method === 'GET') return route.fulfill({ json: settings })
      if (method === 'PUT') {
        writes.push({ body: request.postDataJSON(), csrf: request.headers()['x-tt-csrf'] })
        settings = request.postDataJSON()
        return route.fulfill({ json: settings })
      }
    }
    return route.fulfill({ status: 404, json: { error: { message: 'Not found' } } })
  })
}

test.describe('TOV-041: admin vector search settings', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
    await injectTelegramWebApp(page, initData)
  })

  test('POS + NEU: loads 0.60/50 and saves changed threshold and limit', async ({ page }) => {
    const writes = []
    await stubApi(page, { writes })
    await page.goto('/admin')
    await page.context().addCookies([{ name: 'tt_csrf', value: 'vector-csrf-test', url: page.url() }])
    await page.getByRole('button', { name: 'Поиск опроса' }).click()
    await expect(page.locator('#vector-similarity-threshold')).toHaveValue('0.6')
    await expect(page.locator('#vector-match-limit')).toHaveValue('50')
    await page.locator('#vector-similarity-threshold').fill('0.75')
    await page.locator('#vector-match-limit').fill('5')
    await page.getByRole('button', { name: 'Сохранить поиск' }).click()
    await expect(page.getByText('Настройки поиска сохранены.')).toBeVisible()
    await page.getByRole('button', { name: 'Сохранить поиск' }).click()
    await expect.poll(() => writes.length).toBe(2)
    expect(writes[0].body).toEqual({ similarity_threshold: 0.75, match_limit: 5 })
    expect(writes[0].csrf).toBe('vector-csrf-test')
  })

  test('SEC: non-admin cannot open vector search settings', async ({ page }) => {
    await stubApi(page, { isAdmin: false })
    await page.goto('/admin')
    await expect(page.getByText('Доступ только для администраторов.')).toBeVisible()
  })
})
