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
import { onBeforeUnmount, ref } from 'vue'
import CategoryPicker from './CategoryPicker.vue'
import { apiClient, normalizeApiError } from '../../shared/api/client'

const picker = ref(null)
const selectedCategory = ref(null)
const sellers = ref([])
const loading = ref(false)
const error = ref('')
let sellerRequest
const categoryLabel = category =>
  [category.category_one, category.category_two, category.category_three].filter(Boolean).join(' → ')

function onCategory(category) {
  if (category) {
    selectCategory(category)
  } else {
    sellerRequest?.abort()
    selectedCategory.value = null
    loading.value = false
  }
}

async function selectCategory(category) {
  selectedCategory.value = category
  sellers.value = []
  error.value = ''
  loading.value = true
  sellerRequest?.abort()
  const request = new AbortController()
  sellerRequest = request
  try {
    const { data } = await apiClient.post('/api/v1/catalog/sellers/search', {
      category_one: category.category_one,
      category_two: category.category_two,
      category_three: category.category_three
    }, { signal: request.signal })
    if (!request.signal.aborted) sellers.value = data.sellers || []
  } catch (failure) {
    if (!request.signal.aborted) error.value = normalizeApiError(failure).message
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
}

onBeforeUnmount(() => {
  sellerRequest?.abort()
})
</script>

<style scoped>
.catalog-search { max-width: 760px; padding-top: clamp(.5rem, 3vw, 2rem); }
.catalog-search h1 { margin: 0 0 1.25rem; font-size: clamp(1.7rem, 4vw, 2.45rem); letter-spacing: -.035em; }
.catalog-search__panel { padding: clamp(1rem, 3vw, 1.5rem); background: #fff; border: 1px solid #dfe7f1; border-radius: 16px; }
.catalog-search__form { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: end; gap: .75rem; }
.catalog-search__submit { min-width: 104px; }
.catalog-search__results { margin-top: 1rem; }
.catalog-search__results h2 { margin: 0; font-size: 1.25rem; }
.catalog-search__path { color: #475569; }
.catalog-search__seller-list { list-style: none; padding: 0; margin: 0; }
.catalog-search__seller { display: grid; gap: .3rem; padding: .8rem 0; border-top: 1px solid #e2e8f0; overflow-wrap: anywhere; }

.catalog-search__seller-categories { margin-top: .35rem; }
.catalog-search__seller-categories > span { color: #475569; font-size: .875rem; font-weight: 650; }
.catalog-search__seller-categories ul { display: flex; flex-wrap: wrap; gap: .35rem; margin: .35rem 0 0; padding: 0; list-style: none; }
.catalog-search__seller-categories li { padding: .3rem .6rem; border-radius: 8px; background: #eff6ff; color: #1e3a8a; font-size: .875rem; max-width: 100%; }

@media (max-width: 480px) {
  .catalog-search__form { grid-template-columns: minmax(0, 1fr); }
  .catalog-search__submit { width: 100%; }
}
</style>
