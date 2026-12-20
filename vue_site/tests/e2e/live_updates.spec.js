const { test, expect } = require('@playwright/test')
const { injectTelegramWebApp } = require('./helpers')

const initData = new URLSearchParams({
  user: JSON.stringify({ id: 990000000001, first_name: 'QA' }),
  auth_date: '1700000000',
  hash: 'fixture-validated-by-the-api-stub'
}).toString()

const profile = {
  user_id: 990000000001,
  name: 'QA',
  city: 'Москва',
  role: 'seller',
  rights: 'user',
  offerta: true,
  tfone: '+12025550123',
  onboarding_required: false
}

const rolesState = {
  buyer: { ready: true, missing: [], city: 'Москва' },
  seller: {
    ready: true,
    missing: [],
    organization: 'QA Магазин',
    location: {
      name_of_place: 'р-к Садовод',
      sector: 'А',
      building: '',
      floar: '',
      line: '1',
      place: '',
      address: '',
      photo: '',
      photo_media_id: null
    },
    contacts: [{ id: 1, contacts_type: 'telegram', contacts: '@qa_seller' }]
  },
  loader: { ready: false, missing: ['name_of_place'], location: null }
}

async function stubLiveApi(page, options = {}) {
  const notifications = options.notifications || []
  const getPendingCount = options.getPendingCount || (() => 0)
  const getRequests = options.getRequests || (() => [])
  const onUnreadCountHit = options.onUnreadCountHit
  const onRequestsHit = options.onRequestsHit

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const method = request.method()
    const url = new URL(request.url())
    const pathname = url.pathname

    if (pathname === '/api/v1/auth/telegram-webapp' && method === 'POST') {
      return route.fulfill({ json: { user: profile, onboarding_required: false } })
    }
    if ((pathname === '/api/v1/auth/me' || pathname === '/api/v1/me') && method === 'GET') {
      return route.fulfill({ json: profile })
    }
    if (pathname === '/api/v1/me/roles' && method === 'GET') {
      return route.fulfill({ json: rolesState })
    }
    if (pathname === '/api/v1/subscriptions/me' && method === 'GET') {
      return route.fulfill({ json: { active: false, date_end_subscription: null } })
    }
    if (pathname === '/api/v1/notifications/unread-count' && method === 'GET') {
      if (onUnreadCountHit) onUnreadCountHit()
      const unread = notifications.filter((item) => !item.is_read).length
      return route.fulfill({ json: { unread_count: unread } })
    }
    if (pathname === '/api/v1/notifications' && method === 'GET') {
      const unreadOnly = url.searchParams.get('unread_only') === 'true'
      const limit = Number(url.searchParams.get('limit') || 0)
      let filtered = notifications.slice()
      if (unreadOnly) {
        filtered = filtered.filter((item) => !item.is_read)
      }
      if (Number.isFinite(limit) && limit > 0) {
        filtered = filtered.slice(0, limit)
      }
      const unread = notifications.filter((item) => !item.is_read).length
      return route.fulfill({
        json: {
          items: filtered,
          total: filtered.length,
          unread_count: unread
        }
      })
    }
    if (pathname === '/api/v1/surveys/seller/requests/count' && method === 'GET') {
      return route.fulfill({ json: { pending_count: getPendingCount() } })
    }
    if (pathname === '/api/v1/surveys/seller/requests' && method === 'GET') {
      if (onRequestsHit) onRequestsHit()
      return route.fulfill({ json: getRequests() })
    }
    return route.fulfill({ status: 404, json: { error: { code: 'not_found' } } })
  })
}

