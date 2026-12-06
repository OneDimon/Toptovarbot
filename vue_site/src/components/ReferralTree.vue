<template>
  <div class="tt-referral-tree">
    <ul v-if="treeData && treeData.length" class="tt-referral-tree__list">
      <TreeNode
        v-for="node in treeData"
        :key="node.user_id"
        :node="node"
        :default-expanded="true"
      />
    </ul>
    <p v-else class="tt-referral-tree__empty">Дерево рефералов пока пусто.</p>
  </div>
</template>

<script>
import TreeNode from './TreeNode.vue'

export default {
  name: 'ReferralTree',
  components: { TreeNode },
  props: {
    treeData: {
      type: Array,
      default: () => []
    }
  }
}
</script>

<style scoped>
.tt-referral-tree__list {
  display: grid;
  gap: 10px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.tt-referral-tree__empty {
  margin: 0;
  color: #64748b;
}
</style>
