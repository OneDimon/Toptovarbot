<template>
  <div class="tt-shell" :class="{ 'tt-shell--keyboard': isKeyboardOpen }">
    <header v-if="showNav" class="tt-header">
      <router-link to="/" class="tt-brand">Toptovar</router-link>
      <nav class="tt-desktop-nav" aria-label="Основная навигация">
        <router-link to="/" class="tt-nav-link" exact-active-class="is-active">Кабинет</router-link>
        <router-link to="/feed" class="tt-nav-link" active-class="is-active">Лента</router-link>
        <router-link to="/profile" class="tt-nav-link" active-class="is-active">Настройки</router-link>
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
      <router-link to="/feed" class="tt-mobile-link" active-class="is-active">Лента</router-link>
      <router-link to="/profile" class="tt-mobile-link" active-class="is-active">Настройки</router-link>
      <router-link to="/about" class="tt-mobile-link" active-class="is-active">О сервисе</router-link>
    </nav>
  </div>
</template>

<script setup>
import { useAppShell } from './useAppShell'

const { showNav, isKeyboardOpen } = useAppShell()
</script>

<style scoped src="./AppShell.css"></style>
