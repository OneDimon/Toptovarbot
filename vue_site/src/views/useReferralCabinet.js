import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { apiClient } from '../shared/api/client'

export function useReferralCabinet() {
  const route = useRoute()
  const loading = ref(true)
  const filtering = ref(false)
  const error = ref('')
  const summary = ref(null)
  const treeData = ref([])
  const treeMeta = ref(null)
  const copied = ref(false)

  const q = ref('')
  const status = ref('')
  const active = ref('')
  const sort = ref('points_desc')
  const directLimit = ref(50)
  const childrenLimit = ref(10)
  const directOffset = ref(0)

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

  async function loadData(options = {}) {
    const keepView = Boolean(options.keepView && summary.value)
    if (keepView) {
      filtering.value = true
    } else {
      loading.value = true
      summary.value = null
      treeData.value = []
      treeMeta.value = null
    }
    error.value = ''

    const common = buildCommonFilters()
    const queryUserId = route.query.user_id ? String(route.query.user_id).trim() : ''
    const treeParams = {
      ...common,
      children_limit: Number(childrenLimit.value) || 10
    }
    if (queryUserId) treeParams.user_id = queryUserId

    const meParams = {
      ...common,
      limit: Number(directLimit.value) || 50,
      offset: Number(directOffset.value) || 0
    }

    try {
      const [{ data: treeResp }, { data: meData }] = await Promise.all([
        apiClient.get('/api/v1/referral/tree', { params: treeParams }),
        apiClient.get('/api/v1/referral/me', { params: meParams })
      ])
      treeData.value = treeResp?.tree || []
      treeMeta.value = {
        total_nodes: treeResp?.total_nodes || 0,
        max_depth: treeResp?.max_depth || 0
      }
      summary.value = meData
    } catch (err) {
      error.value = err.normalized?.message || 'Не удалось загрузить реферальные данные.'
    } finally {
      loading.value = false
      filtering.value = false
    }
  }

  async function loadTreeChildren(node, offset = 0) {
    if (!node || node._loading) return
    node._loading = true
    node._error = ''
    const params = {
      ...buildCommonFilters(),
      parent_id: node.user_id,
      limit: Number(childrenLimit.value) || 10,
      offset
    }
    try {
      const { data: res } = await apiClient.get('/api/v1/referral/tree/children', { params })
      const items = Array.isArray(res?.items) ? res.items : []
      if (offset === 0) {
        node.children = items
      } else {
        if (!Array.isArray(node.children)) node.children = []
        node.children.push(...items)
      }
      node.children_count = typeof res?.total === 'number' ? res.total : node.children.length
      node.has_more_children = Boolean(res?.has_more)
    } catch (err) {
      node._error = err.normalized?.message || 'Не удалось загрузить дочерние узлы.'
    } finally {
      node._loading = false
    }
  }

  function applyFilters() {
    directOffset.value = 0
    return loadData({ keepView: true })
  }

  function resetFilters() {
    q.value = ''
    status.value = ''
    active.value = ''
    sort.value = 'points_desc'
    directLimit.value = 50
    childrenLimit.value = 10
    directOffset.value = 0
    return loadData({ keepView: true })
  }

  async function copyInviteLink() {
    if (!summary.value?.invite_link || typeof navigator === 'undefined' || !navigator.clipboard) {
      return
    }
    try {
      await navigator.clipboard.writeText(summary.value.invite_link)
      copied.value = true
      setTimeout(() => {
        copied.value = false
      }, 2000)
    } catch (_) {
      copied.value = false
    }
  }

  onMounted(() => loadData())
  watch(() => route.query.user_id, () => loadData())

  return {
    loading,
    filtering,
    error,
    summary,
    treeData,
    treeMeta,
    copied,
    q,
    status,
    active,
    sort,
    directLimit,
    childrenLimit,
    directOffset,
    loadData,
    applyFilters,
    resetFilters,
    loadTreeChildren,
    copyInviteLink
  }
}
