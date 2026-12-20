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
  role: 'buyer',
  rights: 'user',
  offerta: true,
  tfone: '+12025550123',
  onboarding_required: false
}

function createInitialNotifications() {
  return [
    {
      id: 303,
      category: 'subscription',
      severity: 'warning',
      title: 'Подписка заканчивается',
      body: 'Осталось 2 дня до окончания подписки.',
      action_url: '/subscription',
      action_label: 'Продлить подписку',
      is_read: false,
      created_at: '2026-12-20T12:30:00Z'
    },
    {
      id: 302,
      category: 'referral',
      severity: 'info',
      title: 'Новый партнёр в 1-м колене',
      body: 'По вашей ссылке зарегистрировался участник.',
      action_url: '/referral',
      action_label: 'Открыть структуру',
      is_read: false,
      created_at: '2026-12-20T12:00:00Z'
    },
    {
      id: 301,
      category: 'wallet',
      severity: 'success',
      title: 'Пополнение зачислено',
      body: 'На баланс зачислено 40 коинов.',
      action_url: '/wallet',
      action_label: 'Открыть кошелёк',
      is_read: true,
      created_at: '2026-12-20T11:00:00Z'
    }
  ]
}

async function stubNotificationsApi(page) {
  const items = createInitialNotifications()
  const listRequests = []
  const readIds = []
  let readAllCount = 0

  const getUnreadCount = () => items.filter((item) => !item.is_read).length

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
      return route.fulfill({
        json: {
          buyer: { ready: true, missing: [], city: 'Москва' },
          seller: { ready: false, missing: ['name_of_place'], organization: null, location: null, contacts: [] },
          loader: { ready: false, missing: ['name_of_place'], location: null }
        }
      })
    }
    if (pathname === '/api/v1/subscriptions/me' && method === 'GET') {
      return route.fulfill({
        json: {
          active: false,
          date_end_subscription: null,
          rank: 'ASSISTANT',
          coins_balance: 50,
          day_price: 2,
          month_price: 20
        }
      })
    }
    if (pathname === '/api/v1/notifications/unread-count' && method === 'GET') {
      return route.fulfill({ json: { unread_count: getUnreadCount() } })
    }
    if (pathname === '/api/v1/notifications' && method === 'GET') {
      const unreadOnly = url.searchParams.get('unread_only') || ''
      const category = url.searchParams.get('category') || ''
      listRequests.push({ unreadOnly, category })

      let filtered = items.slice()
      if (unreadOnly === 'true') {
        filtered = filtered.filter((item) => !item.is_read)
      }
      if (category) {
        filtered = filtered.filter((item) => item.category === category)
      }

      return route.fulfill({
        json: {
          items: filtered,
          total: filtered.length,
          unread_count: getUnreadCount()
        }
      })
    }
    const readMatch = pathname.match(/^\/api\/v1\/notifications\/(\d+)\/read$/)
    if (readMatch && method === 'POST') {
      const targetId = Number(readMatch[1])
      readIds.push(targetId)
      const found = items.find((item) => item.id === targetId)
      if (!found) {
        return route.fulfill({ status: 404, json: { error: { code: 'not_found', message: 'Not found' } } })
      }
      found.is_read = true
      found.read_at = '2026-12-20T13:00:00Z'
      return route.fulfill({
        json: {
          id: found.id,
          is_read: true,
          read_at: found.read_at,
          unread_count: getUnreadCount()
        }
      })
    }
    if (pathname === '/api/v1/notifications/read-all' && method === 'POST') {
      readAllCount += 1
      let updated = 0
      for (const item of items) {
        if (!item.is_read) {
          item.is_read = true
          item.read_at = '2026-12-20T13:05:00Z'
          updated += 1
        }
      }
      return route.fulfill({
        json: {
          updated,
          unread_count: 0
        }
      })
    }
    return route.fulfill({ status: 404, json: { error: { code: 'not_found', message: 'Not found' } } })
  })

  return {
    listRequests,
    readIds,
    getReadAllCount: () => readAllCount
  }
}

async function assertNoOverflowAndBellVisible(page) {
  const metrics = await page.evaluate(() => {
    const header = document.querySelector('.tt-header')
    const bell = document.querySelector('.tt-bell-link')
    const headerRect = header ? header.getBoundingClientRect() : null
    const bellRect = bell ? bell.getBoundingClientRect() : null
    return {
      docOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
      headerOverflow: header ? header.scrollWidth > header.clientWidth : true,
      bellVisible: Boolean(bellRect && bellRect.width > 0 && bellRect.height > 0),
      bellInsideViewport: Boolean(
        bellRect &&
          headerRect &&
          bellRect.left >= 0 &&
          bellRect.right <= window.innerWidth + 1
      )
    }
  })

  expect(metrics.docOverflow).toBe(false)
  expect(metrics.headerOverflow).toBe(false)
  expect(metrics.bellVisible).toBe(true)
  expect(metrics.bellInsideViewport).toBe(true)
}

