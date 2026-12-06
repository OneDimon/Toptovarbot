<template>
  <section class="tt-wallet" aria-labelledby="wallet-title">
    <header class="tt-wallet__header">
      <div>
        <h1 id="wallet-title">Кошелёк</h1>
        <p class="tt-wallet__subtitle">Баланс коинов, курс и история операций.</p>
      </div>
      <router-link to="/" class="tt-link-btn">В кабинет</router-link>
    </header>

    <LoadingState v-if="loading" message="Загружаем кошелёк" />
    <ErrorState v-else-if="error" :message="error" @retry="loadAll" />

    <template v-else-if="wallet">
      <section class="tt-card tt-balance-card">
        <div class="tt-balance-grid">
          <div>
            <span class="tt-label">Текущий баланс</span>
            <strong class="tt-balance-value">{{ wallet.coins_balance }} коинов</strong>
            <span class="tt-muted">≈ {{ wallet.rub_equivalent }} ₽</span>
          </div>
          <div>
            <span class="tt-label">Курс коина ({{ wallet.rate_currency }})</span>
            <strong class="tt-rate-value">1 коин = {{ wallet.coin_rate_rub }} ₽</strong>
            <span class="tt-muted">Источник: {{ wallet.rate_source }}</span>
          </div>
        </div>
        <p class="tt-help">{{ wallet.help_text }}</p>
      </section>

      <section v-if="wallet.stub_enabled" class="tt-card">
        <h2>Тестовое пополнение (заглушка)</h2>
        <form class="tt-topup-form" @submit.prevent="createStubTopup">
          <FormField
            label="Сумма пополнения (коинов)"
            required
            :hint="rubPreviewHint"
          >
            <input
              v-model.number="topupAmount"
              type="number"
              min="1"
              max="100000"
              step="1"
              required
            />
          </FormField>
          <button type="submit" :disabled="submitting">
            {{ submitting ? 'Создаём...' : 'Создать тестовое пополнение' }}
          </button>
        </form>

        <div v-if="pendingPayment" class="tt-pending-box">
          <p class="tt-pending-box__title">
            Ожидает подтверждения: <strong>{{ pendingPayment.amount }} коинов</strong>
            ({{ pendingPayment.rub_amount }} ₽)
          </p>
          <p class="tt-muted">ID: {{ pendingPayment.payment_id }}</p>
          <div class="tt-pending-box__actions">
            <button
              type="button"
              class="tt-btn-success"
              :disabled="simulating"
              @click="simulateStatus(pendingPayment.payment_id, 'completed')"
            >
              Подтвердить (успех)
            </button>
            <button
              type="button"
              class="tt-btn-warn"
              :disabled="simulating"
              @click="simulateStatus(pendingPayment.payment_id, 'failed')"
            >
              Имитировать отказ
            </button>
            <button
              type="button"
              :disabled="simulating"
              @click="simulateStatus(pendingPayment.payment_id, 'cancelled')"
            >
              Отменить
            </button>
          </div>
        </div>

        <p v-if="actionMessage" class="tt-action-msg">{{ actionMessage }}</p>
        <p v-if="actionError" class="tt-action-err">{{ actionError }}</p>
      </section>

      <section v-if="wallet.stub_enabled" class="tt-card">
        <h2>Вывод средств (заглушка)</h2>
        <form v-if="!withdrawDraft" class="tt-topup-form" @submit.prevent="prepareWithdrawDraft">
          <FormField label="Способ вывода" required>
            <select v-model="withdrawType" required>
              <option value="usdt_trc20">USDT TRC20</option>
              <option value="usdt_erc20">USDT ERC20</option>
              <option value="btc">Bitcoin</option>
              <option value="bank_card">Банковская карта РФ</option>
            </select>
          </FormField>
          <FormField label="Реквизиты / адрес" required :hint="withdrawAddressHint">
            <input v-model="withdrawAddress" type="text" required />
          </FormField>
          <FormField label="Сумма вывода (коинов)" required hint="Минимум 10 коинов">
            <input v-model.number="withdrawAmount" type="number" min="10" max="100000" step="1" required />
          </FormField>
          <button type="submit">Оформить заявку</button>
        </form>

        <div v-else class="tt-pending-box">
          <p class="tt-pending-box__title">
            Подтвердите заявку на вывод: <strong>{{ withdrawDraft.coins_amount }} коинов</strong>
          </p>
          <p class="tt-muted">Способ: {{ withdrawDraft.wallet_type }} · Адрес: {{ withdrawDraft.wallet_address }}</p>
          <div class="tt-pending-box__actions">
            <button
              type="button"
              class="tt-btn-success"
              :disabled="withdrawing"
              @click="submitWithdraw"
            >
              {{ withdrawing ? 'Отправляем...' : 'Подтвердить вывод' }}
            </button>
            <button type="button" :disabled="withdrawing" @click="withdrawDraft = null">
              Отмена
            </button>
          </div>
        </div>

        <p v-if="withdrawMsg" class="tt-action-msg">{{ withdrawMsg }}</p>
        <p v-if="withdrawErr" class="tt-action-err">{{ withdrawErr }}</p>

        <div v-if="withdrawals.length" class="tt-wd-list-wrap">
          <h3>Мои заявки на вывод</h3>
          <ul class="tt-tx-list">
            <li v-for="wd in withdrawals" :key="wd.id" class="tt-tx-item">
              <div class="tt-tx-item__top">
                <strong>#{{ wd.id }} · {{ wd.wallet_type }}</strong>
                <span class="tt-badge" :class="`tt-badge--${wd.status}`">{{ formatStatus(wd.status) }}</span>
              </div>
              <div class="tt-tx-item__mid">
                <span class="tt-tx-amount">{{ wd.coins_amount }} коинов</span>
                <span class="tt-muted">({{ wd.rub_amount }} ₽)</span>
              </div>
              <p class="tt-tx-desc">{{ wd.wallet_address }}</p>
              <p v-if="wd.admin_comment" class="tt-tx-desc">Комментарий: {{ wd.admin_comment }}</p>
            </li>
          </ul>
        </div>
      </section>

      <section v-else class="tt-card">
        <h2>Пополнение</h2>
        <p class="tt-muted">
          Режим оплаты: {{ wallet.payment_mode }}. Тестовая заглушка отключена.
        </p>
      </section>

      <section class="tt-card">
        <h2>История операций</h2>
        <EmptyState
          v-if="!transactions.length"
          title="Операций пока нет"
          description="После пополнения или списания здесь появится история."
        />
        <ul v-else class="tt-tx-list">
          <li v-for="tx in transactions" :key="tx.id" class="tt-tx-item">
            <div class="tt-tx-item__top">
              <strong>{{ formatType(tx.type) }}</strong>
              <span class="tt-badge" :class="`tt-badge--${tx.status}`">
                {{ formatStatus(tx.status) }}
              </span>
            </div>
            <div class="tt-tx-item__mid">
              <span class="tt-tx-amount">
                {{ tx.coins_amount > 0 ? '+' : '' }}{{ tx.coins_amount }} коинов
              </span>
              <span v-if="tx.rub_amount !== null" class="tt-muted">
                ({{ tx.rub_amount }} ₽)
              </span>
            </div>
            <p v-if="tx.description" class="tt-tx-desc">{{ tx.description }}</p>
            <div class="tt-tx-item__bottom">
              <span class="tt-muted">{{ formatDate(tx.created_at) }}</span>
              <button
                v-if="wallet.stub_enabled && tx.type === 'topup_stub' && tx.status === 'completed' && tx.payment_id"
                type="button"
                class="tt-btn-refund"
                :disabled="simulating"
                @click="simulateStatus(tx.payment_id, 'refunded')"
              >
                Вернуть (refund)
              </button>
            </div>
          </li>
        </ul>
      </section>
    </template>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { apiClient, generateUuid } from '../../shared/api/client'
