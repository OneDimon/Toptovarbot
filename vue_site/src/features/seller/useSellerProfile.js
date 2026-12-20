import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue';
import { generateUuid } from '@/shared/api/client';
import { getLocationBranch, resolveLocationPreset } from '@/shared/locationBranches';

export function useSellerProfile(props, emit) {
  const loading = ref(true);
  const saving = ref(false);
  const errorMessage = ref('');
  const successMessage = ref('');
  const photoError = ref('');
  const localPhotoPreview = ref('');

  const organization = ref('');
  const selectedPreset = ref('р-к Садовод');
  const customPlaceName = ref('');
  const branch = computed(() => getLocationBranch(selectedPreset.value));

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

  const contactLabels = new Map([
    ['telegram', 'Telegram'],
    ['whatsapp_link', 'WhatsApp'],
    ['admin_vk_link', 'ВКонтакте'],
  ]);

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

  function updateLocationField({ field, value }) {
    location[field] = value;
  }

  function setErrorMessage(message) {
    errorMessage.value = message;
  }

  function setPhotoError(message) {
    photoError.value = message;
  }

  function releasePhotoPreview() {
    if (localPhotoPreview.value) {
      URL.revokeObjectURL(localPhotoPreview.value);
      localPhotoPreview.value = '';
    }
  }

  function getCsrfToken() {
    const match = document.cookie.match(/(?:^|; )tt_csrf=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
  }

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
    photoError.value = '';
    releasePhotoPreview();
    localPhotoPreview.value = URL.createObjectURL(file);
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
      releasePhotoPreview();
      photoError.value = err.message;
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
  onBeforeUnmount(releasePhotoPreview);

  return {
    loading,
    saving,
    errorMessage,
    successMessage,
    photoError,
    localPhotoPreview,
    organization,
    selectedPreset,
    customPlaceName,
    branch,
    location,
    contacts,
    newContact,
    editingContactId,
    editingContactValue,
    confirmDeleteId,
    contactLabels,
    onPresetChange,
    updateLocationField,
    setErrorMessage,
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
  };
}
