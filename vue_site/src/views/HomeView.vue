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
      <article
        v-for="role in roles"
        :key="role.id"
        class="tt-role"
        :class="`tt-role--${role.id}`"
      >
        <div class="tt-role__header">
          <div class="tt-role__title-row">
            <span class="tt-role__icon" aria-hidden="true">
              <svg v-if="role.id === 'buyer'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <circle cx="9" cy="21" r="1" />
                <circle cx="20" cy="21" r="1" />
                <path d="M1 1h4l2.68 13.39a2 2 0 0 0 2 1.61h9.72a2 2 0 0 0 2-1.61L23 6H6" />
              </svg>
              <svg v-else-if="role.id === 'seller'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M3 9l1-5h16l1 5" />
                <path d="M5 9v10a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9" />
                <path d="M3 9a3 3 0 0 0 6 0 3 3 0 0 0 6 0 3 3 0 0 0 6 0" />
              </svg>
              <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <rect x="1" y="3" width="15" height="13" rx="2" />
                <path d="M16 8h4l3 3v5h-7V8z" />
                <circle cx="5.5" cy="18.5" r="2.5" />
                <circle cx="18.5" cy="18.5" r="2.5" />
              </svg>
            </span>
            <div class="tt-role__title-group">
              <span class="tt-role__kicker">{{ role.kicker }}</span>
              <h2>{{ role.label }}</h2>
            </div>
          </div>
          <span class="tt-status" :class="{ 'tt-status--ready': role.ready }">
            {{ role.ready ? 'Готова к работе' : 'Нужны настройки' }}
          </span>
          <p class="tt-role__desc">{{ role.description }}</p>
        </div>

        <div class="tt-role__body">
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
                :class="{ 'tt-button--live': action.live }"
              >
                <template v-if="action.live">
                  <span class="tt-button__live-row">
                    <span class="tt-live-dot" aria-hidden="true"></span>
                    <span>{{ action.label }}</span>
                    <span class="tt-live-badge">{{ action.liveBadge }}</span>
                  </span>
                  <span class="tt-button__sub">{{ action.liveHint }}</span>
                </template>
                <template v-else>{{ action.label }}</template>
              </router-link>
            </template>
            <router-link
              :to="{ name: 'Profile', query: { role: role.id } }"
              :aria-label="`Настройки роли ${role.label}`"
              class="tt-button tt-button--secondary"
            >{{ role.ready ? 'Настройки' : 'Заполнить настройки' }}</router-link>
          </div>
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

const roleMeta = {
  buyer: {
    kicker: 'Закупка',
    description: 'Поиск товаров, живой онлайн-опрос и отгрузки'
  },
  seller: {
    kicker: 'Продажи',
    description: 'Витрина магазина, публикация товаров и запросы'
  },
  loader: {
    kicker: 'Логистика',
    description: 'Очередь отгрузок по рядам и проверка точек'
  }
}

const actions = {
  buyer: [
    { to: '/catalog', label: 'Найти продавцов' },
    {
      to: '/surveys/new',
      label: 'Опросить продавцов сейчас',
      live: true,
      liveBadge: 'ОНЛАЙН',
      liveHint: 'ответы по цене и наличию здесь и сейчас'
    },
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
  const meta = roleMeta[role.id] || { kicker: '', description: '' }
  return {
    ...role,
    kicker: meta.kicker,
    description: meta.description,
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
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 275px), 1fr));
  gap: 16px;
}

.tt-role {
  --role-accent: #1d4ed8;
  --role-accent-hover: #1e40af;
  --role-soft: #eff6ff;
  --role-border: #bfdbfe;
  --role-kicker: #1e40af;

  min-width: 0;
  display: flex;
  flex-direction: column;
  background: #fff;
  border: 1px solid var(--role-border);
  border-top: 4px solid var(--role-accent);
  border-radius: 16px;
  overflow: hidden;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
}

