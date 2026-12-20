const { test, expect } = require('@playwright/test')
const { injectTelegramWebApp } = require('./helpers')

const initData = new URLSearchParams({
  user: JSON.stringify({ id: 990000000001, first_name: 'QA' }),
  auth_date: '1700000000',
  hash: 'fixture-validated-by-the-api-stub'
}).toString()

const ONE_BY_ONE_PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=',
  'base64'
)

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

const rolesState = {
  buyer: { ready: true, missing: [], city: 'Москва' },
  seller: { ready: false, missing: ['name_of_place', 'address', 'organization', 'contacts'], organization: null, location: null, contacts: [] },
  loader: { ready: false, missing: ['name_of_place'], location: null }
}

async function stubBuyerSurveysApi(page, options = {}) {
  const getItems = options.getItems || (() => [])
  const requestedStatuses = options.requestedStatuses || []
  const onCancel = options.onCancel

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const method = request.method()
    const url = new URL(request.url())
    const pathname = url.pathname

    if (pathname === '/api/v1/auth/telegram-webapp' && method === 'POST') {
      return route.fulfill({ json: { user: profile, onboarding_required: false } })
    }
    if (pathname === '/api/v1/me' && method === 'GET') {
      return route.fulfill({ json: profile })
    }
    if (pathname === '/api/v1/me/roles' && method === 'GET') {
      return route.fulfill({ json: rolesState })
    }
    if (pathname === '/api/v1/subscriptions/me' && method === 'GET') {
      return route.fulfill({ json: { active: false, date_end_subscription: null } })
    }
    if (pathname === '/api/v1/surveys/my' && method === 'GET') {
      const statusParam = url.searchParams.get('status')
      requestedStatuses.push(statusParam)
      const allItems = getItems(statusParam)
      const filtered = statusParam ? allItems.filter((item) => item.status === statusParam) : allItems
      return route.fulfill({ json: { total: filtered.length, items: filtered } })
    }
    if (pathname.startsWith('/api/v1/surveys/photos/') && method === 'GET') {
      return route.fulfill({ status: 200, contentType: 'image/png', body: ONE_BY_ONE_PNG })
    }
    const cancelMatch = pathname.match(/^\/api\/v1\/surveys\/(\d+)\/cancel$/)
    if (cancelMatch && method === 'POST' && onCancel) {
      return onCancel(route, Number(cancelMatch[1]))
    }
    return route.fulfill({ status: 404, json: { error: { code: 'not_found' } } })
  })
}

