import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { apiClient, generateUuid } from '../../shared/api/client'
import { sessionState } from '../../shared/session'

export function useBuyerDeliveries() {
  const route = useRoute()
  const endpoint = '/api/v1/deliveries'
  const storageKey = 'toptovar-delivery-confirmation:' + sessionState.user?.user_id
  const statuses = {
    new: 'Ожидает грузчика',
    taken: 'Взята грузчиком',
    in_progress: 'В пути',
    done: 'Выполнена',
    cancelled: 'Отменена'
  }
  const emptyDraft = () => ({ description: '', address_from: '', address_to: '' })
  const draft = ref(null)
  const review = ref(null)
  const orders = ref([])
  const error = ref('')
  const loadError = ref('')
  const loading = ref(true)
  const saving = ref(false)
  const created = ref(null)

  function prepare() {
    const payload = { ...draft.value }
    if (Object.values(payload).some(value => !value)) {
      error.value = 'Заполните описание и оба адреса.'
      return
    }
    error.value = ''
    review.value = { payload, key: generateUuid(), attempted: false }
  }

  function discard() {
    draft.value = null
    review.value = null
    error.value = ''
  }

  let loadSequence = 0

  async function loadOrders() {
    const request = ++loadSequence
    const orderId = route.params.orderId
    loading.value = true
    loadError.value = ''
    try {
      const { data } = await apiClient.get(orderId ? endpoint + '/' + encodeURIComponent(orderId) : endpoint)
      if (request === loadSequence) orders.value = orderId ? [data] : data
    } catch (failure) {
      if (request === loadSequence) {
        loadError.value = failure.normalized?.status === 404
          ? 'Заявка не найдена.'
          : 'Не удалось загрузить заявки.'
      }
    } finally {
      if (request === loadSequence) loading.value = false
    }
  }

  async function confirmOrder() {
    if (saving.value) return
    saving.value = true
    error.value = ''
    try {
      review.value.attempted = true
      sessionStorage.setItem(storageKey, JSON.stringify(review.value))
      const { data } = await apiClient.post(endpoint, review.value.payload, {
        headers: { 'Idempotency-Key': review.value.key }
      })
      created.value = data.id
      sessionStorage.removeItem(storageKey)
      discard()
      await loadOrders()
    } catch (failure) {
      const status = failure.normalized?.status
      if ([400, 401, 403, 409, 422].includes(status)) {
        sessionStorage.removeItem(storageKey)
        review.value.attempted = false
      }
      error.value = status === 403
        ? 'Сначала заполните настройки покупателя.'
        : 'Не удалось подтвердить заявку. Проверьте данные или повторите подтверждение.'
    } finally {
      saving.value = false
    }
  }

  onMounted(() => {
    try {
      review.value = JSON.parse(sessionStorage.getItem(storageKey))
    } catch {
      review.value = null
    }
  })

  watch(() => route.params.orderId, loadOrders, { immediate: true })

  return {
    route,
    statuses,
    emptyDraft,
    draft,
    review,
    orders,
    error,
    loadError,
    loading,
    saving,
    created,
    prepare,
    discard,
    loadOrders,
    confirmOrder
  }
}
