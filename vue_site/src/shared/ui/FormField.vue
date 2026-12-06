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

<style scoped>
.tt-field {
  display: grid;
  align-content: start;
  gap: 6px;
}

.tt-field__label {
  display: inline-flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 4px;
  font-size: 14px;
  font-weight: 600;
  color: #0f172a;
}

.tt-field__required {
  color: #dc2626;
  font-weight: 700;
}

.tt-field__optional {
  font-weight: 400;
  color: #64748b;
}

.tt-field__hint {
  font-size: 12px;
  color: #475569;
  font-weight: 400;
}

.tt-field :deep(input:not([type="file"]):not([type="checkbox"])),
.tt-field :deep(textarea),
.tt-field :deep(select) {
  width: 100%;
  min-width: 0;
  border: 1px solid #cbd5e1;
  border-radius: 10px;
  padding: 10px 12px;
  color: inherit;
  font: inherit;
  font-weight: 400;
  background-color: #fff;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}

.tt-field :deep(select) {
  appearance: none;
  -webkit-appearance: none;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%23475569' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='6 9 12 15 18 9'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 12px center;
  background-size: 16px;
  padding-right: 36px;
  cursor: pointer;
}

.tt-field :deep(select:hover:not(:disabled)) {
  border-color: #94a3b8;
}

.tt-field :deep(input:not([type="file"]):not([type="checkbox"]):focus),
.tt-field :deep(textarea:focus),
.tt-field :deep(select:focus) {
  outline: none;
  border-color: #2563eb;
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.14);
}
</style>
