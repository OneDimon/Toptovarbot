import { onBeforeUnmount, ref } from 'vue'
import { apiClient, generateUuid } from '../../shared/api/client'

export function useLoaderConfirmLocation() {
  const query = ref('')
  const searching = ref(false)
  const dropdownOpen = ref(false)
  const sellers = ref([])
  const selected = ref(null)

  const textAddress = ref('')
  const commentLoader = ref('')
  const photoFile = ref(null)
  const previewUrl = ref('')
  const photoError = ref('')
  const photoRef = ref(null)

  const saving = ref(false)
  const error = ref('')
  const success = ref('')
  let debounceTimer = null

  function onQueryInput() {
    selected.value = null
    error.value = ''
    success.value = ''
    if (debounceTimer) clearTimeout(debounceTimer)
    if (query.value.length < 2) {
      sellers.value = []
      dropdownOpen.value = false
      return
    }
    debounceTimer = setTimeout(searchSellers, 250)
  }

  async function searchSellers() {
    if (query.value.length < 2) return
    searching.value = true
    dropdownOpen.value = true
    try {
      const { data } = await apiClient.get('/api/v1/moderation/sellers/search', {
        params: { q: query.value }
      })
      sellers.value = data
    } catch (err) {
      error.value = err.normalized?.message || 'Не удалось выполнить поиск.'
      sellers.value = []
    } finally {
      searching.value = false
    }
  }

  function selectSeller(seller) {
    selected.value = seller
    query.value = seller.name || seller.organization || `Продавец #${seller.seller_id}`
    dropdownOpen.value = false
    textAddress.value = seller.address || ''
    error.value = ''
    success.value = ''
  }

  function pickPhoto(file) {
    if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
    photoFile.value = file
    previewUrl.value = URL.createObjectURL(file)
    photoError.value = ''
  }

  function clearPhoto() {
    if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
    photoFile.value = null
    previewUrl.value = ''
    photoError.value = ''
  }

  onBeforeUnmount(() => {
    if (debounceTimer) clearTimeout(debounceTimer)
    if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
  })

  async function submitCheck() {
    if (!selected.value || saving.value) return
    if (!photoFile.value) {
      photoError.value = 'Прикрепите фото проверки.'
      return
    }
    saving.value = true
    error.value = ''
    success.value = ''
    try {
      const fd = new FormData()
      fd.append('file', photoFile.value)
      const { data: uploaded } = await apiClient.post('/api/v1/moderation/photos', fd, {
        headers: { 'Content-Type': 'multipart/form-data' }
      })
      await apiClient.post(
        '/api/v1/moderation/location-checks',
        {
          seller_id: selected.value.seller_id,
          text_address: textAddress.value,
          photo: uploaded.photo_url,
          comment_loader: commentLoader.value || null
        },
        { headers: { 'Idempotency-Key': generateUuid() } }
      )
      success.value = 'Проверка отправлена администратору.'
      selected.value = null
      query.value = ''
      sellers.value = []
      clearPhoto()
      photoRef.value?.reset()
      commentLoader.value = ''
    } catch (err) {
      error.value = err.normalized?.message || 'Не удалось отправить проверку.'
    } finally {
      saving.value = false
    }
  }

  return {
    query,
    searching,
    dropdownOpen,
    sellers,
    selected,
    textAddress,
    commentLoader,
    previewUrl,
    photoError,
    photoRef,
    saving,
    error,
    success,
    onQueryInput,
    selectSeller,
    pickPhoto,
    clearPhoto,
    submitCheck
  }
}
