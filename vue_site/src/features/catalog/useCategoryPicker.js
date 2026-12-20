import { nextTick, onBeforeUnmount, ref } from 'vue'
import { apiClient, normalizeApiError } from '../../shared/api/client'

export function useCategoryPicker(props, emit) {
  const query = ref('')
  const categories = ref([])
  const menuOpen = ref(false)
  const active = ref(-1)
  const suggesting = ref(false)
  const categoryError = ref('')
  let timer
  let categoryRequest
  let lastSelection

  const listId = `${props.id}-options`
  const optionId = index => `${props.id}-option-${index}`
  const categoryLabel = category =>
    [category.category_one, category.category_two, category.category_three].filter(Boolean).join(' → ')

  function closeSuggestions() {
    clearTimeout(timer)
    categoryRequest?.abort()
    categoryRequest = undefined
    menuOpen.value = false
    suggesting.value = false
    active.value = -1
  }

  function closeIfOutside(event) {
    if (!event.currentTarget.contains(event.relatedTarget)) closeSuggestions()
  }

  function changeQuery(value) {
    query.value = value
    closeSuggestions()
    categories.value = []
    categoryError.value = ''
    if (!value.trim() || exactSelection()) return
    menuOpen.value = true
    suggesting.value = true
    timer = setTimeout(searchCategories, 220)
  }

  function editQuery(value) {
    emit('select', null)
    changeQuery(value)
  }

  function exactSelection() {
    if (!lastSelection) return null
    const path = query.value.split('→').map(part => part.trim()).filter(Boolean)
    const levels = [lastSelection.category_one, lastSelection.category_two, lastSelection.category_three].filter(Boolean)
    if (!path.length || !path.every((part, index) => part.toLowerCase() === levels[index]?.toLowerCase())) return null
    if (path.length === levels.length) return lastSelection
    if (!props.allowParent) return null
    return { category_one: levels[0], category_two: path.length > 1 ? levels[1] : '', category_three: '' }
  }

  function openSuggestions() {
    if (query.value.trim() && !menuOpen.value && !exactSelection()) changeQuery(query.value)
  }

  async function searchCategories() {
    clearTimeout(timer)
    const parts = query.value.split('→').map(part => part.trim())
    const term = parts.at(-1)
    if (!term && parts.length === 1) return
    const params = { q: term, limit: 12 }
    if (parts.length > 1) params.category_one = parts[0]
    if (parts.length > 2) params.category_two = parts[1]
    categoryRequest?.abort()
    const request = new AbortController()
    categoryRequest = request
    menuOpen.value = true
    suggesting.value = true
    categoryError.value = ''
    try {
      const { data } = await apiClient.get('/api/v1/catalog/categories/search', {
        params,
        signal: request.signal
      })
      if (!request.signal.aborted) {
        categories.value = data.items || []
        active.value = -1
      }
    } catch (failure) {
      if (!request.signal.aborted) categoryError.value = normalizeApiError(failure).message
    } finally {
      if (!request.signal.aborted) suggesting.value = false
    }
  }

  function moveSelection(direction) {
    if (!menuOpen.value) {
      openSuggestions()
      return
    }
    const count = categories.value.length
    if (!count) return
    active.value = active.value < 0 && direction < 0 ? count - 1 : (active.value + direction + count) % count
    nextTick(() => document.getElementById(optionId(active.value))?.scrollIntoView({ block: 'nearest' }))
  }

  function submitSearch() {
    const match = (menuOpen.value && categories.value[active.value]) || exactSelection()
    if (match) selectCategory(match)
    else if (categories.value.length === 1) selectCategory(categories.value[0])
    else searchCategories()
  }

  function selectCategory(category) {
    closeSuggestions()
    if (category.id) lastSelection = category
    query.value = categoryLabel(category)
    emit('select', category)
  }

  function handleEnter(event) {
    if (!menuOpen.value) return
    event.preventDefault()
    submitSearch()
  }

  function reset() {
    closeSuggestions()
    query.value = ''
    lastSelection = undefined
    categories.value = []
    categoryError.value = ''
    emit('select', null)
  }

  onBeforeUnmount(closeSuggestions)

  return {
    query,
    categories,
    menuOpen,
    active,
    suggesting,
    categoryError,
    listId,
    optionId,
    categoryLabel,
    closeSuggestions,
    closeIfOutside,
    editQuery,
    openSuggestions,
    moveSelection,
    submitSearch,
    selectCategory,
    handleEnter,
    reset
  }
}
