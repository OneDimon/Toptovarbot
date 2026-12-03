const { test, expect } = require('@playwright/test')
const { randomInt } = require('crypto')
const {
  signInitData,
  injectTelegramWebApp,
  loginViaBotLogin,
  syncTestContact
} = require('./helpers')

function uniqueTestUserId() {
  return randomInt(990000000000, 990001000000)
}

async function authenticatePage(page, testInfo, userId) {
  const isMiniApp = testInfo.project.name.startsWith('miniapp')
  if (isMiniApp) {
    const initData = signInitData(userId)
    await injectTelegramWebApp(page, initData)
  }
  return isMiniApp
}

test.describe('TOV-020: Auth, Navigation & Onboarding (steps 03-05)', () => {
  test('404 screen, navigation, reload and browser back', async ({ page }) => {
    await page.goto('/about')
    await expect(page).toHaveURL(/\/about/)

    await page.goto('/this-route-does-not-exist-404')
    await expect(page.locator('.tt-code')).toHaveText('404')
    await expect(page.getByText('Страница не найдена')).toBeVisible()

    await page.reload()
    await expect(page.locator('.tt-code')).toHaveText('404')

    await page.goBack()
    await expect(page).toHaveURL(/\/about/)
  })

  test('starts Telegram authorization or browser login and preserves the destination', async ({ page }, testInfo) => {
    const userId = uniqueTestUserId()
    const isMiniApp = await authenticatePage(page, testInfo, userId)

    await page.goto('/profile')
    if (!isMiniApp) {
      await expect(page).toHaveURL(/\/login\?redirect=(%2F|\/)profile/)
      await loginViaBotLogin(page, userId)
    }

    await expect(page).toHaveURL((url) =>
      url.pathname === '/onboarding' && url.searchParams.get('redirect') === '/profile'
    )
    await expect(page.getByRole('heading', { name: 'Завершение регистрации' })).toBeVisible()
  })

  test('login, onboarding, role switch in /profile, logout and route protection', async ({ page }, testInfo) => {
    const userId = uniqueTestUserId()
    const isMiniApp = await authenticatePage(page, testInfo, userId)

    await page.goto('/')
    if (!isMiniApp) {
      await loginViaBotLogin(page, userId)
    }

    await expect(page.getByRole('heading', { name: 'Завершение регистрации' })).toBeVisible()
    await syncTestContact(userId)
    if (isMiniApp) {
      await page.getByRole('button', { name: 'Поделиться контактом' }).click()
    } else {
      await page.getByRole('button', { name: 'Я поделился контактом, проверить' }).click()
    }
    await expect(page.getByText('Контакт подтверждён: +12025550123')).toBeVisible()
    await page.getByLabel('Роль').selectOption('buyer')
    await page.getByLabel('Город').fill('Москва')
    await page.getByRole('checkbox').check()
    await page.getByRole('button', { name: 'Продолжить' }).click()
    await expect(page).toHaveURL((url) => url.pathname === '/')

    // Navigate to /profile and switch role
    await page.goto('/profile')
    await expect(page.getByRole('heading', { name: 'Профиль' })).toBeVisible()

    const roleSelect = page.locator('#profile-role')
    await roleSelect.selectOption('seller')
    await page.locator('.tt-field').filter({ hasText: 'Роль' }).getByRole('button', { name: 'Сохранить' }).click()
    await expect(page.locator('.tt-success')).toBeVisible()

    // Reload and verify role persisted
    await page.reload()
    await expect(page.locator('#profile-role')).toHaveValue('seller')

    // Logout and verify route protection
    await page.getByRole('button', { name: 'Выйти' }).click()
    await expect(page).toHaveURL(/\/login/)

    const afterLogout = await page.request.get('/api/v1/me')
    expect(afterLogout.status()).toBe(401)
    await page.goto('/profile')
    if (isMiniApp) {
      await expect(page.getByRole('heading', { name: 'Профиль' })).toBeVisible()
    } else {
      await expect(page).toHaveURL(/\/login\?redirect=(%2F|\/)profile/)
    }
  })
})
