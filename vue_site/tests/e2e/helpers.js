const { execFileSync } = require('child_process')

const SSH_HOST = 'root@41.216.182.201'

function runSsh(remoteCmd) {
  return execFileSync(
    'ssh',
    ['-o', 'BatchMode=yes', SSH_HOST, remoteCmd],
    { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] }
  ).trim()
}

function signInitData(userId) {
  const id = Number(userId)
  return runSsh(
    `PYTHONPATH=/opt/toptovar/Toptovarbot/services /opt/toptovar/.venv-core/bin/python -m core.devtools.sign_init_data --user-id ${id}`
  )
}

async function injectTelegramWebApp(page, initData) {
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
          if (typeof cb === 'function') cb(false)
        }
      }
    }
  }, initData)
}

function confirmBotLogin(code, userId) {
  const payload = JSON.stringify({
    code,
    telegram_id: Number(userId),
    username: `e2e_user_${userId}`,
    first_name: 'E2E'
  })
  const escaped = payload.replace(/'/g, `'\\''`)
  return runSsh(
    `bash -c 'set -a; . /etc/toptovar/core.env; set +a; curl -fsS -X POST http://127.0.0.1:8100/internal/v1/auth/bot-login/confirm -H "Authorization: Bearer $CORE_SERVICE_TOKEN" -H "X-TT-Acting-User: ${Number(userId)}" -H "Content-Type: application/json" -d '\''${escaped}'\'''`
  )
}

function extractCodeFromDeepLink(deepLink) {
  const url = new URL(deepLink)
  const start = url.searchParams.get('start') || ''
  return start.startsWith('login_') ? start.slice('login_'.length) : start
}

async function loginViaBotLogin(page, userId) {
  const startBtn = page.getByRole('button', { name: 'Войти через Telegram' })
  await startBtn.click()

  const openTgLink = page.getByRole('link', { name: 'Открыть Telegram' })
  await openTgLink.waitFor({ state: 'visible' })
  const href = await openTgLink.getAttribute('href')
  const code = extractCodeFromDeepLink(href)
  if (!code) {
    throw new Error(`Failed to extract bot-login code from deep_link: ${href}`)
  }

  confirmBotLogin(code, userId)
  await page.waitForURL((url) => !url.pathname.startsWith('/login'), { timeout: 20000 })
}

module.exports = {
  signInitData,
  injectTelegramWebApp,
  confirmBotLogin,
  loginViaBotLogin
}
