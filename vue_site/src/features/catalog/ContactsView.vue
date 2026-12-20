<template>
  <section class="contacts-view">
    <h1>Контакты продавцов</h1>
    <p v-if="category">Категория: {{ category }}</p>
    <p v-if="loading">Загрузка...</p>
    <p v-else-if="error" class="contacts-view__error">{{ error }}</p>
    <p v-else-if="!sellers.length">Продавцы по данной ссылке не найдены.</p>

    <ul v-else class="contacts-view__list">
      <li v-for="seller in sellers" :key="seller.user_id">
        <strong>{{ seller.name || `Продавец #${seller.user_id}` }}</strong>
        <span v-if="seller.contact"> — {{ seller.contact }}</span>
        <span v-if="seller.location"> ({{ seller.location }})</span>
      </li>
    </ul>
  </section>
</template>

<script setup>
import { useContactsView } from './useContactsView';

const { category, sellers, loading, error } = useContactsView();
</script>
