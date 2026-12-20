import { onBeforeUnmount, ref } from 'vue'
import { apiClient, normalizeApiError } from '../../shared/api/client'

export function useCatalogSearch() {
  const picker = ref(null)
  const selectedCategory = ref(null)
  const sellers = ref([])
  const loading = ref(false)
  const error = ref('')
  let sellerRequest
  const categoryLabel = category =>
    [category.category_one, category.category_two, category.category_three].filter(Boolean).join(' → ')

  function onCategory(category) {
    if (category) {
      selectCategory(category)
    } else {
      sellerRequest?.abort()
      selectedCategory.value = null
      loading.value = false
    }
  }

  async function selectCategory(category) {
    selectedCategory.value = category
    sellers.value = []
    error.value = ''
    loading.value = true
    sellerRequest?.abort()
    const request = new AbortController()
    sellerRequest = request
    try {
      const { data } = await apiClient.post('/api/v1/catalog/sellers/search', {
        category_one: category.category_one,
        category_two: category.category_two,
        category_three: category.category_three
      }, { signal: request.signal })
      if (!request.signal.aborted) sellers.value = data.sellers || []
    } catch (failure) {
      if (!request.signal.aborted) error.value = normalizeApiError(failure).message
    } finally {
      if (!request.signal.aborted) loading.value = false
    }
  }

  onBeforeUnmount(() => {
    sellerRequest?.abort()
  })

  return {
    picker,
    selectedCategory,
    sellers,
    loading,
    error,
    categoryLabel,
    onCategory
  }
}
