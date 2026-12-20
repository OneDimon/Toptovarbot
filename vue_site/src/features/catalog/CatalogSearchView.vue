<template>
  <section class="catalog-search">
    <h1>Поиск продавцов</h1>
    <div class="catalog-search__panel">
      <form class="catalog-search__form" @submit.prevent="picker?.submitSearch()">
        <CategoryPicker id="catalog-category" ref="picker" allow-parent @select="onCategory" />
        <button type="submit" class="catalog-search__submit" :disabled="!picker?.query?.trim()">Искать</button>
      </form>
    </div>

    <div v-if="selectedCategory" class="catalog-search__panel catalog-search__results">
      <h2>Продавцы</h2>
      <p class="catalog-search__path">{{ categoryLabel(selectedCategory) }}</p>
      <p v-if="loading" role="status">Ищем продавцов…</p>
      <p v-else-if="error" role="alert">{{ error }}</p>
      <p v-else-if="!sellers.length">Продавцы в этой категории не найдены.</p>
      <ul v-else class="catalog-search__seller-list">
        <li v-for="seller in sellers" :key="seller.user_id" class="catalog-search__seller">
          <strong>{{ seller.name || `Продавец #${seller.user_id}` }}</strong>
          <span v-if="seller.contact">{{ seller.contact }}</span>
          <span v-if="seller.location">{{ seller.location }}</span>
          <div v-if="seller.matched_categories?.length" class="catalog-search__seller-categories">
            <span>Категории в выдаче</span>
            <ul>
              <li v-for="category in seller.matched_categories" :key="categoryLabel(category)">
                {{ categoryLabel(category) }}
              </li>
            </ul>
          </div>
        </li>
      </ul>
    </div>
  </section>
</template>

<script setup>
import CategoryPicker from './CategoryPicker.vue'
import { useCatalogSearch } from './useCatalogSearch'

const {
  picker,
  selectedCategory,
  sellers,
  loading,
  error,
  categoryLabel,
  onCategory
} = useCatalogSearch()
</script>

<style scoped src="./CatalogSearchView.css"></style>
