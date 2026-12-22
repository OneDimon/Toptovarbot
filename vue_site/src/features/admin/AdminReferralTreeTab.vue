<template>
  <section class="tt-admin-tree" aria-label="Реферальное дерево">
    <p v-if="forbidden" class="error" role="alert">Доступ только для администраторов.</p>
    <template v-else>
      <div class="tt-admin-tree__summary">
        <span class="tt-admin-tree__stat">Всего в реферальной сети: <strong>{{ totalReferralUsers }}</strong></span>
        <span class="tt-admin-tree__mode">{{ modeLabel }}: <strong>{{ totalItems }}</strong></span>
        <button
          v-if="activeRootUserId"
          type="button"
          class="tt-admin-tree__clear-root"
          :disabled="loading || filtering"
          @click="clearRootUser"
        >
          К корням
        </button>
      </div>

      <form class="tt-admin-tree__filters" @submit.prevent="applyFilters">
        <label class="tt-admin-tree__field">
          <span>User ID (корень ветки)</span>
          <input
            v-model.trim="rootUserId"
            type="number"
            min="1"
            placeholder="Все корни"
            aria-label="User ID корня ветки"
          />
        </label>

        <label class="tt-admin-tree__field tt-admin-tree__field--search">
          <span>Поиск по имени или ID</span>
          <input
            v-model.trim="q"
            type="search"
            placeholder="Имя или ID..."
            aria-label="Поиск по имени или ID"
          />
        </label>

        <label class="tt-admin-tree__field">
          <span>Статус</span>
          <select v-model="status" aria-label="Статус">
            <option value="">Все статусы</option>
            <option value="ASSISTANT">Ассистент</option>
            <option value="STAR_1">1★</option>
            <option value="STAR_2">2★</option>
            <option value="STAR_3">3★</option>
            <option value="DIRECTOR">Директор</option>
            <option value="SILVER_DIRECTOR">Серебряный директор</option>
            <option value="GOLD_DIRECTOR">Золотой директор</option>
            <option value="EMERALD_DIRECTOR">Изумрудный директор</option>
            <option value="DIAMOND_DIRECTOR">Бриллиантовый директор</option>
            <option value="DIAMOND_PLUS">Бриллиантовый+</option>
            <option value="BRONZE_MASTER">Бронзовый мастер</option>
            <option value="SILVER_MASTER">Серебряный мастер</option>
            <option value="GOLD_MASTER">Золотой мастер</option>
            <option value="PLATINUM_MASTER">Платиновый мастер</option>
            <option value="STAR_MASTER">Звёздный мастер</option>
          </select>
        </label>

        <label class="tt-admin-tree__field">
          <span>Активность</span>
          <select v-model="active" aria-label="Активность">
            <option value="">Все</option>
            <option value="active">Активные</option>
            <option value="inactive">Неактивные</option>
          </select>
        </label>

        <label class="tt-admin-tree__field">
          <span>Сортировка</span>
          <select v-model="sort" aria-label="Сортировка">
            <option value="points_desc">По ЛО</option>
            <option value="nso_desc">По НСО</option>
            <option value="balance_desc">По балансу</option>
            <option value="status_desc">По рангу</option>
            <option value="name_asc">По имени</option>
          </select>
        </label>

        <label class="tt-admin-tree__field">
          <span>Узлов на уровень</span>
          <select v-model.number="childrenLimit" aria-label="Узлов на уровень">
            <option :value="5">5</option>
            <option :value="10">10</option>
            <option :value="20">20</option>
            <option :value="50">50</option>
          </select>
        </label>

        <div class="tt-admin-tree__actions">
          <button type="submit" :disabled="loading || filtering">Применить</button>
          <button type="button" :disabled="loading || filtering" @click="resetFilters">Сбросить</button>
        </div>
      </form>

      <LoadingState v-if="loading" message="Загружаем реферальное дерево…" />
      <ErrorState v-else-if="error" :message="error" @retry="loadTree" />
      <EmptyState
        v-else-if="!treeData.length"
        title="Узлы не найдены"
        description="Попробуйте изменить фильтры или сбросить поиск."
      />
      <div v-else class="tt-admin-tree__body">
        <ReferralTree
          :tree-data="treeData"
          :on-load-children="loadTreeChildren"
          :children-limit="childrenLimit"
        />
        <div v-if="hasMoreRoots" class="tt-admin-tree__more">
          <button type="button" :disabled="loadingMore" @click="loadMoreRoots">
            {{ loadingMore ? 'Загрузка…' : 'Показать ещё узлы' }}
          </button>
        </div>
      </div>
    </template>
  </section>
</template>

<script setup>
import ReferralTree from '../../components/ReferralTree.vue'
import EmptyState from '../../shared/ui/EmptyState.vue'
import ErrorState from '../../shared/ui/ErrorState.vue'
import LoadingState from '../../shared/ui/LoadingState.vue'
import { useAdminReferralTree } from './useAdminReferralTree'

const {
  loading,
  filtering,
  loadingMore,
  error,
  forbidden,
  treeData,
  modeLabel,
  totalReferralUsers,
  totalItems,
  hasMoreRoots,
  rootUserId,
  activeRootUserId,
  q,
  status,
  active,
  sort,
  childrenLimit,
  loadTree,
  loadTreeChildren,
  applyFilters,
  resetFilters,
  clearRootUser,
  loadMoreRoots
} = useAdminReferralTree()
</script>

<style scoped src="./AdminReferralTreeTab.css"></style>
