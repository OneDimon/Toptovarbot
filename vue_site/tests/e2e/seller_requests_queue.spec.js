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

async function stubSellerApi(page, options = {}) {
  const pendingCount = options.pendingCount ?? 0
  const getRequests = options.getRequests || (() => [])
  const onPhotoUpload = options.onPhotoUpload
  const onRespond = options.onRespond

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
    if (pathname === '/api/v1/surveys/seller/requests/count' && method === 'GET') {
      return route.fulfill({ json: { pending_count: pendingCount } })
    }
    if (pathname === '/api/v1/surveys/seller/requests' && method === 'GET') {
      expect(url.searchParams.get('status')).toBe('pending')
      return route.fulfill({ json: getRequests() })
    }
    if (pathname.startsWith('/api/v1/surveys/photos/') && method === 'GET') {
      return route.fulfill({ status: 200, contentType: 'image/png', body: ONE_BY_ONE_PNG })
    }
    if (pathname === '/api/v1/surveys/photos' && method === 'POST' && onPhotoUpload) {
      return onPhotoUpload(route, request)
    }
    const respondMatch = pathname.match(/^\/api\/v1\/surveys\/assignments\/(\d+)\/respond$/)
    if (respondMatch && method === 'POST' && onRespond) {
      return onRespond(route, request, Number(respondMatch[1]))
    }
    return route.fulfill({ status: 404, json: { error: { code: 'not_found' } } })
  })
}

