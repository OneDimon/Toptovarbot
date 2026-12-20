import { computed, onMounted, ref } from 'vue'
import { apiClient, generateUuid } from '../../shared/api/client'

export function useWallet() {
  const loading = ref(true)
  const error = ref('')
  const wallet = ref(null)
  const transactions = ref([])

  const topupAmount = ref(40)
  const submitting = ref(false)
  const simulating = ref(false)
  const pendingPayment = ref(null)
  const actionMessage = ref('')
  const actionError = ref('')

  const withdrawType = ref('usdt_trc20')
  const withdrawAddress = ref('')
  const withdrawAmount = ref(10)
  const withdrawDraft = ref(null)
  const withdrawing = ref(false)
  const withdrawMsg = ref('')
  const withdrawErr = ref('')
  const withdrawals = ref([])

  const withdrawAddressHint = computed(() => {
    const hints = {
      usdt_trc20: 'Адрес должен начинаться с T (минимум 10 символов)',
      usdt_erc20: 'Адрес должен начинаться с 0x (минимум 10 символов)',
      btc: 'Bitcoin-адрес (минимум 14 символов)',
      bank_card: '16 цифр номера карты'
    }
    return hints[withdrawType.value] || ''
  })

  const rubPreviewHint = computed(() => {
    const rate = Number(wallet.value?.coin_rate_rub || 0)
    const amt = Number(topupAmount.value || 0)
    if (!rate || amt <= 0) return ''
    return `К оплате (условно): ${(amt * rate).toFixed(2)} ₽`
  })

  async function loadAll() {
    loading.value = true
    error.value = ''
    try {
      await refreshWalletAndTx()
    } catch (err) {
      error.value = err.normalized?.message || 'Не удалось загрузить кошелёк.'
    } finally {
      loading.value = false
    }
  }

  async function createStubTopup() {
    actionError.value = ''
    actionMessage.value = ''
    submitting.value = true
    try {
      const { data } = await apiClient.post('/api/v1/wallet/topup/stub', {
        amount: Number(topupAmount.value)
      })
      pendingPayment.value = data
      await refreshWalletAndTx()
    } catch (err) {
      actionError.value = err.normalized?.message || 'Не удалось создать тестовое пополнение.'
    } finally {
      submitting.value = false
    }
  }

  async function simulateStatus(paymentId, status) {
    actionError.value = ''
    actionMessage.value = ''
    simulating.value = true
    try {
      const { data } = await apiClient.post(
        `/api/v1/wallet/topup/stub/${encodeURIComponent(paymentId)}/simulate`,
        { status }
      )
      if (pendingPayment.value?.payment_id === paymentId) {
        pendingPayment.value = null
      }
      actionMessage.value = `Статус платежа ${paymentId}: ${formatStatus(data.status)}. Баланс: ${data.coins_balance} коинов.`
      await refreshWalletAndTx()
    } catch (err) {
      actionError.value = err.normalized?.message || 'Не удалось обновить статус платежа.'
    } finally {
      simulating.value = false
    }
  }

  async function refreshWalletAndTx() {
    const [{ data: w }, { data: tx }, { data: wd }] = await Promise.all([
      apiClient.get('/api/v1/wallet'),
      apiClient.get('/api/v1/wallet/transactions?limit=50'),
      apiClient.get('/api/v1/wallet/withdrawals').catch(() => ({ data: [] }))
    ])
    wallet.value = w
    transactions.value = tx?.items || []
    withdrawals.value = Array.isArray(wd) ? wd : []
  }

  function prepareWithdrawDraft() {
    withdrawErr.value = ''
    withdrawMsg.value = ''
    withdrawDraft.value = {
      wallet_type: withdrawType.value,
      wallet_address: withdrawAddress.value.trim(),
      coins_amount: Number(withdrawAmount.value)
    }
  }

  function cancelWithdrawDraft() {
    withdrawDraft.value = null
  }

  async function submitWithdraw() {
    if (!withdrawDraft.value) return
    withdrawErr.value = ''
    withdrawMsg.value = ''
    withdrawing.value = true
    try {
      const { data } = await apiClient.post(
        '/api/v1/wallet/withdrawals',
        withdrawDraft.value,
        { headers: { 'Idempotency-Key': generateUuid() } }
      )
      withdrawDraft.value = null
      withdrawAddress.value = ''
      withdrawMsg.value = `Заявка #${data.id} создана на ${data.coins_amount} коинов. Остаток: ${data.coins_balance} коинов.`
      await refreshWalletAndTx()
    } catch (err) {
      withdrawErr.value = err.normalized?.message || 'Не удалось создать заявку на вывод.'
    } finally {
      withdrawing.value = false
    }
  }

  function formatType(type) {
    const map = {
      topup_stub: 'Пополнение (заглушка)',
      refund_stub: 'Возврат (заглушка)',
      subscription: 'Подписка',
      withdrawal: 'Вывод средств',
      verification_bonus: 'Бонус за проверку'
    }
    return map[type] || type
  }

  function formatStatus(status) {
    const map = {
      pending: 'Ожидает',
      completed: 'Выполнено',
      failed: 'Ошибка',
      cancelled: 'Отменено',
      refunded: 'Возврат'
    }
    return map[status] || status
  }

  function formatDate(iso) {
    if (!iso) return ''
    try {
      return new Date(iso).toLocaleString('ru-RU')
    } catch (_) {
      return iso
    }
  }

  onMounted(loadAll)

  return {
    loading,
    error,
    wallet,
    transactions,
    topupAmount,
    submitting,
    simulating,
    pendingPayment,
    actionMessage,
    actionError,
    withdrawType,
    withdrawAddress,
    withdrawAmount,
    withdrawDraft,
    withdrawing,
    withdrawMsg,
    withdrawErr,
    withdrawals,
    withdrawAddressHint,
    rubPreviewHint,
    loadAll,
    createStubTopup,
    simulateStatus,
    prepareWithdrawDraft,
    cancelWithdrawDraft,
    submitWithdraw,
    formatType,
    formatStatus,
    formatDate
  }
}
