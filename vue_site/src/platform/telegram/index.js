const launchInitData = typeof window === 'undefined'
  ? ''
  : new URLSearchParams(window.location.hash.slice(1)).get('tgWebAppData') || ''

function getWebApp() {
  if (typeof window === 'undefined') return null
  return window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null
}

export function isTelegramWebApp() {
  return Boolean(getInitData())
}

export function getInitData() {
  const wa = getWebApp()
  return wa?.initData || launchInitData
}

export function removeTelegramLaunchHash() {
  if (launchInitData) {
    const { pathname, search } = window.location
    // Keep signed launch data out of route redirects.
    window.history.replaceState(window.history.state, '', pathname + search)
  }
}

export function ready() {
  if (!isTelegramWebApp()) return
  const wa = getWebApp()
  if (wa && typeof wa.ready === 'function') {
    wa.ready()
  }
  if (wa && typeof wa.expand === 'function') {
    wa.expand()
  }
}

export const BackButton = {
  show() {
    const wa = getWebApp()
    if (wa && wa.BackButton && typeof wa.BackButton.show === 'function') {
      wa.BackButton.show()
    }
  },
  hide() {
    const wa = getWebApp()
    if (wa && wa.BackButton && typeof wa.BackButton.hide === 'function') {
      wa.BackButton.hide()
    }
  },
  onClick(cb) {
    const wa = getWebApp()
    if (wa && wa.BackButton && typeof wa.BackButton.onClick === 'function') {
      wa.BackButton.onClick(cb)
    }
  },
  offClick(cb) {
    const wa = getWebApp()
    if (wa && wa.BackButton && typeof wa.BackButton.offClick === 'function') {
      wa.BackButton.offClick(cb)
    }
  }
}

export function canRequestContact() {
  const wa = getWebApp()
  return isTelegramWebApp() && typeof wa?.requestContact === 'function'
    && (typeof wa.isVersionAtLeast !== 'function' || wa.isVersionAtLeast('6.9'))
}

export function requestContact() {
  return new Promise((resolve) => {
    const wa = getWebApp()
    if (wa && typeof wa.requestContact === 'function') {
      wa.requestContact((ok) => resolve(Boolean(ok)))
      return
    }
    resolve(false)
  })
}

export function openTelegramLink(url) {
  const wa = getWebApp()
  if (wa && typeof wa.openTelegramLink === 'function') {
    wa.openTelegramLink(url)
    return
  }
  if (typeof window !== 'undefined') {
    window.open(url, '_blank', 'noopener,noreferrer')
  }
}

export function themeParams() {
  const wa = getWebApp()
  return (wa && wa.themeParams) || {}
}
