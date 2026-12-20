<template>
  <AppShell>
    <router-view />
  </AppShell>
</template>

<script setup>
import { onMounted } from 'vue'
import AppShell from './app/AppShell.vue'
import { ready } from './platform/telegram'

onMounted(() => ready())
</script>

<style src="./App.css"></style>
