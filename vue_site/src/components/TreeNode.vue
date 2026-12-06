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

<script>
export default {
  name: 'TreeNode',
  props: {
    node: {
      type: Object,
      required: true
    },
    defaultExpanded: {
      type: Boolean,
      default: false
    }
  },
  data() {
    return {
      expanded: this.defaultExpanded || this.node.level === 0
    }
  },
  computed: {
    hasChildren() {
      return Array.isArray(this.node.children) && this.node.children.length > 0
    }
  },
  methods: {
    toggle() {
      this.expanded = !this.expanded
    }
  }
}
</script>

<style scoped>
.tt-tree-item {
  list-style: none;
}

.tt-node {
  display: grid;
  gap: 8px;
  padding: 12px;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  background: #ffffff;
}

.tt-node--active {
  border-color: #bbf7d0;
  background: #f0fdf4;
}

.tt-node__header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.tt-node__title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.tt-node__name {
  font-weight: 700;
  color: #1d4ed8;
  text-decoration: none;
}

.tt-node__name:hover {
  text-decoration: underline;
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
  background: #f1f5f9;
}

.tt-badge--status {
  color: #1e3a8a;
  background: #dbeafe;
}

.tt-node__toggle {
  min-height: 32px;
  padding: 4px 10px;
  font-size: 13px;
}

.tt-node__metrics {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  font-size: 13px;
  color: #475569;
}

.tt-node__children {
  display: grid;
  gap: 8px;
  margin: 4px 0 0;
  padding: 0 0 0 16px;
  border-left: 2px solid #cbd5e1;
}
</style>
