const { test, expect } = require('@playwright/test')
const {
  signInitData,
  injectTelegramWebApp,
  loginViaBotLogin
} = require('./helpers')

function uniqueTestUserId() {
  return 990000000 + Math.floor(Math.random() * 9000000)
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

  test('unauthenticated redirect to /login?redirect=... and return after login', async ({ page }, testInfo) => {
    const userId = uniqueTestUserId()
    const isMiniApp = await authenticatePage(page, testInfo, userId)

    await page.goto('/profile')
    if (!isMiniApp) {
      await expect(page).toHaveURL(/\/login\?redirect=(%2F|\/)profile/)
      await loginViaBotLogin(page, userId)
    }

    // New user is routed to onboarding with redirect preserved, or directly to /profile
    await expect(page).toHaveURL(/\/(onboarding|profile)/)
  })

  test('login, onboarding, role switch in /profile, logout and route protection', async ({ page }, testInfo) => {
    const userId = uniqueTestUserId()
    const isMiniApp = await authenticatePage(page, testInfo, userId)

    await page.goto('/login')
    if (!isMiniApp) {
      await loginViaBotLogin(page, userId)
    }

    // Complete onboarding if required
    await page.waitForURL(/\/(onboarding|$)/, { timeout: 20000 })
    if (page.url().includes('/onboarding')) {
      await page.locator('#onboarding-role').selectOption('buyer')
      await page.locator('#onboarding-city').fill('Москва')
      await page.locator('input[type="checkbox"]').check()
      await page.getByRole('button', { name: 'Продолжить' }).click()
      await page.waitForURL((url) => !url.pathname.startsWith('/onboarding'), { timeout: 20000 })
    }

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

    await page.goto('/profile')
    if (!isMiniApp) {
      await expect(page).toHaveURL(/\/login\?redirect=(%2F|\/)profile/)
    }
  })
})
