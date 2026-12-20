<template>
  <div class="card">
    <h2>Контакты</h2>
    <form class="contact-add" @submit.prevent="$emit('add-contact')">
      <select v-model="newContactTypeModel" aria-label="Тип контакта">
        <option value="telegram">Telegram</option>
        <option value="whatsapp_link">WhatsApp</option>
        <option value="admin_vk_link">ВКонтакте</option>
      </select>
      <input
        v-model.trim="newContactValueModel"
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
          <input v-model.trim="editingContactValueModel" type="text" maxlength="50" aria-label="Новое значение контакта" />
          <button type="button" :disabled="saving" @click="$emit('save-edit', c.id)">Сохранить</button>
          <button type="button" @click="$emit('cancel-edit')">Отмена</button>
        </template>
        <template v-else-if="confirmDeleteId === c.id">
          <span>Удалить {{ labelForType(c.contacts_type) }} ({{ c.contacts || 'значение не указано' }})?</span>
          <button type="button" :disabled="saving" @click="$emit('confirm-delete', c.id)">Да, удалить</button>
          <button type="button" @click="$emit('update:confirmDeleteId', null)">Отмена</button>
        </template>
        <template v-else>
          <span>{{ labelForType(c.contacts_type) }}: {{ c.contacts || 'Не указан' }}</span>
          <button v-if="contactLabels.has(c.contacts_type)" type="button" @click="$emit('start-edit', c)">Редактировать</button>
          <button type="button" @click="$emit('update:confirmDeleteId', c.id)">Удалить</button>
        </template>
      </li>
    </ul>
  </div>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
import { computed } from 'vue';

const props = defineProps({
  contacts: { type: Array, default: () => [] },
  newContactType: { type: String, default: 'telegram' },
  newContactValue: { type: String, default: '' },
  editingContactId: { type: [Number, String], default: null },
  editingContactValue: { type: String, default: '' },
  confirmDeleteId: { type: [Number, String], default: null },
  saving: { type: Boolean, default: false },
  labelForType: { type: Function, required: true },
  contactLabels: { type: Object, required: true },
});

const emit = defineEmits([
  'update:newContactType',
  'update:newContactValue',
  'update:editingContactValue',
  'update:confirmDeleteId',
  'add-contact',
  'start-edit',
  'cancel-edit',
  'save-edit',
  'confirm-delete',
]);

const newContactTypeModel = computed({
  get: () => props.newContactType,
  set: (value) => emit('update:newContactType', value),
});

const newContactValueModel = computed({
  get: () => props.newContactValue,
  set: (value) => emit('update:newContactValue', value),
});

const editingContactValueModel = computed({
  get: () => props.editingContactValue,
  set: (value) => emit('update:editingContactValue', value),
});
</script>

<style scoped src="./SellerContactsCard.css"></style>
