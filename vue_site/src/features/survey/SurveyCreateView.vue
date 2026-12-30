<template>
  <section class="survey-create">
    <div class="survey-create__intro">
      <span class="survey-create__badge">
        <span class="survey-create__dot" aria-hidden="true"></span>
        ОНЛАЙН · ЗДЕСЬ И СЕЙЧАС
      </span>
      <h1>Онлайн-опрос продавцов</h1>
      <p class="survey-create__live-note">
        В часы опросов запрос уходит продавцам в реальном времени. Вне этих часов рассылка начнётся при следующем открытии окна.
      </p>
      <p v-if="surveyWindow && !surveyWindow.open" class="survey-create__closed-warning" role="alert">
        Сейчас онлайн-опросы не работают. Запрос уйдёт с началом рабочего дня в {{ surveyWindow.start_time }} МСК.
      </p>
    </div>
    <form class="survey-create__form" @submit.prevent="sendSurvey('active')">
      <p class="survey-create__legend">
        <span class="survey-create__required-mark" aria-hidden="true">*</span> — обязательные поля
      </p>
      <CategoryPicker id="survey-category" :disabled="submitting" @select="category = $event" />
      <FormField label="Название товара" required>
        <input v-model.trim="productName" type="text" required maxlength="500" :disabled="submitting"
          placeholder="Например, iPhone 15">
      </FormField>
      <PhotoUploadField
        ref="photoFieldRef"
        label="Фото товара"
        required
        :disabled="submitting"
        :preview-url="preview"
        @select="pickPhotoFile"
        @clear="clearPhoto"
        @error="error = $event"
      />
      <p v-if="error" class="survey-create__error" role="alert">{{ error }}</p>
      <div class="survey-create__actions">
        <button type="submit" :disabled="submitting">{{ submitting ? 'Отправляем запрос…' : 'Отправить онлайн-опрос сейчас' }}</button>
        <button type="button" :disabled="submitting" @click="sendSurvey('draft')">Сохранить черновик</button>
        <button v-if="createdSurvey && ['draft', 'active', 'queued'].includes(createdSurvey.status)" type="button"
          :disabled="submitting" @click="cancelDraft">Отменить опрос</button>
      </div>
      <p v-if="createdSurvey" role="status">
        {{ statusLabels[createdSurvey.status] || createdSurvey.status }} №{{ createdSurvey.id }}.
        <span v-if="createdSurvey.status === 'queued' && formatScheduledMsk(createdSurvey.scheduled_at)">
          Рассылка запланирована на {{ formatScheduledMsk(createdSurvey.scheduled_at) }} МСК.
        </span>
        <router-link :to="`/surveys/${createdSurvey.id}/results`">Результаты</router-link>
      </p>
    </form>
    <BuyerSurveysView ref="historyRef" embedded style="margin-top: 1.5rem" />
  </section>
</template>

<script setup>
import CategoryPicker from '../catalog/CategoryPicker.vue'
import FormField from '../../shared/ui/FormField.vue'
import PhotoUploadField from '../../shared/ui/PhotoUploadField.vue'
import BuyerSurveysView from './BuyerSurveysView.vue'
import { useSurveyCreate } from './useSurveyCreate'

const {
  category,
  productName,
  photoFieldRef,
  historyRef,
  preview,
  submitting,
  error,
  createdSurvey,
  surveyWindow,
  statusLabels,
  formatScheduledMsk,
  clearPhoto,
  pickPhotoFile,
  sendSurvey,
  cancelDraft
} = useSurveyCreate()
</script>

<style scoped src="./SurveyCreateView.css"></style>
