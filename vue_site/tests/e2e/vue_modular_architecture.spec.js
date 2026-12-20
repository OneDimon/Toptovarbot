const { test, expect } = require('@playwright/test')
const fs = require('fs')
const path = require('path')
const { injectTelegramWebApp } = require('./helpers')

const srcDir = path.resolve(__dirname, '../../src')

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

function collectVueFiles(dir) {
  const entries = fs.readdirSync(dir, { withFileTypes: true })
  const files = []
  for (const entry of entries) {
    const fullPath = path.join(dir, entry.name)
    if (entry.isDirectory()) {
      files.push(...collectVueFiles(fullPath))
    } else if (entry.isFile() && entry.name.endsWith('.vue')) {
      files.push(fullPath)
    }
  }
  return files
}

function getActiveVueFiles() {
  const views = [
    'HomeView.vue',
    'ProfileView.vue',
    'ReferralUser.vue',
    'LoginView.vue',
    'OnboardingView.vue',
    'AboutView.vue',
    'NotFoundView.vue'
  ].map((name) => path.join(srcDir, 'views', name))

  return [
    path.join(srcDir, 'App.vue'),
    ...collectVueFiles(path.join(srcDir, 'app')),
    ...collectVueFiles(path.join(srcDir, 'features')),
    ...collectVueFiles(path.join(srcDir, 'shared/ui')),
    path.join(srcDir, 'components/ReferralTree.vue'),
    path.join(srcDir, 'components/TreeNode.vue'),
    ...views
  ]
}

async function stubMiniAppApi(page, options = {}) {
  let authenticated = false
  const walletState = {
    balance: 10,
    transactions: []
  }
  const rolesState = {
    buyer: { ready: true, missing: [], city: profile.city },
    seller: {
      ready: true,
      missing: [],
      organization: 'QA Магазин',
      location: {
        name_of_place: 'р-к Садовод',
        sector: 'А',
        building: '',
        floar: '',
        line: '1',
        place: '',
        address: '',
        photo: '',
        photo_media_id: null
      },
      contacts: []
    },
    loader: { ready: false, missing: ['name_of_place'], location: null }
  }
  const subscriptionState = {
    active: false,
    date_end_subscription: null,
    rank: 'ASSISTANT',
    coins_balance: 50,
    day_price: 2,
    month_price: 20
  }

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const method = request.method()
    const pathname = new URL(request.url()).pathname

    if (pathname === '/api/v1/auth/telegram-webapp' && method === 'POST') {
      authenticated = true
      return route.fulfill({ json: { user: profile, onboarding_required: false } })
    }
    if (!authenticated) {
      return route.fulfill({ status: 401, json: { error: { code: 'unauthorized' } } })
    }
    if (pathname === '/api/v1/me' && method === 'GET') {
      return route.fulfill({ json: profile })
    }
    if (pathname === '/api/v1/me/roles' && method === 'GET') {
      return route.fulfill({ json: rolesState })
    }
    if (pathname === '/api/v1/seller/profile' && method === 'GET') {
      return route.fulfill({ json: rolesState.seller })
    }
    if (pathname === '/api/v1/seller/contacts' && method === 'POST') {
      const body = request.postDataJSON()
      const created = {
        id: 101 + rolesState.seller.contacts.length,
        contacts_type: body.contacts_type,
        contacts: body.contacts
      }
      rolesState.seller.contacts.push(created)
      return route.fulfill({ status: 201, json: created })
    }
    if (pathname === '/api/v1/wallet' && method === 'GET') {
      return route.fulfill({
        json: {
          coins_balance: walletState.balance,
          rub_equivalent: (walletState.balance * 12.5).toFixed(2),
          rate_currency: 'RUB',
          coin_rate_rub: 12.5,
          rate_source: 'stub',
          help_text: 'Курс тестовый',
          stub_enabled: true,
          payment_mode: 'stub'
        }
      })
    }
    if (pathname === '/api/v1/wallet/transactions' && method === 'GET') {
      return route.fulfill({ json: { items: walletState.transactions } })
    }
    if (pathname === '/api/v1/wallet/withdrawals' && method === 'GET') {
      return route.fulfill({ json: [] })
    }
    if (pathname === '/api/v1/wallet/topup/stub' && method === 'POST') {
      const { amount } = request.postDataJSON()
      const paymentId = 'stub-pay-1'
      walletState.transactions.unshift({
        id: 1,
        type: 'topup_stub',
        status: 'pending',
        coins_amount: amount,
        rub_amount: amount * 12.5,
        description: 'Тестовое пополнение',
        created_at: '2026-12-20T10:00:00Z',
        payment_id: paymentId
      })
      return route.fulfill({
        json: { payment_id: paymentId, amount, rub_amount: amount * 12.5, status: 'pending' }
      })
    }
    if (pathname.startsWith('/api/v1/wallet/topup/stub/') && pathname.endsWith('/simulate') && method === 'POST') {
      const { status } = request.postDataJSON()
      const tx = walletState.transactions[0]
      if (tx && status === 'completed') {
        tx.status = 'completed'
        walletState.balance += tx.coins_amount
      }
      return route.fulfill({
        json: {
          payment_id: tx ? tx.payment_id : 'stub-pay-1',
          status,
          coins_balance: walletState.balance
        }
      })
    }
    if (pathname === '/api/v1/subscriptions/me' && method === 'GET') {
      return route.fulfill({ json: subscriptionState })
    }
    if (pathname === '/api/v1/subscriptions/purchase' && method === 'POST') {
      if (options.subscriptionInsufficient) {
        return route.fulfill({
          status: 409,
          json: { error: { code: 'insufficient_balance', message: 'Недостаточно коинов на балансе' } }
        })
      }
      const { expected_price: expectedPrice } = request.postDataJSON()
      subscriptionState.active = true
      subscriptionState.date_end_subscription = '2027-01-20T00:00:00Z'
      subscriptionState.coins_balance -= expectedPrice
      return route.fulfill({
        json: {
          active: subscriptionState.active,
          date_end_subscription: subscriptionState.date_end_subscription,
          coins_balance: subscriptionState.coins_balance
        }
      })
    }
    if (pathname === '/api/v1/referral/tree' && method === 'GET') {
      return route.fulfill({
        json: {
          total_nodes: 2,
          max_depth: 2,
          tree: [
            {
              user_id: 2001,
              name: 'Реферал 1',
              active: true,
              status: '1★',
              points: 20,
              group_points: 40,
              sop: 40,
              level: 0,
              children: [
                {
                  user_id: 2002,
                  name: 'Реферал 2',
                  active: false,
                  status: 'Новичок',
                  points: 0,
                  group_points: 0,
                  sop: 0,
                  level: 1,
                  children: []
                }
              ]
            }
          ]
        }
      })
    }
    if (pathname === '/api/v1/referral/me' && method === 'GET') {
      return route.fulfill({
        json: {
          invite_link: 'https://t.me/BotTovarks_bot?start=ref_990000000001',
          status: '1★',
          last_status: null,
          potential_status: '2★',
          balance: 150,
          points: 20,
          group_points: 60,
          sop: 60,
          total_direct: 1,
          active_direct: 1,
          inactive_direct: 0,
          direct_referrals: [
            {
              user_id: 2001,
              name: 'Реферал 1',
              active: true,
              status: '1★',
              points: 20,
              group_points: 40,
              sop: 40,
              rating_count: 0,
              rating_avg: 0
            }
          ]
        }
      })
    }
    if (pathname === '/api/v1/catalog/categories/search' && method === 'GET') {
      return route.fulfill({ json: { items: [] } })
    }
    if (pathname === '/api/v1/admin/location-checks' && method === 'GET') {
      if (options.adminForbidden) {
        return route.fulfill({
          status: 403,
          json: { error: { code: 'forbidden', message: 'Доступ только для администраторов.' } }
        })
      }
      return route.fulfill({ json: [] })
    }
    return route.fulfill({ status: 404, json: { error: { code: 'not_found', message: 'Not found' } } })
  })
}

