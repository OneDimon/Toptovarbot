<template>
  <div class="seller-requests">
    <h1>Заявки продавца</h1>
    <p v-if="loading">Загрузка...</p>
    <p v-if="error" class="error">{{ error }}</p>
    <div v-for="item in requests" :key="item.assignment_id" class="request-card">
      <h3>{{ item.product_name }}</h3>
      <img v-if="item.photo_url?.startsWith('/api/v1/surveys/photos/')" :src="item.photo_url"
        alt="Фото товара из опроса" loading="lazy" width="160">
      <p>Статус: {{ item.status }}</p>
      <div class="response-controls">
        <select v-model="drafts[item.assignment_id].response_type">
          <option value="in_stock">Есть</option>
          <option value="out_of_stock">Нет</option>
          <option value="similar">Похожий товар</option>
          <option value="waiting">Ожидаю</option>
        </select>
        <template v-if="drafts[item.assignment_id].response_type === 'in_stock'">
          <input v-model.number="drafts[item.assignment_id].price" type="number" placeholder="Цена" />
          <input v-model.number="drafts[item.assignment_id].quantity" type="number" placeholder="Количество" />
          <input v-model="drafts[item.assignment_id].photo_url" type="url" placeholder="Фото URL" />
        </template>
        <template v-else-if="drafts[item.assignment_id].response_type === 'waiting'">
          <select v-model.number="drafts[item.assignment_id].wait_days">
            <option :value="1">1 день</option>
            <option :value="3">3 дня</option>
            <option :value="5">5 дней</option>
            <option :value="7">7 дней</option>
          </select>
        </template>
        <template v-else-if="drafts[item.assignment_id].response_type === 'similar'">
          <input v-model="drafts[item.assignment_id].analog_name" type="text" placeholder="Название аналога" />
          <input v-model.number="drafts[item.assignment_id].analog_price" type="number" placeholder="Цена аналога" />
        </template>
        <button @click="submitResponse(item.assignment_id)">Ответить</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { useSellerRequests } from './useSellerRequests'

const { requests, drafts, loading, error, submitResponse } = useSellerRequests()
</script>
