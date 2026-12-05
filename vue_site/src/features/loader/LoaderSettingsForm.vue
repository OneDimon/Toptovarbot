<template>
  <form class="loader-form" @submit.prevent="save">
    <div class="loader-form__fields">
      <label v-for="field in fields" :key="field.id" class="loader-form__field">
        {{ field.label }}
        <input v-model.trim="draft[field.id]" type="text" maxlength="50" :disabled="saving" />
      </label>
      <div class="loader-form__field">
        <label for="loader-lines">Рабочие ряды</label>
        <input id="loader-lines" v-model="linesInput" type="text" aria-describedby="loader-lines-help" :disabled="saving" />
        <small id="loader-lines-help">Введите номера через запятую, например 1, 4, 8.</small>
      </div>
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
import { reactive, ref } from 'vue'
import { saveLoaderSettings } from '../../shared/roleSettings'

const props = defineProps({
  initialLocation: { type: Object, default: null }
})
const emit = defineEmits(['saved'])

const fields = [
  { id: 'name_of_place', label: 'Рынок или место работы' },
  { id: 'address', label: 'Адрес' },
  { id: 'sector', label: 'Сектор' },
  { id: 'building', label: 'Здание' },
  { id: 'floar', label: 'Этаж' }
]
const draft = reactive({})
const linesInput = ref('')
const saving = ref(false)
const saveError = ref('')
const saved = ref(false)

function showLocation(location) {
  for (const { id } of fields) draft[id] = location?.[id] || ''
  linesInput.value = location?.lines?.join(', ') || ''
}

async function save() {
  if (saving.value) return
  saveError.value = ''
  saved.value = false
  const lines = [...new Set(linesInput.value.split(',').map(line => line.trim()).filter(Boolean))]
  if (lines.some(line => !/^\d+$/.test(line))) {
    saveError.value = 'Рабочие ряды указываются целыми неотрицательными числами.'
    return
  }
  saving.value = true
  try {
    const updated = await saveLoaderSettings({ ...draft, lines })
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

input {
  width: 100%;
  min-width: 0;
  border: 1px solid #cbd5e1;
  border-radius: 10px;
  padding: 10px 12px;
  color: inherit;
  font: inherit;
  font-weight: 400;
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
