<template>
  <section class="notif-view" aria-labelledby="notifications-title">
    <header class="notif-header">
      <div>
        <h1 id="notifications-title" class="notif-header__title">Уведомления</h1>
        <p class="notif-header__subtitle">
          Системные события, статус подписки и реферальные начисления
        </p>
      </div>
      <button
        v-if="unreadCount > 0"
        type="button"
        class="notif-read-all-btn"
        :disabled="markingAll || loading"
        @click="markAllRead"
      >
        {{ markingAll ? 'Отмечаем…' : 'Прочитать все' }}
      </button>
    </header>

    <div class="notif-filters">
      <div class="notif-filters__tabs" role="group" aria-label="Фильтр прочтения">
        <button
          type="button"
          class="notif-filter-btn"
          :class="{ 'is-active': !unreadOnly }"
          :aria-pressed="!unreadOnly"
          :disabled="loading"
          @click="setUnreadFilter(false)"
        >
          Все
        </button>
        <button
          type="button"
          class="notif-filter-btn"
          :class="{ 'is-active': unreadOnly }"
          :aria-pressed="unreadOnly"
          :disabled="loading"
          @click="setUnreadFilter(true)"
        >
          Непрочитанные
        </button>
      </div>

      <select
        v-model="category"
        class="notif-filter-select"
        aria-label="Категория уведомлений"
        :disabled="loading"
        @change="loadNotifications"
      >
        <option value="">Все категории</option>
        <option value="referral">Реферальная программа</option>
        <option value="subscription">Подписка</option>
        <option value="wallet">Кошелёк</option>
        <option value="moderation">Модерация</option>
        <option value="system">Система</option>
      </select>
    </div>

    <LoadingState v-if="loading" message="Загружаем уведомления…" />
    <ErrorState v-else-if="error && !items.length" :message="error" @retry="loadNotifications" />
    <EmptyState
      v-else-if="!items.length"
      title="Уведомлений пока нет"
      :description="unreadOnly ? 'Непрочитанных уведомлений нет.' : 'Новые события появятся здесь.'"
    />
    <div v-else class="notif-list">
      <ErrorState v-if="error" :message="error" @retry="loadNotifications" />
      <NotificationItemCard
        v-for="item in items"
        :key="item.id"
        :item="item"
        :busy="busyId === item.id || markingAll"
        @mark-read="markRead"
        @open-action="openAction"
      />
    </div>
  </section>
</template>

<script setup>
import EmptyState from '../../shared/ui/EmptyState.vue'
import ErrorState from '../../shared/ui/ErrorState.vue'
import LoadingState from '../../shared/ui/LoadingState.vue'
import NotificationItemCard from './NotificationItemCard.vue'
import { useNotifications } from './useNotifications'

const {
  items,
  unreadCount,
  loading,
  error,
  category,
  unreadOnly,
  busyId,
  markingAll,
  loadNotifications,
  markRead,
  markAllRead,
  openAction,
  setUnreadFilter
} = useNotifications()
</script>

<style scoped src="./NotificationsView.css"></style>
