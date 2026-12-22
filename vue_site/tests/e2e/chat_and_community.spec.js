const { test, expect } = require('@playwright/test')
const { injectTelegramWebApp } = require('./helpers')

const initData = new URLSearchParams({
  user: JSON.stringify({ id: 990000000001, first_name: 'ChatQA' }),
  auth_date: '1700000000',
  hash: 'fixture-validated-by-the-api-stub'
}).toString()

const userProfile = {
  user_id: 990000000001,
  name: 'ChatQA',
  city: 'Москва',
  role: 'buyer',
  rights: 'user',
  subscription: true,
  offerta: true,
  tfone: '+12025550123',
  onboarding_required: false
}

const ONE_PIXEL_PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==',
  'base64'
)

async function stubChatApi(page) {
  const rooms = {
    community: {
      id: 1,
      room_type: 'community',
      title: 'Чат сообщества',
      subtitle: 'Обсуждения и вопросы участников',
      last_message_body: 'Добро пожаловать!',
      last_message_at: '2026-12-23T10:00:00Z',
      created_at: '2026-12-23T09:00:00Z',
      updated_at: '2026-12-23T10:00:00Z'
    },
    direct: [
      {
        id: 10,
        room_type: 'direct',
        title: 'ИП Север',
        subtitle: 'р-к Южные ворота · линия 4, пав 12',
        buyer_id: userProfile.user_id,
        seller_id: 7001,
        counterparty_user_id: 7001,
        counterparty_name: 'ИП Север',
        last_message_body: 'Здравствуйте, партия в наличии',
        last_message_at: '2026-12-23T10:05:00Z',
        created_at: '2026-12-23T10:00:00Z',
        updated_at: '2026-12-23T10:05:00Z'
      }
    ]
  }

  const messagesByRoom = {
    1: [
      {
        id: 101,
        room_id: 1,
        sender_id: 7001,
        sender_name: 'Иван',
        body: 'Добро пожаловать!',
        created_at: '2026-12-23T10:00:00Z',
        is_mine: false
      }
    ],
    10: [
      {
        id: 201,
        room_id: 10,
        sender_id: 7001,
        sender_name: 'ИП Север',
        body: 'Здравствуйте, партия в наличии',
        created_at: '2026-12-23T10:05:00Z',
        is_mine: false
      }
    ]
  }
  let nextMsgId = 500
  const openDirectCalls = []

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const method = request.method()
    const url = new URL(request.url())
    const pathname = url.pathname

    if (pathname === '/api/v1/auth/telegram-webapp' && method === 'POST') {
      return route.fulfill({ json: { user: userProfile, onboarding_required: false } })
    }
    if ((pathname === '/api/v1/auth/me' || pathname === '/api/v1/me') && method === 'GET') {
      return route.fulfill({ json: userProfile })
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
    if (pathname === '/api/v1/chats' && method === 'GET') {
      return route.fulfill({ json: rooms })
    }
    if (pathname === '/api/v1/chats/direct' && method === 'POST') {
      const body = request.postDataJSON()
      openDirectCalls.push(body)
      return route.fulfill({ json: rooms.direct[0] })
    }
    const msgsMatch = pathname.match(/^\/api\/v1\/chats\/(\d+)\/messages$/)
    if (msgsMatch && method === 'GET') {
      const rid = Number(msgsMatch[1])
      const room = rid === 1 ? rooms.community : rooms.direct.find((r) => r.id === rid)
      return route.fulfill({
        json: {
          room,
          items: messagesByRoom[rid] || [],
          next_before_id: null,
          has_more: false
        }
      })
    }
    if (msgsMatch && method === 'POST') {
      const rid = Number(msgsMatch[1])
      const body = request.postDataJSON()
      const created = {
        id: nextMsgId++,
        room_id: rid,
        sender_id: userProfile.user_id,
        sender_name: userProfile.name,
        body: body.body,
        created_at: '2026-12-23T10:10:00Z',
        is_mine: true
      }
      messagesByRoom[rid] = [...(messagesByRoom[rid] || []), created]
      return route.fulfill({ status: 201, json: { message: created, idempotent_replay: false } })
    }
    if (pathname === '/api/v1/products/feed' && method === 'GET') {
      return route.fulfill({
        json: {
          items: [
            {
              id: 501,
              user_id: 7001,
              name: 'Куртка зимняя опт',
              description: 'Живое фото с точки',
              category: 'Одежда',
              category_two: '',
              category_three: '',
              price: 1500,
              quantity: 120,
              photo_url: '/api/v1/products/501/photo',
              date_publication: '2026-12-23',
              seller_organization: 'ИП Север',
              seller_market: 'р-к Южные ворота',
              seller_location_summary: 'линия 4, пав 12'
            }
          ],
          next_cursor: null,
          has_more: false,
          categories: ['Одежда'],
          markets: ['р-к Южные ворота']
        }
      })
    }
    if (pathname.match(/^\/api\/v1\/products\/\d+\/photo$/) && method === 'GET') {
      return route.fulfill({ contentType: 'image/png', body: ONE_PIXEL_PNG })
    }
    return route.fulfill({ status: 404, json: { error: { code: 'not_found', message: 'Not found' } } })
  })

  return { openDirectCalls }
}

test.describe('TOV-038: Chats list, Community chat, and point direct chat', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
  })

  test('POS + BND: opens community chat from /chats, sends message safely (XSS escaped), zero overflow', async ({ page }) => {
    const pageErrors = []
    page.on('pageerror', (err) => pageErrors.push(err.message))
    await injectTelegramWebApp(page, initData)
    await stubChatApi(page)

    await page.goto('/chats')
    await expect(page.getByText('Чат сообщества')).toBeVisible()
    await expect(page.getByText('Обсуждения и вопросы участников')).toBeVisible()
    await expect(page.getByText('ИП Север')).toBeVisible()
    await expect(page.getByText('р-к Южные ворота · линия 4, пав 12')).toBeVisible()

    const listOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth
    )
    expect(listOverflow).toBe(false)

    await page.getByRole('link', { name: /Чат сообщества/ }).click()
    await expect(page).toHaveURL(/\/chats\/1$/)
    await expect(page.getByText('Добро пожаловать!')).toBeVisible()

    const payload = '<script>window.__xss=1</script> Привет всем!'
    await page.getByLabel('Текст сообщения').fill(payload)
    await page.getByRole('button', { name: 'Отправить' }).click()
    await expect(page.getByText(payload)).toBeVisible()

    const roomOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth
    )
    expect(roomOverflow).toBe(false)
    expect(await page.evaluate(() => window.__xss)).toBeUndefined()
    expect(pageErrors).toEqual([])
  })

  test('POS: feed detail clarify button opens direct chat titled by point and address', async ({ page }) => {
    await injectTelegramWebApp(page, initData)
    const { openDirectCalls } = await stubChatApi(page)

    await page.goto('/feed')
    await page.locator('.feed-card').first().click()
    const dialog = page.getByRole('dialog', { name: 'Куртка зимняя опт' })
    await dialog.getByRole('button', { name: 'Уточнить' }).click()
    await dialog.getByRole('button', { name: /Спросить этого продавца/ }).click()

    await expect.poll(() => openDirectCalls.length).toBe(1)
    expect(openDirectCalls[0]).toEqual({ seller_id: 7001 })
    await expect(page).toHaveURL(/\/chats\/10$/)
    await expect(page.getByRole('heading', { name: 'ИП Север' })).toBeVisible()
    await expect(page.getByText('р-к Южные ворота · линия 4, пав 12')).toBeVisible()
  })
})
