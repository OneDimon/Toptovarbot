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

      <WalletTopupCard
        v-if="wallet.stub_enabled"
        v-model:topup-amount="topupAmount"
        :rub-preview-hint="rubPreviewHint"
        :submitting="submitting"
        :simulating="simulating"
        :pending-payment="pendingPayment"
        :action-message="actionMessage"
        :action-error="actionError"
        @submit="createStubTopup"
        @simulate="simulateStatus"
      />

      <WalletWithdrawCard
        v-if="wallet.stub_enabled"
        v-model:withdraw-type="withdrawType"
        v-model:withdraw-address="withdrawAddress"
        v-model:withdraw-amount="withdrawAmount"
        :withdraw-address-hint="withdrawAddressHint"
        :withdraw-draft="withdrawDraft"
        :withdrawing="withdrawing"
        :withdraw-msg="withdrawMsg"
        :withdraw-err="withdrawErr"
        :withdrawals="withdrawals"
        :format-status="formatStatus"
        @prepare-draft="prepareWithdrawDraft"
        @submit-withdraw="submitWithdraw"
        @cancel-draft="cancelWithdrawDraft"
      />

      <section v-else class="tt-card">
        <h2>Пополнение</h2>
        <p class="tt-muted">
          Режим оплаты: {{ wallet.payment_mode }}. Тестовая заглушка отключена.
        </p>
      </section>

      <WalletTransactionsCard
        :transactions="transactions"
        :stub-enabled="wallet.stub_enabled"
        :simulating="simulating"
        :format-type="formatType"
        :format-status="formatStatus"
        :format-date="formatDate"
        @refund="simulateStatus($event, 'refunded')"
      />
    </template>
  </section>
</template>

<script setup>
import LoadingState from '../../shared/ui/LoadingState.vue'
import ErrorState from '../../shared/ui/ErrorState.vue'
import WalletTopupCard from './WalletTopupCard.vue'
import WalletWithdrawCard from './WalletWithdrawCard.vue'
import WalletTransactionsCard from './WalletTransactionsCard.vue'
import { useWallet } from './useWallet'

const {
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
} = useWallet()
</script>

<style scoped src="./WalletView.css"></style>
