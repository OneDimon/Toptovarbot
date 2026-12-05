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
</style>
