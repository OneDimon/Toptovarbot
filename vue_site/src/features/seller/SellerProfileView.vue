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
      <div class="card">
        <h2>Локация</h2>
        <form @submit.prevent="saveLocation">
          <label>
            <span class="field-title">Рынок или место <span class="required-mark" aria-hidden="true">*</span></span>
            <select v-model="selectedPreset" :disabled="saving" required @change="onPresetChange">
              <option v-for="item in LOCATION_PRESETS" :key="item.value" :value="item.value">
                {{ item.label }}
              </option>
            </select>
          </label>
          <label v-if="selectedPreset === 'Свой вариант'">
            <span class="field-title">Название места</span>
            <input v-model.trim="customPlaceName" type="text" maxlength="50" placeholder="Например: Склад" :disabled="saving" />
          </label>
          <label v-if="branch === 'sadovod'">
            <span class="field-title">Сектор <span class="required-mark" aria-hidden="true">*</span></span>
            <input v-model.trim="location.sector" type="text" maxlength="50" required :disabled="saving" />
          </label>
          <label v-if="branch === 'sadovod' || branch === 'building'">
            <span class="field-title">Здание <span v-if="branch === 'building'" class="required-mark" aria-hidden="true">*</span></span>
            <input v-model.trim="location.building" type="text" maxlength="50" :required="branch === 'building'" :disabled="saving" />
          </label>
          <label v-if="branch === 'sadovod' || branch === 'building'">
            <span class="field-title">Этаж</span>
            <input v-model.trim="location.floar" type="text" maxlength="50" :disabled="saving" />
          </label>
          <label v-if="branch === 'sadovod' || branch === 'building'">
            <span class="field-title">Ряд <span class="required-mark" aria-hidden="true">*</span></span>
            <input v-model.trim="location.line" type="text" maxlength="50" :disabled="saving" />
          </label>
          <label v-if="branch === 'sadovod' || branch === 'building'">
            <span class="field-title">Место (если не указан ряд)</span>
            <input v-model.trim="location.place" type="text" maxlength="50" :disabled="saving" />
          </label>
          <label v-if="branch === 'custom'">
            <span class="field-title">Адрес <span class="required-mark" aria-hidden="true">*</span></span>
            <input v-model.trim="location.address" type="text" maxlength="50" required :disabled="saving" />
          </label>
          <button type="submit" :disabled="saving">Сохранить локацию</button>
        </form>

        <div class="photo-upload">
          <PhotoUploadField
            label="Фото точки"
            optional-hint="необязательно"
            :disabled="saving"
            :uploaded-label="(location.photo_media_id || location.photo) ? 'Фото загружено' : ''"
            @select="uploadPhotoFile"
            @error="errorMessage = $event"
          />
        </div>
      </div>

      <!-- Контакты -->
      <div class="card">
        <h2>Контакты</h2>
        <form class="contact-add" @submit.prevent="addContact">
          <select v-model="newContact.contacts_type" aria-label="Тип контакта">
            <option value="telegram">Telegram</option>
            <option value="whatsapp_link">WhatsApp</option>
            <option value="admin_vk_link">ВКонтакте</option>
          </select>
          <input
            v-model.trim="newContact.contacts"
            type="text"
            maxlength="50"
            aria-label="Контакт продавца (обязательно)"
            placeholder="Контакт продавца * (@username, +79991234567 или https://vk.com/...)"
            required
          />
          <button type="submit" :disabled="saving">Добавить</button>
        </form>

        <ul class="contact-list">
          <li v-for="c in contacts" :key="c.id" class="contact-item">
            <template v-if="editingContactId === c.id">
              <span>{{ labelForType(c.contacts_type) }}:</span>
              <input v-model.trim="editingContactValue" type="text" maxlength="50" aria-label="Новое значение контакта" />
              <button type="button" :disabled="saving" @click="saveContactEdit(c.id)">Сохранить</button>
              <button type="button" @click="cancelContactEdit">Отмена</button>
            </template>
            <template v-else-if="confirmDeleteId === c.id">
              <span>Удалить {{ labelForType(c.contacts_type) }} ({{ c.contacts || 'значение не указано' }})?</span>
              <button type="button" :disabled="saving" @click="confirmDeleteContact(c.id)">Да, удалить</button>
              <button type="button" @click="confirmDeleteId = null">Отмена</button>
            </template>
            <template v-else>
              <span>{{ labelForType(c.contacts_type) }}: {{ c.contacts || 'Не указан' }}</span>
              <button v-if="contactLabels.has(c.contacts_type)" type="button" @click="startContactEdit(c)">Редактировать</button>
              <button type="button" @click="confirmDeleteId = c.id">Удалить</button>
            </template>
          </li>
        </ul>
      </div>
    </div>
  </section>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
