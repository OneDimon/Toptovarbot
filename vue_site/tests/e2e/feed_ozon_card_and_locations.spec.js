const { test, expect } = require('@playwright/test')
const { injectTelegramWebApp } = require('./helpers')

const initData = new URLSearchParams({
  user: JSON.stringify({ id: 990000000001, first_name: 'BuyerQA' }),
  auth_date: '1700000000',
  hash: 'fixture-validated-by-the-api-stub'
}).toString()

const userProfile = {
  user_id: 990000000001,
  name: 'BuyerQA',
  city: 'Москва',
  role: 'buyer',
  rights: 'user',
  subscription: false,
  offerta: true,
  tfone: '+12025550123',
  onboarding_required: false
}

const MARKETS = [
  'Апрашка',
  'Бывш. гостиница Хмельницкий',
  'Поставщики из Китая',
  'р-к Садовод',
  'р-к Южные ворота',
  'Северные ворота',
  'Склад Восток',
  'ТЯК Москва'
]

const FEED_ITEMS = [
  {
    id: 501,
    user_id: 7001,
    name: 'Куртка зимняя опт',
    description: 'Живое фото с точки, размеры 46–54',
    category: 'Одежда',
    category_two: 'Верхняя',
    category_three: 'Куртки',
    price: 1500,
    quantity: 120,
    photo_url: '/api/v1/products/501/photo',
    date_publication: '2026-12-23',
    published_at: '2026-12-23T09:15:00Z',
    seller_organization: 'ИП Север',
    seller_market: 'р-к Южные ворота',
    seller_location_summary: 'линия 4, пав 12',
    seller_rating_avg: 4.8,
    seller_rating_count: 14
  },
  {
    id: 502,
    user_id: 7002,
    name: 'Ботинки демисезон',
    description: 'Без указанного остатка',
    category: 'Обувь',
    category_two: '',
    category_three: '',
    price: 2100,
    quantity: null,
    photo_url: '/api/v1/products/502/photo',
    date_publication: '2026-12-22',
    published_at: '2026-12-22T14:00:00Z',
    seller_organization: 'Склад Восток',
    seller_market: 'Склад Восток',
    seller_location_summary: 'ул. Складская 1',
    seller_rating_avg: 0,
    seller_rating_count: 0
  }
]

const ONE_PIXEL_PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==',
  'base64'
)

async function stubApi(page, { publishedPayloads = [] } = {}) {
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const method = request.method()
    const url = new URL(request.url())
    const pathname = url.pathname

    if (pathname === '/api/v1/auth/telegram-webapp' && method === 'POST') {
      return route.fulfill({ json: { user: userProfile, onboarding_required: false } })
    }
    if ((pathname === '/api/v1/auth/me' || pathname === '/api/v1/me') && method === 'GET') {
      return route.fulfill({ json: userProfile })
    }
    if (pathname === '/api/v1/me/roles' && method === 'GET') {
      return route.fulfill({
        json: {
          buyer: { ready: true, missing: [], city: 'Москва' },
          seller: { ready: true, missing: [], organization: 'QA Точка', location: { name_of_place: 'р-к Садовод' }, contacts: [] },
          loader: { ready: false, missing: ['name_of_place'], location: null }
        }
      })
    }
    if (pathname === '/api/v1/products/feed' && method === 'GET') {
      return route.fulfill({
        json: {
          items: FEED_ITEMS,
          next_cursor: null,
          has_more: false,
          categories: ['Одежда', 'Обувь'],
          markets: MARKETS
        }
      })
    }
    if (pathname.match(/^\/api\/v1\/products\/\d+\/photo$/) && method === 'GET') {
      return route.fulfill({ contentType: 'image/png', body: ONE_PIXEL_PNG })
    }
    if (pathname === '/api/v1/catalog/categories/search' && method === 'GET') {
      return route.fulfill({
        json: {
          items: [
            { id: 1, category_one: 'Одежда', category_two: 'Верхняя', category_three: 'Куртки', score: 1 }
          ]
        }
      })
    }
    if (pathname === '/api/v1/products/photos' && method === 'POST') {
      return route.fulfill({ status: 201, json: { photo_url: '/api/v1/products/photos/11111111-1111-1111-1111-111111111111' } })
    }
    if (pathname === '/api/v1/products/publish' && method === 'POST') {
      const body = request.postDataJSON()
      publishedPayloads.push(body)
      return route.fulfill({
        json: {
          product: {
            id: 901,
            user_id: userProfile.user_id,
            ...body,
            date_publication: '2026-12-23',
            available: true,
            publication_status: 'published',
            outbox_event_id: 77
          },
          outbox_event_id: 77,
          idempotent_replay: false
        }
      })
    }
    return route.fulfill({ status: 404, json: { error: { code: 'not_found', message: 'Not found' } } })
  })
}