.tt-role--buyer {
  --role-accent: #1d4ed8;
  --role-accent-hover: #1e40af;
  --role-soft: #eff6ff;
  --role-border: #bfdbfe;
  --role-kicker: #1e40af;
}

.tt-role--seller {
  --role-accent: #7c3aed;
  --role-accent-hover: #6d28d9;
  --role-soft: #f5f3ff;
  --role-border: #ddd6fe;
  --role-kicker: #5b21b6;
}

.tt-role--loader {
  --role-accent: #c2410c;
  --role-accent-hover: #9a3412;
  --role-soft: #fff7ed;
  --role-border: #fed7aa;
  --role-kicker: #9a3412;
}

.tt-role__header {
  display: flex;
  align-items: flex-start;
  flex-direction: column;
  gap: 8px;
  padding: 16px 18px 14px;
  background: var(--role-soft);
  border-bottom: 1px solid var(--role-border);
}

.tt-role__title-row {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
}

.tt-role__icon {
  flex: 0 0 38px;
  width: 38px;
  height: 38px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  color: #fff;
  background: var(--role-accent);
}

.tt-role__icon svg {
  width: 20px;
  height: 20px;
}

.tt-role__title-group {
  display: grid;
  gap: 1px;
  min-width: 0;
}

.tt-role__kicker {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--role-kicker);
}

.tt-role h2 {
  font-size: 19px;
  line-height: 1.2;
}

.tt-role__desc {
  color: #334155;
  font-size: 13px;
  line-height: 1.35;
}

.tt-role__body {
  display: flex;
  flex-direction: column;
  gap: 16px;
  flex: 1;
  padding: 16px 18px 18px;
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
  padding: 7px 12px;
  border: 1px solid #dbeafe;
  border-radius: 10px;
  color: #1d4ed8;
  background: #eff6ff;
  text-decoration: none;
  font-size: 14px;
  font-weight: 600;
  transition: background-color 0.15s ease, border-color 0.15s ease;
}

.tt-button--secondary {
  color: var(--role-kicker);
  background: var(--role-soft);
  border-color: var(--role-border);
}

.tt-button--primary {
  color: #fff;
  background: var(--role-accent);
  border-color: var(--role-accent);
}

.tt-button--primary:hover {
  background: var(--role-accent-hover);
  border-color: var(--role-accent-hover);
}

.tt-button--live {
  width: 100%;
  flex-direction: column;
  align-items: flex-start;
  gap: 3px;
  padding: 10px 12px;
  color: #fff;
  background: linear-gradient(135deg, #1d4ed8 0%, #0f766e 100%);
  border: 1px solid #0f766e;
  box-shadow: 0 4px 12px rgba(15, 118, 110, 0.22);
}

.tt-button--live:hover {
  background: linear-gradient(135deg, #1e40af 0%, #115e59 100%);
  border-color: #115e59;
}

.tt-button__live-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  width: 100%;
  font-size: 14px;
  font-weight: 700;
}

.tt-live-dot {
  flex: 0 0 9px;
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: #4ade80;
  box-shadow: 0 0 0 0 rgba(74, 222, 128, 0.8);
  animation: tt-live-pulse 1.6s ease-in-out infinite;
}

.tt-live-badge {
  margin-left: auto;
  padding: 2px 6px;
  border-radius: 999px;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.04em;
  color: #052e16;
  background: #86efac;
}

.tt-button__sub {
  font-size: 12px;
  font-weight: 500;
  line-height: 1.25;
  color: rgba(255, 255, 255, 0.92);
}

@keyframes tt-live-pulse {
  0% {
    box-shadow: 0 0 0 0 rgba(74, 222, 128, 0.8);
  }
  70% {
    box-shadow: 0 0 0 7px rgba(74, 222, 128, 0);
  }
  100% {
    box-shadow: 0 0 0 0 rgba(74, 222, 128, 0);
  }
}

@media (prefers-reduced-motion: reduce) {
  .tt-live-dot {
    animation: none;
  }
}
</style>