import { computed, onMounted, reactive, ref } from 'vue';
import { generateUuid } from '@/shared/api/client';
import { LOCATION_PRESETS, getLocationBranch, resolveLocationPreset } from '@/shared/locationBranches';
import PhotoUploadField from '@/shared/ui/PhotoUploadField.vue';

const props = defineProps({
  embedded: { type: Boolean, default: false },
  initialProfile: { type: Object, default: null },
});
const emit = defineEmits(['saved']);

const loading = ref(true);
const saving = ref(false);
const errorMessage = ref('');
const successMessage = ref('');

const organization = ref('');
const selectedPreset = ref('р-к Садовод');
const customPlaceName = ref('');
const branch = computed(() => getLocationBranch(selectedPreset.value));

function onPresetChange() {
  if (branch.value === 'sadovod') {
    location.address = '';
  } else if (branch.value === 'building') {
    location.sector = '';
    location.address = '';
  } else {
    location.sector = '';
    location.building = '';
    location.floar = '';
    location.line = '';
    location.place = '';
  }
}
const location = reactive({
  name_of_place: '',
  sector: '',
  building: '',
  floar: '',
  line: '',
  place: '',
  address: '',
  photo: '',
  photo_media_id: null,
});

const contacts = ref([]);
const newContact = reactive({
  contacts_type: 'telegram',
  contacts: '',
});

const editingContactId = ref(null);
const editingContactValue = ref('');
const confirmDeleteId = ref(null);
let pendingContact = null;

function getCsrfToken() {
  const match = document.cookie.match(/(?:^|; )tt_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : '';
}

const contactLabels = new Map([
  ['telegram', 'Telegram'],
  ['whatsapp_link', 'WhatsApp'],
  ['admin_vk_link', 'ВКонтакте'],
]);

function labelForType(type) {
  return contactLabels.get(type) || 'Неизвестный тип контакта';
}

async function apiRequest(url, options = {}) {
  errorMessage.value = '';
  successMessage.value = '';
  const headers = { ...(options.headers || {}) };
  if (options.method && options.method !== 'GET') {
    headers['X-TT-CSRF'] = getCsrfToken();
  }
  const resp = await fetch(url, { credentials: 'include', ...options, headers });
  if (!resp.ok) {
    let msg = `Ошибка ${resp.status}`;
    try {
      const data = await resp.json();
      if (data?.error?.message) msg = data.error.message;
    } catch (_) { /* ignore non-json error */ }
    throw new Error(msg);
  }
  if (resp.status === 204) return null;
  return resp.json();
}

async function loadProfile() {
  loading.value = true;
  try {
    const data = props.initialProfile || await apiRequest('/api/v1/seller/profile');
    organization.value = data.organization || '';
    if (data.location) showLocation(data.location);
    contacts.value = data.contacts || [];
  } catch (err) {
    errorMessage.value = err.message;
  } finally {
    loading.value = false;
  }
}

function showLocation(savedLocation) {
  Object.assign(location, {
    name_of_place: savedLocation.name_of_place || '',
    sector: savedLocation.sector || '',
    building: savedLocation.building || '',
    floar: savedLocation.floar || '',
    line: savedLocation.line || '',
    place: savedLocation.place || '',
    address: savedLocation.address || '',
    photo: savedLocation.photo || '',
    photo_media_id: savedLocation.photo_media_id || null,
  });
  const preset = resolveLocationPreset(savedLocation.name_of_place || '');
  selectedPreset.value = preset.preset;
  customPlaceName.value = preset.customPlaceName;
}

async function saveOrganization() {
  saving.value = true;
  try {
    await apiRequest('/api/v1/seller/organization', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ organization: organization.value }),
    });
    successMessage.value = 'Организация сохранена';
    emit('saved');
  } catch (err) {
    errorMessage.value = err.message;
  } finally {
    saving.value = false;
  }
}

async function saveLocation() {
  if (saving.value) return;
  saving.value = true;
  const isMarket = branch.value === 'sadovod' || branch.value === 'building';
  const nameOfPlace =
    selectedPreset.value === 'Свой вариант'
      ? (customPlaceName.value || 'Свой вариант')
      : selectedPreset.value;
  try {
    const updated = await apiRequest('/api/v1/seller/location', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name_of_place: nameOfPlace,
        sector: branch.value === 'sadovod' ? location.sector : null,
        building: isMarket ? (location.building || null) : null,
        floar: isMarket ? (location.floar || null) : null,
        line: isMarket ? (location.line || null) : null,
        place: isMarket ? (location.place || null) : null,
        address: branch.value === 'custom' ? location.address : null,
      }),
    });
    const preset = resolveLocationPreset(updated?.name_of_place);
    selectedPreset.value = preset;
    customPlaceName.value = preset === 'Свой вариант' && updated?.name_of_place !== 'Свой вариант' ? (updated?.name_of_place || '') : '';
    showLocation(updated);
    successMessage.value = 'Локация сохранена';
    emit('saved');
  } catch (err) {
    errorMessage.value = err.message;
  } finally {
    saving.value = false;
  }
}