test.describe('TOV-037: Ozon feed, detail modal clarify flow, and all markets', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
  })

  test('POS + BND + NEU: all markets appear, 2-col mobile grid, detail modal clarify flow and no-qty fallback', async ({ page }, testInfo) => {
    const pageErrors = []
    page.on('pageerror', (err) => pageErrors.push(err.message))

    await injectTelegramWebApp(page, initData)
    await stubApi(page)

    await page.goto('/feed')
    const marketSelect = page.getByLabel('Рынок')
    for (const mkt of MARKETS) {
      await expect(marketSelect.locator('option', { hasText: mkt })).toHaveCount(1)
    }

    const cards = page.locator('.feed-card')
    await expect(cards).toHaveCount(2)
    await expect(cards.nth(0)).toContainText('~120 шт.')
    await expect(cards.nth(0)).toContainText('4.8 (14)')

    if (testInfo.project.name.endsWith('mobile')) {
      const b1 = await cards.nth(0).boundingBox()
      const b2 = await cards.nth(1).boundingBox()
      expect(Math.abs(b2.y - b1.y)).toBeLessThan(5)
      expect(b2.x).toBeGreaterThan(b1.x)
    }

    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth
    )
    expect(overflow).toBe(false)

    // Open detail modal on item with quantity
    await cards.nth(0).click()
    const dialog = page.getByRole('dialog', { name: 'Куртка зимняя опт' })
    await expect(dialog).toBeVisible()
    await expect(dialog).toContainText('~120 шт.')
    await expect(dialog).toContainText('Наличие не всегда соответствует')
    await dialog.getByRole('button', { name: 'Уточнить' }).click()
    await expect(dialog.getByRole('link', { name: /Спросить этого продавца/ })).toHaveAttribute('href', '/users/7001')
    await expect(dialog.getByRole('link', { name: /Опросить всех продавцов онлайн/ })).toHaveAttribute('href', '/surveys/new')
    await expect(dialog.getByRole('link', { name: 'Перейти к подписке' })).toHaveAttribute('href', '/subscription')

    await dialog.getByRole('button', { name: 'Закрыть карточку' }).click()
    await expect(dialog).toHaveCount(0)

    // Item without quantity shows "По запросу"
    await cards.nth(1).click()
    const dialog2 = page.getByRole('dialog', { name: 'Ботинки демисезон' })
    await expect(dialog2).toContainText('По запросу')
    await dialog2.getByRole('button', { name: 'Закрыть карточку' }).click()

    expect(pageErrors).toEqual([])
  })

  test('POS: /publish submits optional quantity field', async ({ page }) => {
    const publishedPayloads = []
    await injectTelegramWebApp(page, initData)
    await stubApi(page, { publishedPayloads })

    await page.goto('/publish')
    const form = page.locator('form.publish-form')
    await form.locator('input[type="text"]').first().fill('Свитер опт')
    await form.locator('textarea').fill('Тёплый свитер')
    const catInput = page.getByRole('combobox', { name: 'Категория товара' })
    await catInput.fill('Куртки')
    await page.getByRole('option').first().click()
    await form.locator('input[type="number"]').fill('950')
    await form.locator('input[inputmode="numeric"]').fill('50')
    await form.locator('.tt-photo input[type="file"]').setInputFiles({
      name: 'product.png',
      mimeType: 'image/png',
      buffer: ONE_PIXEL_PNG
    })
    await page.getByRole('button', { name: 'Опубликовать товар' }).click()

    await expect.poll(() => publishedPayloads.length).toBe(1)
    expect(publishedPayloads[0].quantity).toBe(50)
  })
})
