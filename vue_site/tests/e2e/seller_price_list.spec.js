const { test, expect } = require('@playwright/test')
const { injectTelegramWebApp } = require('./helpers')

const initData = new URLSearchParams({
  user: JSON.stringify({ id: 990000000001, first_name: 'QA' }),
  auth_date: '1700000000', hash: 'fixture-validated-by-the-api-stub'
}).toString()
const profile = { user_id: 990000000001, name: 'QA', city: 'Москва', role: 'seller', rights: 'user', offerta: true, onboarding_required: false }
const roles = { seller: { ready: true, missing: [] }, buyer: { ready: false, missing: [] }, loader: { ready: false, missing: [] } }

test.describe('TOV-040 seller price list', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', route => route.abort())
  })

  test('POS/NEU: a duplicate keeps the draft and can republish the existing card', async ({ page }) => {
    let existingCardUpdate
    let publishRequests = 0
    await page.route('**/api/v1/**', route => {
      const request = route.request()
      switch (new URL(request.url()).pathname) {
        case '/api/v1/auth/telegram-webapp': return route.fulfill({ json: { user: profile, onboarding_required: false } })
        case '/api/v1/me': return route.fulfill({ json: profile })
        case '/api/v1/me/roles': return route.fulfill({ json: roles })
        case '/api/v1/seller/profile': return route.fulfill({ json: roles.seller })
        case '/api/v1/catalog/categories/search': return route.fulfill({
          json: { items: [{ id: 10, hash: 'cat-10', category_one: 'Обувь', category_two: 'Спорт', category_three: 'Кроссовки' }] }
        })
        case '/api/v1/products/photos': return route.fulfill({ json: { photo_url: '/api/v1/products/photos/10' } })
        case '/api/v1/products/publish':
          publishRequests += 1
          return route.fulfill({ status: 409, json: { error: { code: 'product_duplicate', details: { product_id: 42, name: 'Кроссовки' } } } })
        case '/api/v1/products/42/availability':
          existingCardUpdate = request.postDataJSON()
          return route.fulfill({ json: { id: 42, name: 'Кроссовки', publication_status: 'published' } })
        default: return route.fulfill({ status: 404, json: {} })
      }
    })
    await injectTelegramWebApp(page, initData)
    await page.goto('/publish')
    const form = page.locator('form.publish-form')
    await form.locator('input[type="text"]').fill('Кроссовки')
    await form.locator('textarea').fill('Спортивная обувь')
    await page.locator('#publish-category').fill('Кроссовки')
    await page.getByRole('option', { name: /Кроссовки/ }).click()
    await form.locator('input[type="number"]').fill('1250')
    await form.locator('input[type="file"]').setInputFiles({
      name: 'product.png', mimeType: 'image/png',
      buffer: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=', 'base64')
    })
    await form.getByRole('button', { name: 'Опубликовать товар' }).click()
    await page.getByRole('button', { name: 'Это новый товар' }).click()
    await expect(form.locator('input[type="text"]')).toHaveValue('Кроссовки')
    expect(publishRequests).toBe(1)
    await form.getByRole('button', { name: 'Опубликовать товар' }).click()
    await page.getByRole('button', { name: 'Активировать старую карточку' }).click()
    await expect(page.locator('.status-card--published')).toContainText('Товар #42')
    expect(existingCardUpdate).toEqual({ available: true, price: 1250, quantity: null, republish: true })
    expect(publishRequests).toBe(2)
  })

  test('POS/NEG/NEU/BND: search, activation, deactivation and invalid price', async ({ page }) => {
    const calls = []
    let firstActivation = true
    const product = { id: 42, name: 'Кроссовки', price: 100, quantity: 2, available: false, publication_status: 'published' }
    await page.route('**/api/v1/**', async route => {
      const req = route.request()
      const url = new URL(req.url())
      const path = url.pathname
      if (path === '/api/v1/auth/telegram-webapp' && req.method() === 'POST') return route.fulfill({ json: { user: profile, onboarding_required: false } })
      if (path === '/api/v1/me') return route.fulfill({ json: profile })
      if (path === '/api/v1/me/roles') return route.fulfill({ json: roles })
      if (path === '/api/v1/seller/profile') return route.fulfill({ json: roles.seller })
      if (path === '/api/v1/products' && req.method() === 'GET') {
        calls.push({ q: url.searchParams.get('q') })
        return route.fulfill({ json: { items: url.searchParams.get('q') === 'нет' ? [] : [product] } })
      }
      if (path === '/api/v1/products/42/availability' && req.method() === 'PATCH') {
        const body = req.postDataJSON()
        calls.push({ body, key: req.headers()['idempotency-key'] })
        if (body.available && firstActivation) {
          firstActivation = false
          return route.fulfill({ status: 503, json: { error: { message: 'Повторите запрос' } } })
        }
        Object.assign(product, body)
        return route.fulfill({ json: product })
      }
      return route.fulfill({ status: 404, json: { error: { code: 'not_found' } } })
    })
    await injectTelegramWebApp(page, initData)
    await page.goto('/seller/products')
    await expect(page.getByRole('heading', { name: 'Мой прайс-лист' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Кроссовки' })).toBeVisible()
    await page.getByRole('searchbox').fill('нет')
    await expect(page.getByText('Товары не найдены.')).toBeVisible()
    await page.getByRole('searchbox').fill('кроссовки')
    await expect(page.getByRole('heading', { name: 'Кроссовки' })).toBeVisible()
    await page.getByLabel('Цена, ₽').fill('-1')
    await page.getByRole('button', { name: 'Активировать и опубликовать' }).click()
    await expect(page.getByRole('alert')).toContainText('неотрицательными')
    expect(calls.filter(call => call.body)).toHaveLength(0)
    await page.getByLabel('Цена, ₽').fill('0')
    await page.getByRole('button', { name: 'Активировать и опубликовать' }).click()
    await expect(page.getByRole('alert')).toContainText('Повторите запрос')
    await page.getByRole('button', { name: 'Активировать и опубликовать' }).click()
    await expect(page.getByText('В продаже', { exact: true })).toBeVisible()
    await page.getByRole('button', { name: 'Снять с продажи' }).click()
    await expect(page.getByText('Нет в продаже', { exact: true })).toBeVisible()
    const mutations = calls.filter(call => call.body)
    expect(mutations).toHaveLength(3)
    expect(mutations[0].body).toEqual({ available: true, price: 0, quantity: 2, republish: true })
    expect(mutations[1]).toEqual(mutations[0])
    expect(mutations[2].body.republish).toBe(false)
    expect(mutations.every(call => call.key)).toBe(true)
  })
})
