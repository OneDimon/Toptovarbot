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
      <button type="button" :class="{ active: tab === 'activity' }" @click="tab = 'activity'">
        Журнал операций
      </button>
      <button type="button" :class="{ active: tab === 'tree' }" @click="tab = 'tree'">
        Реферальное дерево
      </button>
      <button type="button" :class="{ active: tab === 'survey' }" @click="tab = 'survey'">
        Настройки опросов
      </button>
      <button type="button" :class="{ active: tab === 'vector' }" @click="tab = 'vector'">
        Поиск опроса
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

      <AdminActivityLogTab v-else-if="tab === 'activity'" />

      <AdminReferralTreeTab v-else-if="tab === 'tree'" />

      <AdminSurveySettingsTab v-else-if="tab === 'survey'" />

      <AdminVectorSearchSettingsTab v-else-if="tab === 'vector'" />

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
import EmptyState from '../../shared/ui/EmptyState.vue'
import ErrorState from '../../shared/ui/ErrorState.vue'
import FormField from '../../shared/ui/FormField.vue'
import LoadingState from '../../shared/ui/LoadingState.vue'
import AdminActivityLogTab from './AdminActivityLogTab.vue'
import AdminReferralTreeTab from './AdminReferralTreeTab.vue'
import AdminSurveySettingsTab from './AdminSurveySettingsTab.vue'
import AdminVectorSearchSettingsTab from './AdminVectorSearchSettingsTab.vue'
import { useAdminPanel } from './useAdminPanel'

const {
  tab,
  checks,
  comments,
  loading,
  loadError,
  forbidden,
  busyId,
  targetUserId,
  granting,
  grantError,
  grantSuccess,
  loadChecks,
  decide,
  grantAdmin
} = useAdminPanel()
</script>

<style scoped src="./AdminPanelView.css"></style>
