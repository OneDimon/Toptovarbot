const { execFileSync } = require('child_process')
const path = require('path')

const servicesDir = path.resolve(__dirname, '../../../services')

function requireTestConfig() {
  const required = ['TOPTOVAR_E2E_BASE_URL', 'TOPTOVAR_E2E_CORE_URL', 'BOT_TOKEN', 'CORE_SERVICE_TOKEN']
  const missing = required.filter((name) => !process.env[name])
  if (missing.length) {
    throw new Error(`Configure an isolated E2E environment. Missing: ${missing.join(', ')}`)
  }
}

function signInitData(userId) {
  requireTestConfig()
  const args = ['-m', 'core.devtools.sign_init_data', '--user-id', String(userId)]
  return execFileSync(process.env.TOPTOVAR_E2E_PYTHON || 'python', args, {
    cwd: servicesDir,
    encoding: 'utf8',
    timeout: 10000
  }).trim()
}

async function injectTelegramWebApp(page, initData) {
  await page.route('https://telegram.org/js/telegram-web-app.js*', (route) => route.abort())
  await page.addInitScript((data) => {
    window.Telegram = {
      WebApp: {
        initData: data,
        initDataUnsafe: {},
        platform: 'tdesktop',
        version: '7.0',
        ready() {},
        expand() {},
        close() {},
        requestContact(cb) {
          if (typeof cb === 'function') cb(true)
        }
      }
    }
  }, initData)
}

async function postInternal(endpoint, userId, payload) {
  const response = await fetch(new URL(endpoint, process.env.TOPTOVAR_E2E_CORE_URL), {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${process.env.CORE_SERVICE_TOKEN}`,
      'X-TT-Acting-User': String(userId),
      'Content-Type': 'application/json'
    },
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(10000)
  })
  if (!response.ok) throw new Error(`${endpoint} returned HTTP ${response.status}`)
  return response.json()
}

function confirmBotLogin(code, userId) {
  return postInternal('/internal/v1/auth/bot-login/confirm', userId, { code })
}

function syncTestContact(userId) {
  return postInternal(
    '/internal/v1/users/sync-contact',
    userId,
    { phone: '+12025550123' }
  )
}

function extractCodeFromDeepLink(deepLink) {
  const url = new URL(deepLink)
  const start = url.searchParams.get('start') || ''
  return start.startsWith('login_') ? start.slice('login_'.length) : start
}

async function loginViaBotLogin(page, userId) {
  requireTestConfig()
  const startBtn = page.getByRole('button', { name: 'Войти через Telegram' })
  await startBtn.click()

  const openTgLink = page.getByRole('link', { name: 'Открыть Telegram' })
  await openTgLink.waitFor({ state: 'visible' })
  const href = await openTgLink.getAttribute('href')
  const code = extractCodeFromDeepLink(href)
  if (!code) {
    throw new Error(`Failed to extract bot-login code from deep_link: ${href}`)
  }

  await confirmBotLogin(code, userId)
  await page.waitForURL((url) => !url.pathname.startsWith('/login'), { timeout: 20000 })
}

module.exports = {
  signInitData,
  injectTelegramWebApp,
  loginViaBotLogin,
  syncTestContact
}
