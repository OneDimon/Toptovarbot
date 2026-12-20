<template>
  <article class="tt-role" :class="`tt-role--${role.id}`">
    <div class="tt-role__header">
      <div class="tt-role__title-row">
        <span class="tt-role__icon" aria-hidden="true">
          <svg v-if="role.id === 'buyer'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="9" cy="21" r="1" />
            <circle cx="20" cy="21" r="1" />
            <path d="M1 1h4l2.68 13.39a2 2 0 0 0 2 1.61h9.72a2 2 0 0 0 2-1.61L23 6H6" />
          </svg>
          <svg v-else-if="role.id === 'seller'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M3 9l1-5h16l1 5" />
            <path d="M5 9v10a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9" />
            <path d="M3 9a3 3 0 0 0 6 0 3 3 0 0 0 6 0 3 3 0 0 0 6 0" />
          </svg>
          <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <rect x="1" y="3" width="15" height="13" rx="2" />
            <path d="M16 8h4l3 3v5h-7V8z" />
            <circle cx="5.5" cy="18.5" r="2.5" />
            <circle cx="18.5" cy="18.5" r="2.5" />
          </svg>
        </span>
        <div class="tt-role__title-group">
          <span class="tt-role__kicker">{{ role.kicker }}</span>
          <h2>{{ role.label }}</h2>
        </div>
      </div>
      <span class="tt-status" :class="{ 'tt-status--ready': role.ready }">
        {{ role.ready ? 'Готова к работе' : 'Нужны настройки' }}
      </span>
      <p class="tt-role__desc">{{ role.description }}</p>
    </div>

    <div class="tt-role__body">
      <div class="tt-role__summary">
        <ul v-if="role.summary.length" aria-label="Сохранённые данные">
          <li v-for="item in role.summary" :key="item">{{ item }}</li>
        </ul>
        <p v-else>Данные пока не заполнены</p>
        <p v-if="role.missing.length" class="tt-role__missing">
          Заполните {{ role.missing.map(describeMissingField).join(', ') }}.
        </p>
      </div>

      <div class="tt-role__links">
        <template v-if="role.ready">
          <router-link
            v-for="action in role.actions"
            :key="action.to"
            :to="action.to"
            class="tt-button tt-button--primary"
            :class="{ 'tt-button--live': action.live }"
          >
            <template v-if="action.live">
              <span class="tt-button__live-row">
                <span class="tt-live-dot" aria-hidden="true"></span>
                <span>{{ action.label }}</span>
                <span class="tt-live-badge">{{ action.liveBadge }}</span>
              </span>
              <span class="tt-button__sub">{{ action.liveHint }}</span>
            </template>
            <template v-else>
              {{ action.label }}
              <span
                v-if="action.badgeCount > 0"
                class="tt-count-badge"
                :aria-label="`Неотвеченных запросов: ${action.badgeCount}`"
              >{{ action.badgeCount > 99 ? '99+' : action.badgeCount }}</span>
            </template>
          </router-link>
        </template>
        <router-link
          :to="{ name: 'Profile', query: { role: role.id } }"
          :aria-label="`Настройки роли ${role.label}`"
          class="tt-button tt-button--secondary"
        >{{ role.ready ? 'Настройки' : 'Заполнить настройки' }}</router-link>
      </div>
    </div>
  </article>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
import { describeMissingField } from '../../shared/roleSettings'

defineProps({
  role: {
    type: Object,
    required: true
  }
})
</script>

<style scoped src="./CabinetRoleCard.css"></style>
