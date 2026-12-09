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
import { onMounted, ref } from 'vue';
import { useRoute } from 'vue-router';
import { apiClient, normalizeApiError } from '../../shared/api/client';

const route = useRoute();
const category = ref('');
const sellers = ref([]);
const loading = ref(false);
const error = ref('');

onMounted(async () => {
  const link = String(route.query.link || '').trim();
  if (!link) {
    return;
  }
  loading.value = true;
  error.value = '';
  try {
    const { data } = await apiClient.get('/api/v1/catalog/contacts', { params: { link } });
    category.value = data.category || '';
    sellers.value = data.sellers || [];
  } catch (err) {
    error.value = normalizeApiError(err).message || 'Не удалось загрузить контакты';
  } finally {
    loading.value = false;
  }
});
</script>
