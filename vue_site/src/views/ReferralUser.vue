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
          <input
            type="text"
            readonly
            :value="summary.invite_link"
            aria-label="Реферальная ссылка"
          />
          <button type="button" @click="copyInviteLink">
            {{ copied ? 'Скопировано' : 'Скопировать ссылку' }}
          </button>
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
          <strong class="tt-metric__value">
            {{ summary.total_direct }} ({{ summary.active_direct }} акт. / {{ summary.inactive_direct }} неакт.)
          </strong>
        </article>
      </section>

      <section v-if="summary?.next_rank" class="tt-card tt-next-rank">
        <h2>Прогресс до статуса {{ summary.next_rank.rank_name }}</h2>
        <p>
          Порог НСО: <strong>{{ summary.next_rank.min_nso }}</strong> ·
          Осталось набрать: <strong>{{ summary.next_rank.nso_remaining }}</strong>
        </p>
      </section>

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
              <router-link :to="`/users/${item.user_id}`" class="tt-direct-item__name">
                {{ item.name }}
              </router-link>
              <span class="tt-badge" :class="item.active ? 'tt-badge--active' : 'tt-badge--idle'">
                {{ item.active ? 'Активен' : 'Неактивен' }}
              </span>
              <span class="tt-badge tt-badge--status">{{ item.status }}</span>
              <span v-if="item.rating_count > 0" class="tt-direct-item__rating">
                ★ {{ item.rating_avg.toFixed(1) }} ({{ item.rating_count }})
              </span>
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
        <ReferralTree :treeData="treeData" />
      </section>
    </template>
  </section>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { apiClient } from '../shared/api/client'
import ReferralTree from '../components/ReferralTree.vue'
import LoadingState from '../shared/ui/LoadingState.vue'
import ErrorState from '../shared/ui/ErrorState.vue'
import EmptyState from '../shared/ui/EmptyState.vue'

const route = useRoute()
const loading = ref(true)
const error = ref('')
const summary = ref(null)
const treeData = ref([])
const treeMeta = ref(null)
const copied = ref(false)

async function loadData() {
  loading.value = true
  error.value = ''
  summary.value = null
  treeData.value = []
  treeMeta.value = null

  const queryUserId = route.query.user_id ? String(route.query.user_id).trim() : ''
  const treePath = queryUserId
    ? `/api/v1/referral/tree?user_id=${encodeURIComponent(queryUserId)}`
    : '/api/v1/referral/tree'

  try {
    const { data: treeResp } = await apiClient.get(treePath)
    treeData.value = treeResp?.tree || []
    treeMeta.value = {
      total_nodes: treeResp?.total_nodes || 0,
      max_depth: treeResp?.max_depth || 0
    }
    const { data: meData } = await apiClient.get('/api/v1/referral/me')
    summary.value = meData
  } catch (err) {
    error.value = err.normalized?.message || 'Не удалось загрузить реферальные данные.'
  } finally {
    loading.value = false
  }
}

async function copyInviteLink() {
  if (!summary.value?.invite_link || typeof navigator === 'undefined' || !navigator.clipboard) {
    return
  }
  try {
    await navigator.clipboard.writeText(summary.value.invite_link)
    copied.value = true
    setTimeout(() => {
      copied.value = false
    }, 2000)
  } catch (_) {
    copied.value = false
  }
}

onMounted(loadData)
watch(() => route.query.user_id, loadData)
</script>

<style scoped>
.tt-referral {
  display: grid;
  gap: 16px;
}

.tt-referral__header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.tt-referral__header h1,
.tt-card h2 {
  margin: 0;
}

.tt-referral__subtitle {
  margin: 4px 0 0;
  color: #475569;
}

.tt-link-btn {
  display: inline-flex;
  align-items: center;
  min-height: 40px;
  padding: 6px 12px;
  border: 1px solid #dbeafe;
  border-radius: 10px;
  background: #eff6ff;
  color: #1e3a8a;
  font-weight: 650;
  text-decoration: none;
}

.tt-card {
  display: grid;
  gap: 12px;
  padding: 16px;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 16px;
}

.tt-invite__row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.tt-invite__row input {
  flex: 1 1 260px;
}

.tt-metrics-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
}

.tt-metric {
  display: grid;
  gap: 4px;
  padding: 14px;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 14px;
}

.tt-metric__label {
  font-size: 13px;
  color: #64748b;
}

.tt-metric__value {
  font-size: 18px;
  color: #0f172a;
}

.tt-next-rank p,
.tt-tree-meta {
  margin: 0;
  color: #475569;
}

.tt-direct-list {
  display: grid;
  gap: 10px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.tt-direct-item {
  display: grid;
  gap: 6px;
  padding: 12px;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  background: #f8fafc;
}

.tt-direct-item__main {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.tt-direct-item__name {
  font-weight: 700;
  color: #1d4ed8;
  text-decoration: none;
}

.tt-direct-item__name:hover {
  text-decoration: underline;
}

.tt-direct-item__rating {
  font-size: 13px;
  color: #854d0e;
  font-weight: 600;
}

.tt-direct-item__stats {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  font-size: 13px;
  color: #475569;
}

.tt-badge {
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
}

.tt-badge--active {
  color: #166534;
  background: #dcfce7;
}

.tt-badge--idle {
  color: #475569;
  background: #e2e8f0;
}

.tt-badge--status {
  color: #1e3a8a;
  background: #dbeafe;
}
</style>
