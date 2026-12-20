<template>
  <section class="tt-activity" aria-label="Журнал операций">
    <p v-if="forbidden" class="error" role="alert">Доступ только для администраторов.</p>
    <template v-else>
      <div class="tt-activity-kpi" aria-label="Сводка операций">
        <article v-for="card in summaryCards" :key="card.key" class="tt-activity-kpi__card">
          <span class="tt-activity-kpi__label">{{ card.label }}</span>
          <strong class="tt-activity-kpi__value">{{ card.value }}</strong>
        </article>
      </div>

      <form class="tt-activity-filters" @submit.prevent="applyFilters">
        <label class="tt-activity-field">
          <span>Категория</span>
          <select v-model="category" aria-label="Категория">
            <option value="">Все категории</option>
            <option value="topup">Пополнение</option>
            <option value="subscription">Подписка</option>
            <option value="withdrawal">Вывод</option>
            <option value="referral">Рефералка</option>
          </select>
        </label>

        <label class="tt-activity-field">
          <span>Статус</span>
          <select v-model="status" aria-label="Статус">
            <option value="">Все статусы</option>
            <option value="ok">Успешно</option>
            <option value="pending">Ожидает</option>
            <option value="failed">Ошибка</option>
            <option value="rejected">Отказ</option>
            <option value="replay">Повтор (replay)</option>
          </select>
        </label>

        <label class="tt-activity-field">
          <span>User ID</span>
          <input v-model.trim="userId" type="number" min="1" placeholder="Все пользователи" aria-label="User ID">
        </label>

        <div class="tt-activity-filters__actions">
          <button type="submit" :disabled="loading">Применить</button>
          <button type="button" :disabled="loading" @click="resetFilters">Сбросить</button>
        </div>
      </form>

      <LoadingState v-if="loading" message="Загружаем журнал операций…" />
      <ErrorState v-else-if="error" :message="error" @retry="loadAll" />
      <EmptyState
        v-else-if="!items.length"
        title="Событий пока нет"
        description="Попробуйте изменить фильтры или загляните позже."
      />
      <div v-else class="tt-activity-results">
        <p class="tt-activity-total">Всего записей: {{ total }}</p>
        <ul class="tt-activity-list">
          <li v-for="(item, idx) in items" :key="item.id || idx" class="tt-activity-item">
            <div class="tt-activity-item__top">
              <strong class="tt-activity-item__name">{{ item.event_name }}</strong>
              <span class="tt-badge" :class="`tt-badge--${item.status}`">
                {{ formatStatus(item.status) }}
              </span>
            </div>

            <div class="tt-activity-item__meta">
              <span v-if="item.event_category || item.category">
                {{ formatCategory(item.event_category || item.category) }}
              </span>
              <span v-if="item.subject_user_id !== null && item.subject_user_id !== undefined">
                Пользователь #{{ item.subject_user_id }}
              </span>
              <span v-if="item.amount_coins !== null && item.amount_coins !== undefined">
                Сумма: {{ item.amount_coins }} коинов
              </span>
              <span
                v-if="(item.balance_before !== null && item.balance_before !== undefined) || (item.balance_after !== null && item.balance_after !== undefined)"
              >
                Баланс: {{ item.balance_before ?? '—' }} → {{ item.balance_after ?? '—' }}
              </span>
            </div>

            <p v-if="item.metadata && item.metadata.reason" class="tt-activity-item__reason">
              Причина: {{ item.metadata.reason }}
            </p>

            <div class="tt-activity-item__bottom">
              <span class="tt-activity-item__date">{{ formatDate(item.created_at) }}</span>
            </div>
          </li>
        </ul>
      </div>
    </template>
  </section>
</template>

<script setup>
import EmptyState from '../../shared/ui/EmptyState.vue'
import ErrorState from '../../shared/ui/ErrorState.vue'
import LoadingState from '../../shared/ui/LoadingState.vue'
import { useAdminActivityLog } from './useAdminActivityLog'

const {
  items,
  total,
  summaryCards,
  loading,
  error,
  forbidden,
  category,
  status,
  userId,
  loadAll,
  applyFilters,
  resetFilters,
  formatCategory,
  formatStatus,
  formatDate
} = useAdminActivityLog()
</script>

<style scoped src="./AdminActivityLogTab.css"></style>
