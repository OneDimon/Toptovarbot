<template>
  <AppShell>
    <router-view />
  </AppShell>
</template>

<script>
import { onMounted } from 'vue'
import AppShell from './app/AppShell.vue'
import { ready } from './platform/telegram'

export default {
  name: 'App',
  components: {
    AppShell
  },
  setup() {
    onMounted(() => {
      ready()
    })
  }
}
</script>

<style>
*,
*::before,
*::after {
  box-sizing: border-box;
}

body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, sans-serif;
  -webkit-font-smoothing: antialiased;
  background: #f8fafc;
  color: #0f172a;
}

.tt-main :where(input:not([type="checkbox"], [type="radio"], [type="file"], [type="hidden"], [type="range"], [type="color"]), textarea, select) {
  min-height: 44px;
  max-width: 100%;
  padding: .6rem .8rem;
  font: inherit;
  color: #0f172a;
  background: #fff;
  border: 1px solid #cbd5e1;
  border-radius: 10px;
}

.tt-main :where(textarea) { resize: vertical; }

.tt-main :where(button) {
  min-height: 44px;
  padding: .6rem 1rem;
  font: inherit;
  font-weight: 650;
  color: #1e3a8a;
  background: #eff6ff;
  border: 1px solid #dbeafe;
  border-radius: 10px;
  cursor: pointer;
}

.tt-main :where(button[type="submit"]) {
  color: #fff;
  background: #1d4ed8;
  border-color: #1d4ed8;
}

.tt-main :where(button:hover:not(:disabled)) { filter: brightness(.95); }
.tt-main :where(button:disabled, input:disabled, textarea:disabled, select:disabled) {
  opacity: .6;
  cursor: not-allowed;
}

.tt-main :where(input, textarea, select, button):focus-visible {
  outline: 2px solid #2563eb;
  outline-offset: 2px;
}

@media (max-width: 600px) {
  .tt-main :where(input, textarea, select) { font-size: 1rem; }
}
</style>
