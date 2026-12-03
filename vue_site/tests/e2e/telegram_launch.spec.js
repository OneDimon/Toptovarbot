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

const destination = '/profile?source=telegram'

async function stubTelegramAuth(page, { failFirst = false, sessionProfile = profile } = {}) {
  const loginRequests = []
  let authenticated = false
  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const pathname = new URL(request.url()).pathname
    if (pathname === '/api/v1/auth/telegram-webapp') {
      loginRequests.push(request.postDataJSON())
      if (failFirst && loginRequests.length === 1) {
        return route.fulfill({
          status: 503,
          json: { error: { code: 'unavailable', message: 'Сервис временно недоступен' } }
        })
      }
      authenticated = true
      return route.fulfill({ json: { user: profile, onboarding_required: false } })
    }
    if (pathname === '/api/v1/me' && authenticated) {
      return route.fulfill({ json: sessionProfile })
    }
    if (pathname === '/api/v1/me/roles' && authenticated) {
      return route.fulfill({ json: {
        buyer: { ready: true, missing: [], city: profile.city },
        seller: { ready: false, missing: ['organization'], organization: null, location: null, contacts: [] },
        loader: { ready: false, missing: ['name_of_place'], location: null }
      } })
    }
    return route.fulfill({ status: 401, json: { error: { code: 'unauthorized' } } })
  })
  return loginRequests
}

test.describe('Telegram Mini App startup with stubbed API', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
  })

  for (const useSdk of [true, false]) {
    test(`opens the requested route automatically ${useSdk ? 'using SDK initData' : 'when the SDK is unavailable'}`, async ({ page }) => {
      const mainFramePaths = []
      page.on('framenavigated', (frame) => {
        if (frame === page.mainFrame()) mainFramePaths.push(new URL(frame.url()).pathname)
      })
      const loginRequests = await stubTelegramAuth(page)

      if (useSdk) {
        await injectTelegramWebApp(page, initData)
        await page.goto(destination)
      } else {
        await page.route('https://telegram.org/js/telegram-web-app.js*', (route) => route.abort())
        const launchParams = new URLSearchParams({ tgWebAppData: initData, tgWebAppVersion: '7.0' })
        await page.goto(`${destination}#${launchParams}`)
      }

      await expect(page.getByRole('heading', { name: 'Профиль' })).toBeVisible()
      await expect(page).toHaveURL((url) => url.pathname + url.search + url.hash === destination)
      expect(loginRequests).toEqual([{ init_data: initData }])
      expect(mainFramePaths).not.toContain('/login')
    })
  }

  test('retries a temporary auth error and opens the original route', async ({ page }) => {
    const loginRequests = await stubTelegramAuth(page, { failFirst: true })
    await injectTelegramWebApp(page, initData)
    await page.goto(destination)

    await expect(page.getByRole('alert')).toContainText('Сервис временно недоступен')
    await page.getByRole('button', { name: 'Повторить' }).click()

    await expect(page.getByRole('heading', { name: 'Профиль' })).toBeVisible()
    await expect(page).toHaveURL((url) => url.pathname + url.search === destination)
    expect(loginRequests).toEqual([{ init_data: initData }, { init_data: initData }])
  })

  test('rejects a session belonging to a different Telegram account', async ({ page }) => {
    const sessionProfile = { ...profile, user_id: 990000000002, name: 'Другой аккаунт' }
    const loginRequests = await stubTelegramAuth(page, { sessionProfile })
    await injectTelegramWebApp(page, initData)
    await page.goto(destination)

    await expect(page.getByRole('alert')).toContainText('сессия не открылась')
    await expect(page.getByRole('heading', { name: 'Профиль' })).toHaveCount(0)
    expect(loginRequests).toEqual([{ init_data: initData }])
  })
})
