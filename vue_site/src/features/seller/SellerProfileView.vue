<template>
  <section class="seller-profile">
    <h1>Профиль продавца</h1>

    <p v-if="loading">Загрузка профиля...</p>
    <p v-if="errorMessage" class="error">{{ errorMessage }}</p>
    <p v-if="successMessage" class="success">{{ successMessage }}</p>

    <div v-if="!loading" class="sections">
      <!-- Организация -->
      <div class="card">
        <h2>Организация</h2>
        <form @submit.prevent="saveOrganization">
          <label>
            Название организации
            <input v-model.trim="organization" type="text" maxlength="100" required />
          </label>
          <button type="submit" :disabled="saving">Сохранить организацию</button>
        </form>
      </div>

      <!-- Локация -->
      <div class="card">
        <h2>Локация</h2>
        <form @submit.prevent="saveLocation">
          <label>Рынок <input v-model.trim="location.name_of_place" type="text" maxlength="50" /></label>
          <label>Сектор <input v-model.trim="location.sector" type="text" maxlength="50" /></label>
          <label>Здание <input v-model.trim="location.building" type="text" maxlength="50" /></label>
          <label>Этаж <input v-model.trim="location.floar" type="text" maxlength="50" /></label>
          <label>Ряд <input v-model.trim="location.line" type="text" maxlength="50" /></label>
          <label>Место <input v-model.trim="location.place" type="text" maxlength="50" /></label>
          <label>Адрес <input v-model.trim="location.address" type="text" maxlength="50" /></label>
          <button type="submit" :disabled="saving">Сохранить локацию</button>
        </form>

        <div class="photo-upload">
          <label>
            Фото точки (JPEG, PNG, WEBP до 10 МБ)
            <input type="file" accept="image/jpeg,image/png,image/webp" @change="uploadPhoto" />
          </label>
          <p v-if="location.photo_media_id">Загружено фото: {{ location.photo_media_id }}</p>
        </div>
      </div>

      <!-- Контакты -->
      <div class="card">
        <h2>Контакты</h2>
        <form class="contact-add" @submit.prevent="addContact">
          <select v-model="newContact.contacts_type">
            <option value="telegram">Telegram</option>
            <option value="whatsapp_link">WhatsApp</option>
            <option value="admin_vk_link">ВКонтакте</option>
          </select>
          <input
            v-model.trim="newContact.contacts"
            type="text"
            maxlength="50"
            placeholder="@username, +79991234567 или https://vk.com/..."
            required
          />
          <button type="submit" :disabled="saving">Добавить</button>
        </form>

        <ul class="contact-list">
          <li v-for="c in contacts" :key="c.id" class="contact-item">
            <template v-if="editingContactId === c.id">
              <span>{{ labelForType(c.contacts_type) }}:</span>
              <input v-model.trim="editingContactValue" type="text" maxlength="50" />
              <button type="button" @click="saveContactEdit(c.id)">Сохранить</button>
              <button type="button" @click="cancelContactEdit">Отмена</button>
            </template>
            <template v-else-if="confirmDeleteId === c.id">
              <span>Удалить {{ labelForType(c.contacts_type) }} ({{ c.contacts }})?</span>
              <button type="button" @click="confirmDeleteContact(c.id)">Да, удалить</button>
              <button type="button" @click="confirmDeleteId = null">Отмена</button>
            </template>
            <template v-else>
              <span>{{ labelForType(c.contacts_type) }}: {{ c.contacts }}</span>
              <button type="button" @click="startContactEdit(c)">Редактировать</button>
              <button type="button" @click="confirmDeleteId = c.id">Удалить</button>
            </template>
          </li>
        </ul>
      </div>
    </div>
  </section>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue';
import { generateUuid } from '@/shared/api/client';

const loading = ref(true);
const saving = ref(false);
const errorMessage = ref('');
const successMessage = ref('');

const organization = ref('');
const location = reactive({
  name_of_place: '',
  sector: '',
  building: '',
  floar: '',
  line: '',
  place: '',
  address: '',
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

function labelForType(type) {
  if (type === 'telegram') return 'Telegram';
  if (type === 'whatsapp_link') return 'WhatsApp';
  if (type === 'admin_vk_link') return 'ВКонтакте';
  return type;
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
    const data = await apiRequest('/api/v1/seller/profile');
    organization.value = data.organization || '';
    if (data.location) {
      Object.assign(location, {
        name_of_place: data.location.name_of_place || '',
        sector: data.location.sector || '',
        building: data.location.building || '',
        floar: data.location.floar || '',
        line: data.location.line || '',
        place: data.location.place || '',
        address: data.location.address || '',
        photo_media_id: data.location.photo_media_id || null,
      });
    }
    contacts.value = data.contacts || [];
  } catch (err) {
    errorMessage.value = err.message;
  } finally {
    loading.value = false;
  }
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
  } catch (err) {
    errorMessage.value = err.message;
  } finally {
    saving.value = false;
  }
}

async function saveLocation() {
  saving.value = true;
  try {
    const updated = await apiRequest('/api/v1/seller/location', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name_of_place: location.name_of_place || null,
        sector: location.sector || null,
        building: location.building || null,
        floar: location.floar || null,
        line: location.line || null,
        place: location.place || null,
        address: location.address || null,
      }),
    });
    location.photo_media_id = updated.photo_media_id || location.photo_media_id;
    successMessage.value = 'Локация сохранена';
  } catch (err) {
    errorMessage.value = err.message;
  } finally {
    saving.value = false;
  }
}

async function uploadPhoto(event) {
  const file = event.target.files?.[0];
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
  } catch (err) {
    errorMessage.value = err.message;
  } finally {
    saving.value = false;
  }
}

onMounted(loadProfile);
</script>
