<template>
  <section class="tt-referral" aria-labelledby="referral-title">
    <header class="tt-referral__header">
      <div>
        <h1 id="referral-title">Реферальный кабинет</h1>
        <p class="tt-referral__subtitle">
          Приглашения, показатели активности, ранги и структура команды.
        </p>
      </div>
      <router-link to="/" class="tt-link-btn">В кабинет</router-link>
    </header>

    <LoadingState v-if="loading" message="Загружаем реферальные данные" />
    <ErrorState v-else-if="error" :message="error" @retry="loadData" />

    <template v-else>
      <section v-if="summary" class="tt-card tt-invite">
        <h2>Ваша реферальная ссылка</h2>
        <div class="tt-invite__row">
          <input type="text" readonly :value="summary.invite_link" aria-label="Реферальная ссылка" />
          <button type="button" @click="copyInviteLink">{{ copied ? 'Скопировано' : 'Скопировать ссылку' }}</button>
        </div>
      </section>

      <section v-if="summary" class="tt-metrics-grid" aria-label="Показатели">
        <article class="tt-metric">
          <span class="tt-metric__label">Текущий статус</span>
          <strong class="tt-metric__value">{{ summary.status }}</strong>
        </article>
        <article class="tt-metric">
          <span class="tt-metric__label">Прошлый статус</span>
          <strong class="tt-metric__value">{{ summary.last_status || 'Не присвоен' }}</strong>
        </article>
        <article class="tt-metric">
          <span class="tt-metric__label">Потенциальный статус</span>
          <strong class="tt-metric__value">{{ summary.potential_status || 'Не присвоен' }}</strong>
        </article>
        <article class="tt-metric">
          <span class="tt-metric__label">Баллы / Баланс</span>
          <strong class="tt-metric__value">{{ summary.balance }}</strong>
        </article>
        <article class="tt-metric">
          <span class="tt-metric__label">Личный объём (ЛО)</span>
          <strong class="tt-metric__value">{{ summary.points }}</strong>
        </article>
        <article class="tt-metric">
          <span class="tt-metric__label">Групповой объём (ГО)</span>
          <strong class="tt-metric__value">{{ summary.group_points }}</strong>
        </article>
        <article class="tt-metric">
          <span class="tt-metric__label">Совокупный объём (СОП / НСО)</span>
          <strong class="tt-metric__value">{{ summary.sop }}</strong>
        </article>
        <article class="tt-metric">
          <span class="tt-metric__label">Прямые рефералы</span>
          <strong class="tt-metric__value">{{ summary.total_direct }} ({{ summary.active_direct }} акт. / {{ summary.inactive_direct }} неакт.)</strong>
        </article>
        <article class="tt-metric">
          <span class="tt-metric__label">НСО (накоп.)</span>
          <strong class="tt-metric__value">{{ summary.nso ?? summary.sop }}</strong>
        </article>
        <article class="tt-metric">
          <span class="tt-metric__label">ЛГО</span>
          <strong class="tt-metric__value">{{ summary.lgo ?? 0 }}</strong>
        </article>
        <article class="tt-metric">
          <span class="tt-metric__label">СГО</span>
          <strong class="tt-metric__value">{{ summary.sgo ?? 0 }}</strong>
        </article>
        <article class="tt-metric">
          <span class="tt-metric__label">Несгораемое звание</span>
          <strong class="tt-metric__value">{{ summary.locked_min_rank || 'ASSISTANT' }}</strong>
        </article>
      </section>

      <section
        v-if="summary?.next_rank || summary?.keep_rank_shortfall || summary?.next_rank_shortfall"
        class="tt-card tt-next-rank"
      >
        <h2 v-if="summary.next_rank">Прогресс до статуса {{ summary.next_rank.rank_name }}</h2>
        <h2 v-else>Условия звания</h2>
        <p v-if="summary.next_rank">
          Порог НСО: <strong>{{ summary.next_rank.min_nso }}</strong> ·
          Осталось набрать: <strong>{{ summary.next_rank.nso_remaining }}</strong>
        </p>
        <p v-if="summary.keep_rank_shortfall" class="tt-shortfall">
          Для сохранения звания ({{ summary.status }}): осталось
          ЛО <strong>{{ summary.keep_rank_shortfall.lo_remaining ?? 0 }}</strong> ·
          ЛГО <strong>{{ summary.keep_rank_shortfall.lgo_remaining ?? 0 }}</strong> ·
          НСО <strong>{{ summary.keep_rank_shortfall.nso_remaining ?? 0 }}</strong>
        </p>
        <p v-if="summary.next_rank_shortfall" class="tt-shortfall">
          До следующего звания: осталось
          ЛО <strong>{{ summary.next_rank_shortfall.lo_remaining ?? 0 }}</strong> ·
          ЛГО <strong>{{ summary.next_rank_shortfall.lgo_remaining ?? 0 }}</strong> ·
          НСО <strong>{{ summary.next_rank_shortfall.nso_remaining ?? 0 }}</strong>
        </p>
        <div v-if="summary.keep_rank_shortfall || summary.next_rank_shortfall" class="tt-next-rank__actions">
          <router-link to="/subscription" class="tt-link-btn">Добрать ЛО / Продлить подписку</router-link>
        </div>
      </section>

      <ReferralFilterBar
        v-model:q="q"
        v-model:status="status"
        v-model:active="active"
        v-model:sort="sort"
        v-model:directLimit="directLimit"
        v-model:childrenLimit="childrenLimit"
        :disabled="loading || filtering"
        @apply="applyFilters"
        @reset="resetFilters"
      />

      <section v-if="summary" class="tt-card">
        <h2>Прямые рефералы</h2>
        <EmptyState
          v-if="!(summary.direct_referrals && summary.direct_referrals.length)"
          title="Прямых рефералов пока нет"
          description="Поделитесь реферальной ссылкой, чтобы пригласить участников."
        />
        <ul v-else class="tt-direct-list">
          <li v-for="item in summary.direct_referrals" :key="item.user_id" class="tt-direct-item">
            <div class="tt-direct-item__main">
              <router-link :to="`/users/${item.user_id}`" class="tt-direct-item__name">{{ item.name }}</router-link>
              <span class="tt-badge" :class="item.active ? 'tt-badge--active' : 'tt-badge--idle'">
                {{ item.active ? 'Активен' : 'Неактивен' }}
              </span>
              <span class="tt-badge tt-badge--status">{{ item.status }}</span>
              <span v-if="item.rating_count > 0" class="tt-direct-item__rating">★ {{ item.rating_avg.toFixed(1) }} ({{ item.rating_count }})</span>
            </div>
            <div class="tt-direct-item__stats">
              <span>ЛО: {{ item.points }}</span>
              <span>ГО: {{ item.group_points }}</span>
              <span>СОП: {{ item.sop }}</span>
            </div>
          </li>
        </ul>
      </section>

      <section class="tt-card">
        <h2>Реферальное дерево</h2>
        <p v-if="treeMeta" class="tt-tree-meta">
          Участников в дереве: {{ treeMeta.total_nodes }} · Глубина: {{ treeMeta.max_depth }}
        </p>
        <ReferralTree
          :treeData="treeData"
          :on-load-children="loadTreeChildren"
          :children-limit="childrenLimit"
        />
      </section>
    </template>
  </section>
</template>

<script setup>
import ReferralFilterBar from '../components/ReferralFilterBar.vue'
import ReferralTree from '../components/ReferralTree.vue'
import LoadingState from '../shared/ui/LoadingState.vue'
import ErrorState from '../shared/ui/ErrorState.vue'
import EmptyState from '../shared/ui/EmptyState.vue'
import { useReferralCabinet } from './useReferralCabinet'

const {
  loading, filtering, error, summary, treeData, treeMeta, copied,
  q, status, active, sort, directLimit, childrenLimit,
  loadData, applyFilters, resetFilters, loadTreeChildren, copyInviteLink
} = useReferralCabinet()
</script>

<style scoped src="./ReferralUser.css"></style>
