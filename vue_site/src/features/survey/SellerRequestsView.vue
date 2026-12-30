<template>
  <section class="seller-requests">
    <header class="seller-requests__header">
      <h1>Входящие запросы</h1>
      <button type="button" class="seller-requests__refresh" :disabled="loading || submitting" @click="loadRequests()">
        Обновить
      </button>
    </header>

    <p v-if="loading && !currentRequest" class="seller-requests__loading">Загрузка...</p>
    <p v-if="error" class="seller-requests__error" role="alert">{{ error }}</p>
    <p v-if="successMessage" class="seller-requests__success" role="status">{{ successMessage }}</p>

    <div v-if="!loading && !currentRequest" class="seller-requests__empty">
      <p>Новых запросов пока нет</p>
      <button type="button" class="seller-requests__refresh" @click="loadRequests()">Обновить</button>
    </div>

    <article v-else-if="currentRequest && currentDraft" class="request-card">
      <div class="request-card__queue">
        <span class="request-card__counter">Запрос {{ currentIndex + 1 }} из {{ requests.length }}</span>
        <span
          class="request-card__timer"
          :class="{
            'request-card__timer--urgent': isTimerUrgent,
            'request-card__timer--expired': isCurrentExpired
          }"
        >
          {{ formattedTimer }}
        </span>
      </div>

      <div v-if="requests.length > 1" class="request-card__nav">
        <button type="button" class="request-card__nav-btn" :disabled="submitting" @click="prevRequest">Назад</button>
        <button type="button" class="request-card__nav-btn" :disabled="submitting" @click="nextRequest">Пропустить</button>
      </div>

      <div class="request-card__product">
        <p v-if="currentRequest.category_name" class="request-card__category">{{ currentRequest.category_name }}</p>
        <h2 class="request-card__title">{{ currentRequest.product_name }}</h2>
        <img v-if="currentRequest.photo_url?.startsWith('/api/v1/surveys/photos/')" :src="currentRequest.photo_url"
          alt="Фото товара из опроса" loading="lazy" class="request-card__photo" />
      </div>

      <div v-if="isCurrentExpired" class="request-card__expired" role="alert">
        <p>Время ответа на этот запрос истекло (более 30 минут)</p>
        <button type="button" class="seller-requests__refresh" :disabled="loading" @click="loadRequests()">
          Обновить список
        </button>
      </div>

      <form class="request-card__form" @submit.prevent="submitResponse">
        <FormField label="Тип ответа" for-id="seller-response-type" required>
          <select id="seller-response-type" v-model="currentDraft.response_type" :disabled="submitting || isCurrentExpired">
            <option value="in_stock">Есть</option>
            <option value="out_of_stock">Товар закончился</option>
            <option value="similar">Похожий товар</option>
            <option value="waiting">Ожидаю</option>
          </select>
        </FormField>

        <template v-if="currentDraft.response_type === 'in_stock'">
          <FormField label="Цена (₽)" for-id="seller-response-price" required>
            <input id="seller-response-price" v-model.number="currentDraft.price" type="number" min="1" step="any"
              placeholder="Цена" :disabled="submitting || isCurrentExpired" />
          </FormField>
          <FormField label="Количество" for-id="seller-response-quantity" required>
            <input id="seller-response-quantity" v-model.number="currentDraft.quantity" type="number" min="1" step="1"
              placeholder="Количество" :disabled="submitting || isCurrentExpired" />
          </FormField>
        </template>

        <FormField v-if="['out_of_stock', 'waiting'].includes(currentDraft.response_type)"
          label="Ожидаемая дата поступления" for-id="seller-response-expected-on" optional-hint="(необязательно)">
          <input id="seller-response-expected-on" v-model="currentDraft.expected_on" type="date"
            :min="minExpectedOn" :disabled="submitting || isCurrentExpired" />
        </FormField>

        <template v-if="currentDraft.response_type === 'waiting' && !currentDraft.expected_on">
          <FormField label="Срок ожидания" for-id="seller-response-wait-days" required>
            <select id="seller-response-wait-days" v-model.number="currentDraft.wait_days" :disabled="submitting || isCurrentExpired">
              <option :value="1">1 день</option>
              <option :value="3">3 дня</option>
              <option :value="5">5 дней</option>
              <option :value="7">7 дней</option>
            </select>
          </FormField>
        </template>

        <template v-else-if="currentDraft.response_type === 'similar'">
          <FormField label="Название аналога" for-id="seller-response-analog-name" required>
            <input id="seller-response-analog-name" v-model.trim="currentDraft.analog_name" type="text" maxlength="500"
              placeholder="Название аналога" :disabled="submitting || isCurrentExpired" />
          </FormField>
          <FormField label="Цена аналога (₽)" for-id="seller-response-analog-price" required>
            <input id="seller-response-analog-price" v-model.number="currentDraft.analog_price" type="number" min="1" step="any"
              placeholder="Цена аналога" :disabled="submitting || isCurrentExpired" />
          </FormField>
        </template>

        <PhotoUploadField
          v-if="currentDraft.response_type === 'in_stock' || currentDraft.response_type === 'similar'"
          ref="photoFieldRef" label="Фото товара" optional-hint="(необязательно)"
          :disabled="submitting || isCurrentExpired" :preview-url="photoPreviewUrl" :error="photoError"
          @select="pickPhotoFile" @clear="clearPhoto" @error="photoError = $event"
        />

        <FormField label="Комментарий" for-id="seller-response-comment" optional-hint="(необязательно)">
          <textarea id="seller-response-comment" v-model.trim="currentDraft.comment" rows="2" maxlength="500"
            placeholder="Комментарий для покупателя" :disabled="submitting || isCurrentExpired" />
        </FormField>

        <button type="submit" class="request-card__submit" :disabled="isCurrentExpired || submitting">
          {{ submitting ? 'Отправляем...' : 'Ответить' }}
        </button>
      </form>
    </article>
  </section>
</template>

<script setup>
import FormField from '../../shared/ui/FormField.vue'
import PhotoUploadField from '../../shared/ui/PhotoUploadField.vue'
import { useSellerRequests } from './useSellerRequests'

const {
  requests,
  currentIndex,
  currentRequest,
  currentDraft,
  loading,
  submitting,
  error,
  successMessage,
  formattedTimer,
  isCurrentExpired,
  isTimerUrgent,
  photoFieldRef,
  photoPreviewUrl,
  photoError,
  minExpectedOn,
  loadRequests,
  prevRequest,
  nextRequest,
  pickPhotoFile,
  clearPhoto,
  submitResponse
} = useSellerRequests()
</script>

<style scoped src="./SellerRequestsView.css"></style>
