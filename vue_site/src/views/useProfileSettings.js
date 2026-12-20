import { computed, nextTick, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { logout, updateCity } from '../shared/api/auth'
import { clearSession, sessionState, setSessionUser } from '../shared/session'
import { describeMissingField, getRoleSettings, roleDefinitions } from '../shared/roleSettings'

export function useProfileSettings() {
  const route = useRoute()
  const router = useRouter()
  const user = computed(() => sessionState.user)
  const displayName = computed(() => user.value?.name || (user.value ? 'ID ' + user.value.user_id : ''))
  const activeRole = computed(() => roleDefinitions.find(role => role.id === route.query.role)?.id || 'buyer')
  const returnTarget = computed(() => {
    const path = route.query.returnTo
    if (typeof path !== 'string' || !/^\/(?![/\\])/.test(path)) return null
    const target = router.resolve(path)
    return target.meta.requiredRole === activeRole.value ? target.fullPath : null
  })

  const loading = ref(true)
  const settings = ref(null)
  const loadError = ref('')
  const city = ref('')
  const cityError = ref('')
  const citySaved = ref(false)
  const savingCity = ref(false)
  const loggingOut = ref(false)
  const logoutError = ref('')
  let refreshSequence = 0

  async function showTab(id, focus = false) {
    if (activeRole.value !== id) {
      await router.replace({ query: { ...route.query, role: id } })
    }
    if (focus) {
      await nextTick()
      document.getElementById('role-tab-' + id)?.focus()
    }
  }

  function handleTabKey(event, id) {
    const count = roleDefinitions.length
    const current = roleDefinitions.findIndex(role => role.id === id)
    const target = {
      ArrowLeft: (current + count - 1) % count,
      ArrowRight: (current + 1) % count,
      Home: 0,
      End: count - 1
    }[event.key]
    if (target === undefined) return
    event.preventDefault()
    showTab(roleDefinitions[target].id, true)
  }

  async function refreshSettings() {
    const request = ++refreshSequence
    try {
      const current = await getRoleSettings()
      if (request === refreshSequence) {
        settings.value = current
        loadError.value = ''
      }
    } catch (error) {
      if (request === refreshSequence) {
        loadError.value = error.normalized?.message || 'Попробуйте загрузить настройки ещё раз.'
      }
    }
  }

  async function loadProfile() {
    loading.value = true
    await refreshSettings()
    city.value = settings.value?.buyer.city || ''
    loading.value = false
  }

  async function saveCity() {
    if (savingCity.value || !city.value) return
    savingCity.value = true
    cityError.value = ''
    citySaved.value = false
    try {
      const profile = await updateCity(city.value)
      setSessionUser(profile)
      city.value = profile.city
      citySaved.value = true
      await refreshSettings()
    } catch (error) {
      cityError.value = error.normalized?.message || 'Не удалось сохранить город'
    } finally {
      savingCity.value = false
    }
  }

  async function handleLogout() {
    loggingOut.value = true
    logoutError.value = ''
    try {
      await logout()
    } catch (error) {
      logoutError.value = error.normalized?.message || 'Не удалось закрыть сессию'
      return
    } finally {
      loggingOut.value = false
    }
    clearSession()
    await router.replace('/login')
  }

  onMounted(loadProfile)

  return {
    user,
    displayName,
    activeRole,
    returnTarget,
    loading,
    settings,
    loadError,
    city,
    cityError,
    citySaved,
    savingCity,
    loggingOut,
    logoutError,
    roleDefinitions,
    describeMissingField,
    showTab,
    handleTabKey,
    refreshSettings,
    loadProfile,
    saveCity,
    handleLogout
  }
}
