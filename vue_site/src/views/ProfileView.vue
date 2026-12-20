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
import LoadingState from '../shared/ui/LoadingState.vue'
import ErrorState from '../shared/ui/ErrorState.vue'
import SellerProfileView from '../features/seller/SellerProfileView.vue'
import LoaderSettingsForm from '../features/loader/LoaderSettingsForm.vue'
import { useProfileSettings } from './useProfileSettings'

const {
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
} = useProfileSettings()
</script>

<style scoped src="./ProfileView.css"></style>
