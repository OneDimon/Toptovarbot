<template>
  <section class="loader-deliveries">
    <h1>Заявки грузчика</h1>

    <div class="tabs">
      <button type="button" :class="{ active: tab === 'open' }" @click="switchTab('open')">
        Очередь заявок
      </button>
      <button type="button" :class="{ active: tab === 'mine' }" @click="switchTab('mine')">
        Мои заказы
      </button>
    </div>

    <p v-if="actionError" role="alert">{{ actionError }}</p>
    <p v-if="actionSuccess" role="status">{{ actionSuccess }}</p>

    <template v-if="tab === 'open'">
      <label class="filter-toggle">
        <input v-model="onlyMatching" type="checkbox" @change="loadOpen">
        Только мои ряды
      </label>

      <LoadingState v-if="loading" message="Загружаем очередь заявок" />
      <div v-else-if="subscriptionBlocked" role="alert">
        <p>Требуется активная подписка грузчика.</p>
      </div>
      <ErrorState v-else-if="loadError" :message="loadError" @retry="loadOpen" />
      <EmptyState v-else-if="!openOrders.length" message="Открытых заявок пока нет." />
      <ul v-else>
        <li v-for="order in openOrders" :key="order.id">
          <strong>Заявка №{{ order.id }}</strong>
          <span v-if="order.matches_location"> · Подходит по вашим рядам</span>
          <p>{{ order.description }}</p>
          <p>{{ order.address_from }} → {{ order.address_to }}</p>
          <button :disabled="busyId === order.id" @click="takeOrder(order.id)">
            Взять заказ
          </button>
        </li>
      </ul>
    </template>

    <template v-else>
      <LoadingState v-if="loading" message="Загружаем ваши заказы" />
      <ErrorState v-else-if="loadError" :message="loadError" @retry="loadMine" />
      <EmptyState v-else-if="!myOrders.length" message="У вас пока нет взятых заказов." />
      <ul v-else>
        <li v-for="order in myOrders" :key="order.id">
          <strong>Заявка №{{ order.id }}</strong> · {{ statuses[order.status] || order.status }}
          <p>{{ order.description }}</p>
          <p>{{ order.address_from }} → {{ order.address_to }}</p>

          <button
            v-if="order.status === 'taken'"
            :disabled="busyId === order.id"
            @click="startOrder(order.id)"
          >
            Начать отгрузку
          </button>

          <form
            v-else-if="order.status === 'in_progress'"
            class="complete-form"
            @submit.prevent="completeOrder(order.id)"
          >
            <PhotoUploadField
              label="Фото подтверждения"
              required
              :disabled="busyId === order.id"
              :preview-url="getForm(order.id).previewUrl"
              :error="getForm(order.id).photoError"
              @select="pickPhoto(order.id, $event)"
              @clear="clearPhoto(order.id)"
              @error="getForm(order.id).photoError = $event"
            />
            <FormField label="Комментарий" optional-hint="необязательно">
              <input v-model.trim="getForm(order.id).comment_done" maxlength="2000" :disabled="busyId === order.id">
            </FormField>
            <button type="submit" :disabled="busyId === order.id">
              Завершить отгрузку
            </button>
          </form>

          <template v-else-if="order.status === 'done'">
            <router-link :to="`/users/${order.buyer_id}`">Профиль покупателя</router-link>
            <LeaveReviewForm interaction-type="loader_rates_buyer" :interaction-ref="order.id" />
          </template>
        </li>
      </ul>
    </template>
  </section>
</template>

<script setup>
import EmptyState from '../../shared/ui/EmptyState.vue'
import ErrorState from '../../shared/ui/ErrorState.vue'
import FormField from '../../shared/ui/FormField.vue'
import LoadingState from '../../shared/ui/LoadingState.vue'
import PhotoUploadField from '../../shared/ui/PhotoUploadField.vue'
import LeaveReviewForm from '../reviews/LeaveReviewForm.vue'
import { useLoaderDeliveries } from './useLoaderDeliveries'

const {
  statuses,
  tab,
  onlyMatching,
  openOrders,
  myOrders,
  loading,
  loadError,
  subscriptionBlocked,
  actionError,
  actionSuccess,
  busyId,
  getForm,
  pickPhoto,
  clearPhoto,
  loadOpen,
  loadMine,
  switchTab,
  takeOrder,
  startOrder,
  completeOrder
} = useLoaderDeliveries()
</script>
