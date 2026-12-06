<template>
  <section class="deliveries">
    <h1>Мои заявки на отгрузку</h1>
    <template v-if="route.params.orderId">
      <RouterLink to="/deliveries">Все заявки</RouterLink>
      <p v-if="loading">Загрузка заявки…</p>
      <p v-else-if="loadError" role="alert">{{ loadError }}</p>
      <article v-else-if="orders[0]">
        <h2>Заявка №{{ orders[0].id }}</h2>
        <p>{{ statuses[orders[0].status] || orders[0].status }}</p>
        <p>{{ orders[0].description }}</p>
        <p>{{ orders[0].address_from }} → {{ orders[0].address_to }}</p>
      </article>
    </template>
    <template v-else>
      <p v-if="error" role="alert">{{ error }}</p>
      <form v-if="draft && !review" class="deliveries__form" @submit.prevent="prepare">
        <p class="required-legend">
          Поля со звёздочкой <span class="required-mark" aria-hidden="true">*</span> обязательны для заполнения.
        </p>
        <FormField label="Описание груза" required>
          <textarea v-model.trim="draft.description" required maxlength="2000" />
        </FormField>
        <FormField label="Откуда забрать" required>
          <input v-model.trim="draft.address_from" required maxlength="500">
        </FormField>
        <FormField label="Куда доставить" required>
          <input v-model.trim="draft.address_to" required maxlength="500">
        </FormField>
        <div class="deliveries__actions">
          <button type="submit">Проверить заявку</button>
          <button type="button" @click="discard">Отменить черновик</button>
        </div>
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
          <RouterLink :to="{ name: 'BuyerDeliveries', params: { orderId: order.id } }">№{{ order.id }}</RouterLink> · {{ statuses[order.status] || order.status }}
          <p>{{ order.description }}</p>
          <p>{{ order.address_from }} → {{ order.address_to }}</p>
          <template v-if="order.status === 'done' && order.loader_id">
            <RouterLink :to="`/users/${order.loader_id}`">Профиль грузчика</RouterLink>
            <LeaveReviewForm interaction-type="delivery_done" :interaction-ref="order.id" />
          </template>
        </li>
      </ul>
    </template>
  </section>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { apiClient, generateUuid } from '../../shared/api/client'
import { sessionState } from '../../shared/session'
import FormField from '../../shared/ui/FormField.vue'
import LeaveReviewForm from '../reviews/LeaveReviewForm.vue'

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
</script>

<style scoped>
.deliveries form, .deliveries label { display: grid; gap: .5rem; }
.deliveries input, .deliveries textarea { box-sizing: border-box; width: 100%; padding: .5rem; }
.deliveries button { margin: .25rem .5rem .25rem 0; }
.deliveries li p { overflow-wrap: anywhere; }
</style>
