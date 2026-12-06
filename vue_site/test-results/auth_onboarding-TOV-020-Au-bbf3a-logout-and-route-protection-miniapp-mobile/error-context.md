# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: auth_onboarding.spec.js >> TOV-020: Auth, Navigation & Onboarding (steps 03-05) >> login, onboarding, role switch in /profile, logout and route protection
- Location: tests\e2e\auth_onboarding.spec.js:51:3

# Error details

```
TimeoutError: page.waitForURL: Timeout 20000ms exceeded.
=========================== logs ===========================
waiting for navigation until "load"
  navigated to "https://41.216.182.201/login"
============================================================
```

# Page snapshot

```yaml
- main [ref=e4]:
  - generic [ref=e6]:
    - heading "Вход в Toptovar" [level=1] [ref=e7]
    - paragraph [ref=e8]: Авторизуйтесь через Telegram, чтобы продолжить работу с кабинетом.
    - alert [ref=e9]:
      - paragraph [ref=e10]: Ошибка входа
      - paragraph [ref=e11]: Invalid Telegram initData signature
      - button "Повторить" [ref=e12] [cursor=pointer]
```

# Test source

```ts
  1  | const { test, expect } = require('@playwright/test')
  2  | const {
  3  |   signInitData,
  4  |   injectTelegramWebApp,
  5  |   loginViaBotLogin
  6  | } = require('./helpers')
  7  | 
  8  | function uniqueTestUserId() {
  9  |   return 990000000 + Math.floor(Math.random() * 9000000)
  10 | }
  11 | 
  12 | async function authenticatePage(page, testInfo, userId) {
  13 |   const isMiniApp = testInfo.project.name.startsWith('miniapp')
  14 |   if (isMiniApp) {
  15 |     const initData = signInitData(userId)
  16 |     await injectTelegramWebApp(page, initData)
  17 |   }
  18 |   return isMiniApp
  19 | }
  20 | 
  21 | test.describe('TOV-020: Auth, Navigation & Onboarding (steps 03-05)', () => {
  22 |   test('404 screen, navigation, reload and browser back', async ({ page }) => {
  23 |     await page.goto('/about')
  24 |     await expect(page).toHaveURL(/\/about/)
  25 | 
  26 |     await page.goto('/this-route-does-not-exist-404')
  27 |     await expect(page.locator('.tt-code')).toHaveText('404')
  28 |     await expect(page.getByText('Страница не найдена')).toBeVisible()
  29 | 
  30 |     await page.reload()
  31 |     await expect(page.locator('.tt-code')).toHaveText('404')
  32 | 
  33 |     await page.goBack()
  34 |     await expect(page).toHaveURL(/\/about/)
  35 |   })
  36 | 
  37 |   test('unauthenticated redirect to /login?redirect=... and return after login', async ({ page }, testInfo) => {
  38 |     const userId = uniqueTestUserId()
  39 |     const isMiniApp = await authenticatePage(page, testInfo, userId)
  40 | 
  41 |     await page.goto('/profile')
  42 |     if (!isMiniApp) {
  43 |       await expect(page).toHaveURL(/\/login\?redirect=(%2F|\/)profile/)
  44 |       await loginViaBotLogin(page, userId)
  45 |     }
  46 | 
  47 |     // New user is routed to onboarding with redirect preserved, or directly to /profile
  48 |     await expect(page).toHaveURL(/\/(onboarding|profile)/)
  49 |   })
  50 | 
  51 |   test('login, onboarding, role switch in /profile, logout and route protection', async ({ page }, testInfo) => {
  52 |     const userId = uniqueTestUserId()
  53 |     const isMiniApp = await authenticatePage(page, testInfo, userId)
  54 | 
  55 |     await page.goto('/login')
  56 |     if (!isMiniApp) {
  57 |       await loginViaBotLogin(page, userId)
  58 |     }
  59 | 
  60 |     // Complete onboarding if required
> 61 |     await page.waitForURL(/\/(onboarding|$)/, { timeout: 20000 })
     |                ^ TimeoutError: page.waitForURL: Timeout 20000ms exceeded.
  62 |     if (page.url().includes('/onboarding')) {
  63 |       await page.locator('#onboarding-role').selectOption('buyer')
  64 |       await page.locator('#onboarding-city').fill('Москва')
  65 |       await page.locator('input[type="checkbox"]').check()
  66 |       await page.getByRole('button', { name: 'Продолжить' }).click()
  67 |       await page.waitForURL((url) => !url.pathname.startsWith('/onboarding'), { timeout: 20000 })
  68 |     }
  69 | 
  70 |     // Navigate to /profile and switch role
  71 |     await page.goto('/profile')
  72 |     await expect(page.getByRole('heading', { name: 'Профиль' })).toBeVisible()
  73 | 
  74 |     const roleSelect = page.locator('#profile-role')
  75 |     await roleSelect.selectOption('seller')
  76 |     await page.locator('.tt-field').filter({ hasText: 'Роль' }).getByRole('button', { name: 'Сохранить' }).click()
  77 |     await expect(page.locator('.tt-success')).toBeVisible()
  78 | 
  79 |     // Reload and verify role persisted
  80 |     await page.reload()
  81 |     await expect(page.locator('#profile-role')).toHaveValue('seller')
  82 | 
  83 |     // Logout and verify route protection
  84 |     await page.getByRole('button', { name: 'Выйти' }).click()
  85 |     await expect(page).toHaveURL(/\/login/)
  86 | 
  87 |     await page.goto('/profile')
  88 |     if (!isMiniApp) {
  89 |       await expect(page).toHaveURL(/\/login\?redirect=(%2F|\/)profile/)
  90 |     }
  91 |   })
  92 | })
  93 | 
```