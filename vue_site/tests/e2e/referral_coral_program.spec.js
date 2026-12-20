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

  const requests = options.requests || { me: [], tree: [], children: [], activity: [] }

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const method = request.method()
    const url = new URL(request.url())
    const pathname = url.pathname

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
      requests.tree.push(url.toString())
      if (typeof options.treeHandler === 'function') {
        return route.fulfill({ json: options.treeHandler(url) })
      }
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
              children_count: 0,
              has_more_children: false,
              children: []
            }
          ]
        }
      })
    }
    if (pathname === '/api/v1/referral/tree/children' && method === 'GET') {
      requests.children.push(url.toString())
      if (typeof options.childrenHandler === 'function') {
        return route.fulfill({ json: options.childrenHandler(url) })
      }
      return route.fulfill({ json: { items: [], total: 0, has_more: false } })
    }
    if (pathname === '/api/v1/referral/me' && method === 'GET') {
      requests.me.push(url.toString())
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
    if (pathname === '/api/v1/admin/location-checks' && method === 'GET') {
      return route.fulfill({ json: [] })
    }
    if (pathname === '/api/v1/admin/activity-events' && method === 'GET') {
      requests.activity.push(url.toString())
      return route.fulfill({ json: { items: [], total: 0 } })
    }
    if (pathname === '/api/v1/admin/activity-events/summary' && method === 'GET') {
      return route.fulfill({ json: { by_category: {}, by_status: {} } })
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

  test('POS: /referral filter bar renders controls and sends query params on apply', async ({ page }) => {
    const requests = { me: [], tree: [], children: [], activity: [] }
    await stubCoralProgramApi(page, { requests })
    await page.goto('/referral')

    const filterBar = page.locator('.tt-filter-bar')
    await expect(filterBar).toBeVisible()
    await expect(filterBar.getByPlaceholder('Поиск по имени или ID...')).toBeVisible()
    await expect(filterBar.getByLabel('Статус')).toBeVisible()
    await expect(filterBar.getByLabel('Активность')).toBeVisible()
    await expect(filterBar.getByLabel('Сортировка')).toBeVisible()
    await expect(filterBar.getByLabel('Список прямых')).toBeVisible()
    await expect(filterBar.getByLabel('Узлов на уровень')).toBeVisible()

    await filterBar.getByPlaceholder('Поиск по имени или ID...').fill('Директор')
    await filterBar.getByLabel('Статус').selectOption('DIRECTOR')
    await filterBar.getByLabel('Активность').selectOption('active')
    await filterBar.getByLabel('Сортировка').selectOption('nso_desc')
    await filterBar.getByLabel('Список прямых').selectOption('20')
    await filterBar.getByLabel('Узлов на уровень').selectOption('5')
    await filterBar.getByRole('button', { name: 'Применить' }).click()

    await expect.poll(() => requests.me.length).toBeGreaterThanOrEqual(2)
    await expect.poll(() => requests.tree.length).toBeGreaterThanOrEqual(2)

    const lastMeUrl = new URL(requests.me[requests.me.length - 1])
    expect(lastMeUrl.searchParams.get('q')).toBe('Директор')
    expect(lastMeUrl.searchParams.get('status')).toBe('DIRECTOR')
    expect(lastMeUrl.searchParams.get('active')).toBe('active')
    expect(lastMeUrl.searchParams.get('sort')).toBe('nso_desc')
    expect(lastMeUrl.searchParams.get('limit')).toBe('20')
    expect(lastMeUrl.searchParams.get('offset')).toBe('0')

    const lastTreeUrl = new URL(requests.tree[requests.tree.length - 1])
    expect(lastTreeUrl.searchParams.get('children_limit')).toBe('5')
    expect(lastTreeUrl.searchParams.get('q')).toBe('Директор')
    expect(lastTreeUrl.searchParams.get('status')).toBe('DIRECTOR')
    expect(lastTreeUrl.searchParams.get('active')).toBe('active')
    expect(lastTreeUrl.searchParams.get('sort')).toBe('nso_desc')

    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
    expect(overflow).toBe(false)
  })

  test('POS: lazy referral tree expands nested node and loads more children', async ({ page }) => {
    const requests = { me: [], tree: [], children: [], activity: [] }
    await stubCoralProgramApi(page, {
      requests,
      treeHandler: () => ({
        total_nodes: 5,
        max_depth: 3,
        tree: [
          {
            user_id: 1001,
            name: 'Лидер Корня',
            active: true,
            status: 'BRONZE_MASTER',
            points: 100,
            group_points: 1800,
            sop: 4500,
            level: 0,
            children_count: 1,
            has_more_children: false,
            children: [
              {
                user_id: 2001,
                name: 'Директор 1',
                active: true,
                status: 'DIRECTOR',
                points: 70,
                group_points: 520,
                sop: 3100,
                level: 1,
                children_count: 3,
                has_more_children: true,
                children: []
              }
            ]
          }
        ]
      }),
      childrenHandler: (url) => {
        const offset = Number(url.searchParams.get('offset') || '0')
        if (offset === 0) {
          return {
            items: [
              {
                user_id: 3001,
                name: 'Партнёр 1',
                active: true,
                status: 'STAR_2',
                points: 50,
                group_points: 100,
                sop: 200,
                level: 2,
                children_count: 0,
                has_more_children: false,
                children: []
              },
              {
                user_id: 3002,
                name: 'Партнёр 2',
                active: false,
                status: 'STAR_1',
                points: 20,
                group_points: 20,
                sop: 40,
                level: 2,
                children_count: 0,
                has_more_children: false,
                children: []
              }
            ],
            total: 3,
            has_more: true
          }
        }
        return {
          items: [
            {
              user_id: 3003,
              name: 'Партнёр 3',
              active: true,
              status: 'STAR_3',
              points: 80,
              group_points: 150,
              sop: 300,
              level: 2,
              children_count: 0,
              has_more_children: false,
              children: []
            }
          ],
          total: 3,
          has_more: false
        }
      }
    })

    await page.goto('/referral')

    const treeSection = page.locator('.tt-referral-tree')
    await expect(treeSection).toContainText('Лидер Корня')
    await expect(treeSection).toContainText('Директор 1')
    await expect(treeSection).toContainText('Детей: 3')
    await expect(treeSection).not.toContainText('Партнёр 1')

    await treeSection.getByRole('button', { name: 'Развернуть (3)' }).click()

    await expect.poll(() => requests.children.length).toBe(1)
    const firstChildrenUrl = new URL(requests.children[0])
    expect(firstChildrenUrl.searchParams.get('parent_id')).toBe('2001')
    expect(firstChildrenUrl.searchParams.get('offset')).toBe('0')
    expect(firstChildrenUrl.searchParams.get('limit')).toBe('10')

    await expect(treeSection).toContainText('Партнёр 1')
    await expect(treeSection).toContainText('Партнёр 2')

    const loadMoreBtn = treeSection.getByRole('button', { name: 'Показать ещё (1)' })
    await expect(loadMoreBtn).toBeVisible()
    await loadMoreBtn.click()

    await expect.poll(() => requests.children.length).toBe(2)
    const secondChildrenUrl = new URL(requests.children[1])
    expect(secondChildrenUrl.searchParams.get('parent_id')).toBe('2001')
    expect(secondChildrenUrl.searchParams.get('offset')).toBe('2')
    expect(secondChildrenUrl.searchParams.get('limit')).toBe('10')

    await expect(treeSection).toContainText('Партнёр 1')
    await expect(treeSection).toContainText('Партнёр 2')
    await expect(treeSection).toContainText('Партнёр 3')
    await expect(treeSection.getByRole('button', { name: /Показать ещё/ })).toHaveCount(0)
  })

  test('POS: /admin activity log tab includes referral category filter option', async ({ page }) => {
    const requests = { me: [], tree: [], children: [], activity: [] }
    await stubCoralProgramApi(page, { requests })
    await page.goto('/admin')

    await page.getByRole('button', { name: 'Журнал операций' }).click()
    const categorySelect = page.getByLabel('Категория')
    await expect(categorySelect).toBeVisible()
    await expect(categorySelect.locator('option[value="referral"]')).toHaveText('Рефералка')

    await categorySelect.selectOption('referral')
    await page.getByRole('button', { name: 'Применить' }).click()
    await expect.poll(() => requests.activity.length).toBeGreaterThanOrEqual(2)
    const lastActivityUrl = new URL(requests.activity[requests.activity.length - 1])
    expect(lastActivityUrl.searchParams.get('category')).toBe('referral')
  })
})