test.describe('TOV-035: Seller incoming requests queue and badge', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
  })

  test('POS: shows pending count badge 2 on Seller "Входящие запросы" button', async ({ page }) => {
    await stubSellerApi(page, { pendingCount: 2 })
    await injectTelegramWebApp(page, initData)

    await page.goto('/')

    const sellerCard = page.locator('.tt-role--seller')
    const requestsLink = sellerCard.locator('a[href="/seller/requests"]')
    await expect(requestsLink).toBeVisible()
    await expect(requestsLink).toContainText('Входящие запросы')
    await expect(requestsLink).not.toHaveClass(/tt-button--live/)

    const badge = requestsLink.locator('.tt-count-badge')
    await expect(badge).toBeVisible()
    await expect(badge).toHaveText('2')
    await expect(badge).toHaveAttribute('aria-label', 'Неотвеченных запросов: 2')
  })

  test('POS: renders 1 request at a time with timer, uploads photo via PhotoUploadField, responds and shows next request', async ({ page }) => {
    const tracker = { photoUploads: 0, responds: 0, lastRespondPayload: null }
    let queue = [
      {
        assignment_id: 101,
        survey_id: 10,
        seller_id: 990000000001,
        status: 'pending',
        category_id: 10,
        category_name: 'Электроника → Смартфоны → Apple',
        product_name: 'iPhone 15 Pro',
        photo_url: '/api/v1/surveys/photos/11',
        remaining_seconds: 1200,
        is_expired: false,
        created_at: '2026-01-01T10:00:00Z'
      },
      {
        assignment_id: 102,
        survey_id: 11,
        seller_id: 990000000001,
        status: 'pending',
        category_id: 11,
        category_name: 'Электроника → Смартфоны → Samsung',
        product_name: 'Samsung Galaxy S24',
        photo_url: '/api/v1/surveys/photos/12',
        remaining_seconds: 900,
        is_expired: false,
        created_at: '2026-01-01T10:05:00Z'
      }
    ]

    await stubSellerApi(page, {
      getRequests: () => queue,
      onPhotoUpload: (route) => {
        tracker.photoUploads += 1
        return route.fulfill({ status: 201, json: { photo_url: '/api/v1/surveys/photos/99' } })
      },
      onRespond: (route, request, assignmentId) => {
        expect(assignmentId).toBe(101)
        tracker.responds += 1
        tracker.lastRespondPayload = request.postDataJSON()
        queue = queue.filter((item) => item.assignment_id !== assignmentId)
        return route.fulfill({
          json: {
            id: 501,
            survey_id: 10,
            assignment_id: assignmentId,
            seller_id: 990000000001,
            response_type: tracker.lastRespondPayload.response_type,
            price: tracker.lastRespondPayload.price,
            quantity: tracker.lastRespondPayload.quantity,
            photo_url: tracker.lastRespondPayload.photo_url,
            comment: tracker.lastRespondPayload.comment,
            created_at: '2026-01-01T10:10:00Z'
          }
        })
      }
    })
    await injectTelegramWebApp(page, initData)

    await page.goto('/seller/requests')

    await expect(page.locator('.request-card__counter')).toHaveText('Запрос 1 из 2')
    await expect(page.locator('.request-card__title')).toHaveText('iPhone 15 Pro')
    await expect(page.getByText('Samsung Galaxy S24')).toHaveCount(0)
    await expect(page.locator('.request-card__timer')).toHaveText(/^\d{2}:\d{2}$/)
    await expect(page.locator('input[type="url"]')).toHaveCount(0)

    const photoField = page.locator('.request-card__form .tt-photo')
    await expect(photoField).toBeVisible()
    await photoField.locator('input[type="file"]').setInputFiles({
      name: 'answer.png',
      mimeType: 'image/png',
      buffer: ONE_BY_ONE_PNG
    })
    await expect(photoField.locator('.tt-photo__preview img')).toBeVisible()

    await page.locator('#seller-response-price').fill('75000')
    await page.locator('#seller-response-quantity').fill('2')
    await page.locator('#seller-response-comment').fill('В наличии запечатанный')

    await page.getByRole('button', { name: 'Ответить' }).click()

    await expect(page.locator('.seller-requests__success[role="status"]')).toHaveText('Ответ отправлен покупателю!')
    await expect(page.locator('.request-card__counter')).toHaveText('Запрос 1 из 1')
    await expect(page.locator('.request-card__title')).toHaveText('Samsung Galaxy S24')
    await expect(page.getByText('iPhone 15 Pro')).toHaveCount(0)
    await expect(photoField.locator('.tt-photo__preview img')).toHaveCount(0)
    await expect(photoField.locator('input[type="file"]')).toHaveValue('')

    expect(tracker.photoUploads).toBe(1)
    expect(tracker.responds).toBe(1)
    expect(tracker.lastRespondPayload).toMatchObject({
      response_type: 'in_stock',
      price: 75000,
      quantity: 2,
      photo_url: '/api/v1/surveys/photos/99',
      comment: 'В наличии запечатанный'
    })

    const hasOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    )
    expect(hasOverflow).toBe(false)
  })

  test('NEG / BND: disables submit on expired request and shows role="alert" on HTTP 410', async ({ page }) => {
    const queue = [
      {
        assignment_id: 201,
        survey_id: 20,
        seller_id: 990000000001,
        status: 'pending',
        category_id: 10,
        category_name: 'Электроника',
        product_name: 'Просроченный товар',
        photo_url: null,
        remaining_seconds: 0,
        is_expired: true,
        created_at: '2026-01-01T08:00:00Z'
      },
      {
        assignment_id: 202,
        survey_id: 21,
        seller_id: 990000000001,
        status: 'pending',
        category_id: 10,
        category_name: 'Электроника',
        product_name: 'Только что истёкший товар',
        photo_url: null,
        remaining_seconds: 180,
        is_expired: false,
        created_at: '2026-01-01T09:30:00Z'
      }
    ]

    await stubSellerApi(page, {
      getRequests: () => queue,
      onRespond: (route) =>
        route.fulfill({
          status: 410,
          json: {
            error: {
              code: 'survey_expired',
              message: 'Время ответа на опрос истекло'
            }
          }
        })
    })
    await injectTelegramWebApp(page, initData)

    await page.goto('/seller/requests')

    await expect(page.locator('.request-card__title')).toHaveText('Просроченный товар')
    await expect(page.locator('.request-card__expired')).toContainText(
      'Время ответа на этот запрос истекло (более 30 минут)'
    )
    const submitBtn = page.getByRole('button', { name: 'Ответить' })
    await expect(submitBtn).toBeDisabled()
    await expect(page.getByRole('button', { name: 'Обновить список' })).toBeVisible()

    await page.getByRole('button', { name: 'Пропустить' }).click()
    await expect(page.locator('.request-card__title')).toHaveText('Только что истёкший товар')
    await expect(submitBtn).toBeEnabled()

    await page.locator('#seller-response-price').fill('5000')
    await submitBtn.click()

    const alert = page.locator('.seller-requests__error[role="alert"]')
    await expect(alert).toBeVisible()
    await expect(alert).toContainText('Время ответа на опрос истекло')
  })
})
