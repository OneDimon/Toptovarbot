const { test, expect } = require('@playwright/test')
const { injectTelegramWebApp } = require('./helpers')

const initData = new URLSearchParams({
  user: JSON.stringify({ id: 990000000039, first_name: 'QA' }),
  auth_date: '1700000000',
  hash: 'fixture-validated-by-the-api-stub'
}).toString()

const profile = {
  user_id: 990000000039,
  name: 'QA',
  city: 'Москва',
  role: 'buyer',
  rights: 'user',
  offerta: true,
  tfone: '+12025550123',
  onboarding_required: false
}

async function stubSurveyCreateApi(page, windowPayload, { windowStatus = 200 } = {}) {
  await page.route('**/api/v1/**', async (route) => {
    const pathname = new URL(route.request().url()).pathname
    if (pathname === '/api/v1/auth/telegram-webapp') {
      return route.fulfill({ json: { user: profile, onboarding_required: false } })
    }
    if (pathname === '/api/v1/me' || pathname === '/api/v1/auth/me') {
      return route.fulfill({ json: profile })
    }
    if (pathname === '/api/v1/me/roles') {
      return route.fulfill({ json: { buyer: { ready: true, missing: [], city: 'Москва' }, seller: { ready: false, missing: [] }, loader: { ready: false, missing: [] } } })
    }
    if (pathname === '/api/v1/subscriptions/me') {
      return route.fulfill({ json: { active: false } })
    }
    if (pathname === '/api/v1/surveys/my') {
      return route.fulfill({ json: { items: [], total: 0 } })
    }
    if (pathname === '/api/v1/catalog/categories/search' || pathname === '/api/v1/catalog/categories/suggest') {
      return route.fulfill({ json: { items: [] } })
    }
    if (pathname === '/api/v1/notifications/unread-count') {
      return route.fulfill({ json: { unread_count: 0 } })
    }
    if (pathname === '/api/v1/surveys/window') {
      return route.fulfill({ status: windowStatus, json: windowPayload })
    }
    return route.fulfill({ status: 404, json: { error: { code: 'not_found' } } })
  })
}

test.describe('TOV-039: closed survey window warning', () => {
  test.beforeEach(async ({ page }) => {
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
    await injectTelegramWebApp(page, initData)
  })

  test('POS + BND: closed window shows start-of-day warning with configured Moscow start', async ({ page }) => {
    await stubSurveyCreateApi(page, {
      start_time: '07:15', end_time: '17:45', open: false, next_open_at: '2026-12-24T04:15:00Z'
    })
    await page.goto('/surveys/new')
    const warning = page.locator('.survey-create__closed-warning')
    await expect(warning).toBeVisible()
    await expect(warning).toHaveAttribute('role', 'alert')
    await expect(warning).toContainText('Сейчас онлайн-опросы не работают')
    await expect(warning).toContainText('Запрос уйдёт с началом рабочего дня в 07:15 МСК')
  })

  test('NEU: open window hides the warning and keeps the live note', async ({ page }) => {
    await stubSurveyCreateApi(page, {
      start_time: '06:00', end_time: '18:00', open: true, next_open_at: null
    })
    await page.goto('/surveys/new')
    await expect(page.locator('.survey-create__live-note')).toContainText('реальном времени')
    await expect(page.locator('.survey-create__closed-warning')).toHaveCount(0)
    await page.reload()
    await expect(page.locator('.survey-create__closed-warning')).toHaveCount(0)
  })

  test('NEG: window API error does not show a false closed warning', async ({ page }) => {
    await stubSurveyCreateApi(page, { error: { message: 'fail' } }, { windowStatus: 500 })
    await page.goto('/surveys/new')
    await expect(page.getByRole('heading', { name: 'Онлайн-опрос продавцов' })).toBeVisible()
    await expect(page.locator('.survey-create__closed-warning')).toHaveCount(0)
  })

  test('SEC: window request stays on the buyer survey screen', async ({ page }) => {
    const seen = []
    await stubSurveyCreateApi(page, {
      start_time: '06:00', end_time: '18:00', open: false, next_open_at: '2026-12-24T03:00:00Z'
    })
    page.on('request', (request) => {
      if (new URL(request.url()).pathname === '/api/v1/surveys/window') seen.push(request.method())
    })
    await page.goto('/surveys/new')
    await expect(page.locator('.survey-create__closed-warning')).toBeVisible()
    expect(seen).toEqual(['GET'])
  })
})
