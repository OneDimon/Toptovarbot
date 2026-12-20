<template>
  <section class="seller-profile">
    <h1 v-if="!embedded">Профиль продавца</h1>

    <p v-if="loading">Загрузка профиля...</p>
    <p v-if="errorMessage" class="error" role="alert">{{ errorMessage }}</p>
    <p v-if="successMessage" class="success" role="status">{{ successMessage }}</p>

    <div v-if="!loading" class="sections">
      <!-- Организация -->
      <div class="card">
        <h2>Организация</h2>
        <p class="required-legend">
          Поля со звёздочкой <span class="required-mark" aria-hidden="true">*</span> обязательны для заполнения.
        </p>
        <form @submit.prevent="saveOrganization">
          <label>
            <span class="field-title">Название организации <span class="required-mark" aria-hidden="true">*</span></span>
            <input v-model.trim="organization" type="text" maxlength="100" required />
          </label>
          <button type="submit" :disabled="saving">Сохранить организацию</button>
        </form>
      </div>

      <!-- Локация -->
      <SellerLocationCard
        v-model:selected-preset="selectedPreset"
        v-model:custom-place-name="customPlaceName"
        :branch="branch"
        :location="location"
        :local-photo-preview="localPhotoPreview"
        :photo-error="photoError"
        :saving="saving"
        @update-location="updateLocationField"
        @preset-change="onPresetChange"
        @save="saveLocation"
        @upload-photo="uploadPhotoFile"
        @photo-error="setPhotoError"
      />

      <!-- Контакты -->
      <SellerContactsCard
        v-model:new-contact-type="newContact.contacts_type"
        v-model:new-contact-value="newContact.contacts"
        v-model:editing-contact-value="editingContactValue"
        v-model:confirm-delete-id="confirmDeleteId"
        :contacts="contacts"
        :editing-contact-id="editingContactId"
        :saving="saving"
        :label-for-type="labelForType"
        :contact-labels="contactLabels"
        @add-contact="addContact"
        @start-edit="startContactEdit"
        @cancel-edit="cancelContactEdit"
        @save-edit="saveContactEdit"
        @confirm-delete="confirmDeleteContact"
      />
    </div>
  </section>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
import SellerLocationCard from './SellerLocationCard.vue';
import SellerContactsCard from './SellerContactsCard.vue';
import { useSellerProfile } from './useSellerProfile';

const props = defineProps({
  embedded: { type: Boolean, default: false },
  initialProfile: { type: Object, default: null },
});
const emit = defineEmits(['saved']);

const {
  loading,
  saving,
  errorMessage,
  successMessage,
  organization,
  selectedPreset,
  customPlaceName,
  branch,
  location,
  localPhotoPreview,
  photoError,
  contacts,
  newContact,
  editingContactId,
  editingContactValue,
  confirmDeleteId,
  contactLabels,
  onPresetChange,
  updateLocationField,
  setPhotoError,
  labelForType,
  saveOrganization,
  saveLocation,
  uploadPhotoFile,
  addContact,
  startContactEdit,
  cancelContactEdit,
  saveContactEdit,
  confirmDeleteContact,
} = useSellerProfile(props, emit);
</script>

<style scoped src="./SellerProfileView.css"></style>
