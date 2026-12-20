<template>
  <div class="card">
    <h2>Локация</h2>
    <form @submit.prevent="$emit('save')">
      <label>
        <span class="field-title">Рынок или место <span class="required-mark" aria-hidden="true">*</span></span>
        <select v-model="selectedPresetModel" :disabled="saving" required @change="$emit('preset-change')">
          <option v-for="item in LOCATION_PRESETS" :key="item.value" :value="item.value">
            {{ item.label }}
          </option>
        </select>
      </label>
      <label v-if="selectedPreset === 'Свой вариант'">
        <span class="field-title">Название места</span>
        <input v-model.trim="customPlaceNameModel" type="text" maxlength="50" placeholder="Например: Склад" :disabled="saving" />
      </label>
      <label v-if="branch === 'sadovod'">
        <span class="field-title">Сектор <span class="required-mark" aria-hidden="true">*</span></span>
        <input v-model.trim="sectorModel" type="text" maxlength="50" required :disabled="saving" />
      </label>
      <label v-if="branch === 'sadovod' || branch === 'building'">
        <span class="field-title">Здание <span v-if="branch === 'building'" class="required-mark" aria-hidden="true">*</span></span>
        <input v-model.trim="buildingModel" type="text" maxlength="50" :required="branch === 'building'" :disabled="saving" />
      </label>
      <label v-if="branch === 'sadovod' || branch === 'building'">
        <span class="field-title">Этаж</span>
        <input v-model.trim="floarModel" type="text" maxlength="50" :disabled="saving" />
      </label>
      <label v-if="branch === 'sadovod' || branch === 'building'">
        <span class="field-title">Ряд <span class="required-mark" aria-hidden="true">*</span></span>
        <input v-model.trim="lineModel" type="text" maxlength="50" :disabled="saving" />
      </label>
      <label v-if="branch === 'sadovod' || branch === 'building'">
        <span class="field-title">Место (если не указан ряд)</span>
        <input v-model.trim="placeModel" type="text" maxlength="50" :disabled="saving" />
      </label>
      <label v-if="branch === 'custom'">
        <span class="field-title">Адрес <span class="required-mark" aria-hidden="true">*</span></span>
        <input v-model.trim="addressModel" type="text" maxlength="50" required :disabled="saving" />
      </label>
      <button type="submit" :disabled="saving">Сохранить локацию</button>
    </form>

    <div class="photo-upload">
      <PhotoUploadField
        label="Фото точки"
        required
        :disabled="saving"
        :error="photoError"
        :uploaded-label="(location.photo_media_id || location.photo) ? 'Фото загружено' : ''"
        @select="$emit('upload-photo', $event)"
        @error="$emit('photo-error', $event)"
      />
      <div v-if="photoPreviewUrl" class="photo-preview">
        <img :src="photoPreviewUrl" alt="Фото торговой точки" />
      </div>
    </div>
  </div>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
import { computed } from 'vue';
import { LOCATION_PRESETS } from '@/shared/locationBranches';
import PhotoUploadField from '@/shared/ui/PhotoUploadField.vue';

const props = defineProps({
  selectedPreset: { type: String, required: true },
  customPlaceName: { type: String, default: '' },
  branch: { type: String, required: true },
  location: { type: Object, required: true },
  localPhotoPreview: { type: String, default: '' },
  photoError: { type: String, default: '' },
  saving: { type: Boolean, default: false },
});

const emit = defineEmits([
  'update:selectedPreset',
  'update:customPlaceName',
  'update-location',
  'preset-change',
  'save',
  'upload-photo',
  'photo-error',
]);

const selectedPresetModel = computed({
  get: () => props.selectedPreset,
  set: (value) => emit('update:selectedPreset', value),
});

const customPlaceNameModel = computed({
  get: () => props.customPlaceName,
  set: (value) => emit('update:customPlaceName', value),
});

function locationFieldModel(field) {
  return computed({
    get: () => props.location[field] || '',
    set: (value) => emit('update-location', { field, value }),
  });
}

const sectorModel = locationFieldModel('sector');
const buildingModel = locationFieldModel('building');
const floarModel = locationFieldModel('floar');
const lineModel = locationFieldModel('line');
const placeModel = locationFieldModel('place');
const addressModel = locationFieldModel('address');

const photoPreviewUrl = computed(() => {
  if (props.localPhotoPreview) return props.localPhotoPreview;
  if (props.location.photo_media_id || props.location.photo) {
    return '/api/v1/seller/location/photo';
  }
  return '';
});
</script>

<style scoped src="./SellerLocationCard.css"></style>
