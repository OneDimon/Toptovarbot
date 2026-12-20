<template>
  <form class="loader-form" @submit.prevent="save">
    <p class="required-legend">
      Поля со звёздочкой <span class="required-mark" aria-hidden="true">*</span> обязательны для заполнения.
    </p>
    <div class="loader-form__fields">
      <label class="loader-form__field">
        <span>Рынок или место работы <span class="required-mark" aria-hidden="true">*</span></span>
        <select v-model="selectedPreset" :disabled="saving" required @change="onPresetChange">
          <option v-for="item in LOCATION_PRESETS" :key="item.value" :value="item.value">
            {{ item.label }}
          </option>
        </select>
      </label>

      <label v-if="selectedPreset === 'Свой вариант'" class="loader-form__field">
        <span>Название места</span>
        <input v-model.trim="customPlaceName" type="text" maxlength="50" placeholder="Например: Склад" :disabled="saving" />
      </label>

      <label v-if="branch === 'sadovod'" class="loader-form__field">
        <span>Сектор <span class="required-mark" aria-hidden="true">*</span></span>
        <input v-model.trim="draft.sector" type="text" maxlength="50" required :disabled="saving" />
      </label>

      <label v-if="branch === 'sadovod' || branch === 'building'" class="loader-form__field">
        <span>
          Здание
          <span v-if="branch === 'building'" class="required-mark" aria-hidden="true">*</span>
        </span>
        <input v-model.trim="draft.building" type="text" maxlength="50" :required="branch === 'building'" :disabled="saving" />
      </label>

      <label v-if="branch === 'sadovod' || branch === 'building'" class="loader-form__field">
        <span>Этаж <span class="required-mark" aria-hidden="true">*</span></span>
        <input v-model.trim="draft.floar" type="text" maxlength="50" required :disabled="saving" />
      </label>

      <div v-if="branch === 'sadovod' || branch === 'building'" class="loader-form__field">
        <label for="loader-lines">
          Рабочие ряды <span class="required-mark" aria-hidden="true">*</span>
        </label>
        <input
          id="loader-lines"
          v-model="linesInput"
          type="text"
          aria-describedby="loader-lines-help"
          required
          :disabled="saving"
        />
        <small id="loader-lines-help">Введите номера через запятую, например 1, 4, 8.</small>
      </div>

      <label v-if="branch === 'custom'" class="loader-form__field">
        <span>Адрес <span class="required-mark" aria-hidden="true">*</span></span>
        <input v-model.trim="draft.address" type="text" maxlength="50" required :disabled="saving" />
      </label>
    </div>

    <button type="submit" :disabled="saving">
      {{ saving ? 'Сохраняем…' : 'Сохранить локацию грузчика' }}
    </button>
    <p v-if="saveError" class="loader-form__error" role="alert">{{ saveError }}</p>
    <p v-if="saved" class="loader-form__saved" role="status">Локация грузчика сохранена</p>
  </form>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
import { useLoaderSettingsForm } from './useLoaderSettingsForm'

const props = defineProps({
  initialLocation: { type: Object, default: null }
})
const emit = defineEmits(['saved'])

const {
  LOCATION_PRESETS,
  selectedPreset,
  customPlaceName,
  branch,
  draft,
  linesInput,
  saving,
  saveError,
  saved,
  onPresetChange,
  save
} = useLoaderSettingsForm(props, emit)
</script>

<style scoped src="./LoaderSettingsForm.css"></style>
