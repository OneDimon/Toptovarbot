<template>
  <section class="tt-home">
    <div class="tt-card">
      <h1 class="tt-title">Кабинет Toptovar</h1>
      <p class="tt-subtitle">
        Добро пожаловать<span v-if="userName">, {{ userName }}</span>!
      </p>

      <div class="tt-stats">
        <div class="tt-stat">
          <span class="tt-stat__label">Текущая роль</span>
          <span class="tt-stat__value">{{ roleLabel }}</span>
        </div>
        <div class="tt-stat">
          <span class="tt-stat__label">Город</span>
          <span class="tt-stat__value">{{ userCity || 'Не указан' }}</span>
        </div>
      </div>
    </div>

    <div class="tt-grid">
      <router-link to="/catalog" class="tt-tile">
        <span class="tt-tile__title">Каталог</span>
        <span class="tt-tile__desc">Просмотр товаров и предложений</span>
      </router-link>
      <router-link to="/profile" class="tt-tile">
        <span class="tt-tile__title">Профиль</span>
        <span class="tt-tile__desc">Смена роли, города и выход</span>
      </router-link>
      <router-link to="/about" class="tt-tile">
        <span class="tt-tile__title">О сервисе</span>
        <span class="tt-tile__desc">Поддержка, канал и чат</span>
      </router-link>
    </div>
  </section>
</template>

<script>
import { computed } from 'vue'
import { sessionState } from '../shared/session'

const ROLE_LABELS = {
  buyer: 'Покупатель',
  seller: 'Продавец',
  loader: 'Грузчик'
}

export default {
  name: 'HomeView',
  setup() {
    const userName = computed(() => {
      const u = sessionState.user
      if (!u) return ''
      return u.first_name || u.username || ''
    })

    const roleLabel = computed(() => {
      const role = sessionState.user && sessionState.user.role
      return ROLE_LABELS[role] || role || 'Не выбрана'
    })

    const userCity = computed(() => (sessionState.user && sessionState.user.city) || '')

    return {
      userName,
      roleLabel,
      userCity
    }
  }
}
</script>

<style scoped>
.tt-home {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.tt-card {
  padding: 20px;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 16px;
}

.tt-title {
  margin: 0 0 6px;
  font-size: 22px;
  font-weight: 700;
}

.tt-subtitle {
  margin: 0 0 16px;
  font-size: 14px;
  color: #64748b;
}

.tt-stats {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 12px;
}

.tt-stat {
  padding: 12px;
  border-radius: 12px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.tt-stat__label {
  font-size: 12px;
  color: #64748b;
}

.tt-stat__value {
  font-size: 15px;
  font-weight: 600;
  color: #0f172a;
}

.tt-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 12px;
}

.tt-tile {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 16px;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 14px;
  text-decoration: none;
  color: inherit;
}

.tt-tile:hover {
  border-color: #93c5fd;
  background: #f8fafc;
}

.tt-tile__title {
  font-size: 16px;
  font-weight: 600;
  color: #0f172a;
}

.tt-tile__desc {
  font-size: 13px;
  color: #64748b;
}
</style>
