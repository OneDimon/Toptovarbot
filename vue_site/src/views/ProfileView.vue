<template>
  <section class="tt-profile">
    <header class="tt-profile__header">
      <div>
        <h1>Профиль</h1>
        <p>{{ displayName }}<span v-if="user?.tfone"> · {{ user.tfone }}</span></p>
        <router-link v-if="user?.user_id" :to="`/users/${user.user_id}`">
          Мой публичный профиль и отзывы
        </router-link>
      </div>
      <button type="button" class="tt-btn tt-btn--logout" :disabled="loggingOut" @click="handleLogout">
        {{ loggingOut ? 'Выходим…' : 'Выйти' }}
      </button>
    </header>
    <p v-if="logoutError" class="tt-form-error" role="alert">{{ logoutError }}</p>

    <LoadingState v-if="loading" message="Загружаем настройки…" />
    <ErrorState
      v-else-if="!settings"
      title="Не удалось загрузить настройки"
      :message="loadError"
      @retry="loadProfile"
    />

    <template v-else>
      <div class="tt-tabs" role="tablist" aria-label="Настройки ролей">
        <button
          v-for="role in roleDefinitions"
          :id="'role-tab-' + role.id"
          :key="role.id"
          type="button"
          role="tab"
          :aria-controls="'role-panel-' + role.id"
          :aria-selected="activeRole === role.id"
          :tabindex="activeRole === role.id ? 0 : -1"
          @click="showTab(role.id)"
          @keydown="handleTabKey($event, role.id)"
        >
          {{ role.label }}
          <small :class="{ 'tt-tab-ready': settings[role.id].ready && !loadError }">
            {{ loadError ? 'Статус неизвестен' : settings[role.id].ready ? 'Готова к работе' : 'Нужно заполнить' }}
          </small>
        </button>
      </div>

      <ErrorState
        v-if="loadError"
        title="Не удалось обновить статусы"
        :message="loadError"
        @retry="refreshSettings"
      />

      <section
        v-for="role in roleDefinitions"
        v-show="activeRole === role.id"
        :id="'role-panel-' + role.id"
        :key="role.id"
        role="tabpanel"
        :aria-labelledby="'role-tab-' + role.id"
        class="tt-panel"
      >
        <div v-if="!loadError" class="tt-role-status" :class="{ 'tt-role-status--ready': settings[role.id].ready }">
          <template v-if="settings[role.id].ready">
            <p>Функции роли доступны</p>
            <router-link
              v-if="role.id === activeRole && returnTarget"
              :to="returnTarget"
              class="tt-btn tt-btn--primary tt-continue"
            >Продолжить</router-link>
          </template>
          <template v-else>
            <p>{{ role.id === activeRole && returnTarget ? 'Заполните настройки, чтобы открыть функции роли' : 'Осталось заполнить' }}</p>
            <ul>
              <li v-for="field in settings[role.id].missing" :key="field">
                {{ describeMissingField(field) }}
              </li>
            </ul>
          </template>
        </div>

        <form v-if="role.id === 'buyer'" class="tt-buyer-form" @submit.prevent="saveCity">
          <p v-if="settings.buyer.city" class="tt-saved-value">Сохранённый город — {{ settings.buyer.city }}</p>
          <label for="profile-city">Город покупателя</label>
          <div class="tt-form-row">
            <input id="profile-city" v-model.trim="city" type="text" maxlength="100" :disabled="savingCity" required />
            <button type="submit" class="tt-btn tt-btn--primary" :disabled="savingCity">
              {{ savingCity ? 'Сохраняем…' : 'Сохранить город' }}
            </button>
          </div>
          <p v-if="cityError" class="tt-form-error" role="alert">{{ cityError }}</p>
          <p v-if="citySaved" class="tt-form-success" role="status">Город сохранён</p>
        </form>
        <SellerProfileView
          v-else-if="role.id === 'seller'"
          embedded
          :initial-profile="settings.seller"
          @saved="refreshSettings"
        />
        <LoaderSettingsForm
          v-else
          :initial-location="settings.loader.location"
          @saved="refreshSettings"
        />
      </section>
    </template>
  </section>
</template>

<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import LoadingState from '../shared/ui/LoadingState.vue'
import ErrorState from '../shared/ui/ErrorState.vue'
import SellerProfileView from '../features/seller/SellerProfileView.vue'
import LoaderSettingsForm from '../features/loader/LoaderSettingsForm.vue'
import { logout, updateCity } from '../shared/api/auth'
import { clearSession, sessionState, setSessionUser } from '../shared/session'
import { describeMissingField, getRoleSettings, roleDefinitions } from '../shared/roleSettings'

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
</script>

<style scoped>
.tt-profile {
  display: grid;
  gap: 16px;
  max-width: 840px;
  margin: 0 auto;
}

.tt-profile__header,
.tt-panel {
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 16px;
  padding: clamp(14px, 3vw, 22px);
}

.tt-profile__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
}

h1 {
  margin: 0;
  font-size: 24px;
}

.tt-profile__header p {
  margin: 5px 0 0;
  color: #475569;
  overflow-wrap: anywhere;
}

.tt-tabs {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 4px;
  padding: 4px;
  border-radius: 13px;
  background: #e2e8f0;
}

.tt-tabs button {
  min-width: 0;
  min-height: 53px;
  padding: 6px 3px;
  border: none;
  border-radius: 10px;
  background: transparent;
  color: #334155;
  font: inherit;
  font-size: clamp(12px, 2.8vw, 15px);
  font-weight: 650;
  cursor: pointer;
}

.tt-tabs button[aria-selected="true"] {
  background: #fff;
  color: #1d4ed8;
  box-shadow: 0 1px 3px #0f172a24;
}

.tt-tabs small {
  display: block;
  margin-top: 3px;
  color: #475569;
  font-size: 11px;
  font-weight: 500;
}

.tt-tabs .tt-tab-ready {
  color: #047857;
}

.tt-role-status {
  margin-bottom: 16px;
  padding: 10px 12px;
  border-radius: 10px;
  background: #fff7ed;
  color: #9a3412;
  font-size: 14px;
}

.tt-role-status--ready {
  background: #ecfdf5;
  color: #065f46;
}

.tt-role-status p {
  margin: 0;
  font-weight: 600;
}

.tt-role-status ul {
  margin: 6px 0 0;
  padding-left: 20px;
}

.tt-buyer-form label {
  display: block;
  margin-bottom: 6px;
  font-size: 14px;
  font-weight: 600;
}

.tt-saved-value {
  margin: 0 0 14px;
  color: #475569;
}

.tt-form-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.tt-form-row input {
  flex: 1 1 150px;
  min-width: 0;
  padding: 10px 12px;
  border: 1px solid #cbd5e1;
  border-radius: 10px;
  color: inherit;
  font: inherit;
}

.tt-btn {
  padding: 10px 16px;
  border: 0;
  border-radius: 10px;
  font: inherit;
  font-weight: 600;
  cursor: pointer;
}

.tt-btn--primary {
  background: #2563eb;
  color: #fff;
}

.tt-continue {
  display: inline-flex;
  margin-top: 8px;
  text-decoration: none;
}

.tt-btn--logout {
  background: #f1f5f9;
  color: #334155;
}

.tt-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.tt-form-error { color: #b91c1c; }
.tt-form-success { color: #065f46; }
</style>
