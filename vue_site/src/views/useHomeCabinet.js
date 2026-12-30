import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { apiClient } from '../shared/api/client'
import { sessionState } from '../shared/session'
import { getRoleSettings, roleDefinitions } from '../shared/roleSettings'
import { lastSyncTick } from '../features/notifications/notificationsStore'

function getPollIntervalMs() {
  if (typeof window === 'undefined') return 10000
  const custom = Number(window.__TT_LIVE_POLL_MS)
  return Number.isFinite(custom) && custom > 0 ? custom : 10000
}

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
    { to: '/surveys/history', label: 'Мои опросы' },
    { to: '/deliveries', label: 'Заявки на отгрузку' }
  ],
  seller: [
    { to: '/publish', label: 'Опубликовать товар' },
    { to: '/seller/products', label: 'Мой прайс-лист' },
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

export function useHomeCabinet() {
  const settings = ref(null)
  const subscription = ref(null)
  const pendingSurveyCount = ref(0)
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
      actions: actions[role.id].map(action => (
        role.id === 'seller' && action.to === '/seller/requests'
          ? { ...action, badgeCount: pendingSurveyCount.value }
          : action
      ))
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
      if (rolesData?.seller?.ready === true) {
        const countResp = await apiClient
          .get('/api/v1/surveys/seller/requests/count')
          .catch(() => ({ data: { pending_count: 0 } }))
        pendingSurveyCount.value = Number(countResp?.data?.pending_count || 0)
      } else {
        pendingSurveyCount.value = 0
      }
    } catch (requestError) {
      error.value = requestError.normalized?.message || 'Не удалось загрузить настройки ролей.'
    } finally {
      loading.value = false
    }
  }

  let pollTimer = null
  let inFlightSurveyCount = null

  async function refreshPendingSurveyCount() {
    if (settings.value?.seller?.ready !== true) return
    if (inFlightSurveyCount) return inFlightSurveyCount
    inFlightSurveyCount = (async () => {
      try {
        const countResp = await apiClient
          .get('/api/v1/surveys/seller/requests/count')
          .catch(() => null)
        if (countResp?.data && countResp.data.pending_count !== undefined) {
          pendingSurveyCount.value = Number(countResp.data.pending_count || 0)
        }
      } finally {
        inFlightSurveyCount = null
      }
    })()
    return inFlightSurveyCount
  }

  function pollPendingSurveyCount() {
    if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return
    if (settings.value?.seller?.ready !== true) return
    refreshPendingSurveyCount()
  }

  function onVisibilityChange() {
    if (typeof document !== 'undefined' && document.visibilityState === 'visible') {
      pollPendingSurveyCount()
    }
  }

  watch(lastSyncTick, () => {
    refreshPendingSurveyCount()
  })

  onMounted(() => {
    loadRoles()
    if (typeof window !== 'undefined') {
      pollTimer = setInterval(pollPendingSurveyCount, getPollIntervalMs())
      window.addEventListener('focus', pollPendingSurveyCount)
      document.addEventListener('visibilitychange', onVisibilityChange)
    }
  })

  onBeforeUnmount(() => {
    if (pollTimer) {
      clearInterval(pollTimer)
      pollTimer = null
    }
    if (typeof window !== 'undefined') {
      window.removeEventListener('focus', pollPendingSurveyCount)
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
  })

  return {
    sessionState,
    loading,
    error,
    userName,
    subscriptionActive,
    subscriptionBadge,
    pendingSurveyCount,
    roles,
    loadRoles,
    refreshPendingSurveyCount
  }
}
