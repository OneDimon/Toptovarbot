<template>
  <section class="loader-deliveries">
    <h1>Заявки грузчика</h1>

    <div class="tabs">
      <button type="button" :class="{ active: tab === 'open' }" @click="switchTab('open')">
        Очередь заявок
      </button>
      <button type="button" :class="{ active: tab === 'mine' }" @click="switchTab('mine')">
        Мои заказы
      </button>
    </div>

    <p v-if="actionError" role="alert">{{ actionError }}</p>
    <p v-if="actionSuccess" role="status">{{ actionSuccess }}</p>

    <template v-if="tab === 'open'">
      <label class="filter-toggle">
        <input v-model="onlyMatching" type="checkbox" @change="loadOpen">
        Только мои ряды
      </label>

      <LoadingState v-if="loading" message="Загружаем очередь заявок" />
      <div v-else-if="subscriptionBlocked" role="alert">
        <p>Требуется активная подписка грузчика.</p>
      </div>
      <ErrorState v-else-if="loadError" :message="loadError" @retry="loadOpen" />
      <EmptyState v-else-if="!openOrders.length" message="Открытых заявок пока нет." />
      <ul v-else>
        <li v-for="order in openOrders" :key="order.id">
          <strong>Заявка №{{ order.id }}</strong>
          <span v-if="order.matches_location"> · Подходит по вашим рядам</span>
          <p>{{ order.description }}</p>
          <p>{{ order.address_from }} → {{ order.address_to }}</p>
          <button :disabled="busyId === order.id" @click="takeOrder(order.id)">
            Взять заказ
          </button>
        </li>
      </ul>
    </template>

    <template v-else>
      <LoadingState v-if="loading" message="Загружаем ваши заказы" />
      <ErrorState v-else-if="loadError" :message="loadError" @retry="loadMine" />
      <EmptyState v-else-if="!myOrders.length" message="У вас пока нет взятых заказов." />
      <ul v-else>
        <li v-for="order in myOrders" :key="order.id">
          <strong>Заявка №{{ order.id }}</strong> · {{ statuses[order.status] || order.status }}
          <p>{{ order.description }}</p>
          <p>{{ order.address_from }} → {{ order.address_to }}</p>

          <button
            v-if="order.status === 'taken'"
            :disabled="busyId === order.id"
            @click="startOrder(order.id)"
          >
            Начать отгрузку
          </button>

          <form
            v-else-if="order.status === 'in_progress'"
            class="complete-form"
            @submit.prevent="completeOrder(order.id)"
          >
            <PhotoUploadField
              label="Фото подтверждения"
              required
              :disabled="busyId === order.id"
              :preview-url="getForm(order.id).previewUrl"
              :error="getForm(order.id).photoError"
              @select="pickPhoto(order.id, $event)"
              @clear="clearPhoto(order.id)"
              @error="getForm(order.id).photoError = $event"
            />
            <FormField label="Комментарий" optional-hint="необязательно">
              <input v-model.trim="getForm(order.id).comment_done" maxlength="2000" :disabled="busyId === order.id">
            </FormField>
            <button type="submit" :disabled="busyId === order.id">
              Завершить отгрузку
            </button>
          </form>

          <template v-else-if="order.status === 'done'">
            <router-link :to="`/users/${order.buyer_id}`">Профиль покупателя</router-link>
            <LeaveReviewForm interaction-type="loader_rates_buyer" :interaction-ref="order.id" />
          </template>
        </li>
      </ul>
    </template>
  </section>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { apiClient, generateUuid } from '../../shared/api/client'
import EmptyState from '../../shared/ui/EmptyState.vue'
import ErrorState from '../../shared/ui/ErrorState.vue'
import FormField from '../../shared/ui/FormField.vue'
import LoadingState from '../../shared/ui/LoadingState.vue'
import PhotoUploadField from '../../shared/ui/PhotoUploadField.vue'
import LeaveReviewForm from '../reviews/LeaveReviewForm.vue'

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
  } catch (_) {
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
</script>
