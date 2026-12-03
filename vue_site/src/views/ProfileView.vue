<template>
  <section class="tt-card">
    <h1 class="tt-title">Профиль</h1>

    <LoadingState v-if="loading" message="Загружаем профиль..." />

    <ErrorState
      v-else-if="loadError"
      title="Не удалось загрузить профиль"
      :message="loadError"
      @retry="loadProfile"
    />

    <div v-else class="tt-profile">
      <div class="tt-info">
        <div class="tt-info__row">
          <span class="tt-info__label">Имя</span>
          <span class="tt-info__value">{{ displayName }}</span>
        </div>
        <div class="tt-info__row">
          <span class="tt-info__label">Телефон</span>
          <span class="tt-info__value">{{ (user && user.phone) || 'Не указан' }}</span>
        </div>
      </div>

      <ErrorState
        v-if="saveError"
        title="Ошибка сохранения"
        :message="saveError"
        @retry="saveError = ''"
      />

      <p v-if="saveSuccess" class="tt-success">{{ saveSuccess }}</p>

      <div class="tt-field">
        <label class="tt-label" for="profile-role">Роль</label>
        <div class="tt-inline">
          <select id="profile-role" v-model="role" class="tt-input">
            <option value="buyer">Покупатель</option>
            <option value="seller">Продавец</option>
            <option value="loader">Грузчик</option>
          </select>
          <button
            type="button"
            class="tt-btn tt-btn--primary"
            :disabled="savingRole"
            @click="handleUpdateRole"
          >
            {{ savingRole ? 'Сохраняем...' : 'Сохранить' }}
          </button>
        </div>
      </div>

      <div class="tt-field">
        <label class="tt-label" for="profile-city">Город</label>
        <div class="tt-inline">
          <input
            id="profile-city"
            v-model.trim="city"
            type="text"
            class="tt-input"
            placeholder="Укажите город"
          />
          <button
            type="button"
            class="tt-btn tt-btn--primary"
            :disabled="savingCity || !city"
            @click="handleUpdateCity"
          >
            {{ savingCity ? 'Сохраняем...' : 'Сохранить' }}
          </button>
        </div>
      </div>

      <div class="tt-logout">
        <button
          type="button"
          class="tt-btn tt-btn--danger"
          :disabled="loggingOut"
          @click="handleLogout"
        >
          {{ loggingOut ? 'Выходим...' : 'Выйти' }}
        </button>
      </div>
    </div>
  </section>
</template>

<script>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import LoadingState from '../shared/ui/LoadingState.vue'
import ErrorState from '../shared/ui/ErrorState.vue'
import { logout, updateCity, updateRole } from '../shared/api/auth'
import { clearSession, fetchSession, sessionState } from '../shared/session'

export default {
  name: 'ProfileView',
  components: {
    LoadingState,
    ErrorState
  },
  setup() {
    const router = useRouter()

    const loading = ref(false)
    const loadError = ref('')
    const saveError = ref('')
    const saveSuccess = ref('')
    const savingRole = ref(false)
    const savingCity = ref(false)
    const loggingOut = ref(false)

    const role = ref('buyer')
    const city = ref('')

    const user = computed(() => sessionState.user)
    const displayName = computed(() => {
      const u = sessionState.user
      if (!u) return '—'
      return [u.first_name, u.last_name].filter(Boolean).join(' ') || u.username || `ID ${u.id || ''}`
    })

    const loadProfile = async () => {
      loading.value = true
      loadError.value = ''
      try {
        const u = await fetchSession(true)
        if (u) {
          role.value = u.role || 'buyer'
          city.value = u.city || ''
        }
      } catch (err) {
        loadError.value = (err.normalized && err.normalized.message) || 'Ошибка загрузки профиля'
      } finally {
        loading.value = false
      }
    }

    const handleUpdateRole = async () => {
      savingRole.value = true
      saveError.value = ''
      saveSuccess.value = ''
      try {
        await updateRole(role.value)
        await fetchSession(true)
        saveSuccess.value = 'Роль обновлена'
      } catch (err) {
        saveError.value = (err.normalized && err.normalized.message) || 'Не удалось обновить роль'
      } finally {
        savingRole.value = false
      }
    }

    const handleUpdateCity = async () => {
      savingCity.value = true
      saveError.value = ''
      saveSuccess.value = ''
      try {
        await updateCity(city.value)
        await fetchSession(true)
        saveSuccess.value = 'Город обновлён'
      } catch (err) {
        saveError.value = (err.normalized && err.normalized.message) || 'Не удалось обновить город'
      } finally {
        savingCity.value = false
      }
    }

    const handleLogout = async () => {
      loggingOut.value = true
      try {
        await logout()
      } catch (_) {
        // Даже если сервер вернул ошибку, очищаем локальную сессию
      } finally {
        clearSession()
        loggingOut.value = false
        await router.replace('/login')
      }
    }

    onMounted(() => {
      loadProfile()
    })

    return {
      loading,
      loadError,
      saveError,
      saveSuccess,
      savingRole,
      savingCity,
      loggingOut,
      role,
      city,
      user,
      displayName,
      loadProfile,
      handleUpdateRole,
      handleUpdateCity,
      handleLogout
    }
  }
}
</script>

<style scoped>
.tt-card {
  max-width: 560px;
  margin: 0 auto;
  padding: 20px;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 16px;
}

.tt-title {
  margin: 0 0 16px;
  font-size: 22px;
  font-weight: 700;
}

.tt-profile {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.tt-info {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  background: #f8fafc;
  border-radius: 12px;
}

.tt-info__row {
  display: flex;
  justify-content: space-between;
  font-size: 14px;
}

.tt-info__label {
  color: #64748b;
}

.tt-info__value {
  font-weight: 600;
  color: #0f172a;
}

.tt-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.tt-label {
  font-size: 14px;
  font-weight: 600;
}

.tt-inline {
  display: flex;
  gap: 8px;
}

.tt-input {
  flex: 1;
  min-width: 0;
  padding: 10px 12px;
  border: 1px solid #cbd5e1;
  border-radius: 10px;
  font-size: 15px;
  background: #ffffff;
}

.tt-success {
  margin: 0;
  padding: 10px 12px;
  border-radius: 10px;
  background: #ecfdf5;
  color: #065f46;
  font-size: 14px;
}

.tt-logout {
  padding-top: 8px;
  border-top: 1px solid #e2e8f0;
}

.tt-btn {
  padding: 10px 16px;
  border-radius: 10px;
  font-size: 14px;
  font-weight: 600;
  border: none;
  cursor: pointer;
}

.tt-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.tt-btn--primary {
  background: #2563eb;
  color: #ffffff;
}

.tt-btn--danger {
  background: #fee2e2;
  color: #b91c1c;
}
</style>
