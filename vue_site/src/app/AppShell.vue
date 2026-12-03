<template>
  <div class="tt-shell" :class="{ 'tt-shell--keyboard': isKeyboardOpen }">
    <header v-if="showNav" class="tt-header">
      <router-link to="/" class="tt-brand">Toptovar</router-link>
      <nav class="tt-desktop-nav" aria-label="Основная навигация">
        <router-link to="/" class="tt-nav-link" exact-active-class="is-active">Кабинет</router-link>
        <router-link to="/catalog" class="tt-nav-link" active-class="is-active">Каталог</router-link>
        <router-link to="/profile" class="tt-nav-link" active-class="is-active">Профиль</router-link>
        <router-link to="/about" class="tt-nav-link" active-class="is-active">О сервисе</router-link>
      </nav>
    </header>

    <main class="tt-main">
      <div class="tt-container">
        <slot />
      </div>
    </main>

    <nav
      v-if="showNav && !isKeyboardOpen"
      class="tt-mobile-nav"
      aria-label="Мобильная навигация"
    >
      <router-link to="/" class="tt-mobile-link" exact-active-class="is-active">Кабинет</router-link>
      <router-link to="/catalog" class="tt-mobile-link" active-class="is-active">Каталог</router-link>
      <router-link to="/profile" class="tt-mobile-link" active-class="is-active">Профиль</router-link>
      <router-link to="/about" class="tt-mobile-link" active-class="is-active">О сервисе</router-link>
    </nav>
  </div>
</template>

<script>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { sessionState } from '../shared/session'

export default {
  name: 'AppShell',
  setup() {
    const route = useRoute()
    const isKeyboardOpen = ref(false)

    const showNav = computed(() => {
      if (route.meta && route.meta.hideNav) return false
      return Boolean(sessionState.user)
    })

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
      isKeyboardOpen
    }
  }
}
</script>

<style scoped>
.tt-shell {
  min-height: 100dvh;
  display: flex;
  flex-direction: column;
  background: #f8fafc;
  color: #0f172a;
}

.tt-header {
  position: sticky;
  top: 0;
  z-index: 20;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  background: #ffffff;
  border-bottom: 1px solid #e2e8f0;
}

.tt-brand {
  font-size: 18px;
  font-weight: 700;
  color: #0f172a;
  text-decoration: none;
}

.tt-desktop-nav {
  display: none;
  gap: 16px;
}

.tt-nav-link {
  color: #475569;
  text-decoration: none;
  font-size: 14px;
  font-weight: 500;
  padding: 6px 10px;
  border-radius: 8px;
}

.tt-nav-link.is-active {
  color: #1d4ed8;
  background: #eff6ff;
}

.tt-main {
  flex: 1;
  padding: 16px 16px 80px;
}

.tt-shell--keyboard .tt-main {
  padding-bottom: 24px;
}

.tt-container {
  max-width: 960px;
  margin: 0 auto;
}

.tt-mobile-nav {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 30;
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  background: #ffffff;
  border-top: 1px solid #e2e8f0;
  padding: 6px 4px calc(6px + env(safe-area-inset-bottom, 0px));
}

.tt-mobile-link {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 8px 4px;
  font-size: 12px;
  font-weight: 500;
  color: #64748b;
  text-decoration: none;
  border-radius: 8px;
}

.tt-mobile-link.is-active {
  color: #1d4ed8;
  background: #eff6ff;
}

@media (min-width: 768px) {
  .tt-desktop-nav {
    display: flex;
  }

  .tt-mobile-nav {
    display: none;
  }

  .tt-main {
    padding: 24px 24px 40px;
  }
}
</style>
