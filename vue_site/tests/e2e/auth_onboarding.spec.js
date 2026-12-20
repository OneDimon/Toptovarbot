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

const ONE_BY_ONE_PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=',
  'base64'
)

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

  test('one account configures all three roles, opens ready features and rechecks access', async ({ page }, testInfo) => {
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
    await page.getByRole('checkbox').check()
    await page.getByRole('button', { name: 'Продолжить' }).click()
    await expect(page).toHaveURL((url) => url.pathname === '/')

    await expect(page.getByText('Нужны настройки')).toHaveCount(3)
    await expect(page.getByRole('link', { name: 'Опубликовать товар' })).toHaveCount(0)
    await page.goto('/publish')
    await expect(page).toHaveURL((url) => url.pathname === '/profile' && url.searchParams.get('role') === 'seller')
    expect((await page.request.get('/api/v1/surveys/seller/requests')).status()).toBe(403)
    await expect(page.getByRole('heading', { name: 'Профиль' })).toBeVisible()

    const tabs = page.getByRole('tablist', { name: 'Настройки ролей' })
    const buyerTab = tabs.getByRole('tab', { name: /Покупатель/ })
    const sellerTab = tabs.getByRole('tab', { name: /Продавец/ })
    const loaderTab = tabs.getByRole('tab', { name: /Грузчик/ })
    const sellerSettings = page.getByRole('tabpanel', { name: /Продавец/ })
    const loaderSettings = page.getByRole('tabpanel', { name: /Грузчик/ })

    await buyerTab.click()
    await page.getByLabel('Город покупателя').fill('Москва')
    await page.getByRole('button', { name: 'Сохранить город' }).click()
    await expect(buyerTab).toContainText('Готова к работе')

    await sellerTab.click()
    await page.getByLabel('Название организации').fill('QA Организация')
    await page.getByRole('button', { name: 'Сохранить организацию' }).click()
    await expect(page.getByText('Организация сохранена', { exact: true })).toBeVisible()
    await sellerSettings.getByLabel('Рынок', { exact: true }).fill('QA Рынок')
    await sellerSettings.getByLabel('Адрес', { exact: true }).fill('Москва, улица Тестовая, 1')
    await page.getByRole('button', { name: 'Сохранить локацию', exact: true }).click()
    await expect(page.getByText('Локация сохранена', { exact: true })).toBeVisible()
    await sellerSettings.locator('input[type="file"]').setInputFiles({
      name: 'location.png',
      mimeType: 'image/png',
      buffer: ONE_BY_ONE_PNG
    })
    await expect(sellerSettings.getByText('Фото загружено', { exact: true })).toBeVisible()
    await page.getByLabel('Контакт продавца').fill('@qa_cabinet_seller')
    await page.getByRole('button', { name: 'Добавить', exact: true }).click()
    await expect(sellerTab).toContainText('Готова к работе')

    await loaderTab.click()
    await page.getByLabel('Рынок или место работы').fill('QA Рабочая локация')
    await loaderSettings.getByLabel('Адрес', { exact: true }).fill('Москва, улица Тестовая, 2')
    await loaderSettings.getByLabel('Этаж', { exact: true }).fill('4')
    await page.getByLabel('Рабочие ряды').fill('1, 4, 8')
    await page.getByRole('button', { name: 'Сохранить локацию грузчика' }).click()
    await expect(loaderTab).toContainText('Готова к работе')

    await page.reload()
    for (const roleTab of [buyerTab, sellerTab, loaderTab]) {
      await expect(roleTab).toContainText('Готова к работе')
    }
    await expect(page.getByLabel('Рабочие ряды')).toHaveValue('1, 4, 8')

    await sellerTab.click()
    await page.getByRole('link', { name: 'Продолжить', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Публикация товара' })).toBeVisible()

    await page.goto('/')
    await expect(page.getByRole('link', { name: 'Заявки грузчика в Telegram' })).toBeVisible()
    await page.getByRole('link', { name: 'Найти продавцов' }).click()
    await expect(page.getByRole('heading', { name: 'Поиск продавцов по категориям' })).toBeVisible()
    expect((await page.request.get('/api/v1/surveys/seller/requests')).status()).toBe(200)

    await page.goto('/profile?role=seller')
    await page.getByRole('button', { name: 'Удалить', exact: true }).click()
    await page.getByRole('button', { name: 'Да, удалить' }).click()
    await expect(sellerTab).toContainText('Нужно заполнить')
    await expect(buyerTab).toContainText('Готова к работе')
    await expect(loaderTab).toContainText('Готова к работе')
    expect((await page.request.get('/api/v1/surveys/seller/requests')).status()).toBe(403)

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
