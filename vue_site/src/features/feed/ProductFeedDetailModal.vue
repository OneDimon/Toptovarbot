<template>
  <div class="feed-modal-backdrop" @click.self="closeModal">
    <div
      class="feed-modal"
      role="dialog"
      aria-modal="true"
      :aria-label="item.name"
    >
      <header class="feed-modal__header">
        <h2 class="feed-modal__title">{{ item.name }}</h2>
        <button
          type="button"
          class="feed-modal__close"
          aria-label="Закрыть карточку"
          @click="closeModal"
        >
          ×
        </button>
      </header>

      <div class="feed-modal__content">
        <div v-if="hasVisiblePhoto" class="feed-modal__media">
          <img
            :src="item.photo_url"
            :alt="item.name"
            class="feed-modal__image"
            @error="imageFailed = true"
          />
        </div>

        <div class="feed-modal__price-row">
          <strong class="feed-modal__price">{{ formattedPrice }}</strong>
          <time v-if="formattedDate" class="feed-modal__date" :datetime="rawDate">
            Прибыло: {{ formattedDate }}
          </time>
        </div>

        <div class="feed-modal__stock-box">
          <div class="feed-modal__stock-row">
            <span>Количество: <strong>{{ quantityDisplay }}</strong></span>
            <button
              type="button"
              class="feed-modal__clarify-btn"
              @click="toggleClarify"
            >
              Уточнить
            </button>
          </div>
          <p class="feed-modal__disclaimer">
            Наличие не всегда соответствует — это опт, партию могут забрать в любой момент.
          </p>
        </div>

        <div v-if="showClarifyOptions" class="feed-modal__options" aria-label="Варианты уточнения">
          <button
            type="button"
            class="feed-modal__option feed-modal__option--btn"
            :disabled="openingChat"
            @click="startSellerChat"
          >
            <strong>{{ openingChat ? 'Открываем чат…' : 'Спросить этого продавца' }}</strong>
            <span>Откроем постоянный личный чат с точкой продавца</span>
          </button>
          <p v-if="chatError" class="feed-modal__chat-error" role="alert">{{ chatError }}</p>

          <router-link :to="surveyTarget" class="feed-modal__option feed-modal__option--accent" @click="closeModal">
            <strong>Опросить всех продавцов онлайн (15–30 мин)</strong>
            <span>Разошлём запрос продавцам в этой категории и соберём актуальные ответы</span>
          </router-link>

          <aside v-if="!hasSubscription" class="feed-modal__sub-hint">
            <p>Оформите подписку, чтобы без ограничений опрашивать продавцов и открывать контакты.</p>
            <router-link to="/subscription" class="feed-modal__sub-link" @click="closeModal">
              Перейти к подписке
            </router-link>
          </aside>
        </div>

        <div class="feed-modal__seller-box">
          <div class="feed-modal__seller-row">
            <strong>{{ sellerLabel }}</strong>
            <span v-if="ratingLabel" class="feed-modal__rating">★ {{ ratingLabel }}</span>
          </div>
          <p v-if="locationSummary" class="feed-modal__location">{{ locationSummary }}</p>
        </div>

        <p v-if="item.description" class="feed-modal__description">{{ item.description }}</p>

        <ul v-if="categoryChips.length" class="feed-modal__tags" aria-label="Категории товара">
          <li v-for="(chip, index) in categoryChips" :key="`${index}-${chip}`" class="feed-modal__tag">
            #{{ chip }}
          </li>
        </ul>
      </div>
    </div>
  </div>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
import { useProductFeedDetail } from './useProductFeedDetail'

const props = defineProps({
  item: {
    type: Object,
    required: true
  },
  isAuthenticated: {
    type: Boolean,
    default: false
  },
  hasSubscription: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['close'])

const {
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
  surveyTarget,
  toggleClarify,
  startSellerChat,
  closeModal
} = useProductFeedDetail(props, emit)
</script>

<style scoped src="./ProductFeedDetailModal.css"></style>
