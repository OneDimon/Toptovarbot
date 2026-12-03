function getWebApp() {
  if (typeof window === 'undefined') return null
  return window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null
}

export function isTelegramWebApp() {
  const wa = getWebApp()
  return Boolean(wa && wa.initData && wa.initData.length > 0)
}

export function getInitData() {
  const wa = getWebApp()
  return wa && wa.initData ? wa.initData : ''
}

export function ready() {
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
