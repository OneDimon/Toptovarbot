import { onMounted, reactive, ref } from 'vue'
import { apiClient, generateUuid } from '../../shared/api/client'

export function useLoaderDeliveries() {
  const statuses = {
    new: 'Ожидает грузчика',
    taken: 'Взята',
    in_progress: 'В пути',
    done: 'Выполнена',
    cancelled: 'Отменена'
  }

  const tab = ref('open')
  const onlyMatching = ref(false)
  const openOrders = ref([])
  const myOrders = ref([])
  const loading = ref(true)
  const loadError = ref('')
  const subscriptionBlocked = ref(false)
  const actionError = ref('')
  const actionSuccess = ref('')
  const busyId = ref(null)
  const completeForms = reactive({})

  function getForm(orderId) {
    if (!completeForms[orderId]) {
      completeForms[orderId] = { file: null, previewUrl: '', photoError: '', photo_done: '', comment_done: '' }
    }
    return completeForms[orderId]
  }

  function pickPhoto(orderId, file) {
    const form = getForm(orderId)
    if (form.previewUrl) URL.revokeObjectURL(form.previewUrl)
    form.file = file
    form.previewUrl = URL.createObjectURL(file)
    form.photoError = ''
    form.photo_done = ''
  }

  function clearPhoto(orderId) {
    const form = getForm(orderId)
    if (form.previewUrl) URL.revokeObjectURL(form.previewUrl)
    form.file = null
    form.previewUrl = ''
    form.photoError = ''
    form.photo_done = ''
  }

  async function loadOpen() {
    loading.value = true
    loadError.value = ''
    subscriptionBlocked.value = false
    try {
      const { data } = await apiClient.get('/api/v1/deliveries/loader/open', {
        params: { only_matching: onlyMatching.value }
      })
      openOrders.value = data
    } catch (err) {
      if (err.normalized?.status === 403 && err.normalized?.code === 'subscription_required') {
        subscriptionBlocked.value = true
      } else {
        loadError.value = 'Не удалось загрузить очередь заявок.'
      }
    } finally {
      loading.value = false
    }
  }

  async function loadMine() {
    loading.value = true
    loadError.value = ''
    try {
      const { data } = await apiClient.get('/api/v1/deliveries/loader/mine')
      myOrders.value = data
    } catch {
      loadError.value = 'Не удалось загрузить ваши заказы.'
    } finally {
      loading.value = false
    }
  }

  function switchTab(next) {
    tab.value = next
    actionError.value = ''
    actionSuccess.value = ''
    if (next === 'open') loadOpen()
    else loadMine()
  }

  async function takeOrder(orderId) {
    busyId.value = orderId
    actionError.value = ''
    actionSuccess.value = ''
    try {
      await apiClient.post(
        `/api/v1/deliveries/${orderId}/take`,
        {},
        { headers: { 'Idempotency-Key': generateUuid() } }
      )
      actionSuccess.value = `Заявка №${orderId} взята в работу.`
      await loadOpen()
    } catch (err) {
      actionError.value = err.normalized?.message || 'Не удалось взять заявку.'
    } finally {
      busyId.value = null
    }
  }

  async function startOrder(orderId) {
    busyId.value = orderId
    actionError.value = ''
    actionSuccess.value = ''
    try {
      await apiClient.post(
        `/api/v1/deliveries/${orderId}/start`,
        {},
        { headers: { 'Idempotency-Key': generateUuid() } }
      )
      actionSuccess.value = `Отгрузка по заявке №${orderId} начата.`
      await loadMine()
    } catch (err) {
      actionError.value = err.normalized?.message || 'Не удалось начать отгрузку.'
    } finally {
      busyId.value = null
    }
  }

  async function completeOrder(orderId) {
    const form = getForm(orderId)
    if (!form.file && !form.photo_done) {
      form.photoError = 'Прикрепите фото подтверждения доставки.'
      return
    }
    busyId.value = orderId
    actionError.value = ''
    actionSuccess.value = ''
    try {
      let photoDone = form.photo_done
      if (form.file && !photoDone) {
        const fd = new FormData()
        fd.append('file', form.file)
        const { data } = await apiClient.post('/api/v1/deliveries/photos', fd, {
          headers: { 'Content-Type': 'multipart/form-data' }
        })
        photoDone = data.photo_url
        form.photo_done = photoDone
      }
      await apiClient.post(
        `/api/v1/deliveries/${orderId}/complete`,
        {
          photo_done: photoDone,
          comment_done: form.comment_done || null
        },
        { headers: { 'Idempotency-Key': generateUuid() } }
      )
      actionSuccess.value = `Заявка №${orderId} завершена.`
      await loadMine()
    } catch (err) {
      actionError.value = err.normalized?.message || 'Не удалось завершить отгрузку.'
    } finally {
      busyId.value = null
    }
  }

  onMounted(loadOpen)

  return {
    statuses,
    tab,
    onlyMatching,
    openOrders,
    myOrders,
    loading,
    loadError,
    subscriptionBlocked,
    actionError,
    actionSuccess,
    busyId,
    getForm,
    pickPhoto,
    clearPhoto,
    loadOpen,
    loadMine,
    switchTab,
    takeOrder,
    startOrder,
    completeOrder
  }
}
