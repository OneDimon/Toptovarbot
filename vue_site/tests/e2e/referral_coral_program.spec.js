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

async function stubCoralProgramApi(page, options = {}) {
  const subscriptionState = {
    active: options.subscriptionActive ?? true,
    date_end_subscription: options.subscriptionActive === false ? null : '2027-01-20T00:00:00Z',
    rank: 'BRONZE_MASTER',
    coins_balance: 300,
    day_price: 2,
    month_price: 120
  }

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const method = request.method()
    const pathname = new URL(request.url()).pathname

    if (pathname === '/api/v1/auth/telegram-webapp' && method === 'POST') {
      return route.fulfill({ json: { user: profile, onboarding_required: false } })
    }
    if ((pathname === '/api/v1/me' || pathname === '/api/v1/auth/me') && method === 'GET') {
      return route.fulfill({ json: profile })
    }
    if (pathname === '/api/v1/me/roles' && method === 'GET') {
      return route.fulfill({
        json: {
          buyer: { ready: true, missing: [], city: profile.city },
          seller: { ready: false, missing: ['location_photo'], organization: null, location: null, contacts: [] },
          loader: { ready: false, missing: ['name_of_place'], location: null }
        }
      })
    }
    if (pathname === '/api/v1/notifications/unread-count' && method === 'GET') {
      return route.fulfill({ json: { unread_count: 0 } })
    }
    if (pathname === '/api/v1/referral/tree' && method === 'GET') {
      return route.fulfill({
        json: {
          total_nodes: 1,
          max_depth: 1,
          tree: [
            {
              user_id: 2001,
              name: 'Директор 1',
              active: true,
              status: 'DIRECTOR',
              points: 70,
              group_points: 520,
              sop: 3100,
              level: 0,
              children: []
            }
          ]
        }
      })
    }
    if (pathname === '/api/v1/referral/me' && method === 'GET') {
      return route.fulfill({
        json: {
          user_id: profile.user_id,
          has_referral_record: true,
          invite_link: 'https://t.me/BotTovarks_bot?start=ref_990000000001',
          status: 'BRONZE_MASTER',
          last_status: 'DIAMOND_PLUS',
          potential_status: 'BRONZE_MASTER',
          balance: 840,
          points: 70,
          group_points: 1800,
          sop: 2400,
          nso: 4500,
          lgo: 900,
          sgo: 300,
          locked_min_rank: 'GOLD_DIRECTOR',
          min_lo_month: 100,
          month_subscription_cost: 120,
          is_active_month: false,
          keep_rank_shortfall: {
            lo_remaining: 30,
            lgo_remaining: 100,
            nso_remaining: 0,
            branches_remaining: 0
          },
          next_rank_shortfall: {
            lo_remaining: 30,
            lgo_remaining: 200,
            nso_remaining: 500,
            branches_remaining: 1
          },
          total_direct: 1,
          active_direct: 1,
          inactive_direct: 0,
          next_rank: {
            rank_name: 'SILVER_MASTER',
            min_nso: 5000,
            nso_remaining: 500,
            subscription_cost: 140
          },
          direct_referrals: [
            {
              user_id: 2001,
              name: 'Директор 1',
              active: true,
              status: 'DIRECTOR',
              points: 70,
              group_points: 520,
              sop: 3100,
              rating_count: 0,
              rating_avg: 0
            }
          ]
        }
      })
    }
    if (pathname === '/api/v1/subscriptions/me' && method === 'GET') {
      return route.fulfill({ json: subscriptionState })
    }
    if (pathname === '/api/v1/subscriptions/purchase' && method === 'POST') {
      const body = request.postDataJSON()
      subscriptionState.active = true
      subscriptionState.date_end_subscription = '2027-02-20T00:00:00Z'
      subscriptionState.coins_balance -= body.expected_price
      return route.fulfill({
        json: {
          active: subscriptionState.active,
          date_end_subscription: subscriptionState.date_end_subscription,
          coins_balance: subscriptionState.coins_balance
        }
      })
    }
    return route.fulfill({ status: 404, json: { error: { code: 'not_found', message: 'Not found' } } })
  })
}

test.describe('TOV-034: Coral Club v.11.1 referral metrics & progressive subscription', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
    await injectTelegramWebApp(page, initData)
  })

  test('POS: /referral shows Coral Club v.11.1 metrics, shortfall hints, CTA and /subscription shows 120-coin active top-up', async ({ page }) => {
    const pageErrors = []
    page.on('pageerror', (err) => pageErrors.push(err.message))

    await stubCoralProgramApi(page, { subscriptionActive: true })
    await page.goto('/referral')

    const metricsGrid = page.getByLabel('Показатели')
    await expect(metricsGrid).toBeVisible()
    await expect(metricsGrid).toContainText('Текущий статус')
    await expect(metricsGrid).toContainText('BRONZE_MASTER')
    await expect(metricsGrid).toContainText('Личный объём (ЛО)')
    await expect(metricsGrid).toContainText('Групповой объём (ГО)')
    await expect(metricsGrid).toContainText('Совокупный объём (СОП / НСО)')
    await expect(metricsGrid).toContainText('НСО (накоп.)')
    await expect(metricsGrid).toContainText('4500')
    await expect(metricsGrid).toContainText('ЛГО')
    await expect(metricsGrid).toContainText('900')
    await expect(metricsGrid).toContainText('СГО')
    await expect(metricsGrid).toContainText('300')
    await expect(metricsGrid).toContainText('Несгораемое звание')
    await expect(metricsGrid).toContainText('GOLD_DIRECTOR')

    const progressCard = page.locator('.tt-next-rank')
    await expect(progressCard).toContainText('Прогресс до статуса SILVER_MASTER')
    await expect(progressCard).toContainText('Для сохранения звания (BRONZE_MASTER): осталось ЛО 30 · ЛГО 100 · НСО 0')
    await expect(progressCard).toContainText('До следующего звания: осталось ЛО 30 · ЛГО 200 · НСО 500')

    const referralOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    )
    expect(referralOverflow).toBe(false)

    const ctaLink = progressCard.getByRole('link', { name: 'Добрать ЛО / Продлить подписку' })
    await expect(ctaLink).toHaveAttribute('href', '/subscription')
    await ctaLink.click()

    await expect(page).toHaveURL(/\/subscription$/)
    const monthCard = page.locator('.tt-plan', { hasText: 'Подписка на месяц' })
    await expect(monthCard).toContainText('120 коинов')
    await expect(monthCard).toContainText('BRONZE_MASTER')
    await expect(monthCard).toContainText('засчитываются в ЛО текущего месяца')

    const topupButton = monthCard.getByRole('button', {
      name: 'Добрать ЛО / Продлить подписку за 120 коинов'
    })
    await expect(topupButton).toBeVisible()
    await topupButton.click()
    await expect(page.getByText(/Подписка оформлена/)).toBeVisible()

    const subscriptionOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    )
    expect(subscriptionOverflow).toBe(false)
    expect(pageErrors).toEqual([])
  })

  test('NEU: inactive subscription preserves default month purchase button label', async ({ page }) => {
    await stubCoralProgramApi(page, { subscriptionActive: false })
    await page.goto('/subscription')

    const monthCard = page.locator('.tt-plan', { hasText: 'Подписка на месяц' })
    await expect(monthCard).toContainText('120 коинов')
    await expect(monthCard.getByRole('button', { name: 'Купить за 120 коинов' })).toBeVisible()
  })
})
