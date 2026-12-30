<template>
  <section class="buyer-surveys" aria-labelledby="buyer-surveys-title">
    <header class="buyer-surveys__header">
      <h2 v-if="embedded" id="buyer-surveys-title">История моих опросов</h2>
      <h1 v-else id="buyer-surveys-title">Мои онлайн-опросы</h1>
      <router-link v-if="!embedded" to="/surveys/new" class="buyer-surveys__new-link">Новый опрос</router-link>
    </header>

    <div class="buyer-surveys__controls">
      <div class="buyer-surveys__filter">
        <label for="buyer-surveys-status" class="buyer-surveys__filter-label">Статус</label>
        <select id="buyer-surveys-status" v-model="statusFilter" class="buyer-surveys__select">
          <option value="all">Все</option>
          <option value="active">Активные</option>
          <option value="queued">В очереди</option>
          <option value="draft">Черновики</option>
          <option value="cancelled">Отменённые</option>
        </select>
      </div>
      <button type="button" class="buyer-surveys__refresh" :disabled="loading" @click="loadSurveys()">
        Обновить
      </button>
    </div>

    <p v-if="error" class="buyer-surveys__error" role="alert">{{ error }}</p>
    <p v-if="loading && !items.length" class="buyer-surveys__loading">Загрузка...</p>

    <div v-else-if="!items.length" class="buyer-surveys__empty">
      <p>У вас пока нет онлайн-опросов</p>
    </div>

    <div v-else class="buyer-surveys__grid">
      <article v-for="item in items" :key="item.id" class="survey-card">
        <div class="survey-card__top">
          <div class="survey-card__badges">
            <span class="survey-card__status" :class="`survey-card__status--${item.status}`">
              {{ statusLabel(item.status) }}
            </span>
            <span v-if="item.status === 'active' && item.is_expired" class="survey-card__expired">
              Время вышло
            </span>
          </div>
          <span v-if="item.created_at" class="survey-card__date">{{ formatDate(item.created_at) }}</span>
        </div>

        <img
          v-if="item.photo_url?.startsWith('/api/v1/surveys/photos/')"
          :src="item.photo_url"
          :alt="item.product_name || 'Фото товара'"
          loading="lazy"
          class="survey-card__photo"
        />

        <div class="survey-card__body">
          <h2 class="survey-card__title">{{ item.product_name }}</h2>
          <p v-if="item.category_name" class="survey-card__category">{{ item.category_name }}</p>
          <p v-if="item.status === 'queued' && formatScheduledMsk(item.scheduled_at)" class="survey-card__schedule">
            Рассылка {{ formatScheduledMsk(item.scheduled_at) }} МСК
          </p>
          <p class="survey-card__progress">
            Ответов: {{ item.answered_count }} из {{ item.assigned_sellers_count }}
          </p>
        </div>

        <div class="survey-card__actions">
          <router-link :to="`/surveys/${item.id}/results`" class="survey-card__results">Результаты</router-link>
          <button
            v-if="['active', 'draft', 'queued'].includes(item.status) && !item.is_expired"
            type="button"
            class="survey-card__cancel"
            :disabled="busyId === item.id"
            @click="cancelSurvey(item.id)"
          >
            {{ busyId === item.id ? 'Отменяем…' : 'Отменить' }}
          </button>
        </div>
      </article>
    </div>
  </section>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
import { useBuyerSurveys } from './useBuyerSurveys'

defineProps({
  embedded: {
    type: Boolean,
    default: false
  }
})

const {
  items,
  loading,
  error,
  statusFilter,
  busyId,
  loadSurveys,
  cancelSurvey,
  statusLabel,
  formatDate,
  formatScheduledMsk
} = useBuyerSurveys()

defineExpose({
  refresh: () => loadSurveys({ silent: true })
})
</script>

<style scoped src="./BuyerSurveysView.css"></style>
