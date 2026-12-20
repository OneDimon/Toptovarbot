<template>
  <section class="deliveries">
    <h1>Мои заявки на отгрузку</h1>
    <template v-if="route.params.orderId">
      <RouterLink to="/deliveries">Все заявки</RouterLink>
      <p v-if="loading">Загрузка заявки…</p>
      <p v-else-if="loadError" role="alert">{{ loadError }}</p>
      <article v-else-if="orders[0]">
        <h2>Заявка №{{ orders[0].id }}</h2>
        <p>{{ statuses[orders[0].status] || orders[0].status }}</p>
        <p>{{ orders[0].description }}</p>
        <p>{{ orders[0].address_from }} → {{ orders[0].address_to }}</p>
      </article>
    </template>
    <template v-else>
      <p v-if="error" role="alert">{{ error }}</p>
      <form v-if="draft && !review" class="deliveries__form" @submit.prevent="prepare">
        <p class="required-legend">
          Поля со звёздочкой <span class="required-mark" aria-hidden="true">*</span> обязательны для заполнения.
        </p>
        <FormField label="Описание груза" required>
          <textarea v-model.trim="draft.description" required maxlength="2000" />
        </FormField>
        <FormField label="Откуда забрать" required>
          <input v-model.trim="draft.address_from" required maxlength="500">
        </FormField>
        <FormField label="Куда доставить" required>
          <input v-model.trim="draft.address_to" required maxlength="500">
        </FormField>
        <div class="deliveries__actions">
          <button type="submit">Проверить заявку</button>
          <button type="button" @click="discard">Отменить черновик</button>
        </div>
      </form>
      <div v-else-if="review">
        <h2>Проверьте заявку</h2>
        <p>{{ review.payload.description }}</p>
        <p>Откуда: {{ review.payload.address_from }}</p>
        <p>Куда: {{ review.payload.address_to }}</p>
        <button :disabled="saving" @click="confirmOrder">Подтвердить заявку</button>
        <button :disabled="saving || review.attempted" @click="discard">Отменить черновик</button>
      </div>
      <button v-else @click="draft = emptyDraft()">Новая заявка</button>
      <p v-if="created" role="status">Заявка №{{ created }} создана.</p>
      <p v-if="loading">Загрузка заявок…</p>
      <p v-else-if="loadError" role="alert">
        Не удалось загрузить заявки.
        <button @click="loadOrders">Повторить</button>
      </p>
      <p v-else-if="!orders.length">У вас пока нет заявок на отгрузку.</p>
      <ul v-else>
        <li v-for="order in orders" :key="order.id">
          <RouterLink :to="{ name: 'BuyerDeliveries', params: { orderId: order.id } }">№{{ order.id }}</RouterLink> · {{ statuses[order.status] || order.status }}
          <p>{{ order.description }}</p>
          <p>{{ order.address_from }} → {{ order.address_to }}</p>
          <template v-if="order.status === 'done' && order.loader_id">
            <RouterLink :to="`/users/${order.loader_id}`">Профиль грузчика</RouterLink>
            <LeaveReviewForm interaction-type="delivery_done" :interaction-ref="order.id" />
          </template>
        </li>
      </ul>
    </template>
  </section>
</template>

<script setup>
import FormField from '../../shared/ui/FormField.vue'
import LeaveReviewForm from '../reviews/LeaveReviewForm.vue'
import { useBuyerDeliveries } from './useBuyerDeliveries'

const {
  route,
  statuses,
  emptyDraft,
  draft,
  review,
  orders,
  error,
  loadError,
  loading,
  saving,
  created,
  prepare,
  discard,
  loadOrders,
  confirmOrder
} = useBuyerDeliveries()
</script>

<style scoped src="./BuyerDeliveriesView.css"></style>
