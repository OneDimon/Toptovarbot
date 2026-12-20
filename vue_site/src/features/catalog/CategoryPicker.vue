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
/* eslint-env vue/setup-compiler-macros */
import { useCategoryPicker } from './useCategoryPicker'

const props = defineProps({ id: { type: String, required: true }, disabled: Boolean, allowParent: Boolean })
const emit = defineEmits(['select'])

const {
  query,
  categories,
  menuOpen,
  active,
  suggesting,
  categoryError,
  listId,
  optionId,
  categoryLabel,
  closeSuggestions,
  closeIfOutside,
  editQuery,
  openSuggestions,
  moveSelection,
  submitSearch,
  selectCategory,
  handleEnter,
  reset
} = useCategoryPicker(props, emit)

defineExpose({ submitSearch, query, reset })
</script>

<style scoped src="./CategoryPicker.css"></style>
