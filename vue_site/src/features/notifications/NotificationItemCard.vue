<template>
  <article class="notif-card" :class="{ 'notif-card--unread': !item.is_read }">
    <header class="notif-card__head">
      <div class="notif-card__badges">
        <span
          v-if="!item.is_read"
          class="notif-card__dot"
          aria-label="Непрочитано"
        ></span>
        <span class="notif-card__severity" :class="`notif-card__severity--${severityKey}`">
          {{ severityLabel }}
        </span>
        <span v-if="categoryLabel" class="notif-card__category">
          {{ categoryLabel }}
        </span>
      </div>
      <time v-if="formattedDate" class="notif-card__date" :datetime="item.created_at">
        {{ formattedDate }}
      </time>
    </header>

    <h2 class="notif-card__title">{{ item.title }}</h2>
    <p v-if="item.body" class="notif-card__body">{{ item.body }}</p>

    <footer v-if="!item.is_read || item.action_url" class="notif-card__actions">
      <button
        v-if="item.action_url"
        type="button"
        class="notif-card__cta"
        :disabled="busy"
        @click="$emit('open-action', item)"
      >
        {{ item.action_label || 'Открыть' }}
      </button>
      <button
        v-if="!item.is_read"
        type="button"
        class="notif-card__read-btn"
        :disabled="busy"
        @click="$emit('mark-read', item)"
      >
        Прочитано
      </button>
    </footer>
  </article>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
import { computed } from 'vue'

const SEVERITY_LABELS = {
  info: 'Инфо',
  success: 'Успех',
  warning: 'Важно',
  error: 'Ошибка',
  danger: 'Ошибка',
  critical: 'Критично'
}

const CATEGORY_LABELS = {
  referral: 'Реферальная программа',
  subscription: 'Подписка',
  wallet: 'Кошелёк',
  moderation: 'Модерация',
  system: 'Система',
  delivery: 'Отгрузки',
  publication: 'Публикации',
  verification: 'Проверка'
}

const props = defineProps({
  item: {
    type: Object,
    required: true
  },
  busy: {
    type: Boolean,
    default: false
  }
})

defineEmits(['mark-read', 'open-action'])

const severityKey = computed(() => {
  const raw = String(props.item.severity || 'info').toLowerCase()
  return SEVERITY_LABELS[raw] ? raw : 'info'
})

const severityLabel = computed(
  () => SEVERITY_LABELS[String(props.item.severity || 'info').toLowerCase()] || String(props.item.severity || 'Инфо')
)

const categoryLabel = computed(() => {
  if (!props.item.category) return ''
  const key = String(props.item.category).toLowerCase()
  return CATEGORY_LABELS[key] || String(props.item.category)
})

const formattedDate = computed(() => {
  const raw = props.item.created_at
  if (!raw) return ''
  const parsed = new Date(raw)
  if (Number.isNaN(parsed.getTime())) {
    return String(raw)
  }
  return parsed.toLocaleString('ru-RU', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  })
})
</script>

<style scoped src="./NotificationItemCard.css"></style>
