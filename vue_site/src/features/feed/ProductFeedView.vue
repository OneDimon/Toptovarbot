<template>
  <section class="feed-view">
    <header class="feed-header">
      <h1 class="feed-header__title">Лента товаров</h1>
      <p class="feed-header__subtitle">Свежие публикации продавцов в формате канала</p>
    </header>

    <aside v-if="!isAuthenticated" class="feed-guest-banner" aria-label="Вход в кабинет">
      <p class="feed-guest-banner__text">
        Войдите в кабинет, чтобы открывать профили продавцов и пользоваться всеми разделами.
      </p>
      <router-link to="/login" class="tt-button tt-button--primary">Войти в кабинет</router-link>
    </aside>

    <form class="feed-filters" @submit.prevent="applyFilters">
      <input
        v-model="q"
        type="search"
        class="feed-filters__input"
        placeholder="Поиск по товарам и описанию"
        aria-label="Поиск по товарам"
      />
      <select v-model="category" class="feed-filters__select" aria-label="Категория">
        <option value="">Все категории</option>
        <option v-for="cat in categories" :key="cat" :value="cat">
          {{ cat }}
        </option>
      </select>
      <select v-model="market" class="feed-filters__select" aria-label="Рынок">
        <option value="">Все рынки</option>
        <option v-for="mkt in markets" :key="mkt" :value="mkt">
          {{ mkt }}
        </option>
      </select>
      <div class="feed-filters__actions">
        <button type="submit" class="feed-filters__submit" :disabled="loading">Показать</button>
        <button
          type="button"
          class="feed-filters__reset"
          :disabled="loading"
          @click="resetFilters"
        >
          Сбросить
        </button>
      </div>
    </form>

    <LoadingState v-if="loading" message="Загружаем ленту товаров…" />
    <ErrorState v-else-if="error && !items.length" :message="error" @retry="loadInitial" />
    <EmptyState
      v-else-if="!items.length"
      title="Публикаций пока нет"
      description="Попробуйте изменить фильтры или загляните позже."
    />
    <div v-else class="feed-stream">
      <ProductFeedCard
        v-for="item in items"
        :key="item.id"
        :item="item"
        :is-authenticated="isAuthenticated"
        @select="openDetail"
      />

      <ErrorState v-if="error" :message="error" @retry="loadMore" />

      <div v-if="hasMore" class="feed-load-more">
        <button
          type="button"
          class="feed-load-more__btn"
          :disabled="loadingMore"
          @click="loadMore"
        >
          {{ loadingMore ? 'Загружаем…' : 'Загрузить ещё' }}
        </button>
      </div>
    </div>

    <ProductFeedDetailModal
      v-if="selectedItem"
      :item="selectedItem"
      :is-authenticated="isAuthenticated"
      :has-subscription="hasSubscription"
      @close="closeDetail"
    />
  </section>
</template>

<script setup>
import EmptyState from '../../shared/ui/EmptyState.vue'
import ErrorState from '../../shared/ui/ErrorState.vue'
import LoadingState from '../../shared/ui/LoadingState.vue'
import ProductFeedCard from './ProductFeedCard.vue'
import ProductFeedDetailModal from './ProductFeedDetailModal.vue'
import { useProductFeed } from './useProductFeed'

const {
  items,
  categories,
  markets,
  q,
  category,
  market,
  loading,
  loadingMore,
  error,
  hasMore,
  selectedItem,
  isAuthenticated,
  hasSubscription,
  openDetail,
  closeDetail,
  loadInitial,
  loadMore,
  applyFilters,
  resetFilters
} = useProductFeed()
</script>

<style scoped src="./ProductFeedView.css"></style>
