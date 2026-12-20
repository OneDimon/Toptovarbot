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
          <p class="tt-muted">
            Доступ на 30 дней по тарифу вашего ранга ({{ status.rank }}). Потраченные коины засчитываются в ЛО текущего месяца.
          </p>
          <button
            type="button"
            :disabled="buying"
            @click="buyPlan('month', status.month_price)"
          >
            {{
              buyingPlan === 'month'
                ? 'Оформляем...'
                : status.active
                  ? `Добрать ЛО / Продлить подписку за ${status.month_price} коинов`
                  : `Купить за ${status.month_price} коинов`
            }}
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
import LoadingState from '../../shared/ui/LoadingState.vue'
import ErrorState from '../../shared/ui/ErrorState.vue'
import { useSubscription } from './useSubscription'

const {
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
} = useSubscription()
</script>

<style scoped src="./SubscriptionView.css"></style>
