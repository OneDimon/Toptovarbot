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

const survey14 = {
  id: 14,
  buyer_id: 990000000001,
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

const survey14Results = {
  survey: survey14,
  total_assignments: 18,
  answered_count: 3,
  responses: [
    {
      id: 101,
      survey_id: 14,
      assignment_id: 1,
      seller_id: 501,
      seller_organization: 'ООО ТехноМир',
      seller_name: 'Иван Петров',
      seller_market: 'р-к Садовод',
      seller_address: 'линия 4, пав. 12',
      response_type: 'in_stock',
      price: 28500,
      quantity: 5,
      photo_url: '/api/v1/surveys/photos/101',
      analogs: null,
      wait_days: null,
      comment: 'Новые, запечатанные, гарантия 1 год.',
      created_at: '2026-01-15T10:35:00Z'
    },
    {
      id: 102,
      survey_id: 14,
      assignment_id: 2,
      seller_id: 502,
      seller_organization: 'ИП Смирнов',
      seller_name: 'Алексей Смирнов',
      seller_market: 'ТЯК Москва',
      seller_address: 'сектор Б, 22',
      response_type: 'similar',
      price: null,
      quantity: null,
      photo_url: '/api/v1/surveys/photos/102',
      analogs: [
        {
          name: 'Honor 90 12/256',
          price: 31900,
          comment: 'Официальная поставка, цвет зелёный'
        }
      ],
      wait_days: null,
      comment: 'Можем отложить до вечера.',
      created_at: '2026-01-15T10:36:00Z'
    },
    {
      id: 103,
      survey_id: 14,
      assignment_id: 3,
      seller_id: 503,
      seller_organization: 'Салон Мобильных',
      seller_name: 'Ольга',
      seller_market: 'Горбушка',
      seller_address: 'пав. В2-14',
      response_type: 'waiting',
      price: null,
      quantity: null,
      photo_url: null,
      analogs: null,
      wait_days: 3,
      comment: 'Едет партия со склада.',
      created_at: '2026-01-15T10:37:00Z'
    }
  ]
}

async function stubSurveyApi(page) {
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const method = request.method()
    const pathname = new URL(request.url()).pathname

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
      return route.fulfill({ json: { unread_count: 0 } })
    }
    if (pathname === '/api/v1/notifications' && method === 'GET') {
      return route.fulfill({ json: { items: [], total: 0, unread_count: 0 } })
    }
    if (pathname === '/api/v1/catalog/categories/search' && method === 'GET') {
      return route.fulfill({ json: { items: [] } })
    }
    if (pathname === '/api/v1/surveys/my' && method === 'GET') {
      return route.fulfill({ json: { total: 1, items: [survey14] } })
    }
    if (pathname === '/api/v1/surveys/14/results' && method === 'GET') {
      return route.fulfill({ json: survey14Results })
    }
    if (pathname.startsWith('/api/v1/surveys/photos/') && method === 'GET') {
      return route.fulfill({ status: 200, contentType: 'image/png', body: ONE_BY_ONE_PNG })
    }
    return route.fulfill({ status: 404, json: { error: { code: 'not_found' } } })
  })
}

test.describe('TOV-035: Embedded survey history and results card grid', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
    await stubSurveyApi(page)
    await injectTelegramWebApp(page, initData)
  })

  test('POS: /surveys/new embeds "История моих опросов" under form with "хонор 15" and no top history link', async ({ page }) => {
    const pageErrors = []
    page.on('pageerror', (err) => pageErrors.push(err.message))

    await page.goto('/surveys/new')

    await expect(page.getByRole('heading', { name: 'Онлайн-опрос продавцов' })).toBeVisible()
    await expect(page.locator('a[href="/surveys/history"]')).toHaveCount(0)

    const form = page.locator('form.survey-create__form')
    const embeddedHistory = page.locator('section.buyer-surveys')
    await expect(form).toBeVisible()
    await expect(embeddedHistory).toBeVisible()

    await expect(embeddedHistory.getByRole('heading', { name: 'История моих опросов' })).toBeVisible()
    await expect(embeddedHistory.locator('.buyer-surveys__new-link')).toHaveCount(0)

    const formBox = await form.boundingBox()
    const historyBox = await embeddedHistory.boundingBox()
    expect(formBox && historyBox).toBeTruthy()
    expect(historyBox.y).toBeGreaterThanOrEqual(formBox.y + formBox.height - 1)

    const card = embeddedHistory.locator('.survey-card').first()
    await expect(card).toBeVisible()
    await expect(card.locator('.survey-card__title')).toHaveText('хонор 15')
    await expect(card.locator('.survey-card__progress')).toHaveText('Ответов: 3 из 18')

    await page.setViewportSize({ width: 390, height: 844 })
    const hasOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    )
    expect(hasOverflow).toBe(false)
    expect(pageErrors).toEqual([])
  })

  test('POS: /surveys/14/results renders .results-grid with .result-card items and no overflow at 390px', async ({ page }) => {
    const pageErrors = []
    page.on('pageerror', (err) => pageErrors.push(err.message))

    await page.goto('/surveys/14/results')

    await expect(page.getByRole('link', { name: '← К опросам' })).toHaveAttribute('href', '/surveys/new')
    await expect(page.getByRole('heading', { name: 'хонор 15' })).toBeVisible()
    await expect(page.locator('.survey-results__status')).toHaveText('Активен')
    await expect(page.locator('.survey-results__progress')).toHaveText('Ответов: 3 из 18')

    const grid = page.locator('.results-grid')
    await expect(grid).toBeVisible()

    const cards = grid.locator('.result-card')
    await expect(cards).toHaveCount(3)

    const inStockCard = cards.nth(0)
    await expect(inStockCard.locator('.result-card__seller-link')).toHaveText('ООО ТехноМир')
    await expect(inStockCard.locator('.result-card__seller-link')).toHaveAttribute('href', '/sellers/501')
    await expect(inStockCard.locator('.result-card__badge')).toHaveText('В наличии')
    await expect(inStockCard.locator('.result-card__price-pill')).toHaveText('28 500 ₽')
    await expect(inStockCard.locator('.result-card__stock')).toHaveText('В наличии: 5 шт.')

    const similarCard = cards.nth(1)
    await expect(similarCard.locator('.result-card__seller-link')).toHaveText('ИП Смирнов')
    await expect(similarCard.locator('.result-card__badge')).toHaveText('Похожий товар')
    await expect(similarCard).toContainText('Honor 90 12/256')
    await expect(similarCard.locator('.result-card__price-pill')).toHaveText('31 900 ₽')

    const waitingCard = cards.nth(2)
    await expect(waitingCard.locator('.result-card__seller-link')).toHaveText('Салон Мобильных')
    await expect(waitingCard.locator('.result-card__badge')).toHaveText('Ожидается (3 дн.)')
    await expect(waitingCard.locator('.result-card__waiting')).toHaveText('Поставка через 3 дн.')

    await page.setViewportSize({ width: 390, height: 844 })
    const hasOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    )
    expect(hasOverflow).toBe(false)
    expect(pageErrors).toEqual([])
  })
})
