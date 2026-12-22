const { test, expect } = require('@playwright/test')
const { injectTelegramWebApp } = require('./helpers')

const initData = new URLSearchParams({
  user: JSON.stringify({ id: 990000000001, first_name: 'AdminQA' }),
  auth_date: '1700000000',
  hash: 'fixture-validated-by-the-api-stub'
}).toString()

const adminProfile = {
  user_id: 990000000001,
  name: 'AdminQA',
  city: 'Москва',
  role: 'buyer',
  rights: 'admin',
  offerta: true,
  tfone: '+12025550123',
  onboarding_required: false
}

const userProfile = {
  ...adminProfile,
  name: 'UserQA',
  rights: 'user'
}

function buildRootResponse() {
  return {
    mode: 'roots',
    total_referral_users: 42,
    total: 1,
    offset: 0,
    limit: 20,
    has_more: false,
    items: [
      {
        id: 641074145,
        user_id: 641074145,
        referrer_id: 641074145,
        name: 'Юрий Гунько',
        level: 0,
        status: 'GOLD_MASTER',
        points: 160,
        group_points: 1000,
        sop: 1200,
        active: true,
        children_count: 1,
        has_more_children: false,
        children: [
          {
            id: 2001,
            user_id: 2001,
            referrer_id: 641074145,
            name: 'Ветка Первый',
            level: 1,
            status: 'STAR_2',
            points: 50,
            group_points: 120,
            sop: 170,
            active: true,
            children_count: 1,
            has_more_children: true,
            children: []
          }
        ]
      }
    ]
  }
}

async function stubAdminTreeApi(page, { isAdmin, failRoots = false, requests }) {
  const activeProfile = isAdmin ? adminProfile : userProfile

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const method = request.method()
    const url = new URL(request.url())
    const pathname = url.pathname

    if (pathname === '/api/v1/auth/telegram-webapp' && method === 'POST') {
      return route.fulfill({ json: { user: activeProfile, onboarding_required: false } })
    }
    if ((pathname === '/api/v1/auth/me' || pathname === '/api/v1/me') && method === 'GET') {
      return route.fulfill({ json: activeProfile })
    }
    if (pathname === '/api/v1/me/roles' && method === 'GET') {
      return route.fulfill({
        json: {
          buyer: { ready: true, missing: [], city: 'Москва' },
          seller: { ready: false, missing: ['name_of_place'], organization: null, location: null, contacts: [] },
          loader: { ready: false, missing: ['name_of_place'], location: null }
        }
      })
    }
    if (pathname === '/api/v1/admin/location-checks' && method === 'GET') {
      if (!isAdmin) {
        return route.fulfill({
          status: 403,
          json: { error: { code: 'forbidden', message: 'Доступ только для администраторов.' } }
        })
      }
      return route.fulfill({ json: [] })
    }
    if (pathname === '/api/v1/admin/referral/roots' && method === 'GET') {
      requests.roots.push(Object.fromEntries(url.searchParams.entries()))
      if (!isAdmin) {
        return route.fulfill({
          status: 403,
          json: { error: { code: 'forbidden', message: 'Требуются права администратора' } }
        })
      }
      if (failRoots) {
        return route.fulfill({
          status: 500,
          json: { error: { code: 'internal_error', message: 'Ошибка сервера' } }
        })
      }
      const q = url.searchParams.get('q') || ''
      const status = url.searchParams.get('status') || ''
      if (q || status) {
        return route.fulfill({
          json: {
            mode: 'search',
            total_referral_users: 42,
            total: 1,
            offset: 0,
            limit: 20,
            has_more: false,
            items: [
              {
                id: 3001,
                user_id: 3001,
                referrer_id: 2001,
                name: 'Найденный Партнёр',
                level: 0,
                status: 'STAR_1',
                points: 20,
                group_points: 0,
                sop: 20,
                active: true,
                children_count: 0,
                has_more_children: false,
                children: []
              }
            ]
          }
        })
      }
      return route.fulfill({ json: buildRootResponse() })
    }
    if (pathname === '/api/v1/referral/tree/children' && method === 'GET') {
      requests.children.push(Object.fromEntries(url.searchParams.entries()))
      return route.fulfill({
        json: {
          parent_id: Number(url.searchParams.get('parent_id')),
          total: 1,
          offset: 0,
          limit: 10,
          has_more: false,
          items: [
            {
              id: 3001,
              user_id: 3001,
              referrer_id: 2001,
              name: 'Дочерний Уровень 2',
              level: 2,
              status: 'STAR_1',
              points: 15,
              group_points: 0,
              sop: 15,
              active: true,
              children_count: 0,
              has_more_children: false,
              children: []
            }
          ]
        }
      })
    }
    if (pathname === '/api/v1/referral/tree' && method === 'GET') {
      requests.userTree.push(Object.fromEntries(url.searchParams.entries()))
      const uid = Number(url.searchParams.get('user_id'))
      return route.fulfill({
        json: {
          root_user_id: uid,
          total_nodes: 1,
          max_depth: 0,
          tree: [
            {
              id: uid,
              user_id: uid,
              referrer_id: 641074145,
              name: `Ветка #${uid}`,
              level: 0,
              status: 'STAR_2',
              points: 50,
              group_points: 120,
              sop: 170,
              active: true,
              children_count: 0,
              has_more_children: false,
              children: []
            }
          ]
        }
      })
    }
    return route.fulfill({ status: 404, json: { error: { code: 'not_found', message: 'Not found' } } })
  })
}

