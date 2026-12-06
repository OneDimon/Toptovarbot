<template>
  <section class="tt-subscription" aria-labelledby="sub-title">
    <header class="tt-subscription__header">
      <div>
        <h1 id="sub-title">Подписка</h1>
        <p class="tt-subscription__subtitle">
          Оформление подписки на 1 день или месяц за коины.
        </p>
      </div>
      <router-link to="/" class="tt-link-btn">В кабинет</router-link>
    </header>

    <LoadingState v-if="loading" message="Загружаем статус подписки" />
    <ErrorState v-else-if="error" :message="error" @retry="loadStatus" />

    <template v-else-if="status">
      <section class="tt-card">
        <div class="tt-status-row">
          <span class="tt-badge" :class="status.active ? 'tt-badge--active' : 'tt-badge--idle'">
            {{ status.active ? `Активна до ${formatDate(status.date_end_subscription)}` : 'Подписка не активна' }}
          </span>
          <span class="tt-muted">Ранг: <strong>{{ status.rank }}</strong></span>
        </div>
        <div class="tt-balance-row">
          <span>Баланс: <strong>{{ status.coins_balance }} коинов</strong></span>
          <router-link to="/wallet" class="tt-inline-link">Пополнить кошелёк</router-link>
        </div>
        <p v-if="status.active" class="tt-muted">
          При повторной покупке срок продлевается от текущей даты окончания (оставшееся время сохраняется).
        </p>
      </section>

      <section class="tt-plans-grid">
        <article class="tt-card tt-plan">
          <h2>Подписка на 1 день</h2>
          <p class="tt-plan__price">{{ status.day_price }} коина</p>
          <p class="tt-muted">Доступ к отгрузкам и расширенным возможностям на 24 часа.</p>
          <button
            type="button"
            :disabled="buying"
            @click="buyPlan('day', status.day_price)"
          >
            {{ buyingPlan === 'day' ? 'Оформляем...' : `Купить за ${status.day_price} коина` }}
          </button>
        </article>

        <article class="tt-card tt-plan">
          <h2>Подписка на месяц</h2>
          <p class="tt-plan__price">{{ status.month_price }} коинов</p>
          <p class="tt-muted">Доступ на 30 дней по тарифу вашего ранга ({{ status.rank }}).</p>
          <button
            type="button"
            :disabled="buying"
            @click="buyPlan('month', status.month_price)"
          >
            {{ buyingPlan === 'month' ? 'Оформляем...' : `Купить за ${status.month_price} коинов` }}
          </button>
        </article>
      </section>

      <p v-if="actionMsg" class="tt-msg-ok">{{ actionMsg }}</p>
      <div v-if="actionErr" class="tt-msg-err">
        <p>{{ actionErr }}</p>
        <router-link v-if="needTopup" to="/wallet" class="tt-inline-link">
          Перейти в кошелёк
        </router-link>
      </div>

      <div>
        <router-link to="/" class="tt-link-btn">Продолжить без подписки</router-link>
      </div>
    </template>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { apiClient, generateUuid } from '../../shared/api/client'
import LoadingState from '../../shared/ui/LoadingState.vue'
import ErrorState from '../../shared/ui/ErrorState.vue'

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
</script>

<style scoped>
.tt-subscription {
  display: grid;
  gap: 16px;
}

.tt-subscription__header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.tt-subscription__header h1,
.tt-plan h2 {
  margin: 0;
}

.tt-subscription__subtitle {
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
  gap: 10px;
  padding: 16px;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 16px;
}

.tt-status-row,
.tt-balance-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.tt-badge {
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 13px;
  font-weight: 600;
}

.tt-badge--active {
  color: #166534;
  background: #dcfce7;
}

.tt-badge--idle {
  color: #854d0e;
  background: #fef3c7;
}

.tt-muted {
  margin: 0;
  font-size: 14px;
  color: #64748b;
}

.tt-inline-link {
  color: #1d4ed8;
  font-weight: 600;
  text-decoration: none;
}

.tt-inline-link:hover {
  text-decoration: underline;
}

.tt-plans-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 14px;
}

.tt-plan__price {
  margin: 0;
  font-size: 22px;
  font-weight: 700;
  color: #0f172a;
}

.tt-msg-ok {
  margin: 0;
  color: #166534;
  font-weight: 600;
}

.tt-msg-err {
  display: grid;
  gap: 6px;
  color: #b91c1c;
  font-weight: 600;
}

.tt-msg-err p {
  margin: 0;
}
</style>
