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
import FormField from './FormField.vue'
import { usePhotoUploadField } from './usePhotoUploadField'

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
const { inputRef, reset, clear, onChange } = usePhotoUploadField(emit)

defineExpose({ reset })
</script>

<style scoped src="./PhotoUploadField.css"></style>
