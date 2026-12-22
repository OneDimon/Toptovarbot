<template>
  <section class="tt-room" aria-label="Чат">
    <header class="tt-room__header">
      <router-link to="/chats" class="tt-room__back">← Чаты</router-link>
      <div v-if="room" class="tt-room__meta">
        <h1 class="tt-room__title">{{ room.title }}</h1>
        <p v-if="room.subtitle" class="tt-room__subtitle">{{ room.subtitle }}</p>
      </div>
    </header>

    <LoadingState v-if="loading" message="Загружаем сообщения…" />
    <ErrorState v-else-if="error && !room" :message="error" @retry="loadInitial(false)" />
    <template v-else>
      <div
        ref="messagesContainerRef"
        class="tt-room__messages"
        @scroll.passive="onMessagesScroll"
      >
        <p v-if="loadingMore" class="tt-room__loading-more" role="status">
          Загружаем ранние…
        </p>
        <button
          v-else-if="hasMore"
          type="button"
          class="tt-room__earlier"
          @click="loadEarlier"
        >
          Загрузить ранние сообщения
        </button>

        <EmptyState
          v-if="!messages.length"
          title="Сообщений пока нет"
          description="Напишите первое сообщение."
        />

        <ul v-else class="tt-msg-list">
          <li
            v-for="msg in messages"
            :key="msg.id"
            class="tt-msg"
            :class="{ 'tt-msg--mine': msg.is_mine }"
          >
            <div class="tt-msg__bubble">
              <div v-if="!msg.is_mine" class="tt-msg__sender">{{ msg.sender_name }}</div>
              <p class="tt-msg__body">{{ msg.body }}</p>
              <time class="tt-msg__time">{{ formatTime(msg.created_at) }}</time>
            </div>
          </li>
        </ul>
      </div>

      <p v-if="sendError" class="tt-room__error" role="alert">{{ sendError }}</p>

      <form class="tt-room__composer" @submit.prevent="submitMessage">
        <textarea
          v-model="draft"
          rows="2"
          maxlength="2000"
          placeholder="Напишите сообщение…"
          aria-label="Текст сообщения"
          :disabled="sending"
          @keydown.enter.exact.prevent="submitMessage"
        />
        <button type="submit" :disabled="sending || !draft.trim()">
          {{ sending ? 'Отправка…' : 'Отправить' }}
        </button>
      </form>
    </template>
  </section>
</template>

<script setup>
import EmptyState from '../../shared/ui/EmptyState.vue'
import ErrorState from '../../shared/ui/ErrorState.vue'
import LoadingState from '../../shared/ui/LoadingState.vue'
import { useChatRoom } from './useChatRoom'

const {
  messagesContainerRef,
  loading,
  loadingMore,
  sending,
  error,
  sendError,
  room,
  messages,
  hasMore,
  draft,
  loadInitial,
  loadEarlier,
  onMessagesScroll,
  submitMessage,
  formatTime
} = useChatRoom()
</script>

<style scoped src="./ChatRoomView.css"></style>
