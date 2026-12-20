<template>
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
            v-if="stubEnabled && tx.type === 'topup_stub' && tx.status === 'completed' && tx.payment_id"
            type="button"
            class="tt-btn-refund"
            :disabled="simulating"
            @click="$emit('refund', tx.payment_id)"
          >
            Вернуть (refund)
          </button>
        </div>
      </li>
    </ul>
  </section>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
import EmptyState from '../../shared/ui/EmptyState.vue'

defineProps({
  transactions: { type: Array, default: () => [] },
  stubEnabled: { type: Boolean, default: false },
  simulating: { type: Boolean, default: false },
  formatType: { type: Function, required: true },
  formatStatus: { type: Function, required: true },
  formatDate: { type: Function, required: true }
})

defineEmits(['refund'])
</script>

<style scoped src="./WalletTransactionsCard.css"></style>