test.describe('TOV-033: Notifications Center (Bell + /notifications)', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
  })

  test('TC-5.1: header bell badge shows 2, single read updates to 1, Прочитать все clears badge', async ({ page }) => {
    const pageErrors = []
    page.on('pageerror', (err) => pageErrors.push(err.message))

    await injectTelegramWebApp(page, initData)
    const apiState = await stubNotificationsApi(page)

    await page.goto('/')
    await expect(page.getByRole('heading', { name: 'Кабинет' })).toBeVisible()

    const bellLink = page.getByRole('link', { name: 'Уведомления' })
    await expect(bellLink).toBeVisible()
    const badge = bellLink.locator('.tt-bell-badge')
    await expect(badge).toHaveText('2')

    await bellLink.click()
    await expect(page).toHaveURL((url) => url.pathname === '/notifications')
    await expect(page.getByRole('heading', { name: 'Уведомления' })).toBeVisible()
    await expect(page.getByText('Подписка заканчивается')).toBeVisible()
    await expect(page.getByText('Новый партнёр в 1-м колене')).toBeVisible()
    await expect(page.getByText('Пополнение зачислено')).toBeVisible()

    const firstCard = page.locator('.notif-card').filter({ hasText: 'Подписка заканчивается' })
    await firstCard.getByRole('button', { name: 'Прочитано' }).click()

    await expect.poll(() => apiState.readIds.includes(303)).toBe(true)
    await expect(badge).toHaveText('1')
    await expect(firstCard.getByRole('button', { name: 'Прочитано' })).toHaveCount(0)

    await page.getByRole('button', { name: 'Прочитать все' }).click()
    await expect.poll(() => apiState.getReadAllCount()).toBe(1)
    await expect(badge).toHaveCount(0)
    await expect(page.getByRole('button', { name: 'Прочитать все' })).toHaveCount(0)

    expect(pageErrors).toEqual([])
  })

  test('TC-5.2: filtering by Непрочитанные and category sends query params and shows empty state', async ({ page }) => {
    const pageErrors = []
    page.on('pageerror', (err) => pageErrors.push(err.message))

    await injectTelegramWebApp(page, initData)
    const apiState = await stubNotificationsApi(page)

    await page.goto('/notifications')
    await expect(page.getByText('Подписка заканчивается')).toBeVisible()
    await expect(page.getByText('Пополнение зачислено')).toBeVisible()

    await page.getByRole('button', { name: 'Непрочитанные', exact: true }).click()
    await expect.poll(() =>
      apiState.listRequests.some((r) => r.unreadOnly === 'true' && r.category === '')
    ).toBe(true)

    await expect(page.getByText('Подписка заканчивается')).toBeVisible()
    await expect(page.getByText('Новый партнёр в 1-м колене')).toBeVisible()
    await expect(page.getByText('Пополнение зачислено')).toHaveCount(0)

    await page.getByLabel('Категория уведомлений').selectOption('wallet')
    await expect.poll(() =>
      apiState.listRequests.some((r) => r.unreadOnly === 'true' && r.category === 'wallet')
    ).toBe(true)

    await expect(page.locator('.tt-state--empty')).toBeVisible()
    await expect(page.getByText('Уведомлений пока нет')).toBeVisible()
    await expect(page.getByText('Непрочитанных уведомлений нет.')).toBeVisible()
    await expect(page.getByText('Подписка заканчивается')).toHaveCount(0)

    expect(pageErrors).toEqual([])
  })

  test('TC-5.3: zero horizontal overflow in header and page, CTA marks read and navigates to /subscription', async ({ page }) => {
    const pageErrors = []
    page.on('pageerror', (err) => pageErrors.push(err.message))

    await injectTelegramWebApp(page, initData)
    const apiState = await stubNotificationsApi(page)

    await page.goto('/')
    await expect(page.getByRole('heading', { name: 'Кабинет' })).toBeVisible()
    await assertNoOverflowAndBellVisible(page)

    const bellLink = page.getByRole('link', { name: 'Уведомления' })
    const badge = bellLink.locator('.tt-bell-badge')
    await expect(badge).toHaveText('2')

    await bellLink.click()
    await expect(page).toHaveURL((url) => url.pathname === '/notifications')
    await expect(page.getByRole('heading', { name: 'Уведомления' })).toBeVisible()
    await assertNoOverflowAndBellVisible(page)

    const subCard = page.locator('.notif-card').filter({ hasText: 'Подписка заканчивается' })
    await subCard.getByRole('button', { name: 'Продлить подписку' }).click()

    await expect.poll(() => apiState.readIds.includes(303)).toBe(true)
    await expect(page).toHaveURL((url) => url.pathname === '/subscription')
    await expect(page.getByRole('heading', { name: 'Подписка на 1 день' })).toBeVisible()
    await expect(badge).toHaveText('1')
    await assertNoOverflowAndBellVisible(page)

    expect(pageErrors).toEqual([])
  })
})
