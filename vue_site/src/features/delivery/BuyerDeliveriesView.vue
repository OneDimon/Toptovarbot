<template>
  <section class="deliveries">
    <h1>Мои заявки на отгрузку</h1>
    <p v-if="error" role="alert">{{ error }}</p>
    <form v-if="draft && !review" @submit.prevent="prepare">
      <label>Описание груза <textarea v-model.trim="draft.description" required maxlength="2000" /></label>
      <label>Откуда забрать <input v-model.trim="draft.address_from" required maxlength="500"></label>
      <label>Куда доставить <input v-model.trim="draft.address_to" required maxlength="500"></label>
      <button type="submit">Проверить заявку</button>
      <button type="button" @click="discard">Отменить черновик</button>
    </form>
    <div v-else-if="review">
      <h2>Проверьте заявку</h2>
      <p>{{ review.payload.description }}</p>
      <p>Откуда: {{ review.payload.address_from }}</p>
      <p>Куда: {{ review.payload.address_to }}</p>
      <button :disabled="saving" @click="confirmOrder">Подтвердить заявку</button>
      <button :disabled="saving || review.attempted" @click="discard">Отменить черновик</button>
    </div>
    <button v-else @click="draft = emptyDraft()">Новая заявка</button>
    <p v-if="created" role="status">Заявка №{{ created }} создана.</p>
    <p v-if="loading">Загрузка заявок…</p>
    <p v-else-if="loadError" role="alert">
      Не удалось загрузить заявки.
      <button @click="loadOrders">Повторить</button>
    </p>
    <p v-else-if="!orders.length">У вас пока нет заявок на отгрузку.</p>
    <ul v-else>
      <li v-for="order in orders" :key="order.id">
        <strong>№{{ order.id }} · {{ statuses[order.status] || order.status }}</strong>
        <p>{{ order.description }}</p>
        <p>{{ order.address_from }} → {{ order.address_to }}</p>
      </li>
    </ul>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { apiClient, generateUuid } from '../../shared/api/client'
import { sessionState } from '../../shared/session'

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
const loadError = ref(false)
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

async function loadOrders() {
  loading.value = true
  loadError.value = false
  try {
    orders.value = (await apiClient.get(endpoint)).data
  } catch {
    loadError.value = true
  } finally {
    loading.value = false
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
  loadOrders()
})
</script>

<style scoped>
.deliveries form, .deliveries label { display: grid; gap: .5rem; }
.deliveries input, .deliveries textarea { box-sizing: border-box; width: 100%; padding: .5rem; }
.deliveries button { margin: .25rem .5rem .25rem 0; }
.deliveries li p { overflow-wrap: anywhere; }
</style>