import FormField from '../../shared/ui/FormField.vue'
import LoadingState from '../../shared/ui/LoadingState.vue'
import ErrorState from '../../shared/ui/ErrorState.vue'
import EmptyState from '../../shared/ui/EmptyState.vue'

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
</script>

<style scoped>
.tt-wallet {
  display: grid;
  gap: 16px;
}

.tt-wallet__header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.tt-wallet__header h1,
.tt-card h2 {
  margin: 0;
}

.tt-wallet__subtitle {
  margin: 4px 0 0;
  color: #475569;
}

.tt-link-btn {
  display: inline-flex;
  align-items: center;
  min-height: 40px;
  padding: 6px 12px;
  border: 1px solid #dbeafe;
  border-radius: 10px;
  background: #eff6ff;
  color: #1e3a8a;
  font-weight: 650;
  text-decoration: none;
}

.tt-card {
  display: grid;
  gap: 12px;
  padding: 16px;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 16px;
}

.tt-balance-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 12px;
}

.tt-balance-grid > div {
  display: grid;
  gap: 4px;
}

.tt-label {
  font-size: 13px;
  color: #64748b;
}

.tt-balance-value {
  font-size: 24px;
  color: #0f172a;
}

.tt-rate-value {
  font-size: 18px;
  color: #0f172a;
}

.tt-muted {
  font-size: 13px;
  color: #64748b;
}

.tt-help {
  margin: 0;
  padding: 10px 12px;
  border-radius: 10px;
  background: #f8fafc;
  color: #475569;
  font-size: 14px;
}

.tt-topup-form {
  display: grid;
  gap: 12px;
  max-width: 360px;
}

.tt-pending-box {
  display: grid;
  gap: 8px;
  padding: 12px;
  border: 1px solid #fde68a;
  border-radius: 12px;
  background: #fffbeb;
}

.tt-pending-box__title {
  margin: 0;
}

.tt-pending-box__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.tt-btn-success {
  color: #166534 !important;
  background: #dcfce7 !important;
  border-color: #bbf7d0 !important;
}

.tt-btn-warn {
  color: #991b1b !important;
  background: #fee2e2 !important;
  border-color: #fecaca !important;
}

.tt-action-msg {
  margin: 0;
  color: #166534;
  font-weight: 600;
}

.tt-action-err {
  margin: 0;
  color: #b91c1c;
  font-weight: 600;
}

.tt-tx-list {
  display: grid;
  gap: 10px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.tt-tx-item {
  display: grid;
  gap: 6px;
  padding: 12px;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  background: #f8fafc;
}

.tt-tx-item__top,
.tt-tx-item__bottom {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.tt-tx-item__mid {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 8px;
}

.tt-tx-amount {
  font-weight: 700;
}

.tt-tx-desc {
  margin: 0;
  font-size: 13px;
  color: #475569;
}

.tt-badge {
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
}

.tt-badge--completed {
  color: #166534;
  background: #dcfce7;
}

.tt-badge--pending {
  color: #854d0e;
  background: #fef3c7;
}

.tt-badge--failed,
.tt-badge--cancelled {
  color: #991b1b;
  background: #fee2e2;
}

.tt-badge--refunded {
  color: #1e3a8a;
  background: #dbeafe;
}

.tt-btn-refund {
  min-height: 32px !important;
  padding: 4px 10px !important;
  font-size: 13px;
}
</style>
