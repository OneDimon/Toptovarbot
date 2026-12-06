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
import { ref } from 'vue'
import { apiClient, generateUuid } from '../../shared/api/client'
import FormField from '../../shared/ui/FormField.vue'

const props = defineProps({
  interactionType: { type: String, required: true },
  interactionRef: { type: Number, required: true }
})

const rating = ref(5)
const reviewText = ref('')
const saving = ref(false)
const done = ref(false)
const error = ref('')
const key = generateUuid()

async function submitReview() {
  if (saving.value || done.value) return
  saving.value = true
  error.value = ''
  try {
    await apiClient.post(
      '/api/v1/reviews',
      {
        interaction_type: props.interactionType,
        interaction_ref: props.interactionRef,
        rating: rating.value,
        review_text: reviewText.value || null
      },
      { headers: { 'Idempotency-Key': key } }
    )
    done.value = true
  } catch (err) {
    error.value = err.normalized?.message || 'Не удалось сохранить отзыв.'
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.leave-review {
  display: grid;
  gap: 10px;
  margin-top: 10px;
  padding: 12px;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  background: #f8fafc;
}
.leave-review__error { color: #b91c1c; margin: 0; font-size: 13px; }
.leave-review__ok { color: #065f46; margin: 0; font-size: 13px; }
</style>