test('BND: active Vue components follow Option 2 modular architecture', async () => {
  const activeFiles = getActiveVueFiles()
  expect(activeFiles.length).toBeGreaterThan(0)

  const violations = []
  const styleTagRegex = /<style\b([^>]*)>([\s\S]*?)<\/style>/gi

  for (const filePath of activeFiles) {
    const relPath = path.relative(srcDir, filePath).replace(/\\/g, '/')
    if (!fs.existsSync(filePath)) {
      violations.push(`${relPath}: file does not exist`)
      continue
    }
    const content = fs.readFileSync(filePath, 'utf8')
    const lineCount = content.replace(/\r?\n$/, '').split(/\r?\n/).length
    if (lineCount > 180) {
      violations.push(`${relPath}: ${lineCount} lines exceeds 180-line limit`)
    }

    let match
    styleTagRegex.lastIndex = 0
    while ((match = styleTagRegex.exec(content)) !== null) {
      const attrs = match[1] || ''
      const body = match[2] || ''
      if (!/\bsrc=["']\.\/[^"']+\.css["']/.test(attrs)) {
        violations.push(`${relPath}: <style> tag must reference external ./<Name>.css via src`)
      }
      if (body.trim() !== '') {
        violations.push(`${relPath}: <style> tag must not contain inline CSS`)
      }
    }
  }

  expect(violations, violations.join('\n')).toEqual([])
})

