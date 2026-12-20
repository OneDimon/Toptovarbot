const { test, expect } = require('@playwright/test')
const { injectTelegramWebApp } = require('./helpers')

const initData = new URLSearchParams({
  user: JSON.stringify({ id: 990000000001, first_name: 'AdminQA' }),
  auth_date: '1700000000',
  hash: 'fixture-validated-by-the-api-stub'
}).toString()

const adminProfile = {
  user_id: 990000000001,
  name: 'AdminQA',
  city: 'Москва',
  role: 'buyer',
  rights: 'admin',
  offerta: true,
  tfone: '+12025550123',
  onboarding_required: false
}

const userProfile = {
  ...adminProfile,
  name: 'UserQA',
  rights: 'user'
}

const ACTIVITY_EVENTS = [
  {
    id: 202,
    created_at: '2026-12-20T12:15:00Z',
    event_category: 'subscription',
    event_name: 'subscription.rejected',
    status: 'rejected',
    actor_user_id: 502,
    subject_user_id: 502,
    amount_coins: 20,
    balance_before: 10,
    balance_after: 10,
    metadata: { reason: 'insufficient_balance' }
  },
  {
    id: 201,
    created_at: '2026-12-20T12:00:00Z',
    event_category: 'topup',
    event_name: 'topup.completed',
    status: 'ok',
    actor_user_id: 501,
    subject_user_id: 501,
    amount_coins: 40,
    balance_before: 0,
    balance_after: 40,
    metadata: {}
  }
]

const ACTIVITY_SUMMARY = {
  by_category: {
    topup: 3,
    subscription: 2,
    withdrawal: 1
  },
  by_status: {
    ok: 4,
    rejected: 1,
    failed: 1
  },
  total: 6
}

async function stubAdminActivityApi(page, { isAdmin, activityRequests }) {
  const activeProfile = isAdmin ? adminProfile : userProfile

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const method = request.method()
    const url = new URL(request.url())
    const pathname = url.pathname

    if (pathname === '/api/v1/auth/telegram-webapp' && method === 'POST') {
      return route.fulfill({ json: { user: activeProfile, onboarding_required: false } })
    }
    if ((pathname === '/api/v1/auth/me' || pathname === '/api/v1/me') && method === 'GET') {
      return route.fulfill({ json: activeProfile })
    }
    if (pathname === '/api/v1/me/roles' && method === 'GET') {
      return route.fulfill({
        json: {
          buyer: { ready: true, missing: [], city: 'Москва' },
          seller: { ready: false, missing: ['name_of_place'], organization: null, location: null, contacts: [] },
          loader: { ready: false, missing: ['name_of_place'], location: null }
        }
      })
    }
    if (pathname === '/api/v1/admin/location-checks' && method === 'GET') {
      if (!isAdmin) {
        return route.fulfill({
          status: 403,
          json: { error: { code: 'forbidden', message: 'Доступ только для администраторов.' } }
        })
      }
      return route.fulfill({ json: [] })
    }
    if (pathname === '/api/v1/admin/activity-events/summary' && method === 'GET') {
      if (!isAdmin) {
        return route.fulfill({
          status: 403,
          json: { error: { code: 'forbidden', message: 'Доступ только для администраторов.' } }
        })
      }
      return route.fulfill({ json: ACTIVITY_SUMMARY })
    }
    if (pathname === '/api/v1/admin/activity-events' && method === 'GET') {
      if (!isAdmin) {
        return route.fulfill({
          status: 403,
          json: { error: { code: 'forbidden', message: 'Доступ только для администраторов.' } }
        })
      }
      const category = url.searchParams.get('category') || ''
      const status = url.searchParams.get('status') || ''
      const userId = url.searchParams.get('user_id') || ''
      const limit = url.searchParams.get('limit') || ''
      activityRequests.push({ category, status, userId, limit })

      let filtered = ACTIVITY_EVENTS.slice()
      if (category) {
        filtered = filtered.filter((ev) => ev.event_category === category)
      }
      if (status) {
        filtered = filtered.filter((ev) => ev.status === status)
      }
      if (userId) {
        filtered = filtered.filter((ev) => String(ev.subject_user_id) === String(userId))
      }

      return route.fulfill({ json: { items: filtered, total: filtered.length } })
    }
    return route.fulfill({ status: 404, json: { error: { code: 'not_found', message: 'Not found' } } })
  })
}

test.describe('TOV-032: Admin Activity Log (/admin)', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
  })

  test('POS + BND: admin opens Журнал операций, views KPI and events, filters and has zero overflow', async ({ page }) => {
    const pageErrors = []
    page.on('pageerror', (err) => pageErrors.push(err.message))

    const activityRequests = []
    await injectTelegramWebApp(page, initData)
    await stubAdminActivityApi(page, { isAdmin: true, activityRequests })

    await page.goto('/admin')
    await expect(page.getByRole('heading', { name: 'Панель администратора' })).toBeVisible()

    await page.getByRole('button', { name: 'Журнал операций' }).click()

    const kpiStrip = page.getByLabel('Сводка операций')
    await expect(kpiStrip).toBeVisible()
    await expect(kpiStrip).toContainText('Пополнения')
    await expect(kpiStrip).toContainText('3')
    await expect(kpiStrip).toContainText('Подписки')
    await expect(kpiStrip).toContainText('2')
    await expect(kpiStrip).toContainText('Выводы')
    await expect(kpiStrip).toContainText('1')
    await expect(kpiStrip).toContainText('Отказы')

    await expect(page.getByText('topup.completed')).toBeVisible()
    await expect(page.getByText('subscription.rejected')).toBeVisible()
    await expect(page.getByText(/insufficient_balance/)).toBeVisible()

    const initialOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth
    )
    expect(initialOverflow).toBe(false)

    await page.getByLabel('Категория').selectOption('subscription')
    await page.getByLabel('Статус').selectOption('rejected')
    await page.getByRole('button', { name: 'Применить' }).click()

    await expect.poll(() =>
      activityRequests.some(
        (r) => r.category === 'subscription' && r.status === 'rejected' && r.limit === '50'
      )
    ).toBe(true)

    await expect(page.getByText('subscription.rejected')).toBeVisible()
    await expect(page.getByText('topup.completed')).toHaveCount(0)

    const filteredOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth
    )
    expect(filteredOverflow).toBe(false)

    await page.getByRole('button', { name: 'Сбросить' }).click()
    await expect(page.getByText('topup.completed')).toBeVisible()

    expect(pageErrors).toEqual([])
  })

  test('SEC + NEG: non-admin receives 403 and no activity events are leaked', async ({ page }) => {
    const activityRequests = []
    await injectTelegramWebApp(page, initData)
    await stubAdminActivityApi(page, { isAdmin: false, activityRequests })

    await page.goto('/admin')
    await expect(page.getByRole('alert')).toContainText('Доступ только для администраторов.')
    await expect(page.getByText('topup.completed')).toHaveCount(0)
    await expect(page.getByText('subscription.rejected')).toHaveCount(0)
    await expect(page.getByText('insufficient_balance')).toHaveCount(0)
    expect(activityRequests).toEqual([])
  })
})
