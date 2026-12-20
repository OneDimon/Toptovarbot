import { computed, ref, watch } from 'vue'

export function useTreeNode(props) {
  const expanded = ref(props.depth === 0)

  watch(
    () => props.node,
    () => {
      expanded.value = props.depth === 0
    }
  )

  const hasChildren = computed(
    () =>
      (Array.isArray(props.node.children) && props.node.children.length > 0) ||
      (props.node.children_count || 0) > 0
  )

  const childrenCount = computed(() => {
    if (typeof props.node.children_count === 'number') {
      return props.node.children_count
    }
    return Array.isArray(props.node.children) ? props.node.children.length : 0
  })

  const remaining = computed(() => {
    const loaded = Array.isArray(props.node.children) ? props.node.children.length : 0
    return Math.max(0, (props.node.children_count || 0) - loaded)
  })

  async function toggle() {
    const nextExpanded = !expanded.value
    expanded.value = nextExpanded
    if (
      nextExpanded &&
      (props.node.children_count || 0) > 0 &&
      (!props.node.children || props.node.children.length === 0) &&
      typeof props.onLoadChildren === 'function'
    ) {
      await props.onLoadChildren(props.node, 0)
    }
  }

  async function loadMore() {
    if (typeof props.onLoadChildren !== 'function' || props.node._loading) return
    const offset = Array.isArray(props.node.children) ? props.node.children.length : 0
    await props.onLoadChildren(props.node, offset)
  }

  return {
    expanded,
    hasChildren,
    childrenCount,
    remaining,
    toggle,
    loadMore
  }
}
