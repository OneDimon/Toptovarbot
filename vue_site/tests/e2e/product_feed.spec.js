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

const FEED_ITEMS = [
  {
    id: 105,
    user_id: 501,
    name: 'Кроссовки Nike Air',
    description: 'Оригинальная партия, размеры 40-45',
    category: 'Обувь',
    category_two: 'Кроссовки',
    category_three: '',
    price: 4500,
    photo: '/api/v1/products/105/photo',
    photo_url: '/api/v1/products/105/photo',
    date_publication: '2026-12-20',
    published_at: '2026-12-20T12:00:00Z',
    available: true,
    seller_name: 'Магазин Обувь',
    organization: 'Магазин Обувь',
    market: 'р-к Садовод',
    name_of_place: 'р-к Садовод',
    location: 'р-к Садовод, линия 1, место 12'
  },
  {
    id: 104,
    user_id: 502,
    name: 'Чехол MagSafe',
    description: 'Прозрачный силикон для iPhone',
    category: 'Электроника',
    category_two: 'Аксессуары',
    category_three: '',
    price: 350,
    photo: '/api/v1/products/104/photo',
    photo_url: '/api/v1/products/104/photo',
    date_publication: '2026-12-20',
    published_at: '2026-12-20T11:30:00Z',
    available: true,
    seller_name: 'Техно Мир',
    organization: 'Техно Мир',
    market: 'ТЯК Москва',
    name_of_place: 'ТЯК Москва',
    location: 'ТЯК Москва, сектор Б'
  },
  {
    id: 103,
    user_id: 503,
    name: 'Ботинки зимние',
    description: 'Натуральная кожа и мех',
    category: 'Обувь',
    category_two: 'Ботинки',
    category_three: '',
    price: 5900,
    photo: '/api/v1/products/103/photo',
    photo_url: '/api/v1/products/103/photo',
    date_publication: '2026-12-20',
    published_at: '2026-12-20T11:00:00Z',
    available: true,
    seller_name: 'Обувной ряд',
    organization: 'Обувной ряд',
    market: 'р-к Садовод',
    name_of_place: 'р-к Садовод',
    location: 'р-к Садовод, линия 4'
  },
  {
    id: 102,
    user_id: 501,
    name: 'Лоферы классические',
    description: 'Повседневная модель, опт от 5 пар',
    category: 'Обувь',
    category_two: 'Лоферы',
    category_three: '',
    price: 3800,
    photo: '/api/v1/products/102/photo',
    photo_url: '/api/v1/products/102/photo',
    date_publication: '2026-12-20',
    published_at: '2026-12-20T10:30:00Z',
    available: true,
    seller_name: 'Магазин Обувь',
    organization: 'Магазин Обувь',
    market: 'р-к Садовод',
    name_of_place: 'р-к Садовод',
    location: 'р-к Садовод, линия 1, место 12'
  },
  {
    id: 101,
    user_id: 504,
    name: 'Наушники TWS Pro',
    description: 'Шумоподавление, кейс USB-C',
    category: 'Электроника',
    category_two: 'Аудио',
    category_three: '',
    price: 1900,
    photo: '/api/v1/products/101/photo',
    photo_url: '/api/v1/products/101/photo',
    date_publication: '2026-12-20',
    published_at: '2026-12-20T10:00:00Z',
    available: true,
    seller_name: 'Аудио Точка',
    organization: 'Аудио Точка',
    market: 'ТЯК Москва',
    name_of_place: 'ТЯК Москва',
    location: 'ТЯК Москва, сектор В'
  }
]

const PAGE_SIZE = 3

