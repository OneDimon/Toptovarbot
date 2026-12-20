<template>
  <li class="tt-tree-item">
    <div class="tt-node" :class="{ 'tt-node--active': node.active }">
      <div class="tt-node__header">
        <div class="tt-node__title-row">
          <router-link :to="`/users/${node.user_id}`" class="tt-node__name">
            {{ node.name }}
          </router-link>
          <span class="tt-badge" :class="node.active ? 'tt-badge--active' : 'tt-badge--idle'">
            {{ node.active ? 'Активен' : 'Неактивен' }}
          </span>
          <span class="tt-badge tt-badge--status">{{ node.status }}</span>
          <span v-if="(node.children_count || 0) > 0" class="tt-badge tt-badge--children">
            Детей: {{ node.children_count }}
          </span>
        </div>

        <button
          v-if="hasChildren"
          type="button"
          class="tt-node__toggle"
          :disabled="node._loading"
          @click="toggle"
        >
          {{ expanded ? 'Свернуть' : `Развернуть (${childrenCount})` }}
        </button>
      </div>

      <div class="tt-node__metrics">
        <span>ЛО: <strong>{{ node.points }}</strong></span>
        <span>ГО: <strong>{{ node.group_points }}</strong></span>
        <span>СОП: <strong>{{ node.sop }}</strong></span>
        <span v-if="node.last_status">Прошлый: {{ node.last_status }}</span>
        <span v-if="node.potential_status">Потенциал: {{ node.potential_status }}</span>
      </div>

      <p
        v-if="expanded && node._loading && !(node.children && node.children.length)"
        class="tt-node__status"
      >
        Загрузка…
      </p>
      <p v-if="expanded && node._error" class="tt-node__error" role="alert">
        {{ node._error }}
      </p>

      <ul v-if="expanded && node.children && node.children.length" class="tt-node__children">
        <TreeNode
          v-for="child in node.children"
          :key="child.user_id"
          :node="child"
          :depth="depth + 1"
          :on-load-children="onLoadChildren"
          :children-limit="childrenLimit"
        />
      </ul>

      <div v-if="expanded && node.has_more_children" class="tt-node__more">
        <button
          type="button"
          class="tt-node__more-btn"
          :disabled="node._loading"
          @click="loadMore"
        >
          {{ node._loading ? 'Загрузка…' : (remaining > 0 ? `Показать ещё (${remaining})` : 'Показать ещё') }}
        </button>
      </div>
    </div>
  </li>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
import { useTreeNode } from './useTreeNode'

const props = defineProps({
  node: {
    type: Object,
    required: true
  },
  depth: {
    type: Number,
    default: 0
  },
  onLoadChildren: {
    type: Function,
    default: null
  },
  childrenLimit: {
    type: Number,
    default: 10
  }
})

const { expanded, hasChildren, childrenCount, remaining, toggle, loadMore } = useTreeNode(props)
</script>

<style scoped src="./TreeNode.css"></style>
