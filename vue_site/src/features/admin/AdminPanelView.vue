<template>
  <section class="admin-panel">
    <h1>Панель администратора</h1>

    <div class="admin-panel__tabs">
      <button type="button" :class="{ active: tab === 'checks' }" @click="tab = 'checks'">
        Модерация локаций
      </button>
      <button type="button" :class="{ active: tab === 'rights' }" @click="tab = 'rights'">
        Выдача прав администратора
      </button>
    </div>

    <p v-if="forbidden" class="error" role="alert">Доступ только для администраторов.</p>
    <template v-else>
      <template v-if="tab === 'checks'">
        <LoadingState v-if="loading" message="Загружаем очередь модерации…" />
        <ErrorState v-else-if="loadError" :message="loadError" @retry="loadChecks" />
        <EmptyState v-else-if="!checks.length" message="Очередь модерации пуста." />
        <ul v-else class="admin-panel__list">
          <li v-for="item in checks" :key="item.id">
            <strong>Проверка №{{ item.id }}</strong> · Продавец: {{ item.seller_name || `#${item.seller_id}` }}
            <p>Грузчик: {{ item.loader_name || `#${item.loader_id}` }}</p>
            <p>Фактический адрес: {{ item.text_address }}</p>
            <p v-if="item.comment_loader">Комментарий грузчика: {{ item.comment_loader }}</p>
            <FormField label="Комментарий администратора" optional-hint="необязательно">
              <input v-model.trim="comments[item.id]" type="text" maxlength="2000" :disabled="busyId === item.id">
            </FormField>
            <div class="admin-panel__actions">
              <button type="button" :disabled="busyId === item.id" @click="decide(item.id, true)">Принять</button>
              <button type="button" :disabled="busyId === item.id" @click="decide(item.id, false)">Отклонить</button>
            </div>
          </li>
        </ul>
      </template>

      <template v-else>
        <form class="admin-panel__grant" @submit.prevent="grantAdmin">
          <FormField label="Telegram ID пользователя" required>
            <input v-model.trim="targetUserId" type="number" min="1" required :disabled="granting">
          </FormField>
          <button type="submit" :disabled="granting">
            {{ granting ? 'Выдаём…' : 'Выдать права администратора' }}
          </button>
          <p v-if="grantError" class="error" role="alert">{{ grantError }}</p>
          <p v-if="grantSuccess" class="ok" role="status">{{ grantSuccess }}</p>
        </form>
      </template>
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

const tab = ref('checks')
const checks = ref([])
const comments = reactive({})
const loading = ref(true)
const loadError = ref('')
const forbidden = ref(false)
const busyId = ref(null)

const targetUserId = ref('')
const granting = ref(false)
const grantError = ref('')
const grantSuccess = ref('')

async function loadChecks() {
  loading.value = true
  loadError.value = ''
  forbidden.value = false
  try {
    const { data } = await apiClient.get('/api/v1/admin/location-checks', { params: { status: 'pending' } })
    checks.value = data
  } catch (err) {
    if (err.normalized?.status === 403) forbidden.value = true
    else loadError.value = err.normalized?.message || 'Не удалось загрузить очередь.'
  } finally {
    loading.value = false
  }
}

async function decide(checkId, approved) {
  busyId.value = checkId
  try {
    await apiClient.post(
      `/api/v1/admin/location-checks/${checkId}/decision`,
      { approved, comment_admin: comments[checkId] || null },
      { headers: { 'Idempotency-Key': generateUuid() } }
    )
    await loadChecks()
  } catch (err) {
    loadError.value = err.normalized?.message || 'Не удалось сохранить решение.'
  } finally {
    busyId.value = null
  }
}

async function grantAdmin() {
  if (granting.value) return
  granting.value = true
  grantError.value = ''
  grantSuccess.value = ''
  try {
    const { data } = await apiClient.post('/api/v1/admin/rights/grant', {
      target_user_id: Number(targetUserId.value)
    })
    grantSuccess.value = data.already_admin
      ? `У пользователя #${data.target_user_id} уже есть права администратора.`
      : `Пользователю #${data.target_user_id} выданы права администратора.`
    targetUserId.value = ''
  } catch (err) {
    grantError.value = err.normalized?.message || 'Не удалось выдать права.'
  } finally {
    granting.value = false
  }
}

onMounted(loadChecks)
</script>

<style scoped>
.admin-panel { max-width: 720px; margin: 0 auto; padding: 16px; display: grid; gap: 14px; }
.admin-panel__tabs, .admin-panel__actions { display: flex; gap: 8px; flex-wrap: wrap; }
.admin-panel__tabs button.active { background: #2563eb; color: #fff; }
.admin-panel__list { list-style: none; padding: 0; display: grid; gap: 12px; }
.admin-panel__list li { padding: 12px; border: 1px solid #e2e8f0; border-radius: 10px; display: grid; gap: 8px; }
.admin-panel__grant { display: grid; gap: 10px; max-width: 360px; }
.error { color: #b91c1c; }
.ok { color: #065f46; }
</style>
