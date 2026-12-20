import { computed, ref } from 'vue'

export function useTreeNode(props) {
  const expanded = ref(props.defaultExpanded || props.node.level === 0)

  const hasChildren = computed(() => Array.isArray(props.node.children) && props.node.children.length > 0)

  function toggle() {
    expanded.value = !expanded.value
  }

  return {
    expanded,
    hasChildren,
    toggle
  }
}
