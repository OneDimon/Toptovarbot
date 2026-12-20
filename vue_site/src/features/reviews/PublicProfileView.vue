<template>
  <section class="public-profile">
    <LoadingState v-if="loading" message="Загружаем профиль…" />
    <ErrorState v-else-if="error" :message="error" @retry="loadAll" />
    <template v-else-if="profile">
      <header class="public-profile__head">
        <h1>{{ profile.name || `Пользователь #${profile.user_id}` }}</h1>
        <p v-if="profile.city || profile.organization">
          {{ [profile.city, profile.organization].filter(Boolean).join(' · ') }}
        </p>
        <p class="public-profile__rating">
          Рейтинг: <strong>{{ profile.rating.avg_rating.toFixed(2) }}</strong>
          ({{ profile.rating.total_reviews }} отзывов)
        </p>
        <ul class="public-profile__roles">
          <li v-if="profile.rating.as_seller_avg !== null">Продавец: {{ profile.rating.as_seller_avg }}</li>
          <li v-if="profile.rating.as_loader_avg !== null">Грузчик: {{ profile.rating.as_loader_avg }}</li>
          <li v-if="profile.rating.as_buyer_avg !== null">Покупатель: {{ profile.rating.as_buyer_avg }}</li>
        </ul>
      </header>

      <div class="public-profile__filters">
        <button
          v-for="f in filters"
          :key="f.value"
          type="button"
          :class="{ active: role === f.value }"
          @click="setRole(f.value)"
        >
          {{ f.label }}
        </button>
      </div>

      <EmptyState v-if="!reviews.length" message="Отзывов пока нет." />
      <ul v-else class="public-profile__list">
        <li v-for="item in reviews" :key="item.id">
          <strong>{{ '⭐'.repeat(item.rating) }}</strong>
          <span> · {{ item.author_name || `Пользователь #${item.author_id}` }}</span>
          <p v-if="item.review_text">{{ item.review_text }}</p>
        </li>
      </ul>

      <div v-if="page > 1 || hasNext" class="public-profile__pager">
        <button type="button" :disabled="page <= 1" @click="goPage(page - 1)">Назад</button>
        <span>Стр. {{ page }}</span>
        <button type="button" :disabled="!hasNext" @click="goPage(page + 1)">Вперёд</button>
      </div>
    </template>
  </section>
</template>

<script setup>
import EmptyState from '../../shared/ui/EmptyState.vue'
import ErrorState from '../../shared/ui/ErrorState.vue'
import LoadingState from '../../shared/ui/LoadingState.vue'
import { usePublicProfile } from './usePublicProfile'

const {
  filters,
  profile,
  reviews,
  role,
  page,
  hasNext,
  loading,
  error,
  loadAll,
  setRole,
  goPage
} = usePublicProfile()
</script>

<style scoped src="./PublicProfileView.css"></style>
