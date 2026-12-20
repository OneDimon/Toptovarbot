const { test, expect } = require('@playwright/test')
const { injectTelegramWebApp } = require('./helpers')

const initData = new URLSearchParams({
  user: JSON.stringify({ id: 990000000001, first_name: 'QA' }),
  auth_date: '1700000000',
  hash: 'fixture-validated-by-the-api-stub'
}).toString()

const profile = {
  user_id: 990000000001,
  name: 'Farofwar',
  city: 'Москва',
  role: 'buyer',
  rights: 'user',
  offerta: true,
  tfone: '+12025550123',
  onboarding_required: false
}

async function stubCabinetApi(page) {
  await page.route('**/api/v1/**', async (route) => {
    const pathname = new URL(route.request().url()).pathname
    if (pathname === '/api/v1/auth/telegram-webapp') {
      return route.fulfill({ json: { user: profile, onboarding_required: false } })
    }
    if (pathname === '/api/v1/me') {
      return route.fulfill({ json: profile })
    }
    if (pathname === '/api/v1/me/roles') {
      return route.fulfill({
        json: {
          buyer: { ready: true, missing: [], city: 'Москва' },
          seller: { ready: false, missing: ['name_of_place', 'address', 'organization', 'contacts'], organization: null, location: null, contacts: [] },
          loader: { ready: false, missing: ['name_of_place', 'address'], location: null }
        }
      })
    }
    if (pathname === '/api/v1/subscriptions/me') {
      return route.fulfill({ json: { active: false, date_end_subscription: null } })
    }
    if (pathname === '/api/v1/catalog/categories/suggest') {
      return route.fulfill({ json: { items: [] } })
    }
    return route.fulfill({ status: 404, json: { error: { code: 'not_found' } } })
  })
}

test.describe('TOV-029: Cabinet role separation and live online survey', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
    await stubCabinetApi(page)
    await injectTelegramWebApp(page, initData)
  })

  test('differentiates all 3 role cards without horizontal overflow and opens live survey screen', async ({ page }) => {
    await page.goto('/')

    const buyer = page.locator('.tt-role--buyer')
    const seller = page.locator('.tt-role--seller')
    const loader = page.locator('.tt-role--loader')

    await expect(buyer).toBeVisible()
    await expect(seller).toBeVisible()
    await expect(loader).toBeVisible()

    // Check role descriptions and preserved statuses
    await expect(buyer).toContainText('Поиск товаров, живой онлайн-опрос и отгрузки')
    await expect(seller).toContainText('Витрина магазина, публикация товаров и запросы')
    await expect(loader).toContainText('Очередь отгрузок по рядам и проверка точек')
    await expect(buyer).toContainText('Готова к работе')
    await expect(seller).toContainText('Нужны настройки')
    await expect(loader).toContainText('Нужны настройки')

    // Colors of top accent borders and tinted headers must be pairwise distinct
    const styles = await page.evaluate(() => {
      const read = (sel) => {
        const card = document.querySelector(sel)
        const header = card.querySelector('.tt-role__header')
        return {
          borderTopColor: getComputedStyle(card).borderTopColor,
          headerBg: getComputedStyle(header).backgroundColor
        }
      }
      return {
        buyer: read('.tt-role--buyer'),
        seller: read('.tt-role--seller'),
        loader: read('.tt-role--loader'),
        overflow: document.documentElement.scrollWidth > window.innerWidth
      }
    })

    expect(styles.overflow).toBe(false)
    expect(new Set([styles.buyer.borderTopColor, styles.seller.borderTopColor, styles.loader.borderTopColor]).size).toBe(3)
    expect(new Set([styles.buyer.headerBg, styles.seller.headerBg, styles.loader.headerBg]).size).toBe(3)

    // Live online survey button
    const liveButton = buyer.locator('.tt-button--live')
    await expect(liveButton).toContainText('Опросить продавцов сейчас')
    await expect(liveButton).toContainText('ОНЛАЙН')
    await expect(liveButton).toContainText('здесь и сейчас')

    await liveButton.click()
    await expect(page).toHaveURL(/\/surveys\/new/)
    await expect(page.getByRole('heading', { name: 'Онлайн-опрос продавцов' })).toBeVisible()
    await expect(page.locator('.survey-create__live-note')).toContainText('реальном времени')
    await expect(page.getByRole('button', { name: 'Отправить онлайн-опрос сейчас' })).toBeVisible()
  })
})
