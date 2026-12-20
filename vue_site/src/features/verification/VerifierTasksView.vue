<template>
  <section class="verifier-tasks">
    <h1>QR-верификация точек</h1>

    <form class="verifier-tasks__token" @submit.prevent="lookupToken">
      <FormField label="Токен из QR или ссылки" optional-hint="ручной ввод">
        <input v-model.trim="tokenInput" type="text" maxlength="128" placeholder="Вставьте токен">
      </FormField>
      <button type="submit" :disabled="busy || !tokenInput">Открыть по токену</button>
    </form>

    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="resultMsg" class="ok" role="status">{{ resultMsg }}</p>

    <div v-if="activeTask" class="verifier-tasks__active">
      <h2>Задание #{{ activeTask.id }} · {{ activeTask.seller_name || `Продавец #${activeTask.seller_id}` }}</h2>
      <p v-if="activeTask.organization">Организация: {{ activeTask.organization }}</p>
      <p v-if="activeTask.name_of_place || activeTask.address">
        Точка: {{ [activeTask.name_of_place, activeTask.address].filter(Boolean).join(', ') }}
      </p>

      <button v-if="activeTask.status === 'pending'" type="button" :disabled="busy" @click="takeTask(activeTask.id)">
        Взять задание
      </button>

      <form v-else-if="activeTask.status === 'taken'" class="verifier-tasks__submit" @submit.prevent="submitTask">
        <FormField label="Контакт 1 (у продавца)" required>
          <input v-model.trim="contact1" type="text" required maxlength="200" :disabled="busy">
        </FormField>
        <FormField label="Контакт 2 (у продавца)" required>
          <input v-model.trim="contact2" type="text" required maxlength="200" :disabled="busy">
        </FormField>
        <PhotoUploadField
          ref="photoRef"
          label="Фото точки"
          required
          :disabled="busy"
          :preview-url="previewUrl"
          :error="photoError"
          @select="pickPhoto"
          @clear="clearPhoto"
          @error="photoError = $event"
        />
        <button type="submit" :disabled="busy">
          {{ busy ? 'Проверяем…' : 'Отправить результат' }}
        </button>
      </form>
    </div>

    <h2>Очередь заданий</h2>
    <LoadingState v-if="loading" message="Загружаем очередь…" />
    <EmptyState v-else-if="!tasks.length" message="Открытых заданий пока нет." />
    <ul v-else class="verifier-tasks__list">
      <li v-for="t in tasks" :key="t.id">
        <strong>#{{ t.id }}</strong> · {{ t.seller_name || `Продавец #${t.seller_id}` }}
        <p v-if="t.name_of_place || t.address">{{ [t.name_of_place, t.address].filter(Boolean).join(', ') }}</p>
        <button type="button" :disabled="busy" @click="takeTask(t.id)">Взять задание</button>
      </li>
    </ul>
  </section>
</template>

<script setup>
import EmptyState from '../../shared/ui/EmptyState.vue'
import FormField from '../../shared/ui/FormField.vue'
import LoadingState from '../../shared/ui/LoadingState.vue'
import PhotoUploadField from '../../shared/ui/PhotoUploadField.vue'
import { useVerifierTasks } from './useVerifierTasks'

const {
  tokenInput,
  tasks,
  activeTask,
  loading,
  busy,
  error,
  resultMsg,
  contact1,
  contact2,
  previewUrl,
  photoError,
  photoRef,
  lookupToken,
  takeTask,
  pickPhoto,
  clearPhoto,
  submitTask
} = useVerifierTasks()
</script>

<style scoped src="./VerifierTasksView.css"></style>
