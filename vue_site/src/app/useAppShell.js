import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { sessionState } from '../shared/session'
import {
  dismissLiveToast,
  liveToast,
  refreshUnreadCount,
  resetNotificationsState,
  unreadCount
} from '../features/notifications/notificationsStore'

function isSafeInternalUrl(url) {
  return typeof url === 'string' && url.startsWith('/') && !url.startsWith('//')
}

function getPollIntervalMs() {
  if (typeof window === 'undefined') return 10000
  const custom = Number(window.__TT_LIVE_POLL_MS)
  return Number.isFinite(custom) && custom > 0 ? custom : 10000
}

export function useAppShell() {
  const route = useRoute()
  const router = useRouter()
  const isKeyboardOpen = ref(false)
  let pollTimer = null

  const showNav = computed(() => {
    if (route.meta && route.meta.hideNav) return false
    return Boolean(sessionState.user)
  })

  const showChatWidget = computed(() => showNav.value && !route.path.startsWith('/chats'))

  function pollNow() {
    if (showNav.value && typeof document !== 'undefined' && document.visibilityState !== 'hidden') {
      refreshUnreadCount({ notifyOnIncrease: true })
    }
  }

  function stopPolling() {
    if (pollTimer) {
      clearInterval(pollTimer)
      pollTimer = null
    }
  }

  function startPolling() {
    stopPolling()
    if (typeof window === 'undefined') return
    pollTimer = setInterval(pollNow, getPollIntervalMs())
  }

  function openLiveToast() {
    const target = liveToast.value?.action_url
    dismissLiveToast()
    router.push(isSafeInternalUrl(target) ? target : '/notifications')
  }

  watch(
    showNav,
    (visible) => {
      if (visible) {
        startPolling()
      } else {
        stopPolling()
        resetNotificationsState()
      }
    },
    { immediate: true }
  )

  watch(
    [showNav, () => route.fullPath],
    () => {
      if (showNav.value) {
        refreshUnreadCount()
      } else {
        resetNotificationsState()
      }
    },
    { immediate: true }
  )

  let baseHeight = typeof window !== 'undefined' ? window.innerHeight : 0

  const updateKeyboardState = () => {
    if (typeof window === 'undefined') return
    const vv = window.visualViewport
    if (vv) {
      isKeyboardOpen.value = baseHeight - vv.height > 140
    }
  }

  const onFocusIn = (e) => {
    const tag = e.target && e.target.tagName ? e.target.tagName.toLowerCase() : ''
    if (tag === 'input' || tag === 'textarea' || tag === 'select') {
      if (typeof window !== 'undefined' && window.innerWidth < 768) {
        isKeyboardOpen.value = true
      }
    }
  }

  const onFocusOut = () => {
    setTimeout(() => {
      const active = document.activeElement
      const tag = active && active.tagName ? active.tagName.toLowerCase() : ''
      if (tag !== 'input' && tag !== 'textarea' && tag !== 'select') {
        isKeyboardOpen.value = false
        updateKeyboardState()
      }
    }, 100)
  }

  const onVisibilityChange = () => {
    if (typeof document !== 'undefined' && document.visibilityState === 'visible') {
      pollNow()
    }
  }

  onMounted(() => {
    if (typeof window !== 'undefined') {
      baseHeight = window.innerHeight
      if (window.visualViewport) {
        window.visualViewport.addEventListener('resize', updateKeyboardState)
      }
      document.addEventListener('focusin', onFocusIn)
      document.addEventListener('focusout', onFocusOut)
      window.addEventListener('focus', pollNow)
      document.addEventListener('visibilitychange', onVisibilityChange)
    }
  })

  onBeforeUnmount(() => {
    stopPolling()
    if (typeof window !== 'undefined') {
      if (window.visualViewport) {
        window.visualViewport.removeEventListener('resize', updateKeyboardState)
      }
      document.removeEventListener('focusin', onFocusIn)
      document.removeEventListener('focusout', onFocusOut)
      window.removeEventListener('focus', pollNow)
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
  })

  return {
    showNav,
    showChatWidget,
    isKeyboardOpen,
    unreadCount,
    liveToast,
    dismissLiveToast,
    openLiveToast
  }
}
