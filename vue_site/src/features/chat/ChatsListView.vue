<template>
  <section class="tt-chats" aria-labelledby="chats-title">
    <header class="tt-chats__header">
      <h1 id="chats-title">Чаты</h1>
      <p class="tt-chats__subtitle">Общение с участниками и переписки с точками продавцов</p>
    </header>

    <LoadingState v-if="loading" message="Загружаем переписки…" />
    <ErrorState v-else-if="error" :message="error" @retry="loadChats" />
    <template v-else>
      <router-link
        v-if="community"
        :to="`/chats/${community.id}`"
        class="tt-community-card"
      >
        <div class="tt-community-card__main">
          <strong class="tt-community-card__title">{{ community.title }}</strong>
          <span class="tt-community-card__subtitle">{{ community.subtitle }}</span>
          <span v-if="community.last_message_body" class="tt-community-card__preview">
            {{ community.last_message_body }}
          </span>
        </div>
        <span v-if="community.last_message_at" class="tt-chat-item__time">
          {{ formatTime(community.last_message_at) }}
        </span>
      </router-link>

      <section class="tt-chats__section" aria-label="Личные переписки">
        <h2 class="tt-chats__section-title">Личные переписки</h2>
        <EmptyState
          v-if="!directRooms.length"
          title="Переписок пока нет"
          description="Откройте карточку товара в ленте и нажмите «Уточнить → Спросить этого продавца»."
        />
        <ul v-else class="tt-chat-list">
          <li v-for="room in directRooms" :key="room.id">
            <router-link :to="`/chats/${room.id}`" class="tt-chat-item">
              <div class="tt-chat-item__top">
                <strong class="tt-chat-item__title">{{ room.title }}</strong>
                <span v-if="room.last_message_at" class="tt-chat-item__time">
                  {{ formatTime(room.last_message_at) }}
                </span>
              </div>
              <span v-if="room.subtitle" class="tt-chat-item__address">{{ room.subtitle }}</span>
              <span v-if="room.last_message_body" class="tt-chat-item__preview">
                {{ room.last_message_body }}
              </span>
            </router-link>
          </li>
        </ul>
      </section>
    </template>
  </section>
</template>

<script setup>
import EmptyState from '../../shared/ui/EmptyState.vue'
import ErrorState from '../../shared/ui/ErrorState.vue'
import LoadingState from '../../shared/ui/LoadingState.vue'
import { useChatsList } from './useChatsList'

const {
  loading,
  error,
  community,
  directRooms,
  loadChats,
  formatTime
} = useChatsList()
</script>

<style scoped src="./ChatsListView.css"></style>
