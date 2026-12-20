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

async function stubPublishApi(page, tracker, handlers) {
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const method = request.method()
    const pathname = new URL(request.url()).pathname

    if (pathname === '/api/v1/auth/telegram-webapp' && method === 'POST') {
      return route.fulfill({ json: { user: profile, onboarding_required: false } })
    }
    if (pathname === '/api/v1/me' && method === 'GET') {
      return route.fulfill({ json: profile })
    }
    if (pathname === '/api/v1/me/roles' && method === 'GET') {
      return route.fulfill({ json: rolesState })
    }
    if (pathname === '/api/v1/seller/profile' && method === 'GET') {
      return route.fulfill({ json: rolesState.seller })
    }
    if (pathname === '/api/v1/catalog/categories/search' && method === 'GET') {
      return route.fulfill({
        json: {
          items: [
            {
              id: 10,
              hash: 'cat-10',
              category_one: 'Электроника',
              category_two: 'Смартфоны',
              category_three: 'Apple'
            }
          ]
        }
      })
    }
    if (pathname === '/api/v1/products/photos' && method === 'POST') {
      tracker.productPhotoUploads += 1
      return route.fulfill({ json: { photo_url: '/api/v1/products/photos/10' } })
    }
    if (pathname === '/api/v1/products/publish' && method === 'POST') {
      tracker.productPublishes += 1
      return handlers.onPublish(route, request)
    }
    if (pathname.startsWith('/api/v1/products/') && method === 'GET') {
      tracker.productPolls += 1
      return handlers.onGetProduct(route, pathname)
    }
    return route.fulfill({ status: 404, json: { error: { code: 'not_found' } } })
  })
}

async function fillPublishForm(page) {
  const form = page.locator('form.publish-form')
  await form.locator('input[type="text"]').fill('Тестовый товар')
  await form.locator('textarea').fill('Описание тестового товара')
  await page.locator('#publish-category').fill('Apple')
  await page.getByRole('option', { name: /Apple/ }).click()
  await form.locator('input[type="number"]').fill('1250')
  await form.locator('.tt-photo input[type="file"]').setInputFiles({
    name: 'product.png',
    mimeType: 'image/png',
    buffer: ONE_BY_ONE_PNG
  })
  await expect(form.locator('.tt-photo__preview img')).toBeVisible()
}