test.describe('Live UI and notifications updates without reload', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
  })

  test('POS: live-updates bell badge, shows toast and adds notification to /notifications on focus', async ({ page }) => {
    const pageErrors = []
    page.on('pageerror', (err) => pageErrors.push(err.message))

    const notifications = []
    let unreadCountCalls = 0

    await injectTelegramWebApp(page, initData)
    await stubLiveApi(page, {
      notifications,
      onUnreadCountHit: () => {
        unreadCountCalls += 1
      }
    })

    await page.goto('/notifications')
    await expect(page.locator('.tt-state--empty')).toBeVisible()
    await expect.poll(() => unreadCountCalls).toBeGreaterThanOrEqual(1)

    const bellBadge = page.locator('.tt-bell-link .tt-bell-badge')
    await expect(bellBadge).toHaveCount(0)

    notifications.unshift({
      id: 901,
      category: 'system',
      severity: 'info',
      title: 'Новый входящий запрос',
      body: 'Покупатель ищет AirPods Pro 2',
      action_url: '/seller/requests',
      action_label: 'Открыть запрос',
      is_read: false,
      created_at: '2026-12-20T14:00:00Z'
    })

    await page.evaluate(() => window.dispatchEvent(new Event('focus')))

    await expect(bellBadge).toHaveText('1')
    const toast = page.locator('.tt-live-toast')
    await expect(toast).toBeVisible()
    await expect(toast).toContainText('Новый входящий запрос')
    await expect(page.locator('.notif-card').filter({ hasText: 'Новый входящий запрос' })).toBeVisible()

    const hasOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    )
    expect(hasOverflow).toBe(false)
    expect(pageErrors).toEqual([])
  })

  test('POS: updates Seller pending count badge from 0 to 2 on Home cabinet without reload', async ({ page }) => {
    const pageErrors = []
    page.on('pageerror', (err) => pageErrors.push(err.message))

    let pendingCount = 0
    await page.addInitScript(() => {
      window.__TT_LIVE_POLL_MS = 300
    })
    await injectTelegramWebApp(page, initData)
    await stubLiveApi(page, {
      getPendingCount: () => pendingCount
    })

    await page.goto('/')
    const requestsLink = page.locator('.tt-role--seller a[href="/seller/requests"]')
    await expect(requestsLink).toBeVisible()
    const badge = requestsLink.locator('.tt-count-badge')
    await expect(badge).toHaveCount(0)

    pendingCount = 2

    await expect(badge).toBeVisible()
    await expect(badge).toHaveText('2')
    expect(pageErrors).toEqual([])
  })

  test('POS + NEU: appends new request to empty /seller/requests and preserves draft price during polling', async ({ page }) => {
    const pageErrors = []
    page.on('pageerror', (err) => pageErrors.push(err.message))

    let queue = []
    let requestsHits = 0

    await page.addInitScript(() => {
      window.__TT_LIVE_POLL_MS = 300
    })
    await injectTelegramWebApp(page, initData)
    await stubLiveApi(page, {
      getRequests: () => queue,
      onRequestsHit: () => {
        requestsHits += 1
      }
    })

    await page.goto('/seller/requests')
    await expect(page.locator('.seller-requests__empty')).toBeVisible()

    queue = [
      {
        assignment_id: 301,
        survey_id: 31,
        seller_id: 990000000001,
        status: 'pending',
        category_id: 10,
        category_name: 'Электроника → Аудио',
        product_name: 'AirPods Pro 2',
        photo_url: null,
        remaining_seconds: 1200,
        is_expired: false,
        created_at: '2026-12-20T14:00:00Z'
      }
    ]

    await expect(page.locator('.request-card__title')).toHaveText('AirPods Pro 2')
    const priceInput = page.locator('#seller-response-price')
    await priceInput.fill('1500')

    const hitsAfterFill = requestsHits
    queue = [
      ...queue,
      {
        assignment_id: 302,
        survey_id: 32,
        seller_id: 990000000001,
        status: 'pending',
        category_id: 10,
        category_name: 'Электроника → Аудио',
        product_name: 'AirPods Max',
        photo_url: null,
        remaining_seconds: 1100,
        is_expired: false,
        created_at: '2026-12-20T14:01:00Z'
      }
    ]

    await expect.poll(() => requestsHits).toBeGreaterThanOrEqual(hitsAfterFill + 2)
    await expect(priceInput).toHaveValue('1500')
    await expect(page.locator('.request-card__title')).toHaveText('AirPods Pro 2')
    await expect(page.locator('.request-card__counter')).toHaveText('Запрос 1 из 2')
    expect(pageErrors).toEqual([])
  })
})
