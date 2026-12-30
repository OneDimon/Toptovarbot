const { test, expect } = require('@playwright/test')
const { injectTelegramWebApp } = require('./helpers')

test('TOV-039 CROSS POS BND queued survey shows Moscow schedule in history and results', async ({ page }, testInfo) => {
  test.skip(!testInfo.project.name.startsWith('miniapp'))
  const survey = {
    id: 39, product_name: 'Тестовый товар', status: 'queued',
    scheduled_at: '2026-12-24T03:00:00Z', answered_count: 0,
    assigned_sellers_count: 0, is_expired: false
  }
  await page.route('https://cdn.jsdelivr.net/**', route => route.abort())
  await page.route('**/api/v1/**', route => {
    const path = new URL(route.request().url()).pathname
    if (path === '/api/v1/auth/telegram-webapp') return route.fulfill({ json: { user: { user_id: 999000000039, role: 'buyer', rights: 'user', offerta: true, name: 'QA' }, onboarding_required: false } })
    if (path === '/api/v1/me') return route.fulfill({ json: { user_id: 999000000039, role: 'buyer', rights: 'user', offerta: true, name: 'QA' } })
    if (path === '/api/v1/me/roles') return route.fulfill({ json: { buyer: { ready: true, missing: [] }, seller: { ready: false, missing: [] }, loader: { ready: false, missing: [] } } })
    if (path === '/api/v1/subscriptions/me') return route.fulfill({ json: { active: false } })
    if (path === '/api/v1/surveys/my') return route.fulfill({ json: { items: [survey], total: 1 } })
    if (path === '/api/v1/surveys/39/results') return route.fulfill({ json: { survey, responses: [], answered_count: 0, total_assignments: 0 } })
    return route.fulfill({ status: 404, json: {} })
  })
  await injectTelegramWebApp(page, new URLSearchParams({ user: JSON.stringify({ id: 999000000039, first_name: 'QA' }), auth_date: '1700000000', hash: 'fixture-validated-by-the-api-stub' }).toString())
  await page.goto('/surveys/history')
  await expect(page.locator('.survey-card__status')).toHaveText('В очереди')
  await expect(page.getByText(/24\.12\.2026.*06:00 МСК/)).toBeVisible()
  await page.getByRole('link', { name: 'Результаты' }).click()
  await expect(page.getByText('Опрос ожидает рассылки продавцам.')).toBeVisible()
  await expect(page.getByText(/24\.12\.2026.*06:00 МСК/)).toBeVisible()
})
