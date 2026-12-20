import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { submitOnboarding } from '../shared/api/auth'
import { fetchSession, sessionState } from '../shared/session'
import { canRequestContact, requestContact } from '../platform/telegram'

export function useOnboarding() {
  const route = useRoute()
  const router = useRouter()

  const canShareContact = canRequestContact()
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
    if (submitting.value || !offerta.value || !hasPhone.value) return
    submitting.value = true
    errorMessage.value = ''
    try {
      await submitOnboarding({ offerta: offerta.value })
      const user = await fetchSession(true)
      if (!user || user.onboarding_required) {
        errorMessage.value = 'Подтверждение регистрации пока не получено. Проверьте контакт и попробуйте снова.'
        return
      }
      const redirect = route.query.redirect
      await router.replace(typeof redirect === 'string' && /^\/(?![/\\])/.test(redirect) ? redirect : '/')
    } catch (err) {
      errorMessage.value = (err.normalized && err.normalized.message) || 'Не удалось завершить регистрацию'
    } finally {
      submitting.value = false
    }
  }

  return {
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
  }
}
