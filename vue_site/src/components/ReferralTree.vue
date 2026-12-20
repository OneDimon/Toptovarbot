<template>
  <div class="tt-referral-tree">
    <ul v-if="treeData && treeData.length" class="tt-referral-tree__list">
      <TreeNode
        v-for="node in treeData"
        :key="node.user_id"
        :node="node"
        :depth="0"
        :on-load-children="onLoadChildren"
        :children-limit="childrenLimit"
      />
    </ul>
    <p v-else class="tt-referral-tree__empty">Дерево рефералов пока пусто.</p>
  </div>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
import TreeNode from './TreeNode.vue'

defineProps({
  treeData: {
    type: Array,
    default: () => []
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
</script>

<style scoped src="./ReferralTree.css"></style>