test.describe('TOV-036: Admin Referral Tree (/admin)', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
  })

  test('POS + BND: admin opens tree tab, expands child, searches, opens user branch, resets with zero overflow', async ({ page }) => {
    const pageErrors = []
    page.on('pageerror', (err) => pageErrors.push(err.message))

    const requests = { roots: [], children: [], userTree: [] }
    await injectTelegramWebApp(page, initData)
    await stubAdminTreeApi(page, { isAdmin: true, requests })

    await page.goto('/admin')
    await page.getByRole('button', { name: 'Реферальное дерево' }).click()

    await expect(page.getByText('Всего в реферальной сети:')).toBeVisible()
    await expect(page.getByText('42')).toBeVisible()
    await expect(page.getByText('Юрий Гунько')).toBeVisible()
    await expect(page.getByText('Ветка Первый')).toBeVisible()

    const initialOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth
    )
    expect(initialOverflow).toBe(false)

    // Expand nested node
    await page.getByRole('button', { name: 'Развернуть (1)' }).click()
    await expect.poll(() => requests.children.some((r) => r.parent_id === '2001')).toBe(true)
    await expect(page.getByText('Дочерний Уровень 2')).toBeVisible()

    // Search mode
    await page.getByLabel('Поиск по имени или ID').fill('Найденный')
    await page.getByLabel('Статус').selectOption('STAR_1')
    await page.getByRole('button', { name: 'Применить' }).click()
    await expect.poll(() => requests.roots.some((r) => r.q === 'Найденный' && r.status === 'STAR_1')).toBe(true)
    await expect(page.getByText('Найденный Партнёр')).toBeVisible()

    // Specific user root branch
    await page.getByLabel('User ID корня ветки').fill('2001')
    await page.getByRole('button', { name: 'Применить' }).click()
    await expect.poll(() => requests.userTree.some((r) => r.user_id === '2001')).toBe(true)
    await expect(page.getByText('Ветка #2001')).toBeVisible()

    const branchOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth
    )
    expect(branchOverflow).toBe(false)

    // Reset back to roots
    await page.getByRole('button', { name: 'Сбросить' }).click()
    await expect(page.getByText('Юрий Гунько')).toBeVisible()
    expect(pageErrors).toEqual([])
  })

  test('NEG: error response on roots endpoint shows error state with retry button', async ({ page }) => {
    const requests = { roots: [], children: [], userTree: [] }
    await injectTelegramWebApp(page, initData)
    await stubAdminTreeApi(page, { isAdmin: true, failRoots: true, requests })

    await page.goto('/admin')
    await page.getByRole('button', { name: 'Реферальное дерево' }).click()
    await expect(page.getByText('Ошибка сервера')).toBeVisible()
    await expect(page.getByRole('button', { name: 'Повторить' })).toBeVisible()
  })

  test('SEC: non-admin receives 403 and no referral tree requests are sent', async ({ page }) => {
    const requests = { roots: [], children: [], userTree: [] }
    await injectTelegramWebApp(page, initData)
    await stubAdminTreeApi(page, { isAdmin: false, requests })

    await page.goto('/admin')
    await expect(page.getByRole('alert')).toContainText('Доступ только для администраторов.')
    await expect(page.getByText('Юрий Гунько')).toHaveCount(0)
    expect(requests.roots).toEqual([])
    expect(requests.children).toEqual([])
    expect(requests.userTree).toEqual([])
  })
})
