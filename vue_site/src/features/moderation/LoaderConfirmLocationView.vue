<template>
  <section class="confirm-location">
    <h1>Подтвердить точку продавца</h1>

    <div class="seller-picker">
      <FormField
        label="Продавец (имя, организация или контакт)"
        required
        hint="Начните вводить от 2 символов и выберите продавца из списка"
      >
        <input
          v-model.trim="query"
          type="text"
          maxlength="100"
          autocomplete="off"
          placeholder="Например: Иван, Садовод или @username"
          @input="onQueryInput"
        >
      </FormField>

      <p v-if="searching" class="seller-picker__hint">Ищем продавцов…</p>
      <ul v-else-if="dropdownOpen && sellers.length" class="seller-picker__dropdown" role="listbox">
        <li v-for="s in sellers" :key="s.seller_id">
          <button type="button" @click="selectSeller(s)">
            <strong>{{ s.name || `Продавец #${s.seller_id}` }}</strong>
            <span v-if="s.organization"> · {{ s.organization }}</span>
            <small v-if="s.name_of_place || s.address">
              {{ [s.name_of_place, s.address].filter(Boolean).join(', ') }}
            </small>
          </button>
        </li>
      </ul>
      <p v-else-if="dropdownOpen && query.length >= 2 && !searching" class="seller-picker__hint">
        Продавцы не найдены
      </p>
    </div>

    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="success" class="ok" role="status">{{ success }}</p>

    <form v-if="selected" class="confirm-location__form" @submit.prevent="submitCheck">
      <h2>Проверка: {{ selected.name || `Продавец #${selected.seller_id}` }}</h2>
      <FormField label="Фактический адрес" required>
        <input v-model.trim="textAddress" type="text" required maxlength="2000" :disabled="saving">
      </FormField>
      <PhotoUploadField
        ref="photoRef"
        label="Фото проверки"
        required
        :disabled="saving"
        :preview-url="previewUrl"
        :error="photoError"
        @select="pickPhoto"
        @clear="clearPhoto"
        @error="photoError = $event"
      />
      <FormField label="Комментарий" optional-hint="необязательно">
        <textarea v-model.trim="commentLoader" maxlength="2000" :disabled="saving" />
      </FormField>
      <button type="submit" :disabled="saving">
        {{ saving ? 'Отправляем…' : 'Отправить на модерацию' }}
      </button>
    </form>
  </section>
</template>

<script setup>
import FormField from '../../shared/ui/FormField.vue'
import PhotoUploadField from '../../shared/ui/PhotoUploadField.vue'
import { useLoaderConfirmLocation } from './useLoaderConfirmLocation'

const {
  query,
  searching,
  dropdownOpen,
  sellers,
  selected,
  textAddress,
  commentLoader,
  previewUrl,
  photoError,
  photoRef,
  saving,
  error,
  success,
  onQueryInput,
  selectSeller,
  pickPhoto,
  clearPhoto,
  submitCheck
} = useLoaderConfirmLocation()
</script>

<style scoped src="./LoaderConfirmLocationView.css"></style>
