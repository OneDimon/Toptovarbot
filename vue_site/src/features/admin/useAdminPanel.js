import { onMounted, reactive, ref } from 'vue'
import { apiClient, generateUuid } from '../../shared/api/client'

export function useAdminPanel() {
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

  return {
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
  }
}
