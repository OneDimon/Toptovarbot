import { ref } from 'vue'
import { apiClient, generateUuid } from '../../shared/api/client'

export function useLeaveReviewForm(props) {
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

  return {
    rating,
    reviewText,
    saving,
    done,
    error,
    submitReview
  }
}
