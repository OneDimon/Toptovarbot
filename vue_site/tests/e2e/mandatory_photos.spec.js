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

async function stubMandatoryPhotosApi(page, tracker) {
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
    if (pathname === '/api/v1/seller/location/photo' && method === 'POST') {
      tracker.sellerPhotoUploads += 1
      rolesState.seller.location.photo_media_id = 77
      return route.fulfill({ json: { id: 77, url: '/api/v1/seller/location/photo' } })
    }
    if (pathname === '/api/v1/seller/location/photo' && method === 'GET') {
      return route.fulfill({ status: 200, contentType: 'image/png', body: ONE_BY_ONE_PNG })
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
      return route.fulfill({ json: { product: { id: 55, name: 'iPhone 15', publication_status: 'queued' } } })
    }
    if (pathname === '/api/v1/surveys/photos' && method === 'POST') {
      tracker.surveyPhotoUploads += 1
      return route.fulfill({ json: { photo_url: '/api/v1/surveys/photos/20' } })
    }
    if (pathname === '/api/v1/surveys' && method === 'POST') {
      tracker.surveyCreates += 1
      const body = request.postDataJSON()
      return route.fulfill({
        json: {
          id: 101,
          status: body.status,
          result_hash: 'survey-hash-101'
        }
      })
    }
    return route.fulfill({ status: 404, json: { error: { code: 'not_found' } } })
  })
}

test.describe('TOV-030: Mandatory photos in Mini App / site', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
  })

  test('TC-2.1: SellerLocationCard requires Фото точки without необязательно and shows preview', async ({ page }) => {
    const tracker = { sellerPhotoUploads: 0, productPhotoUploads: 0, productPublishes: 0, surveyPhotoUploads: 0, surveyCreates: 0 }
    await stubMandatoryPhotosApi(page, tracker)
    await injectTelegramWebApp(page, initData)

    await page.goto('/profile?role=seller')

    const sellerPanel = page.getByRole('tabpanel', { name: /Продавец/ })
    const photoBlock = sellerPanel.locator('.photo-upload')

    await expect(photoBlock).toBeVisible()
    await expect(photoBlock).toContainText('Фото точки')
    await expect(photoBlock.locator('.tt-field__required')).toHaveText('*')
    await expect(photoBlock).not.toContainText('необязательно')
    await expect(photoBlock.locator('.photo-preview img')).toHaveCount(0)

    await photoBlock.locator('input[type="file"]').setInputFiles({
      name: 'point.png',
      mimeType: 'image/png',
      buffer: ONE_BY_ONE_PNG
    })

    expect(tracker.sellerPhotoUploads).toBe(1)
    await expect(photoBlock.getByText('Фото загружено', { exact: true })).toBeVisible()
    await expect(photoBlock.locator('.photo-preview img')).toBeVisible()
  })

  test('TC-2.2: PublishProductView requires Фото товара and shows inline error without photo', async ({ page }) => {
    const tracker = { sellerPhotoUploads: 0, productPhotoUploads: 0, productPublishes: 0, surveyPhotoUploads: 0, surveyCreates: 0 }
    await stubMandatoryPhotosApi(page, tracker)
    await injectTelegramWebApp(page, initData)

    await page.goto('/publish')

    const form = page.locator('form.publish-form')
    const photoField = form.locator('.tt-photo')

    await expect(photoField).toContainText('Фото товара')
    await expect(photoField.locator('.tt-field__required')).toHaveText('*')
    await expect(photoField).not.toContainText('необязательно')

    await form.locator('input[type="text"]').fill('iPhone 15')
    await form.locator('textarea').fill('Новый смартфон')
    await page.locator('#publish-category').fill('Apple')
    await page.getByRole('option', { name: /Apple/ }).click()
    await form.locator('input[type="number"]').fill('85000')

    await form.getByRole('button', { name: 'Опубликовать товар' }).click()

    await expect(photoField.getByRole('alert')).toHaveText('Прикрепите фото товара.')
    expect(tracker.productPhotoUploads).toBe(0)
    expect(tracker.productPublishes).toBe(0)
  })

  test('TC-2.3: SurveyCreateView requires Фото товара and blocks both active and draft submits without photo', async ({ page }) => {
    const tracker = { sellerPhotoUploads: 0, productPhotoUploads: 0, productPublishes: 0, surveyPhotoUploads: 0, surveyCreates: 0 }
    await stubMandatoryPhotosApi(page, tracker)
    await injectTelegramWebApp(page, initData)

    await page.goto('/surveys/new')

    const form = page.locator('form.survey-create__form')
    const photoField = form.locator('.tt-photo')

    await expect(form.locator('.survey-create__legend')).toContainText('* — обязательные поля')
    await expect(photoField).toContainText('Фото товара')
    await expect(photoField.locator('.tt-field__required')).toHaveText('*')
    await expect(photoField).not.toContainText('необязательно')

    await page.locator('#survey-category').fill('Apple')
    await page.getByRole('option', { name: /Apple/ }).click()
    await page.getByPlaceholder('Например, iPhone 15').fill('iPhone 15 Pro')

    await page.getByRole('button', { name: 'Отправить онлайн-опрос сейчас' }).click()
    await expect(form.locator('.survey-create__error')).toHaveText('Прикрепите фото товара.')
    expect(tracker.surveyPhotoUploads).toBe(0)
    expect(tracker.surveyCreates).toBe(0)

    await page.getByRole('button', { name: 'Сохранить черновик' }).click()
    await expect(form.locator('.survey-create__error')).toHaveText('Прикрепите фото товара.')
    expect(tracker.surveyPhotoUploads).toBe(0)
    expect(tracker.surveyCreates).toBe(0)

    await photoField.locator('input[type="file"]').setInputFiles({
      name: 'survey.png',
      mimeType: 'image/png',
      buffer: ONE_BY_ONE_PNG
    })
    await page.getByRole('button', { name: 'Сохранить черновик' }).click()
    await expect(form.getByRole('status')).toContainText('Черновик №101.')
    expect(tracker.surveyPhotoUploads).toBe(1)
    expect(tracker.surveyCreates).toBe(1)
  })
})
