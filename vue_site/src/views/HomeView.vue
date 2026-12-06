<template>
  <section class="tt-home" aria-labelledby="cabinet-title">
    <header class="tt-intro">
      <h1 id="cabinet-title">Кабинет</h1>
      <p v-if="userName">{{ userName }}</p>
      <p v-if="subscriptionBadge" class="tt-sub-badge" :class="subscriptionActive ? 'is-active' : ''">
        {{ subscriptionBadge }}
      </p>
      <div class="tt-intro__actions">
        <router-link to="/wallet" class="tt-button">
          Кошелёк
        </router-link>
        <router-link to="/subscription" class="tt-button">
          Подписка
        </router-link>
        <router-link to="/referral" class="tt-button">
          Реферальный кабинет
        </router-link>
        <router-link v-if="sessionState.user?.rights === 'admin'" to="/admin" class="tt-button">
          Панель администратора
        </router-link>
      </div>
    </header>

    <LoadingState v-if="loading" message="Загружаем настройки ролей" />
    <ErrorState v-else-if="error" :message="error" @retry="loadRoles" />

    <div v-else class="tt-role-grid">
      <article v-for="role in roles" :key="role.id" class="tt-role">
        <div class="tt-role__header">
          <h2>{{ role.label }}</h2>
          <span class="tt-status" :class="{ 'tt-status--ready': role.ready }">
            {{ role.ready ? 'Готова к работе' : 'Нужны настройки' }}
          </span>
        </div>

        <div class="tt-role__summary">
          <ul v-if="role.summary.length" aria-label="Сохранённые данные">
            <li v-for="item in role.summary" :key="item">{{ item }}</li>
          </ul>
          <p v-else>Данные пока не заполнены</p>
          <p v-if="role.missing.length" class="tt-role__missing">
            Заполните {{ role.missing.map(describeMissingField).join(', ') }}.
          </p>
        </div>

        <div class="tt-role__links">
          <template v-if="role.ready">
            <router-link
              v-for="action in role.actions"
              :key="action.to"
              :to="action.to"
              class="tt-button tt-button--primary"
            >{{ action.label }}</router-link>
          </template>
          <router-link
            :to="{ name: 'Profile', query: { role: role.id } }"
            :aria-label="`Настройки роли ${role.label}`"
            class="tt-button"
          >{{ role.ready ? 'Настройки' : 'Заполнить настройки' }}</router-link>
        </div>
      </article>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { apiClient } from '../shared/api/client'
import { sessionState } from '../shared/session'
import { describeMissingField, getRoleSettings, roleDefinitions } from '../shared/roleSettings'
import LoadingState from '../shared/ui/LoadingState.vue'
import ErrorState from '../shared/ui/ErrorState.vue'

const actions = {
  buyer: [
    { to: '/catalog', label: 'Найти продавцов' },
    { to: '/surveys/new', label: 'Опросить продавцов' },
    { to: '/deliveries', label: 'Заявки на отгрузку' }
  ],
  seller: [
    { to: '/publish', label: 'Опубликовать товар' },
    { to: '/seller/requests', label: 'Входящие запросы' },
    { to: '/seller/verification', label: 'QR-верификация' }
  ],
  loader: [
    { to: '/loader/deliveries', label: 'Очередь и заказы' },
    { to: '/loader/confirm-location', label: 'Проверить точку продавца' },
    { to: '/verify', label: 'QR-проверки' }
  ]
}

const summaryByRole = {
  buyer: ({ city }) => [city],
  seller: ({ organization, location, contacts }) => [
    organization,
    [location?.name_of_place, location?.address].filter(Boolean).join(', '),
    contacts?.length ? `Сохранено контактов: ${contacts.length}` : ''
  ],
  loader: ({ location }) => [
    [location?.name_of_place, location?.address].filter(Boolean).join(', '),
    location?.floar ? `Этаж ${location.floar}` : '',
    location?.lines?.length ? `Ряды ${location.lines.join(', ')}` : ''
  ]
}

const settings = ref(null)
const subscription = ref(null)
const loading = ref(true)
const error = ref('')
const userName = computed(() => sessionState.user?.name || '')
const subscriptionActive = computed(() => subscription.value?.active === true)
const subscriptionBadge = computed(() => {
  if (!subscription.value) return ''
  if (subscription.value.active && subscription.value.date_end_subscription) {
    return `Подписка активна до ${new Date(subscription.value.date_end_subscription).toLocaleDateString('ru-RU')}`
  }
  return subscription.value.active ? 'Подписка активна' : 'Без подписки'
})
const roles = computed(() => roleDefinitions.map(role => {
  const saved = settings.value?.[role.id] || {}
  return {
    ...role,
    ready: saved.ready === true,
    missing: saved.missing || [],
    summary: summaryByRole[role.id](saved).filter(Boolean),
    actions: actions[role.id]
  }
}))

async function loadRoles() {
  loading.value = true
  error.value = ''
  try {
    const [rolesData, subResp] = await Promise.all([
      getRoleSettings(),
      apiClient.get('/api/v1/subscriptions/me').catch(() => ({ data: null }))
    ])
    settings.value = rolesData
    subscription.value = subResp?.data || null
  } catch (requestError) {
    error.value = requestError.normalized?.message || 'Не удалось загрузить настройки ролей.'
  } finally {
    loading.value = false
  }
}

onMounted(loadRoles)
</script>

<style scoped>
.tt-home {
  display: grid;
  gap: 20px;
}

.tt-intro h1,
.tt-role h2,
.tt-intro p,
.tt-role p {
  margin: 0;
}

.tt-intro h1 {
  font-size: clamp(24px, 5vw, 32px);
}

.tt-intro p {
  margin-top: 4px;
  color: #475569;
}

.tt-intro__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
}

.tt-sub-badge {
  display: inline-block;
  margin-top: 6px !important;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  color: #854d0e;
  background: #fef3c7;
}

.tt-sub-badge.is-active {
  color: #166534;
  background: #dcfce7;
}

.tt-role-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 255px), 1fr));
  gap: 14px;
}

.tt-role {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 18px;
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 16px;
}

.tt-role__header {
  display: flex;
  align-items: flex-start;
  flex-direction: column;
  gap: 6px;
}

.tt-role h2 {
  font-size: 19px;
}

.tt-status {
  padding: 4px 8px;
  border-radius: 6px;
  color: #854d0e;
  background: #fef3c7;
  font-size: 12px;
  font-weight: 600;
}

.tt-status--ready {
  color: #166534;
  background: #dcfce7;
}

.tt-role__summary {
  display: grid;
  gap: 8px;
  color: #475569;
  font-size: 14px;
  line-height: 1.45;
  overflow-wrap: anywhere;
}

.tt-role__summary ul {
  display: grid;
  gap: 4px;
  list-style: none;
  margin: 0;
  padding: 0;
}

.tt-role__missing {
  color: #854d0e;
}

.tt-role__links {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: auto;
}

.tt-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 42px;
  padding: 7px 10px;
  border: 1px solid #dbeafe;
  border-radius: 8px;
  color: #1d4ed8;
  background: #eff6ff;
  text-decoration: none;
  font-size: 14px;
  font-weight: 600;
}

.tt-button--primary {
  color: #fff;
  background: #1d4ed8;
  border-color: #1d4ed8;
}
</style>