test.describe('TOV-035: Publish product status polling and form reset', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
  })

  test('POS: polls queued -> published, shows feed link, and resets all form fields', async ({ page }) => {
    const tracker = { productPhotoUploads: 0, productPublishes: 0, productPolls: 0 }
    let pollAttempt = 0

    await stubPublishApi(page, tracker, {
      onPublish: (route) =>
        route.fulfill({
          json: { product: { id: 241, name: 'Тестовый товар', publication_status: 'queued' } }
        }),
      onGetProduct: (route, pathname) => {
        expect(pathname).toBe('/api/v1/products/241')
        pollAttempt += 1
        const status = pollAttempt === 1 ? 'queued' : 'published'
        return route.fulfill({
          json: { id: 241, name: 'Тестовый товар', publication_status: status }
        })
      }
    })
    await injectTelegramWebApp(page, initData)

    await page.goto('/publish')
    await fillPublishForm(page)

    const form = page.locator('form.publish-form')
    await form.getByRole('button', { name: 'Опубликовать товар' }).click()

    const statusCard = page.locator('.status-card--published')
    await expect(statusCard).toBeVisible()
    await expect(statusCard).toContainText('Товар опубликован')
    await expect(statusCard).toContainText('Товар #241: Тестовый товар')
    await expect(statusCard.getByRole('link', { name: 'Открыть ленту товаров' })).toHaveAttribute('href', '/feed')

    await expect(form.locator('input[type="text"]')).toHaveValue('')
    await expect(form.locator('textarea')).toHaveValue('')
    await expect(form.locator('input[type="number"]')).toHaveValue('')
    await expect(page.locator('#publish-category')).toHaveValue('')
    await expect(form.locator('.tt-photo__preview img')).toHaveCount(0)
    await expect(form.locator('.tt-photo input[type="file"]')).toHaveValue('')
    expect(tracker.productPublishes).toBe(1)
    expect(tracker.productPolls).toBe(2)
  })

  test('NEG: polls queued -> failed with CHANNEL error, shows alert and preserves form fields', async ({ page }) => {
    const tracker = { productPhotoUploads: 0, productPublishes: 0, productPolls: 0 }

    await stubPublishApi(page, tracker, {
      onPublish: (route) =>
        route.fulfill({
          json: { product: { id: 242, name: 'Тестовый товар', publication_status: 'queued' } }
        }),
      onGetProduct: (route, pathname) => {
        expect(pathname).toBe('/api/v1/products/242')
        return route.fulfill({
          json: {
            id: 242,
            name: 'Тестовый товар',
            publication_status: 'failed',
            delivery_error: 'CHANNEL is not configured'
          }
        })
      }
    })
    await injectTelegramWebApp(page, initData)

    await page.goto('/publish')
    await fillPublishForm(page)

    const form = page.locator('form.publish-form')
    await form.getByRole('button', { name: 'Опубликовать товар' }).click()

    const statusCard = page.locator('.status-card--failed')
    await expect(statusCard).toBeVisible()
    await expect(statusCard).toHaveAttribute('role', 'alert')
    await expect(statusCard).toContainText('Товар не опубликован')
    await expect(statusCard).toContainText('Товар #242: Тестовый товар')
    await expect(statusCard).toContainText(
      'Причина: Канал Telegram для публикации не настроен на сервере (CHANNEL is not configured).'
    )

    await expect(form.locator('input[type="text"]')).toHaveValue('Тестовый товар')
    await expect(form.locator('textarea')).toHaveValue('Описание тестового товара')
    await expect(form.locator('input[type="number"]')).toHaveValue('1250')
    await expect(page.locator('#publish-category')).toHaveValue('Электроника → Смартфоны → Apple')
    await expect(form.locator('.tt-photo__preview img')).toBeVisible()
  })

  test('BND+NEU: disables submit during polling (single POST) and preserves form on HTTP 429', async ({ page }) => {
    const tracker = { productPhotoUploads: 0, productPublishes: 0, productPolls: 0 }
    let publishMode = 'queued'
    let releaseFirstPoll
    const firstPollReady = new Promise((resolve) => {
      releaseFirstPoll = resolve
    })
    let markPollIntercepted
    const pollIntercepted = new Promise((resolve) => {
      markPollIntercepted = resolve
    })

    await stubPublishApi(page, tracker, {
      onPublish: (route) => {
        if (publishMode === 'rate_limit') {
          return route.fulfill({
            status: 429,
            json: {
              error: {
                code: 'rate_limited',
                message: 'Слишком много запросов. Повторите позже.'
              }
            }
          })
        }
        return route.fulfill({
          json: { product: { id: 243, name: 'Тестовый товар', publication_status: 'queued' } }
        })
      },
      onGetProduct: async (route, pathname) => {
        expect(pathname).toBe('/api/v1/products/243')
        markPollIntercepted()
        await firstPollReady
        return route.fulfill({
          json: { id: 243, name: 'Тестовый товар', publication_status: 'published' }
        })
      }
    })
    await injectTelegramWebApp(page, initData)

    await page.goto('/publish')
    await fillPublishForm(page)

    const form = page.locator('form.publish-form')
    const submitBtn = form.locator('button[type="submit"]')
    await submitBtn.click()

    await pollIntercepted
    await expect(submitBtn).toBeDisabled()
    await expect(submitBtn).toHaveText('Проверяем публикацию...')
    await expect(page.locator('.status-card--queued')).toContainText('Проверяем публикацию…')

    await submitBtn.click({ force: true })
    expect(tracker.productPublishes).toBe(1)

    releaseFirstPoll()
    await expect(page.locator('.status-card--published')).toBeVisible()
    await expect(submitBtn).toBeEnabled()

    publishMode = 'rate_limit'
    await fillPublishForm(page)
    await submitBtn.click()

    const errorAlert = page.locator('section.publish-product > p.status-error[role="alert"]')
    await expect(errorAlert).toHaveText('Слишком много запросов. Повторите позже.')
    await expect(submitBtn).toBeEnabled()
    await expect(form.locator('input[type="text"]')).toHaveValue('Тестовый товар')
    await expect(form.locator('textarea')).toHaveValue('Описание тестового товара')
    await expect(form.locator('input[type="number"]')).toHaveValue('1250')
    await expect(page.locator('#publish-category')).toHaveValue('Электроника → Смартфоны → Apple')
    await expect(form.locator('.tt-photo__preview img')).toBeVisible()
    expect(tracker.productPublishes).toBe(2)
  })
})
