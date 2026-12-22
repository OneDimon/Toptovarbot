<template>
  <div class="tt-chat-widget">
    <section
      v-if="isOpen"
      class="tt-chat-popup"
      role="dialog"
      aria-label="Мини-чат"
    >
      <header class="tt-chat-popup__header">
        <button
          v-if="activeRoomId"
          type="button"
          class="tt-chat-popup__icon-btn"
          aria-label="К списку чатов"
          @click="backToList"
        >
          ←
        </button>
        <div class="tt-chat-popup__title-wrap">
          <strong class="tt-chat-popup__title">
            {{ activeRoomId ? (activeRoom?.title || 'Чат') : 'Чаты' }}
          </strong>
          <span v-if="activeRoomId && activeRoom?.subtitle" class="tt-chat-popup__subtitle">
            {{ activeRoom.subtitle }}
          </span>
        </div>
        <div class="tt-chat-popup__controls">
          <button
            type="button"
            class="tt-chat-popup__icon-btn"
            aria-label="Открыть на весь экран"
            @click="openFullPage"
          >
            ↗
          </button>
          <button
            type="button"
            class="tt-chat-popup__icon-btn"
            aria-label="Закрыть мини-чат"
            @click="closeWidget"
          >
            ×
          </button>
        </div>
      </header>

      <div v-if="!activeRoomId" class="tt-chat-popup__list">
        <p v-if="loadingList" class="tt-chat-popup__status">Загружаем чаты…</p>
        <p v-else-if="listError" class="tt-chat-popup__error" role="alert">{{ listError }}</p>
        <template v-else>
          <button
            v-if="community"
            type="button"
            class="tt-chat-popup__room-btn tt-chat-popup__room-btn--community"
            @click="selectRoom(community.id)"
          >
            <strong>{{ community.title }}</strong>
            <span>{{ community.subtitle }}</span>
          </button>

          <button
            v-for="room in directRooms"
            :key="room.id"
            type="button"
            class="tt-chat-popup__room-btn"
            @click="selectRoom(room.id)"
          >
            <strong>{{ room.title }}</strong>
            <span v-if="room.subtitle">{{ room.subtitle }}</span>
            <span v-if="room.last_message_body" class="tt-chat-popup__preview">{{ room.last_message_body }}</span>
          </button>

          <p v-if="!directRooms.length" class="tt-chat-popup__status">
            Личных переписок пока нет.
          </p>
        </template>
      </div>

      <template v-else>
        <div
          ref="messagesContainerRef"
          class="tt-chat-popup__messages"
          @scroll.passive="onMessagesScroll"
        >
          <p v-if="loadingRoom" class="tt-chat-popup__status">Загружаем сообщения…</p>
          <p v-else-if="roomError" class="tt-chat-popup__error" role="alert">{{ roomError }}</p>
          <template v-else>
            <p v-if="loadingMore" class="tt-chat-popup__status" role="status">
              Загружаем ранние…
            </p>
            <button
              v-else-if="hasMore"
              type="button"
              class="tt-chat-popup__earlier"
              @click="loadEarlier"
            >
              Загрузить ранние
            </button>

            <p v-if="!messages.length" class="tt-chat-popup__status">Сообщений пока нет.</p>
            <ul v-else class="tt-chat-popup__msg-list">
              <li
                v-for="msg in messages"
                :key="msg.id"
                class="tt-chat-popup__msg"
                :class="{ 'tt-chat-popup__msg--mine': msg.is_mine }"
              >
                <div class="tt-chat-popup__bubble">
                  <div v-if="!msg.is_mine" class="tt-chat-popup__sender">{{ msg.sender_name }}</div>
                  <p class="tt-chat-popup__body">{{ msg.body }}</p>
                  <time class="tt-chat-popup__time">{{ formatTime(msg.created_at) }}</time>
                </div>
              </li>
            </ul>
          </template>
        </div>

        <p v-if="sendError" class="tt-chat-popup__send-error" role="alert">{{ sendError }}</p>
        <form class="tt-chat-popup__composer" @submit.prevent="submitMessage">
          <input
            v-model="draft"
            type="text"
            maxlength="2000"
            placeholder="Написать…"
            aria-label="Сообщение в мини-чате"
            :disabled="sending"
          />
          <button type="submit" :disabled="sending || !draft.trim()">→</button>
        </form>
      </template>
    </section>

    <button
      v-if="!isOpen"
      type="button"
      class="tt-chat-fab"
      aria-label="Открыть мини-чат"
      @click="toggleWidget"
    >
      💬 Чаты
    </button>
  </div>
</template>

<script setup>
import { useChatFloatingWidget } from './useChatFloatingWidget'

const {
  isOpen,
  activeRoomId,
  loadingList,
  listError,
  community,
  directRooms,
  messagesContainerRef,
  loadingRoom,
  loadingMore,
  sending,
  roomError,
  sendError,
  activeRoom,
  messages,
  hasMore,
  draft,
  toggleWidget,
  closeWidget,
  selectRoom,
  backToList,
  loadEarlier,
  onMessagesScroll,
  submitMessage,
  openFullPage,
  formatTime
} = useChatFloatingWidget()
</script>

<style scoped src="./ChatFloatingWidget.css"></style>
