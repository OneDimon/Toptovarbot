<template>
  <article class="feed-card">
    <header class="feed-card__head">
      <div class="feed-card__author">
        <router-link
          v-if="isAuthenticated"
          :to="'/users/' + item.user_id"
          class="feed-card__author-link"
        >
          {{ sellerLabel }}
        </router-link>
        <span v-else class="feed-card__author-name">{{ sellerLabel }}</span>
        <span v-if="locationSummary" class="feed-card__location">{{ locationSummary }}</span>
      </div>
      <div class="feed-card__meta-right">
        <span v-if="!hasVisiblePhoto" class="feed-card__price-badge">{{ formattedPrice }}</span>
        <time v-if="formattedDate" class="feed-card__date" :datetime="rawDate">
          {{ formattedDate }}
        </time>
      </div>
    </header>

    <div v-if="hasVisiblePhoto" class="feed-card__media">
      <img
        :src="item.photo_url"
        :alt="item.name"
        class="feed-card__image"
        loading="lazy"
        @error="imageFailed = true"
      />
      <span class="feed-card__price-pill">{{ formattedPrice }}</span>
    </div>

    <div class="feed-card__body">
      <h2 class="feed-card__title">{{ item.name }}</h2>
      <p v-if="item.description" class="feed-card__description">{{ item.description }}</p>

      <ul v-if="categoryChips.length" class="feed-card__tags" aria-label="Категории товара">
        <li
          v-for="(chip, index) in categoryChips"
          :key="`${index}-${chip}`"
          class="feed-card__tag"
        >
          #{{ chip }}
        </li>
      </ul>
    </div>
  </article>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
import { computed, ref, watch } from 'vue'

const props = defineProps({
  item: {
    type: Object,
    required: true
  },
  isAuthenticated: {
    type: Boolean,
    default: false
  }
})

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

const sellerLabel = computed(
  () => props.item.seller_organization || `Продавец #${props.item.user_id}`
)

const locationSummary = computed(() =>
  [props.item.seller_market, props.item.seller_location_summary].filter(Boolean).join(' · ')
)

const categoryChips = computed(() =>
  [props.item.category, props.item.category_two, props.item.category_three].filter(Boolean)
)

const rawDate = computed(() => props.item.published_at || props.item.date_publication || '')

const formattedDate = computed(() => {
  if (!rawDate.value) return ''
  const parsed = new Date(rawDate.value)
  if (Number.isNaN(parsed.getTime())) {
    return String(rawDate.value)
  }
  if (props.item.published_at) {
    return parsed.toLocaleString('ru-RU', {
      day: 'numeric',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit'
    })
  }
  return parsed.toLocaleDateString('ru-RU', {
    day: 'numeric',
    month: 'short',
    year: 'numeric'
  })
})
</script>

<style scoped src="./ProductFeedCard.css"></style>
