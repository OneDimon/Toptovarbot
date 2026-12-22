import { computed, ref, watch } from 'vue'

export function useProductFeedCard(props, emit) {
  const imageFailed = ref(false)

  watch(
    () => props.item.photo_url,
    () => {
      imageFailed.value = false
    }
  )

  const hasVisiblePhoto = computed(() => Boolean(props.item.photo_url) && !imageFailed.value)

  const formattedPrice = computed(() => {
    const numeric = Number(props.item.price)
    if (Number.isFinite(numeric)) {
      return `${numeric.toLocaleString('ru-RU')} ₽`
    }
    return `${props.item.price ?? 0} ₽`
  })

  const quantityLabel = computed(() => {
    const qty = props.item.quantity
    if (qty === null || qty === undefined || qty === '') return ''
    const numeric = Number(qty)
    if (!Number.isFinite(numeric)) return ''
    return `~${numeric.toLocaleString('ru-RU')} шт.`
  })

  const sellerLabel = computed(
    () => props.item.seller_organization || `Продавец #${props.item.user_id}`
  )

  const locationSummary = computed(() =>
    [props.item.seller_market, props.item.seller_location_summary].filter(Boolean).join(' · ')
  )

  const ratingCount = computed(() => Number(props.item.seller_rating_count || 0))
  const ratingLabel = computed(() => {
    if (ratingCount.value <= 0) return ''
    const avg = Number(props.item.seller_rating_avg || 0)
    return `${avg.toFixed(1)} (${ratingCount.value})`
  })

  const rawDate = computed(() => props.item.published_at || props.item.date_publication || '')

  const formattedDate = computed(() => {
    if (!rawDate.value) return ''
    const parsed = new Date(rawDate.value)
    if (Number.isNaN(parsed.getTime())) {
      return String(rawDate.value)
    }
    return parsed.toLocaleDateString('ru-RU', {
      day: 'numeric',
      month: 'short',
      year: 'numeric'
    })
  })

  function openCard() {
    emit('select', props.item)
  }

  return {
    imageFailed,
    hasVisiblePhoto,
    formattedPrice,
    quantityLabel,
    sellerLabel,
    locationSummary,
    ratingLabel,
    rawDate,
    formattedDate,
    openCard
  }
}