async function stubFeedApi(page, { authenticated, feedRequests }) {
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const method = request.method()
    const url = new URL(request.url())
    const pathname = url.pathname

    if (pathname === '/api/v1/auth/telegram-webapp' && method === 'POST') {
      return route.fulfill({ json: { user: profile, onboarding_required: false } })
    }
    if ((pathname === '/api/v1/auth/me' || pathname === '/api/v1/me') && method === 'GET') {
      if (!authenticated) {
        return route.fulfill({ status: 401, json: { error: { code: 'unauthorized', message: 'Unauthorized' } } })
      }
      return route.fulfill({ json: profile })
    }
    if (pathname === '/api/v1/me/roles' && method === 'GET') {
      if (!authenticated) {
        return route.fulfill({ status: 401, json: { error: { code: 'unauthorized' } } })
      }
      return route.fulfill({
        json: {
          buyer: { ready: true, missing: [], city: 'Москва' },
          seller: { ready: false, missing: ['name_of_place'], organization: null, location: null, contacts: [] },
          loader: { ready: false, missing: ['name_of_place'], location: null }
        }
      })
    }
    if (pathname === '/api/v1/subscriptions/me' && method === 'GET') {
      if (!authenticated) {
        return route.fulfill({ status: 401, json: { error: { code: 'unauthorized' } } })
      }
      return route.fulfill({ json: { active: false, date_end_subscription: null } })
    }
    if (pathname === '/api/v1/catalog/categories/search' && method === 'GET') {
      return route.fulfill({
        json: {
          items: [
            { id: 1, hash: 'cat-shoes', category_one: 'Обувь', category_two: '', category_three: '' },
            { id: 2, hash: 'cat-elec', category_one: 'Электроника', category_two: '', category_three: '' }
          ]
        }
      })
    }
    if (pathname === '/api/v1/products/feed' && method === 'GET') {
      const q = (url.searchParams.get('q') || '').trim()
      const category = (url.searchParams.get('category') || '').trim()
      const market = (url.searchParams.get('market') || '').trim()
      const cursor = url.searchParams.get('cursor') || ''
      const limit = Number(url.searchParams.get('limit') || PAGE_SIZE)

      feedRequests.push({ q, category, market, cursor, limit })

      let filtered = FEED_ITEMS.slice()
      if (category) {
        const needle = category.toLowerCase()
        filtered = filtered.filter((item) => item.category.toLowerCase().includes(needle))
      }
      if (market) {
        const needle = market.toLowerCase()
        filtered = filtered.filter((item) => item.market.toLowerCase().includes(needle))
      }
      if (q) {
        const needle = q.toLowerCase()
        filtered = filtered.filter(
          (item) =>
            item.name.toLowerCase().includes(needle) ||
            item.description.toLowerCase().includes(needle)
        )
      }
      if (cursor) {
        const cursorNum = Number(cursor)
        if (!Number.isNaN(cursorNum)) {
          filtered = filtered.filter((item) => item.id < cursorNum)
        }
      }

      const pageLimit = Math.min(limit || PAGE_SIZE, PAGE_SIZE)
      const items = filtered.slice(0, pageLimit)
      const hasMore = filtered.length > pageLimit
      const nextCursor = hasMore && items.length ? String(items[items.length - 1].id) : null

      return route.fulfill({
        json: {
          items,
          next_cursor: nextCursor,
          has_more: hasMore,
          categories: ['Обувь', 'Электроника'],
          markets: ['р-к Садовод', 'ТЯК Москва']
        }
      })
    }
    if (/^\/api\/v1\/products\/\d+\/photo$/.test(pathname) && method === 'GET') {
      return route.fulfill({ status: 200, contentType: 'image/png', body: ONE_BY_ONE_PNG })
    }
    return route.fulfill({ status: 404, json: { error: { code: 'not_found' } } })
  })
}

async function setFilterField(page, labelRegex, value) {
  const field = page.getByLabel(labelRegex).or(page.getByPlaceholder(labelRegex)).first()
  await expect(field).toBeVisible()
  const tagName = await field.evaluate((el) => el.tagName)
  if (tagName === 'SELECT') {
    await field.selectOption(value)
    return
  }
  await field.fill(value)
  const option = page.getByRole('option', { name: new RegExp(value, 'i') }).first()
  if (await option.isVisible().catch(() => false)) {
    await option.click()
  }
}

async function submitFiltersIfButtonPresent(page) {
  const submitBtn = page.getByRole('button', { name: /Показать|Найти|Применить/i }).first()
  if (await submitBtn.isVisible().catch(() => false)) {
    await submitBtn.click()
  }
}