test.describe('TOV-035: Buyer survey history', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
  })

  test('POS: navigates from "/" via "Мои опросы", renders survey card with photo, progress and results link without overflow', async ({ page }) => {
    const surveys = [
      {
        id: 14,
        category_id: 10,
        category_name: 'Электроника → Смартфоны → Honor',
        product_name: 'хонор 15',
        photo_url: '/api/v1/surveys/photos/55',
        status: 'active',
        result_hash: 'hash-14',
        assigned_sellers_count: 18,
        answered_count: 3,
        created_at: '2026-01-15T10:30:00Z',
        expires_at: '2026-01-15T11:00:00Z',
        is_expired: false
      }
    ]

    await stubBuyerSurveysApi(page, { getItems: () => surveys })
    await injectTelegramWebApp(page, initData)

    await page.goto('/')

    const buyerCard = page.locator('.tt-role--buyer')
    const historyButton = buyerCard.getByRole('link', { name: 'Мои опросы' })
    await expect(historyButton).toBeVisible()
    await historyButton.click()

    await expect(page).toHaveURL(/\/surveys\/history/)
    await expect(page.getByRole('heading', { name: 'Мои онлайн-опросы' })).toBeVisible()

    const card = page.locator('.survey-card').first()
    await expect(card).toBeVisible()
    await expect(card.locator('.survey-card__title')).toHaveText('хонор 15')
    await expect(card.locator('.survey-card__progress')).toHaveText('Ответов: 3 из 18')

    const photo = card.locator('img.survey-card__photo')
    await expect(photo).toBeVisible()
    await expect(photo).toHaveAttribute('src', '/api/v1/surveys/photos/55')

    const resultsLink = card.getByRole('link', { name: 'Результаты' })
    await expect(resultsLink).toBeVisible()
    await expect(resultsLink).toHaveAttribute('href', '/surveys/14/results')

    const hasOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    )
    expect(hasOverflow).toBe(false)
  })

  test('NEU: switching status filter to draft sends status=draft and shows empty-state', async ({ page }) => {
    const requestedStatuses = []
    const surveys = [
      {
        id: 14,
        category_id: 10,
        category_name: 'Электроника → Смартфоны → Honor',
        product_name: 'хонор 15',
        photo_url: '/api/v1/surveys/photos/55',
        status: 'active',
        result_hash: 'hash-14',
        assigned_sellers_count: 18,
        answered_count: 3,
        created_at: '2026-01-15T10:30:00Z',
        expires_at: '2026-01-15T11:00:00Z',
        is_expired: false
      }
    ]

    await stubBuyerSurveysApi(page, {
      getItems: () => surveys,
      requestedStatuses
    })
    await injectTelegramWebApp(page, initData)

    await page.goto('/surveys/history')
    await expect(page.locator('.survey-card')).toHaveCount(1)

    await page.locator('#buyer-surveys-status').selectOption('draft')

    await expect(page.locator('.buyer-surveys__empty')).toContainText('У вас пока нет онлайн-опросов')
    await expect(page.locator('.survey-card')).toHaveCount(0)
    expect(requestedStatuses).toContain('draft')
  })

  test('POS: cancels active survey without reload and shows "Время вышло" on expired active survey', async ({ page }) => {
    let surveys = [
      {
        id: 14,
        category_id: 10,
        category_name: 'Электроника',
        product_name: 'хонор 15',
        photo_url: '/api/v1/surveys/photos/55',
        status: 'active',
        result_hash: 'hash-14',
        assigned_sellers_count: 18,
        answered_count: 3,
        created_at: '2026-01-15T10:30:00Z',
        expires_at: '2026-01-15T11:00:00Z',
        is_expired: false
      },
      {
        id: 15,
        category_id: 10,
        category_name: 'Электроника',
        product_name: 'Просроченный опрос',
        photo_url: null,
        status: 'active',
        result_hash: 'hash-15',
        assigned_sellers_count: 5,
        answered_count: 1,
        created_at: '2026-01-15T09:00:00Z',
        expires_at: '2026-01-15T09:30:00Z',
        is_expired: true
      }
    ]
    let cancelledId = null

    await stubBuyerSurveysApi(page, {
      getItems: () => surveys,
      onCancel: (route, surveyId) => {
        cancelledId = surveyId
        surveys = surveys.map((item) => (
          item.id === surveyId ? { ...item, status: 'cancelled' } : item
        ))
        return route.fulfill({
          json: {
            id: surveyId,
            buyer_id: 990000000001,
            product_name: 'хонор 15',
            status: 'cancelled',
            result_hash: 'hash-14',
            assigned_sellers_count: 18,
            created_at: '2026-01-15T10:30:00Z'
          }
        })
      }
    })
    await injectTelegramWebApp(page, initData)

    await page.goto('/surveys/history')

    const cards = page.locator('.survey-card')
    await expect(cards).toHaveCount(2)

    const activeCard = cards.nth(0)
    const expiredCard = cards.nth(1)

    await expect(expiredCard.locator('.survey-card__expired')).toHaveText('Время вышло')
    await expect(expiredCard.getByRole('button', { name: 'Отменить' })).toHaveCount(0)

    await activeCard.getByRole('button', { name: 'Отменить' }).click()
    expect(cancelledId).toBe(14)

    await expect(activeCard.locator('.survey-card__status')).toHaveText('Отменён')
    await expect(activeCard.getByRole('button', { name: 'Отменить' })).toHaveCount(0)
  })
})
