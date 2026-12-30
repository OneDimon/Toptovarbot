<template>
  <section class="price-list">
    <h1>Мой прайс-лист</h1>
    <label>Поиск по названию <input v-model.trim="query" type="search" maxlength="100" /></label>
    <p v-if="loading" role="status">Загружаем товары…</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="notice" role="status">{{ notice }}</p>
    <p v-if="!loading && !items.length">Товары не найдены.</p>
    <ul v-else class="price-list__items">
      <li v-for="item in items" :key="item.id">
        <h2>{{ item.name }}</h2>
        <p>{{ item.available ? 'В продаже' : 'Нет в продаже' }}</p>
        <p>Публикация: {{ item.publication_status }}</p>
        <label>Цена, ₽ <input v-model="edits[item.id].price" type="number" min="0" step="1" :disabled="savingId !== null" /></label>
        <label>Количество <input v-model="edits[item.id].quantity" type="number" min="0" step="1" :disabled="savingId !== null" /></label>
        <button v-if="item.available" type="button" :disabled="savingId !== null" @click="setAvailability(item, false)">Снять с продажи</button>
        <button v-else type="button" :disabled="savingId !== null" @click="setAvailability(item, true, true)">Активировать и опубликовать</button>
      </li>
    </ul>
  </section>
</template>

<script setup>
import { useSellerPriceList } from './useSellerPriceList'
const { query, items, loading, savingId, error, notice, edits, setAvailability } = useSellerPriceList()
</script>

<style scoped src="./SellerPriceListView.css"></style>
