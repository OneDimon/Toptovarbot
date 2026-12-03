<template>
  <section class="catalog-search">
    <h1>Поиск продавцов по категориям</h1>

    <form class="catalog-search__form" @submit.prevent="searchCategories">
      <input
        v-model="query"
        type="text"
        placeholder="Введите категорию или товар..."
        class="catalog-search__input"
      />
      <button type="submit" :disabled="loading">Искать</button>
    </form>

    <p v-if="error" class="catalog-search__error">{{ error }}</p>

    <ul v-if="categories.length" class="catalog-search__categories">
      <li
        v-for="cat in categories"
        :key="cat.hash"
        class="catalog-search__category-item"
        @click="selectCategory(cat)"
      >
        {{ cat.category_one }} → {{ cat.category_two }} → {{ cat.category_three }}
      </li>
    </ul>

    <div v-if="selectedCategory" class="catalog-search__sellers">
      <h2>
        Продавцы: {{ selectedCategory.category_one }} →
        {{ selectedCategory.category_two }} →
        {{ selectedCategory.category_three }}
      </h2>

      <p v-if="!sellers.length && !loading">Продавцы в этой категории не найдены.</p>

      <ul v-else class="catalog-search__seller-list">
        <li v-for="seller in sellers" :key="seller.user_id">
          <strong>{{ seller.name || `Продавец #${seller.user_id}` }}</strong>
          <span v-if="seller.contact"> — {{ seller.contact }}</span>
          <span v-if="seller.location"> ({{ seller.location }})</span>
        </li>
      </ul>
    </div>
  </section>
</template>

<script setup>
import { ref } from 'vue';

const query = ref('');
const categories = ref([]);
const selectedCategory = ref(null);
const sellers = ref([]);
const loading = ref(false);
const error = ref('');

async function searchCategories() {
  loading.value = true;
  error.value = '';
  try {
    const params = new URLSearchParams({ q: query.value.trim() });
    const res = await fetch(`/api/v1/catalog/categories/search?${params.toString()}`);
    if (!res.ok) {
      throw new Error(`Ошибка поиска категорий (${res.status})`);
    }
    const data = await res.json();
    categories.value = data.items || [];
  } catch (err) {
    error.value = err.message || 'Не удалось выполнить поиск';
  } finally {
    loading.value = false;
  }
}

async function selectCategory(cat) {
  selectedCategory.value = cat;
  loading.value = true;
  error.value = '';
  try {
    const res = await fetch('/api/v1/catalog/sellers/search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        category_one: cat.category_one,
        category_two: cat.category_two,
        category_three: cat.category_three,
      }),
    });
    if (!res.ok) {
      throw new Error(`Ошибка загрузки продавцов (${res.status})`);
    }
    const data = await res.json();
    sellers.value = data.sellers || [];
  } catch (err) {
    error.value = err.message || 'Не удалось загрузить продавцов';
  } finally {
    loading.value = false;
  }
}
</script>
