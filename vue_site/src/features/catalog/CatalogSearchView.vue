<template>
  <section class="catalog-search">
    <h1>Поиск продавцов</h1>
    <div class="catalog-search__panel">
      <form class="catalog-search__form" @submit.prevent="submitSearch">
        <div class="catalog-search__field" @focusout="closeIfOutside">
          <label for="catalog-category">Категория товара</label>
          <input
            id="catalog-category"
            :value="query"
            type="search"
            role="combobox"
            autocomplete="off"
            maxlength="200"
            placeholder="Введите название категории"
            aria-autocomplete="list"
            :aria-expanded="menuOpen"
            :aria-controls="menuOpen ? 'catalog-category-options' : undefined"
            :aria-activedescendant="active >= 0 ? optionId(active) : undefined"
            @input="changeQuery($event.target.value)"
            @focus="openSuggestions"
            @keydown.down.prevent="moveSelection(1)"
            @keydown.up.prevent="moveSelection(-1)"
            @keydown.esc.prevent.stop="closeSuggestions"
          />
          <div v-if="menuOpen" class="catalog-search__menu">
            <ul id="catalog-category-options" role="listbox" aria-label="Категории товаров">
              <li
                v-for="(category, index) in categories"
                :id="optionId(index)"
                :key="category.hash"
                role="option"
                :aria-selected="index === active"
                @mousedown.prevent
                @click="selectCategory(category)"
              >
                {{ categoryLabel(category) }}
              </li>
            </ul>
            <p v-if="suggesting" role="status">Ищем категории…</p>
            <p v-else-if="categoryError" role="alert">{{ categoryError }}</p>
            <p v-else-if="!categories.length" role="status">Категории не найдены.</p>
          </div>
        </div>
        <button type="submit" class="catalog-search__submit" :disabled="!query.trim()">Искать</button>
      </form>
    </div>

    <div v-if="selectedCategory" class="catalog-search__panel catalog-search__results">
      <h2>Продавцы</h2>
      <p class="catalog-search__path">{{ categoryLabel(selectedCategory) }}</p>
      <p v-if="loading" role="status">Ищем продавцов…</p>
      <p v-else-if="error" role="alert">{{ error }}</p>
      <p v-else-if="!sellers.length">Продавцы в этой категории не найдены.</p>
      <ul v-else class="catalog-search__seller-list">
        <li v-for="seller in sellers" :key="seller.user_id">
          <strong>{{ seller.name || `Продавец #${seller.user_id}` }}</strong>
          <span v-if="seller.contact">{{ seller.contact }}</span>
          <span v-if="seller.location">{{ seller.location }}</span>
        </li>
      </ul>
    </div>
  </section>
</template>

<script setup>
import { nextTick, onBeforeUnmount, ref } from 'vue'
import { apiClient, normalizeApiError } from '../../shared/api/client'

const query = ref('')
const categories = ref([])
const selectedCategory = ref(null)
const sellers = ref([])
const menuOpen = ref(false)
const active = ref(-1)
const suggesting = ref(false)
const categoryError = ref('')
const loading = ref(false)
const error = ref('')
let timer
let categoryRequest
let sellerRequest

const optionId = index => `catalog-category-option-${index}`
const categoryLabel = category =>
  [category.category_one, category.category_two, category.category_three].filter(Boolean).join(' → ')

function closeSuggestions() {
  clearTimeout(timer)
  categoryRequest?.abort()
  categoryRequest = undefined
  menuOpen.value = false
  suggesting.value = false
  active.value = -1
}

function closeIfOutside(event) {
  if (!event.currentTarget.contains(event.relatedTarget)) closeSuggestions()
}

function changeQuery(value) {
  query.value = value
  closeSuggestions()
  categories.value = []
  categoryError.value = ''
  if (!value.trim()) return
  menuOpen.value = true
  suggesting.value = true
  timer = setTimeout(searchCategories, 220)
}

function openSuggestions() {
  if (query.value.trim() && !menuOpen.value) changeQuery(query.value)
}

async function searchCategories() {
  clearTimeout(timer)
  const term = query.value.trim()
  if (!term) return
  categoryRequest?.abort()
  const request = new AbortController()
  categoryRequest = request
  menuOpen.value = true
  suggesting.value = true
  categoryError.value = ''
  try {
    const { data } = await apiClient.get('/api/v1/catalog/categories/search', {
      params: { q: term, limit: 12 },
      signal: request.signal
    })
    if (!request.signal.aborted) {
      categories.value = data.items || []
      active.value = -1
    }
  } catch (failure) {
    if (!request.signal.aborted) categoryError.value = normalizeApiError(failure).message
  } finally {
    if (!request.signal.aborted) suggesting.value = false
  }
}

function moveSelection(direction) {
  if (!menuOpen.value) {
    openSuggestions()
    return
  }
  const count = categories.value.length
  if (!count) return
  active.value = active.value < 0 && direction < 0 ? count - 1 : (active.value + direction + count) % count
  nextTick(() => document.getElementById(optionId(active.value))?.scrollIntoView({ block: 'nearest' }))
}

function submitSearch() {
  const match = menuOpen.value && categories.value[active.value]
  if (match) selectCategory(match)
  else searchCategories()
}

async function selectCategory(category) {
  closeSuggestions()
  query.value = category.category_three || category.category_two || category.category_one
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
  closeSuggestions()
  sellerRequest?.abort()
})
</script>

<style scoped>
.catalog-search { max-width: 760px; padding-top: clamp(.5rem, 3vw, 2rem); }
.catalog-search h1 { margin: 0 0 1.25rem; font-size: clamp(1.7rem, 4vw, 2.45rem); letter-spacing: -.035em; }
.catalog-search__panel { padding: clamp(1rem, 3vw, 1.5rem); background: #fff; border: 1px solid #dfe7f1; border-radius: 16px; }
.catalog-search__form { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: end; gap: .75rem; }
.catalog-search__field { position: relative; min-width: 0; }
.catalog-search label { display: block; margin-bottom: .45rem; color: #334155; font-weight: 650; }
.catalog-search input { width: 100%; }
.catalog-search__submit { min-width: 104px; }
.catalog-search__menu { position: absolute; z-index: 4; inset: calc(100% + 6px) 0 auto; max-height: 16rem; overflow: auto; overscroll-behavior: contain; background: #fff; border: 1px solid #dbe5f1; border-radius: 12px; box-shadow: 0 10px 24px #1725541a; }
.catalog-search__menu ul, .catalog-search__seller-list { list-style: none; padding: 0; margin: 0; }
.catalog-search__menu li { padding: .7rem .85rem; cursor: pointer; overflow-wrap: anywhere; }
.catalog-search__menu li + li { border-top: 1px solid #edf2f7; }
.catalog-search__menu li:hover, .catalog-search__menu li[aria-selected="true"] { background: #eff6ff; color: #1d4ed8; }
.catalog-search__menu p { margin: 0; padding: .8rem; }
.catalog-search__results { margin-top: 1rem; }
.catalog-search__results h2 { margin: 0; font-size: 1.25rem; }
.catalog-search__path { color: #475569; }
.catalog-search__seller-list li { display: grid; gap: .3rem; padding: .8rem 0; border-top: 1px solid #e2e8f0; overflow-wrap: anywhere; }

@media (max-width: 480px) {
  .catalog-search__form { grid-template-columns: minmax(0, 1fr); }
  .catalog-search__submit { width: 100%; }
}
</style>
