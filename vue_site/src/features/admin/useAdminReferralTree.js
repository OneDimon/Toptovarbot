import { computed, onMounted, ref } from 'vue'
import { apiClient } from '../../shared/api/client'

export function useAdminReferralTree() {
  const loading = ref(true)
  const filtering = ref(false)
  const loadingMore = ref(false)
  const error = ref('')
  const forbidden = ref(false)

  const treeData = ref([])
  const mode = ref('roots')
  const totalReferralUsers = ref(0)
  const totalItems = ref(0)
  const hasMoreRoots = ref(false)
  const offset = ref(0)

  const rootUserId = ref('')
  const activeRootUserId = ref(null)
  const q = ref('')
  const status = ref('')
  const active = ref('')
  const sort = ref('points_desc')
  const childrenLimit = ref(10)

  const modeLabel = computed(() => {
    if (mode.value === 'user' && activeRootUserId.value) {
      return `Ветка пользователя #${activeRootUserId.value}`
    }
    if (mode.value === 'search') {
      return 'Результаты поиска'
    }
    return 'Корневые узлы'
  })

  function buildCommonFilters() {
    const params = {
      sort: sort.value || 'points_desc'
    }
    const qVal = String(q.value || '').trim()
    const statusVal = String(status.value || '').trim()
    const activeVal = String(active.value || '').trim()
    if (qVal) params.q = qVal
    if (statusVal) params.status = statusVal
    if (activeVal) params.active = activeVal
    return params
  }

  function parseRootUserId() {
    const raw = String(rootUserId.value ?? '').trim()
    if (!raw) return null
    const parsed = Number(raw)
    if (!Number.isInteger(parsed) || parsed <= 0) return null
    return parsed
  }

  async function loadTree(options = {}) {
    const appendRoots = Boolean(options.appendRoots)
    const keepView = Boolean(options.keepView && treeData.value.length)

    if (appendRoots) {
      loadingMore.value = true
    } else if (keepView) {
      filtering.value = true
    } else {
      loading.value = true
    }
    error.value = ''
    forbidden.value = false

    const common = buildCommonFilters()
    const targetId = parseRootUserId()
    const limitVal = Number(childrenLimit.value) || 10

    try {
      if (targetId && !appendRoots) {
        const { data } = await apiClient.get('/api/v1/referral/tree', {
          params: {
            ...common,
            user_id: targetId,
            children_limit: limitVal
          }
        })
        mode.value = 'user'
        activeRootUserId.value = targetId
        treeData.value = Array.isArray(data?.tree) ? data.tree : []
        totalItems.value = typeof data?.total_nodes === 'number' ? data.total_nodes : treeData.value.length
        hasMoreRoots.value = false
        offset.value = treeData.value.length
      } else {
        const requestOffset = appendRoots ? offset.value : 0
        const { data } = await apiClient.get('/api/v1/admin/referral/roots', {
          params: {
            ...common,
            limit: 20,
            offset: requestOffset,
            children_limit: limitVal
          }
        })
        const items = Array.isArray(data?.items) ? data.items : []
        mode.value = data?.mode === 'search' ? 'search' : 'roots'
        activeRootUserId.value = null
        totalReferralUsers.value = typeof data?.total_referral_users === 'number' ? data.total_referral_users : 0
        totalItems.value = typeof data?.total === 'number' ? data.total : items.length
        if (appendRoots) {
          treeData.value = [...treeData.value, ...items]
        } else {
          treeData.value = items
        }
        hasMoreRoots.value = Boolean(data?.has_more)
        offset.value = treeData.value.length
      }
    } catch (err) {
      if (err.normalized?.status === 403) {
        forbidden.value = true
      } else {
        error.value = err.normalized?.message || 'Не удалось загрузить реферальное дерево.'
      }
    } finally {
      loading.value = false
      filtering.value = false
      loadingMore.value = false
    }
  }

  async function loadTreeChildren(node, childOffset = 0) {
    if (!node || node._loading) return
    node._loading = true
    node._error = ''
    const params = mode.value === 'user'
      ? {
          ...buildCommonFilters(),
          parent_id: node.user_id,
          limit: Number(childrenLimit.value) || 10,
          offset: childOffset
        }
      : {
          sort: sort.value || 'points_desc',
          parent_id: node.user_id,
          limit: Number(childrenLimit.value) || 10,
          offset: childOffset
        }
    try {
      const { data: res } = await apiClient.get('/api/v1/referral/tree/children', { params })
      const items = Array.isArray(res?.items) ? res.items : []
      if (childOffset === 0) {
        node.children = items
      } else {
        if (!Array.isArray(node.children)) node.children = []
        node.children.push(...items)
      }
      node.children_count = typeof res?.total === 'number' ? res.total : node.children.length
      node.has_more_children = Boolean(res?.has_more)
    } catch (err) {
      if (err.normalized?.status === 403) {
        forbidden.value = true
      } else {
        node._error = err.normalized?.message || 'Не удалось загрузить дочерние узлы.'
      }
    } finally {
      node._loading = false
    }
  }

  function applyFilters() {
    offset.value = 0
    return loadTree({ keepView: true })
  }

  function resetFilters() {
    rootUserId.value = ''
    activeRootUserId.value = null
    q.value = ''
    status.value = ''
    active.value = ''
    sort.value = 'points_desc'
    childrenLimit.value = 10
    offset.value = 0
    return loadTree({ keepView: true })
  }

  function clearRootUser() {
    rootUserId.value = ''
    activeRootUserId.value = null
    offset.value = 0
    return loadTree({ keepView: true })
  }

  function loadMoreRoots() {
    if (loadingMore.value || !hasMoreRoots.value) return
    return loadTree({ appendRoots: true })
  }

  onMounted(() => loadTree())

  return {
    loading,
    filtering,
    loadingMore,
    error,
    forbidden,
    treeData,
    mode,
    modeLabel,
    totalReferralUsers,
    totalItems,
    hasMoreRoots,
    rootUserId,
    activeRootUserId,
    q,
    status,
    active,
    sort,
    childrenLimit,
    loadTree,
    loadTreeChildren,
    applyFilters,
    resetFilters,
    clearRootUser,
    loadMoreRoots
  }
}
