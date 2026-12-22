import { computed, onMounted, ref } from 'vue'
import { normalizeApiError } from '../../shared/api/client'
import { sessionState } from '../../shared/session'
import { fetchProductFeed } from './api'

export function useProductFeed() {
  const items = ref([])
  const categories = ref([])
  const markets = ref([])
  const q = ref('')
  const category = ref('')
  const market = ref('')
  const loading = ref(false)
  const loadingMore = ref(false)
  const error = ref('')
  const hasMore = ref(false)
  const nextCursor = ref(null)
  const selectedItem = ref(null)

  const isAuthenticated = computed(() => Boolean(sessionState.user))
  const hasSubscription = computed(() => Boolean(sessionState.user?.subscription))

  function openDetail(item) {
    selectedItem.value = item
  }

  function closeDetail() {
    selectedItem.value = null
  }

  let activeRequestId = 0

  function buildParams(cursor = null) {
    const params = {}
    const trimmedQuery = q.value.trim()
    if (trimmedQuery) {
      params.q = trimmedQuery
    }
    if (category.value) {
      params.category = category.value
    }
    if (market.value) {
      params.market = market.value
    }
    if (cursor !== null && cursor !== undefined && cursor !== '') {
      params.cursor = cursor
    }
    return params
  }

  async function loadInitial() {
    const requestId = ++activeRequestId
    loading.value = true
    error.value = ''
    try {
      const data = await fetchProductFeed(buildParams())
      if (requestId !== activeRequestId) return
      items.value = Array.isArray(data?.items) ? data.items : []
      categories.value = Array.isArray(data?.categories) ? data.categories : []
      markets.value = Array.isArray(data?.markets) ? data.markets : []
      hasMore.value = Boolean(data?.has_more)
      nextCursor.value = data?.next_cursor ?? null
    } catch (err) {
      if (requestId !== activeRequestId) return
      error.value = normalizeApiError(err).message
    } finally {
      if (requestId === activeRequestId) {
        loading.value = false
      }
    }
  }

  async function loadMore() {
    if (
      loading.value ||
      loadingMore.value ||
      !hasMore.value ||
      nextCursor.value === null ||
      nextCursor.value === undefined
    ) {
      return
    }
    const requestId = activeRequestId
    loadingMore.value = true
    error.value = ''
    try {
      const data = await fetchProductFeed(buildParams(nextCursor.value))
      if (requestId !== activeRequestId) return
      const incoming = Array.isArray(data?.items) ? data.items : []
      const seenIds = new Set(items.value.map((item) => item.id))
      const uniqueIncoming = incoming.filter((item) => !seenIds.has(item.id))
      items.value = [...items.value, ...uniqueIncoming]
      if (!categories.value.length && Array.isArray(data?.categories)) {
        categories.value = data.categories
      }
      if (!markets.value.length && Array.isArray(data?.markets)) {
        markets.value = data.markets
      }
      hasMore.value = Boolean(data?.has_more)
      nextCursor.value = data?.next_cursor ?? null
    } catch (err) {
      if (requestId !== activeRequestId) return
      error.value = normalizeApiError(err).message
    } finally {
      if (requestId === activeRequestId) {
        loadingMore.value = false
      }
    }
  }

  async function applyFilters() {
    nextCursor.value = null
    hasMore.value = false
    await loadInitial()
  }

  async function resetFilters() {
    q.value = ''
    category.value = ''
    market.value = ''
    nextCursor.value = null
    hasMore.value = false
    await loadInitial()
  }

  onMounted(loadInitial)

  return {
    items,
    categories,
    markets,
    q,
    category,
    market,
    loading,
    loadingMore,
    error,
    hasMore,
    nextCursor,
    selectedItem,
    isAuthenticated,
    hasSubscription,
    openDetail,
    closeDetail,
    loadInitial,
    loadMore,
    applyFilters,
    resetFilters
  }
}
