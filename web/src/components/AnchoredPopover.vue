<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue"

const props = withDefaults(
  defineProps<{
    open: boolean
    anchor: HTMLElement | null
    maxHeight?: number
  }>(),
  { maxHeight: 240 },
)
const emit = defineEmits<{ close: [restoreFocus: boolean]; opened: [] }>()
const panel = ref<HTMLElement | null>(null)
let observer: ResizeObserver | undefined

function position(): void {
  const element = panel.value
  if (!element || !props.anchor) return
  const anchor = props.anchor.getBoundingClientRect()
  const viewport = window.visualViewport
  const leftEdge = (viewport?.offsetLeft ?? 0) + 8
  const topEdge = (viewport?.offsetTop ?? 0) + 8
  const rightEdge = leftEdge + (viewport?.width ?? window.innerWidth) - 16
  const bottomEdge = topEdge + (viewport?.height ?? window.innerHeight) - 16
  const below = Math.max(0, bottomEdge - anchor.bottom - 6)
  const above = Math.max(0, anchor.top - topEdge - 6)
  const openAbove = below < Math.min(props.maxHeight, element.scrollHeight) && above > below
  element.style.width = `${Math.min(anchor.width, rightEdge - leftEdge)}px`
  element.style.left = `${Math.max(leftEdge, Math.min(anchor.left, rightEdge - anchor.width))}px`
  element.style.maxHeight = `${Math.min(props.maxHeight, openAbove ? above : below)}px`
  element.style.top = `${openAbove ? anchor.top - 6 - element.getBoundingClientRect().height : anchor.bottom + 6}px`
}

async function sync(): Promise<void> {
  await nextTick()
  const element = panel.value
  if (!element) return
  if (!props.open) {
    if (element.matches(":popover-open")) element.hidePopover()
    return
  }
  if (!props.anchor?.isConnected) return
  if (!element.matches(":popover-open")) element.showPopover()
  position()
  emit("opened")
}

function onPointerDown(event: PointerEvent): void {
  const target = event.target as Node
  if (props.open && !panel.value?.contains(target) && !props.anchor?.contains(target))
    emit("close", false)
}

function onScroll(event: Event): void {
  if (props.open && !panel.value?.contains(event.target as Node)) emit("close", false)
}

function revealFocus(event: FocusEvent): void {
  if (!panel.value || !(event.target instanceof HTMLElement)) return
  const bounds = panel.value.getBoundingClientRect()
  const focused = event.target.getBoundingClientRect()
  if (focused.bottom > bounds.bottom)
    panel.value.scrollTop += focused.bottom - bounds.bottom + 5
  else if (focused.top < bounds.top) panel.value.scrollTop -= bounds.top - focused.top + 5
}

watch(() => props.open, sync, { flush: "post" })
watch(
  () => props.anchor,
  (anchor, previous) => {
    if (previous) observer?.unobserve(previous)
    if (anchor) observer?.observe(anchor)
  },
)
onMounted(() => {
  observer = new ResizeObserver(() => {
    if (props.open) position()
  })
  if (props.anchor) observer.observe(props.anchor)
  if (panel.value) observer.observe(panel.value)
  window.addEventListener("pointerdown", onPointerDown)
  window.addEventListener("scroll", onScroll, true)
  window.addEventListener("resize", position)
  window.visualViewport?.addEventListener("resize", position)
  if (props.open) void sync()
})
onBeforeUnmount(() => {
  observer?.disconnect()
  window.removeEventListener("pointerdown", onPointerDown)
  window.removeEventListener("scroll", onScroll, true)
  window.removeEventListener("resize", position)
  window.visualViewport?.removeEventListener("resize", position)
})
</script>

<template>
  <div
    ref="panel"
    popover="manual"
    class="anchored-popover"
    @keydown.esc.stop.prevent="emit('close', true)"
    @keydown.tab="panel?.hidePopover()"
    @focusin="revealFocus"
  >
    <slot />
  </div>
</template>
