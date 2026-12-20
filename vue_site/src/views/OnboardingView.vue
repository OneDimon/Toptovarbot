<template>
  <section class="tt-card">
    <h1 class="tt-title">Завершение регистрации</h1>
    <p class="tt-subtitle">
      Заполните базовые данные, чтобы начать работу с сервисом.
    </p>

    <ErrorState
      v-if="errorMessage"
      title="Не удалось сохранить данные"
      :message="errorMessage"
      @retry="errorMessage = ''"
    />

    <form class="tt-form" @submit.prevent="handleSubmit">
      <div class="tt-field">
        <span class="tt-label">Телефон</span>
        <div v-if="hasPhone" class="tt-phone-ok">
          Контакт подтверждён: {{ phoneDisplay }}
        </div>
        <div v-else-if="canShareContact" class="tt-phone-actions">
          <button
            type="button"
            class="tt-btn tt-btn--secondary"
            @click="handleRequestContact"
          >
            Поделиться контактом
          </button>
        </div>
        <div v-else class="tt-phone-actions">
          <a
            href="https://t.me/BotTovarks_bot?start=share_contact"
            target="_blank"
            rel="noopener noreferrer"
            class="tt-btn tt-btn--secondary"
          >
            Передать контакт в боте
          </a>
          <button
            type="button"
            class="tt-btn tt-btn--ghost"
            :disabled="checkingPhone"
            @click="handleCheckPhone"
          >
            {{ checkingPhone ? 'Проверяем...' : 'Я поделился контактом, проверить' }}
          </button>
        </div>
      </div>

      <label class="tt-checkbox">
        <input v-model="offerta" type="checkbox" required />
        <span>Я принимаю условия оферты и политики обработки данных</span>
      </label>

      <button
        type="submit"
        class="tt-btn tt-btn--primary"
        :disabled="submitting || !offerta || !hasPhone"
      >
        {{ submitting ? 'Сохраняем...' : 'Продолжить' }}
      </button>
    </form>
  </section>
</template>

<script setup>
import ErrorState from '../shared/ui/ErrorState.vue'
import { useOnboarding } from './useOnboarding'

const {
  canShareContact,
  offerta,
  submitting,
  checkingPhone,
  errorMessage,
  hasPhone,
  phoneDisplay,
  handleRequestContact,
  handleCheckPhone,
  handleSubmit
} = useOnboarding()
</script>

<style scoped src="./OnboardingView.css"></style>
