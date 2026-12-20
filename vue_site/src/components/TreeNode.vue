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
        </div>

        <button
          v-if="hasChildren"
          type="button"
          class="tt-node__toggle"
          @click="toggle"
        >
          {{ expanded ? 'Свернуть' : `Развернуть (${node.children.length})` }}
        </button>
      </div>

      <div class="tt-node__metrics">
        <span>ЛО: <strong>{{ node.points }}</strong></span>
        <span>ГО: <strong>{{ node.group_points }}</strong></span>
        <span>СОП: <strong>{{ node.sop }}</strong></span>
        <span v-if="node.last_status">Прошлый: {{ node.last_status }}</span>
        <span v-if="node.potential_status">Потенциал: {{ node.potential_status }}</span>
      </div>

      <ul v-if="expanded && hasChildren" class="tt-node__children">
        <TreeNode
          v-for="child in node.children"
          :key="child.user_id"
          :node="child"
        />
      </ul>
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
  defaultExpanded: {
    type: Boolean,
    default: false
  }
})

const { expanded, hasChildren, toggle } = useTreeNode(props)
</script>

<style scoped src="./TreeNode.css"></style>
