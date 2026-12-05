<template>
  <div class="category-picker__field" @focusout="closeIfOutside">
    <label :for="id">Категория товара</label>
    <input
      :id="id"
      :value="query"
      type="search"
      role="combobox"
      autocomplete="off"
      maxlength="200"
      placeholder="Введите название категории"
      :disabled="disabled"
      aria-autocomplete="list"
      :aria-expanded="menuOpen"
      :aria-controls="menuOpen ? listId : undefined"
      :aria-activedescendant="active >= 0 ? optionId(active) : undefined"
      @input="editQuery($event.target.value)"
      @focus="openSuggestions"
      @keydown.enter="handleEnter"
      @keydown.down.prevent="moveSelection(1)"
      @keydown.up.prevent="moveSelection(-1)"
      @keydown.esc.prevent.stop="closeSuggestions"
    />
    <div v-if="menuOpen" class="category-picker__menu">
      <ul :id="listId" role="listbox" aria-label="Категории товаров">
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
</template>

<script setup>
/* global defineProps, defineEmits, defineExpose */
import { nextTick, onBeforeUnmount, ref } from 'vue'
import { apiClient, normalizeApiError } from '../../shared/api/client'

const props = defineProps({ id: { type: String, required: true }, disabled: Boolean, allowParent: Boolean })
const emit = defineEmits(['select'])
const query = ref('')
const categories = ref([])
const menuOpen = ref(false)
const active = ref(-1)
const suggesting = ref(false)
const categoryError = ref('')
let timer
let categoryRequest
let lastSelection

const listId = `${props.id}-options`
const optionId = index => `${props.id}-option-${index}`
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
  if (!value.trim() || exactSelection()) return
  menuOpen.value = true
  suggesting.value = true
  timer = setTimeout(searchCategories, 220)
}

function editQuery(value) {
  emit('select', null)
  changeQuery(value)
}

function exactSelection() {
  if (!lastSelection) return null
  const path = query.value.split('→').map(part => part.trim()).filter(Boolean)
  const levels = [lastSelection.category_one, lastSelection.category_two, lastSelection.category_three].filter(Boolean)
  if (!path.length || !path.every((part, index) => part.toLowerCase() === levels[index]?.toLowerCase())) return null
  if (path.length === levels.length) return lastSelection
  if (!props.allowParent) return null
  return { category_one: levels[0], category_two: path.length > 1 ? levels[1] : '', category_three: '' }
}

function openSuggestions() {
  if (query.value.trim() && !menuOpen.value && !exactSelection()) changeQuery(query.value)
}

async function searchCategories() {
  clearTimeout(timer)
  const parts = query.value.split('→').map(part => part.trim())
  const term = parts.at(-1)
  if (!term && parts.length === 1) return
  const params = { q: term, limit: 12 }
  if (parts.length > 1) params.category_one = parts[0]
  if (parts.length > 2) params.category_two = parts[1]
  categoryRequest?.abort()
  const request = new AbortController()
  categoryRequest = request
  menuOpen.value = true
  suggesting.value = true
  categoryError.value = ''
  try {
    const { data } = await apiClient.get('/api/v1/catalog/categories/search', {
      params,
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
  const match = (menuOpen.value && categories.value[active.value]) || exactSelection()
  if (match) selectCategory(match)
  else if (categories.value.length === 1) selectCategory(categories.value[0])
  else searchCategories()
}

function selectCategory(category) {
  closeSuggestions()
  if (category.id) lastSelection = category
  query.value = categoryLabel(category)
  emit('select', category)
}

function handleEnter(event) {
  if (!menuOpen.value) return
  event.preventDefault()
  submitSearch()
}

defineExpose({ submitSearch, query })
onBeforeUnmount(closeSuggestions)
</script>

<style scoped>
.category-picker__field { position: relative; min-width: 0; }
.category-picker__field label { display: block; margin-bottom: .45rem; color: #334155; font-weight: 650; }
.category-picker__field input { width: 100%; }
.category-picker__menu { position: absolute; z-index: 4; inset: calc(100% + 6px) 0 auto; max-height: 16rem; overflow: auto; overscroll-behavior: contain; background: #fff; border: 1px solid #dbe5f1; border-radius: 12px; box-shadow: 0 10px 24px #1725541a; }
.category-picker__menu ul { list-style: none; padding: 0; margin: 0; }
.category-picker__menu li { padding: .7rem .85rem; cursor: pointer; overflow-wrap: anywhere; }
.category-picker__menu li + li { border-top: 1px solid #edf2f7; }
.category-picker__menu li:hover, .category-picker__menu li[aria-selected="true"] { background: #eff6ff; color: #1d4ed8; }
.category-picker__menu p { margin: 0; padding: .8rem; }
</style>
