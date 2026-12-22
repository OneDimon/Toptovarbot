<template>
  <div class="tt-shell" :class="{ 'tt-shell--keyboard': isKeyboardOpen }">
    <header v-if="showNav" class="tt-header">
      <router-link to="/" class="tt-brand">Toptovar</router-link>
      <div class="tt-header__right">
        <nav class="tt-desktop-nav" aria-label="Основная навигация">
          <router-link to="/" class="tt-nav-link" exact-active-class="is-active">Кабинет</router-link>
          <router-link to="/feed" class="tt-nav-link" active-class="is-active">Лента</router-link>
          <router-link to="/chats" class="tt-nav-link" active-class="is-active">Чаты</router-link>
          <router-link to="/profile" class="tt-nav-link" active-class="is-active">Настройки</router-link>
          <router-link to="/about" class="tt-nav-link" active-class="is-active">О сервисе</router-link>
        </nav>
        <router-link
          to="/notifications"
          class="tt-bell-link"
          active-class="is-active"
          aria-label="Уведомления"
        >
          <svg
            class="tt-bell-icon"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
          >
            <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
            <path d="M13.73 21a2 2 0 0 1-3.46 0" />
          </svg>
          <span v-if="unreadCount > 0" class="tt-bell-badge">{{ unreadCount > 99 ? '99+' : unreadCount }}</span>
        </router-link>
      </div>
    </header>

    <div v-if="showNav && liveToast" class="tt-live-toast" role="status" aria-live="polite">
      <div class="tt-live-toast__body">
        <strong>{{ liveToast.title }}</strong>
        <p v-if="liveToast.body">{{ liveToast.body }}</p>
      </div>
      <div class="tt-live-toast__actions">
        <button type="button" class="tt-live-toast__open" @click="openLiveToast">
          {{ liveToast.action_label || 'Открыть' }}
        </button>
        <button type="button" class="tt-live-toast__close" aria-label="Закрыть уведомление" @click="dismissLiveToast">×</button>
      </div>
    </div>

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
      <router-link to="/feed" class="tt-mobile-link" active-class="is-active">Лента</router-link>
      <router-link to="/chats" class="tt-mobile-link" active-class="is-active">Чаты</router-link>
      <router-link to="/profile" class="tt-mobile-link" active-class="is-active">Настройки</router-link>
      <router-link to="/about" class="tt-mobile-link" active-class="is-active">О сервисе</router-link>
    </nav>

    <ChatFloatingWidget v-if="showChatWidget" />
  </div>
</template>

<script setup>
import ChatFloatingWidget from '../features/chat/ChatFloatingWidget.vue'
import { useAppShell } from './useAppShell'

const {
  showNav,
  showChatWidget,
  isKeyboardOpen,
  unreadCount,
  liveToast,
  dismissLiveToast,
  openLiveToast
} = useAppShell()
</script>

<style scoped src="./AppShell.css"></style>