test.describe('TOV-031: Public Product Feed (/feed)', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
  })

  test('TC-3.1: guest opens /feed directly without redirect, sees cards, photos and login link', async ({ page }) => {
    const feedRequests = []
    await stubFeedApi(page, { authenticated: false, feedRequests })

    await page.goto('/feed')

    await expect(page).toHaveURL((url) => url.pathname === '/feed')
    await expect(page.getByText('Кроссовки Nike Air')).toBeVisible()
    await expect(page.getByText('Чехол MagSafe')).toBeVisible()
    await expect(page.getByText('Ботинки зимние')).toBeVisible()
    expect(feedRequests.length).toBeGreaterThanOrEqual(1)

    const firstPhoto = page.locator('img[src*="/api/v1/products/105/photo"]').first()
    await expect(firstPhoto).toBeVisible()

    const loginLink = page.getByRole('link', { name: 'Войти в кабинет' })
    await expect(loginLink).toBeVisible()
    await expect(loginLink).toHaveAttribute('href', '/login')
  })

  test('TC-3.2: user without subscription opens Лента tab, paginates via cursor, filters feed without overflow', async ({ page }, testInfo) => {
    const feedRequests = []
    await stubFeedApi(page, { authenticated: true, feedRequests })
    await injectTelegramWebApp(page, initData)

    await page.goto('/')
    await expect(page.getByRole('heading', { name: 'Кабинет' })).toBeVisible()

    const nav = testInfo.project.name.endsWith('mobile')
      ? page.locator('.tt-mobile-nav')
      : page.locator('.tt-desktop-nav')
    await nav.getByRole('link', { name: 'Лента', exact: true }).click()

    await expect(page).toHaveURL((url) => url.pathname === '/feed')
    await expect(page.getByText('Кроссовки Nike Air')).toBeVisible()
    await expect(page.getByText('Ботинки зимние')).toBeVisible()
    await expect(page.getByText('Лоферы классические')).toHaveCount(0)

    const cards = page.locator('.feed-card')
    await expect(cards).toHaveCount(3)
    const box1 = await cards.nth(0).boundingBox()
    const box2 = await cards.nth(1).boundingBox()
    const box3 = await cards.nth(2).boundingBox()
    expect(box1 && box2 && box3).toBeTruthy()
    if (testInfo.project.name.endsWith('mobile')) {
      expect(Math.abs(box2.y - box1.y)).toBeLessThan(5)
      expect(box2.x).toBeGreaterThan(box1.x)
      expect(box3.y).toBeGreaterThan(box1.y)
    } else {
      expect(Math.abs(box2.y - box1.y)).toBeLessThan(5)
      expect(Math.abs(box3.y - box1.y)).toBeLessThan(5)
      expect(box2.x).toBeGreaterThan(box1.x)
      expect(box3.x).toBeGreaterThan(box2.x)
    }

    const loadMoreBtn = page.getByRole('button', { name: 'Загрузить ещё' })
    await expect(loadMoreBtn).toBeVisible()
    await loadMoreBtn.click()

    await expect.poll(() => feedRequests.some((r) => r.cursor === '103')).toBe(true)
    await expect(page.getByText('Лоферы классические')).toBeVisible()
    await expect(page.getByText('Наушники TWS Pro')).toBeVisible()

    for (const item of FEED_ITEMS) {
      await expect(page.getByText(item.name, { exact: true })).toHaveCount(1)
    }

    const overflowAfterLoadMore = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth
    )
    expect(overflowAfterLoadMore).toBe(false)

    await setFilterField(page, /категор/i, 'Обувь')
    await setFilterField(page, /рынок/i, 'р-к Садовод')
    await setFilterField(page, /поиск/i, 'Кроссовки')
    await submitFiltersIfButtonPresent(page)

    await expect.poll(() =>
      feedRequests.some(
        (r) =>
          r.category.includes('Обувь') &&
          r.market.includes('Садовод') &&
          r.q.includes('Кроссовки')
      )
    ).toBe(true)

    await expect(page.getByText('Кроссовки Nike Air')).toBeVisible()
    await expect(page.getByText('Чехол MagSafe')).toHaveCount(0)

    const overflowAfterFilter = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth
    )
    expect(overflowAfterFilter).toBe(false)
  })

  test('TC-3.3: product photo img src points to /api/v1/products/{id}/photo and empty filter shows clean empty state', async ({ page }) => {
    const feedRequests = []
    await stubFeedApi(page, { authenticated: true, feedRequests })
    await injectTelegramWebApp(page, initData)

    await page.goto('/feed')
    await expect(page.getByText('Кроссовки Nike Air')).toBeVisible()

    const photoImg = page.locator('img[src="/api/v1/products/105/photo"]').first()
    await expect(photoImg).toBeVisible()
    await expect.poll(() =>
      photoImg.evaluate((img) => img.complete && img.naturalWidth > 0)
    ).toBe(true)

    await setFilterField(page, /поиск/i, 'несуществующий-товар-xyz')
    await submitFiltersIfButtonPresent(page)

    await expect.poll(() => feedRequests.some((r) => r.q === 'несуществующий-товар-xyz')).toBe(true)
    await expect(page.getByText('Кроссовки Nike Air')).toHaveCount(0)
    await expect(page.locator('.tt-state--empty, [role="status"]').first()).toBeVisible()
    await expect(page.getByRole('alert')).toHaveCount(0)
  })
})
