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

      <div class="tt-field">
        <label class="tt-label" for="onboarding-role">Роль</label>
        <select id="onboarding-role" v-model="role" class="tt-input" required>
          <option value="buyer">Покупатель</option>
          <option value="seller">Продавец</option>
          <option value="loader">Грузчик</option>
        </select>
      </div>

      <div class="tt-field">
        <label class="tt-label" for="onboarding-city">Город</label>
        <input
          id="onboarding-city"
          v-model.trim="city"
          type="text"
          class="tt-input"
          placeholder="Например, Москва"
          required
        />
      </div>

      <label class="tt-checkbox">
        <input v-model="offerta" type="checkbox" required />
        <span>Я принимаю условия оферты и политики обработки данных</span>
      </label>

      <button
        type="submit"
        class="tt-btn tt-btn--primary"
        :disabled="submitting || !offerta || !city"
      >
        {{ submitting ? 'Сохраняем...' : 'Продолжить' }}
      </button>
    </form>
  </section>
</template>

<script>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import ErrorState from '../shared/ui/ErrorState.vue'
import { submitOnboarding } from '../shared/api/auth'
import { fetchSession, sessionState } from '../shared/session'
import { canRequestContact, requestContact } from '../platform/telegram'

export default {
  name: 'OnboardingView',
  components: {
    ErrorState
  },
  setup() {
    const route = useRoute()
    const router = useRouter()

    const canShareContact = canRequestContact()
    const role = ref((sessionState.user && sessionState.user.role) || 'buyer')
    const city = ref((sessionState.user && sessionState.user.city) || '')
    const offerta = ref(Boolean(sessionState.user && sessionState.user.offerta))
    const submitting = ref(false)
    const checkingPhone = ref(false)
    const errorMessage = ref('')

    const phoneDisplay = computed(() => sessionState.user?.tfone || '')
    const hasPhone = computed(() => Boolean(phoneDisplay.value))

    const handleRequestContact = async () => {
      errorMessage.value = ''
      try {
        if (await requestContact()) {
          await handleCheckPhone()
        }
      } catch (_) {
        errorMessage.value = 'Не удалось запросить контакт. Попробуйте снова.'
      }
    }

    const handleCheckPhone = async () => {
      checkingPhone.value = true
      errorMessage.value = ''
      try {
        const user = await fetchSession(true)
        if (!user?.tfone) {
          errorMessage.value = 'Контакт пока не получен. Отправьте номер в боте и нажмите «проверить» снова.'
        }
      } catch (err) {
        errorMessage.value = (err.normalized && err.normalized.message) || 'Не удалось проверить контакт'
      } finally {
        checkingPhone.value = false
      }
    }

    const handleSubmit = async () => {
      submitting.value = true
      errorMessage.value = ''
      try {
        await submitOnboarding({
          offerta: offerta.value,
          role: role.value,
          city: city.value
        })
        await fetchSession(true)
        const redirect = typeof route.query.redirect === 'string' && route.query.redirect
          ? route.query.redirect
          : '/'
        await router.replace(redirect)
      } catch (err) {
        errorMessage.value = (err.normalized && err.normalized.message) || 'Не удалось завершить регистрацию'
      } finally {
        submitting.value = false
      }
    }

    return {
      canShareContact,
      role,
      city,
      offerta,
      submitting,
      checkingPhone,
      errorMessage,
      hasPhone,
      phoneDisplay,
      handleRequestContact,
      handleCheckPhone,
      handleSubmit
    }
  }
}
</script>

<style scoped>
.tt-card {
  max-width: 480px;
  margin: 24px auto;
  padding: 24px;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 16px;
}

.tt-title {
  margin: 0 0 8px;
  font-size: 22px;
  font-weight: 700;
}

.tt-subtitle {
  margin: 0 0 20px;
  font-size: 14px;
  color: #64748b;
}

.tt-form {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.tt-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.tt-label {
  font-size: 14px;
  font-weight: 600;
  color: #0f172a;
}

.tt-input {
  padding: 10px 12px;
  border: 1px solid #cbd5e1;
  border-radius: 10px;
  font-size: 15px;
  background: #ffffff;
}

.tt-phone-actions {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.tt-phone-ok {
  padding: 10px 12px;
  border-radius: 10px;
  background: #ecfdf5;
  color: #065f46;
  font-size: 14px;
  font-weight: 500;
}

.tt-checkbox {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 13px;
  color: #334155;
}

.tt-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 12px 16px;
  border-radius: 10px;
  font-size: 15px;
  font-weight: 600;
  text-decoration: none;
  cursor: pointer;
  border: none;
}

.tt-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.tt-btn--primary {
  background: #2563eb;
  color: #ffffff;
}

.tt-btn--secondary {
  background: #eff6ff;
  color: #1d4ed8;
}

.tt-btn--ghost {
  background: #f1f5f9;
  color: #0f172a;
}
</style>