test.describe('Modular Vue screens and child components in Mini App', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith('miniapp'))
    await page.route('https://cdn.jsdelivr.net/**', (route) => route.abort())
  })

  test('POS + NEU: smoke across decomposed screens and child components without pageerror', async ({ page }) => {
    const pageErrors = []
    page.on('pageerror', (err) => pageErrors.push(err.message))

    await injectTelegramWebApp(page, initData)
    await stubMiniAppApi(page)

    await page.goto('/wallet')
    await expect(page.getByRole('heading', { name: 'Кошелёк' })).toBeVisible()
    await expect(page.locator('.tt-balance-value')).toContainText('10 коинов')
    await page.getByRole('button', { name: 'Создать тестовое пополнение' }).click()
    await expect(page.getByText('Ожидает подтверждения:')).toBeVisible()
    await page.getByRole('button', { name: 'Подтвердить (успех)' }).click()
    await expect(page.locator('.tt-balance-value')).toContainText('50 коинов')
    await expect(page.locator('.tt-tx-list')).toContainText('Пополнение (заглушка)')
    await expect(page.locator('.tt-tx-list')).toContainText('Выполнено')

    const withdrawSection = page.locator('section.tt-card', { hasText: 'Вывод средств (заглушка)' })
    await withdrawSection.locator('input[type="text"]').fill('TQA1234567890')
    await withdrawSection.getByRole('button', { name: 'Оформить заявку' }).click()
    await expect(withdrawSection.getByText('Подтвердите заявку на вывод:')).toBeVisible()
    await expect(withdrawSection.getByText(/TQA1234567890/)).toBeVisible()

    await page.goto('/profile?role=seller')
    await expect(page.getByRole('tab', { name: /Покупатель/ })).toBeVisible()
    await expect(page.getByRole('tab', { name: /Продавец/ })).toHaveAttribute('aria-selected', 'true')
    await expect(page.getByRole('heading', { name: 'Локация' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Контакты' })).toBeVisible()
    await page.getByLabel('Контакт продавца (обязательно)').fill('@qa_seller')
    await page.getByRole('button', { name: 'Добавить' }).click()
    await expect(page.getByText('Telegram: @qa_seller')).toBeVisible()
    await page.getByRole('tab', { name: /Грузчик/ }).click()
    await expect(page.getByRole('button', { name: 'Сохранить локацию грузчика' })).toBeVisible()

    await page.goto('/subscription')
    await expect(page.getByRole('heading', { name: 'Подписка на 1 день' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Подписка на месяц' })).toBeVisible()
    await page.getByRole('button', { name: 'Купить за 20 коинов' }).click()
    await expect(page.getByText(/Подписка оформлена/)).toBeVisible()
    await expect(page.getByText(/Активна до/)).toBeVisible()

    await page.goto('/referral')
    await expect(page.getByLabel('Реферальная ссылка')).toHaveValue('https://t.me/BotTovarks_bot?start=ref_990000000001')
    await expect(page.getByLabel('Показатели')).toContainText('1★')
    await expect(page.getByLabel('Показатели')).toContainText('Личный объём (ЛО)')
    await expect(page.locator('.tt-node__children')).toContainText('Реферал 2')
    await page.getByRole('button', { name: 'Свернуть' }).click()
    await expect(page.locator('.tt-node__children')).toHaveCount(0)
    await page.getByRole('button', { name: 'Развернуть (1)' }).click()
    await expect(page.locator('.tt-node__children')).toContainText('Реферал 2')

    await page.goto('/publish')
    await expect(page.getByRole('combobox', { name: 'Категория товара' })).toBeVisible()
    await expect(page.locator('input[type="file"]')).toBeVisible()

    await page.goto('/about')
    await expect(page.getByRole('heading', { name: 'О сервисе Toptovar' })).toBeVisible()

    await page.goto('/this-does-not-exist-404')
    await expect(page.getByRole('heading', { name: '404' })).toBeVisible()
    await expect(page.getByText('Страница не найдена')).toBeVisible()

    expect(pageErrors).toEqual([])
  })

  test('NEG + SEC: validation errors, insufficient balance 409 and admin 403', async ({ page }) => {
    await injectTelegramWebApp(page, initData)
    await stubMiniAppApi(page, { subscriptionInsufficient: true, adminForbidden: true })

    await page.goto('/publish')
    await page.locator('input[type="file"]').setInputFiles({
      name: 'invalid.txt',
      mimeType: 'text/plain',
      buffer: Buffer.from('not an image')
    })
    await expect(page.getByRole('alert')).toContainText('Выберите фото JPEG, PNG или WebP')

    await page.goto('/subscription')
    await page.getByRole('button', { name: 'Купить за 20 коинов' }).click()
    await expect(page.getByText('Недостаточно коинов на балансе')).toBeVisible()
    await expect(page.getByRole('link', { name: 'Перейти в кошелёк' })).toBeVisible()

    await page.goto('/admin')
    await expect(page.getByRole('alert')).toContainText('Доступ только для администраторов.')
  })
})
