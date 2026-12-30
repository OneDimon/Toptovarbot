<template>
  <section class="admin-vector-search-settings" aria-label="Настройки поиска опроса">
    <h2>Поиск опроса</h2>
    <p>Порог сходства и лимит ближайших товаров. Стартовые значения: 0.60 и 50.</p>
    <p v-if="loading" role="status">Загружаем настройки поиска…</p>
    <p v-else-if="loadError" class="error" role="alert">{{ loadError }} <button type="button" @click="loadSettings">Повторить</button></p>
    <form v-else @submit.prevent="saveSettings">
      <label for="vector-similarity-threshold">Порог сходства</label>
      <input id="vector-similarity-threshold" v-model.number="similarityThreshold" type="number" min="0" max="1" step="0.01" required :disabled="saving">
      <label for="vector-match-limit">Лимит выборки</label>
      <input id="vector-match-limit" v-model.number="matchLimit" type="number" min="1" max="200" step="1" required :disabled="saving">
      <button type="submit" :disabled="saving">{{ saving ? 'Сохраняем…' : 'Сохранить поиск' }}</button>
      <p v-if="saveError" class="error" role="alert">{{ saveError }}</p>
      <p v-if="saveSuccess" class="ok" role="status">Настройки поиска сохранены.</p>
    </form>
  </section>
</template>

<script setup>
import { useAdminVectorSearchSettings } from './useAdminVectorSearchSettings'

const { similarityThreshold, matchLimit, loading, loadError, saving, saveError, saveSuccess, loadSettings, saveSettings } = useAdminVectorSearchSettings()
</script>

<style scoped src="./AdminVectorSearchSettingsTab.css"></style>
