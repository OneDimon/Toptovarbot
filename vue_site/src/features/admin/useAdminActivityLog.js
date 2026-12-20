import { computed, onMounted, ref } from 'vue'
import { apiClient } from '../../shared/api/client'

const CATEGORY_LABELS = {
  topup: 'Пополнение',
  subscription: 'Подписка',
  withdrawal: 'Вывод',
  referral: 'Рефералка'
}

const STATUS_LABELS = {
  ok: 'Успешно',
  pending: 'Ожидает',
  failed: 'Ошибка',
  rejected: 'Отказ',
  replay: 'Повтор (replay)'
}

function readMetric(val) {
  if (typeof val === 'number' && Number.isFinite(val)) return val
  if (val && typeof val === 'object') {
    if (typeof val.count === 'number') return val.count
    if (typeof val.total === 'number') return val.total
  }
  return null
}

export function formatCategory(category) {
  return CATEGORY_LABELS[category] || category || ''
}

export function formatStatus(status) {
  return STATUS_LABELS[status] || status || ''
}

export function formatDate(iso) {
  if (!iso) return ''
  try {
    const date = new Date(iso)
    if (Number.isNaN(date.getTime())) return String(iso)
    return date.toLocaleString('ru-RU')
  } catch {
    return String(iso)
  }
}

export function useAdminActivityLog() {
  const items = ref([])
  const total = ref(0)
  const summary = ref(null)
  const loading = ref(true)
  const error = ref('')
  const forbidden = ref(false)

  const category = ref('')
  const status = ref('')
  const userId = ref('')

  const summaryCards = computed(() => {
    const s = summary.value || {}
    const topups =
      readMetric(s.by_category?.topup) ??
      readMetric(s.categories?.topup) ??
      readMetric(s.topup_count) ??
      readMetric(s.topup) ??
      readMetric(s.topups) ??
      0
    const subscriptions =
      readMetric(s.by_category?.subscription) ??
      readMetric(s.categories?.subscription) ??
      readMetric(s.subscription_count) ??
      readMetric(s.subscription) ??
      readMetric(s.subscriptions) ??
      0
    const withdrawals =
      readMetric(s.by_category?.withdrawal) ??
      readMetric(s.categories?.withdrawal) ??
      readMetric(s.withdrawal_count) ??
      readMetric(s.withdrawal) ??
      readMetric(s.withdrawals) ??
      0
    const rejectedDirect =
      readMetric(s.rejected_count) ??
      readMetric(s.rejected) ??
      readMetric(s.rejections) ??
      readMetric(s.failed_count) ??
      readMetric(s.failures)
    const statusMap = s.by_status || s.statuses || null
    const rejections =
      rejectedDirect ??
      (statusMap
        ? (readMetric(statusMap.rejected) ?? 0) + (readMetric(statusMap.failed) ?? 0)
        : 0)

    return [
      { key: 'topup', label: 'Пополнения', value: topups },
      { key: 'subscription', label: 'Подписки', value: subscriptions },
      { key: 'withdrawal', label: 'Выводы', value: withdrawals },
      { key: 'rejected', label: 'Отказы', value: rejections }
    ]
  })

  function buildParams() {
    const params = { limit: 50 }
    const cat = String(category.value || '').trim()
    const st = String(status.value || '').trim()
    const uid = String(userId.value ?? '').trim()
    if (cat) params.category = cat
    if (st) params.status = st
    if (uid) params.user_id = uid
    return params
  }

  async function loadAll() {
    loading.value = true
    error.value = ''
    forbidden.value = false
    try {
      const [eventsRes, summaryRes] = await Promise.all([
        apiClient.get('/api/v1/admin/activity-events', { params: buildParams() }),
        apiClient.get('/api/v1/admin/activity-events/summary')
      ])
      const eventsData = eventsRes.data
      const nextItems = Array.isArray(eventsData) ? eventsData : (eventsData?.items || [])
      items.value = nextItems
      total.value = typeof eventsData?.total === 'number' ? eventsData.total : nextItems.length
      summary.value = summaryRes.data || {}
    } catch (err) {
      if (err.normalized?.status === 403) {
        forbidden.value = true
        items.value = []
        total.value = 0
        summary.value = null
      } else {
        error.value = err.normalized?.message || 'Не удалось загрузить журнал операций.'
      }
    } finally {
      loading.value = false
    }
  }

  function applyFilters() {
    return loadAll()
  }

  function resetFilters() {
    category.value = ''
    status.value = ''
    userId.value = ''
    return loadAll()
  }

  onMounted(loadAll)

  return {
    items,
    total,
    summary,
    summaryCards,
    loading,
    error,
    forbidden,
    category,
    status,
    userId,
    loadAll,
    applyFilters,
    resetFilters,
    formatCategory,
    formatStatus,
    formatDate
  }
}
