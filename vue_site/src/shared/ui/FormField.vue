<template>
  <div class="tt-field">
    <label :for="forId || undefined" class="tt-field__label">
      <span>{{ label }}</span>
      <span v-if="required" class="tt-field__required" aria-hidden="true">*</span>
      <small v-if="optionalHint" class="tt-field__optional">{{ optionalHint }}</small>
    </label>
    <slot />
    <small v-if="hint" class="tt-field__hint">{{ hint }}</small>
  </div>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
defineProps({
  label: { type: String, required: true },
  required: { type: Boolean, default: false },
  optionalHint: { type: String, default: '' },
  hint: { type: String, default: '' },
  forId: { type: String, default: '' }
})
</script>

<style scoped src="./FormField.css"></style>
