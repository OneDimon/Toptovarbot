<template>
  <section class="tt-card tt-login">
    <h1 class="tt-title">Вход в Toptovar</h1>
    <p class="tt-subtitle">
      Авторизуйтесь через Telegram, чтобы продолжить работу с кабинетом.
    </p>

    <LoadingState v-if="autoLoggingIn" message="Выполняем вход через Telegram Mini App..." />

    <ErrorState
      v-else-if="errorMessage"
      title="Ошибка входа"
      :message="errorMessage"
      @retry="handleRetry"
    />

    <div v-else-if="botLogin" class="tt-bot-login">
      <p class="tt-bot-login__hint">
        Откройте бота в Telegram и подтвердите вход:
      </p>
      <a
        :href="botLogin.deep_link"
        target="_blank"
        rel="noopener noreferrer"
        class="tt-btn tt-btn--primary"
      >
        Открыть Telegram
      </a>
      <p class="tt-bot-login__status">
        Ожидаем подтверждение...
      </p>
      <button
        type="button"
        class="tt-btn tt-btn--secondary"
        :disabled="cancelling"
        @click="handleCancel"
      >
        {{ cancelling ? 'Отмена...' : 'Отменить' }}
      </button>
    </div>

    <div v-else class="tt-login-actions">
      <button
        type="button"
        class="tt-btn tt-btn--primary"
        :disabled="starting"
        @click="isMiniApp ? runMiniAppLogin() : handleStartBotLogin()"
      >
        {{ starting ? 'Создаём ссылку...' : 'Войти через Telegram' }}
      </button>
    </div>
  </section>
</template>

<script setup>
import LoadingState from '../shared/ui/LoadingState.vue'
import ErrorState from '../shared/ui/ErrorState.vue'
import { useLogin } from './useLogin'

const {
  isMiniApp,
  autoLoggingIn,
  starting,
  cancelling,
  errorMessage,
  botLogin,
  runMiniAppLogin,
  handleStartBotLogin,
  handleCancel,
  handleRetry
} = useLogin()
</script>

<style scoped src="./LoginView.css"></style>
