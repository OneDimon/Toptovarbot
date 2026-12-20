import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { sessionState } from '../shared/session'
import {
  unreadCount,
  refreshUnreadCount,
  setUnreadCount
} from '../features/notifications/notificationsStore'

export function useAppShell() {
  const route = useRoute()
  const isKeyboardOpen = ref(false)

  const showNav = computed(() => {
    if (route.meta && route.meta.hideNav) return false
    return Boolean(sessionState.user)
  })

  watch(
    [showNav, () => route.fullPath],
    () => {
      if (showNav.value) {
        refreshUnreadCount()
      } else {
        setUnreadCount(0)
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

  onMounted(() => {
    if (typeof window !== 'undefined') {
      baseHeight = window.innerHeight
      if (window.visualViewport) {
        window.visualViewport.addEventListener('resize', updateKeyboardState)
      }
      document.addEventListener('focusin', onFocusIn)
      document.addEventListener('focusout', onFocusOut)
    }
  })

  onBeforeUnmount(() => {
    if (typeof window !== 'undefined') {
      if (window.visualViewport) {
        window.visualViewport.removeEventListener('resize', updateKeyboardState)
      }
      document.removeEventListener('focusin', onFocusIn)
      document.removeEventListener('focusout', onFocusOut)
    }
  })

  return {
    showNav,
    isKeyboardOpen,
    unreadCount
  }
}
