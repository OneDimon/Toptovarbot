<template>
  <section class="admin-survey-settings" aria-label="Настройки опросов">
    <h2>Настройки опросов</h2>
    <p>Время указано по Москве.</p>
    <p v-if="loading" role="status">Загружаем настройки…</p>
    <p v-else-if="loadError" class="error" role="alert">{{ loadError }} <button type="button" @click="loadSettings">Повторить</button></p>
    <form v-else @submit.prevent="saveSettings">
      <label for="survey-start-time">Начало окна, МСК</label>
      <input id="survey-start-time" v-model="startTime" type="time" required :disabled="saving">
      <label for="survey-end-time">Конец окна, МСК</label>
      <input id="survey-end-time" v-model="endTime" type="time" required :disabled="saving">
      <label for="survey-cache-ttl">Срок кэша ответов, часы</label>
      <input id="survey-cache-ttl" v-model.number="cacheTtlHours" type="number" min="24" max="120" step="1" required :disabled="saving">
      <label for="survey-batch-size">Размер порции рассылки</label>
      <input id="survey-batch-size" v-model.number="batchSize" type="number" min="1" max="1000" step="1" required :disabled="saving">
      <button type="submit" :disabled="saving">{{ saving ? 'Сохраняем…' : 'Сохранить настройки' }}</button>
      <p v-if="saveError" class="error" role="alert">{{ saveError }}</p>
      <p v-if="saveSuccess" class="ok" role="status">Настройки сохранены.</p>
    </form>
  </section>
</template>

<script setup>
import { useAdminSurveySettings } from './useAdminSurveySettings'

const { startTime, endTime, cacheTtlHours, batchSize, loading, loadError, saving, saveError, saveSuccess, loadSettings, saveSettings } = useAdminSurveySettings()
</script>

<style scoped src="./AdminSurveySettingsTab.css"></style>
