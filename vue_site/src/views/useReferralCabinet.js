import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { apiClient } from '../shared/api/client'

export function useReferralCabinet() {
  const route = useRoute()
  const loading = ref(true)
  const error = ref('')
  const summary = ref(null)
  const treeData = ref([])
  const treeMeta = ref(null)
  const copied = ref(false)

  async function loadData() {
    loading.value = true
    error.value = ''
    summary.value = null
    treeData.value = []
    treeMeta.value = null

    const queryUserId = route.query.user_id ? String(route.query.user_id).trim() : ''
    const treePath = queryUserId
      ? `/api/v1/referral/tree?user_id=${encodeURIComponent(queryUserId)}`
      : '/api/v1/referral/tree'

    try {
      const { data: treeResp } = await apiClient.get(treePath)
      treeData.value = treeResp?.tree || []
      treeMeta.value = {
        total_nodes: treeResp?.total_nodes || 0,
        max_depth: treeResp?.max_depth || 0
      }
      const { data: meData } = await apiClient.get('/api/v1/referral/me')
      summary.value = meData
    } catch (err) {
      error.value = err.normalized?.message || 'Не удалось загрузить реферальные данные.'
    } finally {
      loading.value = false
    }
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

  onMounted(loadData)
  watch(() => route.query.user_id, loadData)

  return {
    loading,
    error,
    summary,
    treeData,
    treeMeta,
    copied,
    loadData,
    copyInviteLink
  }
}
