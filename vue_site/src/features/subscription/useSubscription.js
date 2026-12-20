import { onMounted, ref } from 'vue'
import { apiClient, generateUuid } from '../../shared/api/client'

export function useSubscription() {
  const loading = ref(true)
  const error = ref('')
  const status = ref(null)
  const buying = ref(false)
  const buyingPlan = ref('')
  const actionMsg = ref('')
  const actionErr = ref('')
  const needTopup = ref(false)

  async function loadStatus() {
    loading.value = true
    error.value = ''
    try {
      const { data } = await apiClient.get('/api/v1/subscriptions/me')
      status.value = data
    } catch (err) {
      error.value = err.normalized?.message || 'Не удалось загрузить данные подписки.'
    } finally {
      loading.value = false
    }
  }

  async function buyPlan(plan, expectedPrice) {
    actionMsg.value = ''
    actionErr.value = ''
    needTopup.value = false
    buying.value = true
    buyingPlan.value = plan

    try {
      const { data } = await apiClient.post(
        '/api/v1/subscriptions/purchase',
        { plan, expected_price: expectedPrice },
        { headers: { 'Idempotency-Key': generateUuid() } }
      )
      actionMsg.value = `Подписка оформлена до ${formatDate(data.date_end_subscription)}. Остаток: ${data.coins_balance} коинов.`
      await loadStatus()
    } catch (err) {
      const code = err.normalized?.code
      if (code === 'price_changed') {
        await loadStatus()
        actionErr.value = 'Цена подписки обновилась. Проверьте новую стоимость и подтвердите покупку повторно.'
      } else if (code === 'insufficient_balance') {
        needTopup.value = true
        actionErr.value = err.normalized?.message || 'Недостаточно коинов на балансе.'
      } else {
        actionErr.value = err.normalized?.message || 'Не удалось оформить подписку.'
      }
    } finally {
      buying.value = false
      buyingPlan.value = ''
    }
  }

  function formatDate(iso) {
    if (!iso) return ''
    try {
      return new Date(iso).toLocaleString('ru-RU')
    } catch (_) {
      return iso
    }
  }

  onMounted(loadStatus)

  return {
    loading,
    error,
    status,
    buying,
    buyingPlan,
    actionMsg,
    actionErr,
    needTopup,
    loadStatus,
    buyPlan,
    formatDate
  }
}
