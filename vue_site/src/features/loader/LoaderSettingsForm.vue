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
import { computed, reactive, ref } from 'vue'
import { LOCATION_PRESETS, getLocationBranch, resolveLocationPreset } from '../../shared/locationBranches'
import { saveLoaderSettings } from '../../shared/roleSettings'

const props = defineProps({
  initialLocation: { type: Object, default: null }
})
const emit = defineEmits(['saved'])

const selectedPreset = ref('р-к Садовод')
const customPlaceName = ref('')
const branch = computed(() => getLocationBranch(selectedPreset.value))

const draft = reactive({
  sector: '',
  building: '',
  floar: '',
  address: ''
})
const linesInput = ref('')
const saving = ref(false)
const saveError = ref('')
const saved = ref(false)

function showLocation(location) {
  const rawName = location?.name_of_place || ''
  const preset = resolveLocationPreset(rawName)
  selectedPreset.value = preset
  customPlaceName.value = preset === 'Свой вариант' && rawName !== 'Свой вариант' ? rawName : ''
  draft.sector = location?.sector || ''
  draft.building = location?.building || ''
  draft.floar = location?.floar || ''
  draft.address = location?.address || ''
  linesInput.value = location?.lines?.join(', ') || ''
}

function onPresetChange() {
  if (branch.value === 'sadovod') {
    draft.address = ''
  } else if (branch.value === 'building') {
    draft.sector = ''
    draft.address = ''
  } else {
    draft.sector = ''
    draft.building = ''
    draft.floar = ''
    linesInput.value = ''
  }
}

async function save() {
  if (saving.value) return
  saveError.value = ''
  saved.value = false

  const isMarket = branch.value === 'sadovod' || branch.value === 'building'
  const lines = isMarket
    ? [...new Set(linesInput.value.split(',').map(line => line.trim()).filter(Boolean))]
    : []
  if (isMarket && (!lines.length || lines.some(line => !/^\d+$/.test(line)))) {
    saveError.value = 'Рабочие ряды указываются целыми неотрицательными числами.'
    return
  }

  const nameOfPlace =
    selectedPreset.value === 'Свой вариант'
      ? (customPlaceName.value || 'Свой вариант')
      : selectedPreset.value

  const payload = {
    name_of_place: nameOfPlace,
    sector: branch.value === 'sadovod' ? draft.sector : null,
    building: isMarket ? (draft.building || null) : null,
    floar: isMarket ? draft.floar : null,
    address: branch.value === 'custom' ? draft.address : null,
    lines
  }

  saving.value = true
  try {
    const updated = await saveLoaderSettings(payload)
    showLocation(updated.loader.location)
    saved.value = true
    emit('saved')
  } catch (error) {
    saveError.value = error.normalized?.message || 'Не удалось сохранить локацию грузчика'
  } finally {
    saving.value = false
  }
}

showLocation(props.initialLocation)
</script>

<style scoped>
.required-legend {
  margin: 0 0 12px;
  font-size: 13px;
  color: #475569;
}

.required-mark {
  color: #dc2626;
  font-weight: 700;
}

.loader-form__fields {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 210px), 1fr));
  gap: 12px;
}

.loader-form__field {
  display: grid;
  align-content: start;
  gap: 6px;
  font-size: 14px;
  font-weight: 600;
}

input, select {
  width: 100%;
  min-width: 0;
  border: 1px solid #cbd5e1;
  border-radius: 10px;
  padding: 10px 12px;
  color: inherit;
  font: inherit;
  font-weight: 400;
  background: #fff;
}

select {
  appearance: none;
  -webkit-appearance: none;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%23475569' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='6 9 12 15 18 9'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 12px center;
  background-size: 16px;
  padding-right: 36px;
  cursor: pointer;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}

select:hover:not(:disabled) {
  border-color: #94a3b8;
}

select:focus {
  outline: none;
  border-color: #2563eb;
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.14);
}

small {
  color: #475569;
  font-weight: 400;
}

button {
  margin-top: 16px;
  padding: 10px 16px;
  border: 0;
  border-radius: 10px;
  background: #2563eb;
  color: #fff;
  font: inherit;
  font-weight: 600;
  cursor: pointer;
}

button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.loader-form__error { color: #b91c1c; }
.loader-form__saved { color: #065f46; }
</style>
