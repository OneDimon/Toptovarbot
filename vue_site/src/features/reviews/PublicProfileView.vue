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
import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { apiClient } from '../../shared/api/client'
import EmptyState from '../../shared/ui/EmptyState.vue'
import ErrorState from '../../shared/ui/ErrorState.vue'
import LoadingState from '../../shared/ui/LoadingState.vue'

const route = useRoute()
const filters = [
  { value: 'all', label: 'Все' },
  { value: 'seller', label: 'Продавец' },
  { value: 'loader', label: 'Грузчик' },
  { value: 'buyer', label: 'Покупатель' }
]

const profile = ref(null)
const reviews = ref([])
const role = ref('all')
const page = ref(1)
const hasNext = ref(false)
const loading = ref(true)
const error = ref('')

async function loadReviews() {
  const { data } = await apiClient.get(`/api/v1/users/${route.params.userId}/reviews`, {
    params: { role: role.value, page: page.value, limit: 10 }
  })
  reviews.value = data.items
  hasNext.value = data.has_next
}

async function loadAll() {
  loading.value = true
  error.value = ''
  try {
    const { data } = await apiClient.get(`/api/v1/users/${route.params.userId}/profile`)
    profile.value = data
    await loadReviews()
  } catch (err) {
    error.value = err.normalized?.message || 'Не удалось загрузить профиль.'
  } finally {
    loading.value = false
  }
}

async function setRole(nextRole) {
  role.value = nextRole
  page.value = 1
  error.value = ''
  try {
    await loadReviews()
  } catch (err) {
    error.value = err.normalized?.message || 'Не удалось загрузить отзывы.'
  }
}

async function goPage(nextPage) {
  page.value = nextPage
  error.value = ''
  try {
    await loadReviews()
  } catch (err) {
    error.value = err.normalized?.message || 'Не удалось загрузить отзывы.'
  }
}

onMounted(loadAll)
watch(() => route.params.userId, loadAll)
</script>

<style scoped>
.public-profile { max-width: 720px; margin: 0 auto; padding: 16px; display: grid; gap: 14px; }
.public-profile__filters, .public-profile__pager { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
.public-profile__filters button.active { background: #2563eb; color: #fff; }
.public-profile__list { list-style: none; padding: 0; display: grid; gap: 10px; }
.public-profile__list li { padding: 10px; border: 1px solid #e2e8f0; border-radius: 10px; }
</style>
