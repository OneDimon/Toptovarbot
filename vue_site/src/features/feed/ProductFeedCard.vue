<template>
  <article
    class="feed-card"
    tabindex="0"
    role="button"
    :aria-label="`Открыть товар ${item.name}`"
    @click="openCard"
    @keydown.enter.prevent="openCard"
    @keydown.space.prevent="openCard"
  >
    <div v-if="hasVisiblePhoto" class="feed-card__media">
      <img
        :src="item.photo_url"
        :alt="item.name"
        class="feed-card__image"
        loading="lazy"
        @error="imageFailed = true"
      />
      <span v-if="formattedDate" class="feed-card__date-pill">
        <time :datetime="rawDate">{{ formattedDate }}</time>
      </span>
    </div>

    <div class="feed-card__body">
      <div class="feed-card__price-row">
        <strong class="feed-card__price">{{ formattedPrice }}</strong>
        <span v-if="quantityLabel" class="feed-card__qty">{{ quantityLabel }}</span>
      </div>

      <h2 class="feed-card__title">{{ item.name }}</h2>

      <div class="feed-card__meta">
        <router-link
          v-if="isAuthenticated"
          :to="'/users/' + item.user_id"
          class="feed-card__seller"
          @click.stop
        >
          {{ sellerLabel }}
        </router-link>
        <span v-else class="feed-card__seller">{{ sellerLabel }}</span>
        <span v-if="ratingLabel" class="feed-card__rating">★ {{ ratingLabel }}</span>
      </div>

      <p v-if="locationSummary" class="feed-card__location">{{ locationSummary }}</p>
      <time v-if="!hasVisiblePhoto && formattedDate" class="feed-card__date" :datetime="rawDate">
        {{ formattedDate }}
      </time>
    </div>
  </article>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
import { useProductFeedCard } from './useProductFeedCard'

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

const emit = defineEmits(['select'])

const {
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
} = useProductFeedCard(props, emit)
</script>

<style scoped src="./ProductFeedCard.css"></style>
