<template>
  <section class="tt-card">
    <h2>Тестовое пополнение (заглушка)</h2>
    <form class="tt-topup-form" @submit.prevent="$emit('submit')">
      <FormField
        label="Сумма пополнения (коинов)"
        required
        :hint="rubPreviewHint"
      >
        <input
          v-model.number="topupAmountModel"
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
          @click="$emit('simulate', pendingPayment.payment_id, 'completed')"
        >
          Подтвердить (успех)
        </button>
        <button
          type="button"
          class="tt-btn-warn"
          :disabled="simulating"
          @click="$emit('simulate', pendingPayment.payment_id, 'failed')"
        >
          Имитировать отказ
        </button>
        <button
          type="button"
          :disabled="simulating"
          @click="$emit('simulate', pendingPayment.payment_id, 'cancelled')"
        >
          Отменить
        </button>
      </div>
    </div>

    <p v-if="actionMessage" class="tt-action-msg">{{ actionMessage }}</p>
    <p v-if="actionError" class="tt-action-err">{{ actionError }}</p>
  </section>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
import { computed } from 'vue'
import FormField from '../../shared/ui/FormField.vue'

const props = defineProps({
  topupAmount: { type: [Number, String], default: 40 },
  rubPreviewHint: { type: String, default: '' },
  submitting: { type: Boolean, default: false },
  simulating: { type: Boolean, default: false },
  pendingPayment: { type: Object, default: null },
  actionMessage: { type: String, default: '' },
  actionError: { type: String, default: '' }
})

const emit = defineEmits(['update:topupAmount', 'submit', 'simulate'])

const topupAmountModel = computed({
  get: () => props.topupAmount,
  set: (value) => emit('update:topupAmount', value)
})
</script>

<style scoped src="./WalletTopupCard.css"></style>
