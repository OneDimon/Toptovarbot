<template>
  <form class="leave-review" @submit.prevent="submitReview">
    <FormField label="Оценка" required>
      <select v-model.number="rating" :disabled="saving || done" required>
        <option :value="5">5 — Отлично</option>
        <option :value="4">4 — Хорошо</option>
        <option :value="3">3 — Нормально</option>
        <option :value="2">2 — Плохо</option>
        <option :value="1">1 — Очень плохо</option>
      </select>
    </FormField>
    <FormField label="Комментарий" optional-hint="необязательно">
      <textarea v-model.trim="reviewText" maxlength="2000" :disabled="saving || done" />
    </FormField>
    <button type="submit" :disabled="saving || done">
      {{ saving ? 'Отправляем…' : done ? 'Отзыв отправлен' : 'Оставить отзыв' }}
    </button>
    <p v-if="error" class="leave-review__error" role="alert">{{ error }}</p>
    <p v-if="done" class="leave-review__ok" role="status">Спасибо! Ваш отзыв сохранён.</p>
  </form>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
import FormField from '../../shared/ui/FormField.vue'
import { useLeaveReviewForm } from './useLeaveReviewForm'

const props = defineProps({
  interactionType: { type: String, required: true },
  interactionRef: { type: Number, required: true }
})

const { rating, reviewText, saving, done, error, submitReview } = useLeaveReviewForm(props)
</script>

<style scoped src="./LeaveReviewForm.css"></style>
