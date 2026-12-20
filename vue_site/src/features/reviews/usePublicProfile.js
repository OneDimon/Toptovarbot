import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { apiClient } from '../../shared/api/client'

export function usePublicProfile() {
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

  return {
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
  }
}
