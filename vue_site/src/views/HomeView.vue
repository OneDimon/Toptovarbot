<template>
  <section class="tt-home" aria-labelledby="cabinet-title">
    <header class="tt-intro">
      <h1 id="cabinet-title">Кабинет</h1>
      <p v-if="userName">{{ userName }}</p>
      <p v-if="subscriptionBadge" class="tt-sub-badge" :class="subscriptionActive ? 'is-active' : ''">
        {{ subscriptionBadge }}
      </p>
      <div class="tt-intro__actions">
        <router-link to="/wallet" class="tt-button">
          Кошелёк
        </router-link>
        <router-link to="/subscription" class="tt-button">
          Подписка
        </router-link>
        <router-link to="/referral" class="tt-button">
          Реферальный кабинет
        </router-link>
        <router-link to="/feed" class="tt-button">
          Лента товаров
        </router-link>
        <router-link to="/chats" class="tt-button">
          Чаты
        </router-link>
        <router-link v-if="sessionState.user?.rights === 'admin'" to="/admin" class="tt-button">
          Панель администратора
        </router-link>
      </div>
    </header>

    <LoadingState v-if="loading" message="Загружаем настройки ролей" />
    <ErrorState v-else-if="error" :message="error" @retry="loadRoles" />

    <div v-else class="tt-role-grid">
      <CabinetRoleCard v-for="role in roles" :key="role.id" :role="role" />
    </div>
  </section>
</template>

<script setup>
import LoadingState from '../shared/ui/LoadingState.vue'
import ErrorState from '../shared/ui/ErrorState.vue'
import CabinetRoleCard from '../features/cabinet/CabinetRoleCard.vue'
import { useHomeCabinet } from './useHomeCabinet'

const {
  sessionState,
  loading,
  error,
  userName,
  subscriptionActive,
  subscriptionBadge,
  roles,
  loadRoles
} = useHomeCabinet()
</script>

<style scoped src="./HomeView.css"></style>
