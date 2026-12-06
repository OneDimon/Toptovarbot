<template>
  <div class="tt-photo">
    <FormField
      :label="label"
      :required="required"
      :optional-hint="optionalHint"
      hint="JPEG, PNG или WebP, до 10 МБ"
    >
      <input
        ref="inputRef"
        type="file"
        accept="image/jpeg,image/png,image/webp"
        :disabled="disabled"
        class="tt-photo__input"
        @change="onChange"
      />
    </FormField>

    <div v-if="previewUrl" class="tt-photo__preview">
      <img :src="previewUrl" :alt="`Предпросмотр: ${label}`" />
      <button type="button" class="tt-photo__clear" :disabled="disabled" @click="clear">
        Убрать фото
      </button>
    </div>

    <p v-else-if="uploadedLabel" class="tt-photo__status">{{ uploadedLabel }}</p>
    <p v-if="error" class="tt-photo__error" role="alert">{{ error }}</p>
  </div>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
import { ref } from 'vue'
import FormField from './FormField.vue'

defineProps({
  label: { type: String, default: 'Фото' },
  required: { type: Boolean, default: false },
  optionalHint: { type: String, default: '' },
  disabled: { type: Boolean, default: false },
  previewUrl: { type: String, default: '' },
  uploadedLabel: { type: String, default: '' },
  error: { type: String, default: '' }
})

const emit = defineEmits(['select', 'clear', 'error'])
const inputRef = ref(null)

function reset() {
  if (inputRef.value) inputRef.value.value = ''
}

function clear() {
  reset()
  emit('clear')
}

function onChange(event) {
  const file = event.target.files?.[0]
  if (!file) return
  if (file.size > 10 * 1024 * 1024 || !['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
    reset()
    emit('error', 'Выберите фото JPEG, PNG или WebP размером до 10 МБ.')
    return
  }
  emit('select', file)
}

defineExpose({ reset })
</script>

<style scoped>
.tt-photo {
  display: grid;
  gap: 8px;
}

.tt-photo__input {
  width: 100%;
  padding: 8px;
  border: 1px dashed #94a3b8;
  border-radius: 10px;
  font: inherit;
  background: #fff;
}

.tt-photo__input::file-selector-button {
  background: #eff6ff;
  color: #1d4ed8;
  border: 1px solid #bfdbfe;
  border-radius: 8px;
  padding: 8px 14px;
  font: inherit;
  font-weight: 600;
  cursor: pointer;
  margin-right: 12px;
  transition: background-color 0.15s ease;
}

.tt-photo__input::file-selector-button:hover:not(:disabled) {
  background: #dbeafe;
}

.tt-photo__preview {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.tt-photo__preview img {
  max-width: 140px;
  max-height: 140px;
  border-radius: 8px;
  object-fit: cover;
  border: 1px solid #e2e8f0;
}

.tt-photo__clear {
  padding: 6px 12px;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: #fff;
  color: #0f172a;
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}

.tt-photo__status {
  margin: 0;
  font-size: 13px;
  color: #065f46;
}

.tt-photo__error {
  margin: 0;
  font-size: 13px;
  color: #b91c1c;
}
</style>
