import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { normalizeApiError } from '../../shared/api/client'
import { openDirectChat } from '../chat/api'

export function useProductFeedDetail(props, emit) {
  const router = useRouter()
  const showClarifyOptions = ref(false)
  const imageFailed = ref(false)
  const openingChat = ref(false)
  const chatError = ref('')

  const hasVisiblePhoto = computed(() => Boolean(props.item?.photo_url) && !imageFailed.value)

  const formattedPrice = computed(() => {
    const numeric = Number(props.item?.price)
    if (Number.isFinite(numeric)) {
      return `${numeric.toLocaleString('ru-RU')} ₽`
    }
    return `${props.item?.price ?? 0} ₽`
  })

  const quantityDisplay = computed(() => {
    const qty = props.item?.quantity
    if (qty === null || qty === undefined || qty === '') {
      return 'По запросу'
    }
    const numeric = Number(qty)
    if (!Number.isFinite(numeric)) return 'По запросу'
    return `~${numeric.toLocaleString('ru-RU')} шт.`
  })

  const sellerLabel = computed(
    () => props.item?.seller_organization || `Продавец #${props.item?.user_id}`
  )

  const locationSummary = computed(() =>
    [props.item?.seller_market, props.item?.seller_location_summary].filter(Boolean).join(' · ')
  )

  const ratingLabel = computed(() => {
    const count = Number(props.item?.seller_rating_count || 0)
    if (count <= 0) return ''
    return `${Number(props.item?.seller_rating_avg || 0).toFixed(1)} (${count})`
  })

  const categoryChips = computed(() =>
    [props.item?.category, props.item?.category_two, props.item?.category_three].filter(Boolean)
  )

  const rawDate = computed(() => props.item?.published_at || props.item?.date_publication || '')

  const formattedDate = computed(() => {
    if (!rawDate.value) return ''
    const parsed = new Date(rawDate.value)
    if (Number.isNaN(parsed.getTime())) return String(rawDate.value)
    if (props.item?.published_at) {
      return parsed.toLocaleString('ru-RU', {
        day: 'numeric',
        month: 'long',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
      })
    }
    return parsed.toLocaleDateString('ru-RU', {
      day: 'numeric',
      month: 'long',
      year: 'numeric'
    })
  })

  const sellerContactTarget = computed(() =>
    props.isAuthenticated
      ? `/users/${props.item?.user_id}`
      : '/login?redirect=/feed'
  )

  const surveyTarget = computed(() =>
    props.isAuthenticated
      ? '/surveys/new'
      : '/login?redirect=/surveys/new'
  )

  function toggleClarify() {
    showClarifyOptions.value = !showClarifyOptions.value
    chatError.value = ''
  }

  async function startSellerChat() {
    if (!props.isAuthenticated) {
      closeModal()
      router.push('/login?redirect=/feed')
      return
    }
    if (openingChat.value || !props.item?.user_id) return
    openingChat.value = true
    chatError.value = ''
    try {
      const room = await openDirectChat(props.item.user_id)
      closeModal()
      router.push(`/chats/${room.id}`)
    } catch (err) {
      chatError.value = normalizeApiError(err).message
    } finally {
      openingChat.value = false
    }
  }

  function closeModal() {
    emit('close')
  }

  function onKeydown(event) {
    if (event.key === 'Escape') {
      closeModal()
    }
  }

  onMounted(() => {
    window.addEventListener('keydown', onKeydown)
  })

  onBeforeUnmount(() => {
    window.removeEventListener('keydown', onKeydown)
  })

  return {
    showClarifyOptions,
    imageFailed,
    openingChat,
    chatError,
    hasVisiblePhoto,
    formattedPrice,
    quantityDisplay,
    sellerLabel,
    locationSummary,
    ratingLabel,
    categoryChips,
    rawDate,
    formattedDate,
    sellerContactTarget,
    surveyTarget,
    toggleClarify,
    startSellerChat,
    closeModal
  }
}
