<template>
  <section class="survey-results">
    <nav class="survey-results__nav">
      <router-link to="/surveys/new" class="survey-results__back">← К опросам</router-link>
    </nav>

    <p v-if="loading && !results" class="survey-results__loading">Загрузка...</p>
    <p v-else-if="error && !results" class="survey-results__error" role="alert">{{ error }}</p>

    <template v-if="results">
      <header class="survey-results__header">
        <img
          v-if="isPhotoUrl(results.survey.photo_url)"
          :src="results.survey.photo_url"
          :alt="results.survey.product_name || 'Фото товара'"
          class="survey-results__preview"
        />
        <div class="survey-results__summary">
          <div class="survey-results__title-row">
            <h1 class="survey-results__title">{{ results.survey.product_name }}</h1>
            <span class="survey-results__status" :class="`survey-results__status--${results.survey.status}`">
              {{ surveyStatusLabel(results.survey.status) }}
            </span>
          </div>
          <p v-if="results.survey.category_name" class="survey-results__category">{{ results.survey.category_name }}</p>
          <p v-if="results.survey.status === 'queued' && formatScheduledMsk(results.survey.scheduled_at)" class="survey-results__schedule">
            Рассылка {{ formatScheduledMsk(results.survey.scheduled_at) }} МСК
          </p>
          <p class="survey-results__progress">
            Ответов: {{ results.answered_count }} из {{ results.total_assignments }}
          </p>
        </div>
      </header>

      <p v-if="error" class="survey-results__error" role="alert">{{ error }}</p>

      <div v-if="!results.responses?.length" class="survey-results__empty">
        <p v-if="results.survey.status === 'queued'">Опрос ожидает рассылки продавцам.</p>
        <p v-else>Ответов продавцов пока нет. Новые ответы появятся здесь автоматически.</p>
      </div>

      <div v-else class="results-grid">
        <article v-for="r in results.responses" :key="r.id" class="result-card">
          <header class="result-card__head">
            <div class="result-card__seller">
              <router-link :to="`/sellers/${r.seller_id}`" class="result-card__seller-link">
                {{ sellerTitle(r) }}
              </router-link>
              <span v-if="sellerLocation(r)" class="result-card__location">{{ sellerLocation(r) }}</span>
            </div>
            <div class="result-card__meta">
              <span class="result-card__badge" :class="`result-card__badge--${r.response_type}`">
                {{ responseTypeLabel(r) }}
              </span>
              <time v-if="r.created_at" class="result-card__date" :datetime="r.created_at">
                {{ formatDate(r.created_at) }}
              </time>
            </div>
          </header>

          <div v-if="isPhotoUrl(r.photo_url)" class="result-card__media">
            <img :src="r.photo_url" :alt="sellerTitle(r)" class="result-card__image" loading="lazy" />
            <span v-if="cardPrice(r) !== null" class="result-card__price-pill">
              {{ formatPrice(cardPrice(r)) }}
            </span>
          </div>

          <div class="result-card__body">
            <p v-if="!isPhotoUrl(r.photo_url) && cardPrice(r) !== null" class="result-card__price">
              Цена: <strong>{{ formatPrice(cardPrice(r)) }}</strong>
            </p>
            <p v-if="r.response_type === 'in_stock' && r.quantity != null" class="result-card__stock">
              В наличии: {{ r.quantity }} шт.
            </p>
            <p v-if="formatExpectedOn(r.expected_on)" class="result-card__waiting">
              Ожидается {{ formatExpectedOn(r.expected_on) }}
            </p>
            <p v-else-if="r.response_type === 'waiting' && r.wait_days != null" class="result-card__waiting">
              Поставка через {{ r.wait_days }} дн.
            </p>
            <ul v-if="r.response_type === 'similar' && r.analogs?.length" class="result-card__analogs">
              <li v-for="(analog, idx) in r.analogs" :key="idx" class="result-card__analog">
                <div class="result-card__analog-head">
                  <strong class="result-card__analog-name">{{ analog.name }}</strong>
                  <span v-if="analog.price != null" class="result-card__analog-price">
                    {{ formatPrice(analog.price) }}
                  </span>
                </div>
                <p v-if="analog.comment" class="result-card__analog-comment">{{ analog.comment }}</p>
              </li>
            </ul>
            <p v-if="r.comment" class="result-card__comment">{{ r.comment }}</p>
          </div>
        </article>
      </div>
    </template>
  </section>
</template>

<script setup>
import { useSurveyResults } from './useSurveyResults'

const {
  results,
  loading,
  error,
  surveyStatusLabel,
  responseTypeLabel,
  formatPrice,
  formatDate,
  formatExpectedOn,
  formatScheduledMsk,
  sellerTitle,
  sellerLocation,
  cardPrice,
  isPhotoUrl
} = useSurveyResults()
</script>

<style scoped src="./SurveyResultsView.css"></style>
