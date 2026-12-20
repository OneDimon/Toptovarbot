<template>
  <section class="tt-card">
    <h2>Вывод средств (заглушка)</h2>
    <form v-if="!withdrawDraft" class="tt-topup-form" @submit.prevent="$emit('prepare-draft')">
      <FormField label="Способ вывода" required>
        <select v-model="withdrawTypeModel" required>
          <option value="usdt_trc20">USDT TRC20</option>
          <option value="usdt_erc20">USDT ERC20</option>
          <option value="btc">Bitcoin</option>
          <option value="bank_card">Банковская карта РФ</option>
        </select>
      </FormField>
      <FormField label="Реквизиты / адрес" required :hint="withdrawAddressHint">
        <input v-model="withdrawAddressModel" type="text" required />
      </FormField>
      <FormField label="Сумма вывода (коинов)" required hint="Минимум 10 коинов">
        <input v-model.number="withdrawAmountModel" type="number" min="10" max="100000" step="1" required />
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
          @click="$emit('submit-withdraw')"
        >
          {{ withdrawing ? 'Отправляем...' : 'Подтвердить вывод' }}
        </button>
        <button type="button" :disabled="withdrawing" @click="$emit('cancel-draft')">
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
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
import { computed } from 'vue'
import FormField from '../../shared/ui/FormField.vue'

const props = defineProps({
  withdrawType: { type: String, default: 'usdt_trc20' },
  withdrawAddress: { type: String, default: '' },
  withdrawAmount: { type: [Number, String], default: 10 },
  withdrawAddressHint: { type: String, default: '' },
  withdrawDraft: { type: Object, default: null },
  withdrawing: { type: Boolean, default: false },
  withdrawMsg: { type: String, default: '' },
  withdrawErr: { type: String, default: '' },
  withdrawals: { type: Array, default: () => [] },
  formatStatus: { type: Function, required: true }
})

const emit = defineEmits([
  'update:withdrawType',
  'update:withdrawAddress',
  'update:withdrawAmount',
  'prepare-draft',
  'submit-withdraw',
  'cancel-draft'
])

const withdrawTypeModel = computed({
  get: () => props.withdrawType,
  set: (value) => emit('update:withdrawType', value)
})

const withdrawAddressModel = computed({
  get: () => props.withdrawAddress,
  set: (value) => emit('update:withdrawAddress', value)
})

const withdrawAmountModel = computed({
  get: () => props.withdrawAmount,
  set: (value) => emit('update:withdrawAmount', value)
})
</script>

<style scoped src="./WalletWithdrawCard.css"></style>
