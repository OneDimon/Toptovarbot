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

const defaults = { start_time: '06:00', end_time: '18:00', cache_ttl_hours: 72, batch_size: 50 }

async function stubApi(page, { isAdmin = true, writes = [], failSave = false } = {}) {
  let settings = { ...defaults }
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    const method = request.method()
    const activeProfile = { ...profile, rights: isAdmin ? 'admin' : 'user' }
    if (path === '/api/v1/auth/telegram-webapp' && method === 'POST') return route.fulfill({ json: { user: activeProfile, onboarding_required: false } })
    if ((path === '/api/v1/auth/me' || path === '/api/v1/me') && method === 'GET') return route.fulfill({ json: activeProfile })
    if (path === '/api/v1/me/roles' && method === 'GET') return route.fulfill({ json: { buyer: { ready: true, missing: [], city: 'Москва' }, seller: { ready: false, missing: [] }, loader: { ready: false, missing: [] } } })
    if (path === '/api/v1/admin/location-checks' && method === 'GET') return route.fulfill({ status: isAdmin ? 200 : 403, json: isAdmin ? [] : { error: { message: 'Доступ только для администраторов.' } } })
    if (path === '/api/v1/admin/survey-settings') {
      if (!isAdmin) return route.fulfill({ status: 403, json: { error: { message: 'Доступ только для администраторов.' } } })
      if (method === 'GET') return route.fulfill({ json: settings })
      if (method === 'PUT') {
        writes.push({ body: request.postDataJSON(), csrf: request.headers()['x-tt-csrf'] })
        if (failSave) return route.fulfill({ status: 422, json: { error: { message: 'Неверные настройки.' } } })
        settings = request.postDataJSON()
        return route.fulfill({ json: settings })
      }
    }
    return route.fulfill({ status: 404, json: { error: { message: 'Not found' } } })
  })
}

test.describe('TOV-039: admin survey settings', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
    await injectTelegramWebApp(page, initData)
  })

  test('POS + BND + NEU: loads defaults, saves limits, and repeats same values with CSRF', async ({ page }) => {
    const writes = []
    await stubApi(page, { writes })
    await page.goto('/admin')
    await page.context().addCookies([{ name: 'tt_csrf', value: 'survey-csrf-test', url: page.url() }])
    await page.getByRole('button', { name: 'Настройки опросов' }).click()
    await expect(page.locator('#survey-start-time')).toHaveValue('06:00')
    await expect(page.locator('#survey-end-time')).toHaveValue('18:00')
    await expect(page.locator('#survey-cache-ttl')).toHaveValue('72')
    await expect(page.locator('#survey-batch-size')).toHaveValue('50')
    await page.locator('#survey-cache-ttl').fill('24')
    await page.locator('#survey-batch-size').fill('1000')
    await page.getByRole('button', { name: 'Сохранить настройки' }).click()
    await expect(page.getByText('Настройки сохранены.')).toBeVisible()
    await page.getByRole('button', { name: 'Сохранить настройки' }).click()
    await expect.poll(() => writes.length).toBe(2)
    expect(writes[0].body).toEqual({ start_time: '06:00', end_time: '18:00', cache_ttl_hours: 24, batch_size: 1000 })
    expect(writes[1].body).toEqual(writes[0].body)
    expect(writes[0].csrf).toBe('survey-csrf-test')
  })

  test('NEG + BND: invalid interval and out-of-range numbers prevent save; API error is shown', async ({ page }) => {
    const writes = []
    await stubApi(page, { writes, failSave: true })
    await page.goto('/admin')
    await page.getByRole('button', { name: 'Настройки опросов' }).click()
    await page.locator('#survey-start-time').fill('18:00')
    await page.getByRole('button', { name: 'Сохранить настройки' }).click()
    await expect(page.getByText('Начало окна должно быть раньше конца.')).toBeVisible()
    expect(writes).toHaveLength(0)
    await page.locator('#survey-start-time').fill('06:00')
    await page.locator('#survey-cache-ttl').fill('23')
    await page.getByRole('button', { name: 'Сохранить настройки' }).click()
    expect(writes).toHaveLength(0)
    await page.locator('#survey-cache-ttl').fill('120')
    await page.locator('#survey-batch-size').fill('1')
    await page.getByRole('button', { name: 'Сохранить настройки' }).click()
    await expect(page.getByText('Неверные настройки.')).toBeVisible()
    expect(writes).toHaveLength(1)
  })

  test('SEC: non-admin cannot read survey settings', async ({ page }) => {
    await stubApi(page, { isAdmin: false })
    const reads = []
    page.on('request', (request) => { if (request.url().includes('/api/v1/admin/survey-settings')) reads.push(request) })
    await page.goto('/admin')
    await expect(page.getByText('Доступ только для администраторов.')).toBeVisible()
    expect(reads).toHaveLength(0)
  })
})