async function uploadPhotoFile(file) {
  if (!file) return;
  saving.value = true;
  try {
    const form = new FormData();
    form.append('file', file);
    const res = await apiRequest('/api/v1/seller/location/photo', {
      method: 'POST',
      body: form,
    });
    location.photo_media_id = res.id;
    successMessage.value = 'Фото загружено';
    emit('saved');
  } catch (err) {
    errorMessage.value = err.message;
  } finally {
    saving.value = false;
  }
}

async function addContact() {
  if (saving.value) return;
  const body = JSON.stringify(newContact);
  if (pendingContact?.body !== body) {
    pendingContact = { body, key: generateUuid() };
  }
  saving.value = true;
  try {
    const created = await apiRequest('/api/v1/seller/contacts', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Idempotency-Key': pendingContact.key,
      },
      body,
    });
    pendingContact = null;
    contacts.value.push(created);
    if (JSON.stringify(newContact) === body) newContact.contacts = '';
    successMessage.value = 'Контакт добавлен';
    emit('saved');
  } catch (err) {
    errorMessage.value = err.message;
  } finally {
    saving.value = false;
  }
}

function startContactEdit(contact) {
  editingContactId.value = contact.id;
  editingContactValue.value = contact.contacts;
  confirmDeleteId.value = null;
}

function cancelContactEdit() {
  editingContactId.value = null;
  editingContactValue.value = '';
}

async function saveContactEdit(contactId) {
  saving.value = true;
  try {
    const updated = await apiRequest(`/api/v1/seller/contacts/${contactId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ contacts: editingContactValue.value }),
    });
    const idx = contacts.value.findIndex((c) => c.id === contactId);
    if (idx !== -1) contacts.value[idx] = updated;
    cancelContactEdit();
    successMessage.value = 'Контакт обновлён';
    emit('saved');
  } catch (err) {
    errorMessage.value = err.message;
  } finally {
    saving.value = false;
  }
}

async function confirmDeleteContact(contactId) {
  saving.value = true;
  try {
    await apiRequest(`/api/v1/seller/contacts/${contactId}`, { method: 'DELETE' });
    contacts.value = contacts.value.filter((c) => c.id !== contactId);
    confirmDeleteId.value = null;
    successMessage.value = 'Контакт удалён';
    emit('saved');
  } catch (err) {
    errorMessage.value = err.message;
  } finally {
    saving.value = false;
  }
}

onMounted(loadProfile);
</script>

<style scoped>
.sections {
  display: grid;
  gap: 16px;
}

.card {
  padding: clamp(12px, 3vw, 18px);
  border: 1px solid #e2e8f0;
  border-radius: 12px;
}

h2 {
  margin: 0 0 12px;
  font-size: 17px;
}

form {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 164px), 1fr));
  align-items: end;
  gap: 10px;
}

label {
  display: grid;
  align-content: start;
  gap: 6px;
  font-size: 14px;
  font-weight: 600;
}

input,
select {
  min-width: 0;
  width: 100%;
  padding: 8px 10px;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: #fff;
  color: inherit;
  font: inherit;
  font-weight: 400;
}

button {
  justify-self: start;
  padding: 8px 12px;
  border: 0;
  border-radius: 8px;
  background: #eff6ff;
  color: #1d4ed8;
  font: inherit;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}

button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.photo-upload { margin-top: 12px; }
.contact-list { margin: 12px 0 0; padding: 0; }
.contact-list:empty { display: none; }
.contact-item {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  padding: 8px 0;
  border-top: 1px solid #e2e8f0;
  overflow-wrap: anywhere;
}
.contact-item span { flex: 1 1 160px; }
.contact-item input { width: auto; flex: 1 1 125px; }
.required-legend { margin: 0 0 10px; font-size: 13px; color: #475569; }
.required-mark { color: #dc2626; font-weight: 700; margin-left: 2px; }
.field-title { display: inline-flex; align-items: baseline; gap: 2px; }
select {
  appearance: none;
  -webkit-appearance: none;
  background-color: #fff;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%23475569' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='6 9 12 15 18 9'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 12px center;
  background-size: 16px;
  padding-right: 36px;
  border: 1px solid #cbd5e1;
  border-radius: 10px;
  cursor: pointer;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
select:hover:not(:disabled) { border-color: #94a3b8; }
select:focus {
  outline: none;
  border-color: #2563eb;
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.14);
}
.error { color: #b91c1c; }
.success { color: #065f46; }
</style>
