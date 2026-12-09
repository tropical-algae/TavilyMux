<script setup lang="ts">
import { Check, ChevronDown, Layers, Search } from "lucide-vue-next"
import { computed, nextTick, ref, useId } from "vue"
import { useI18n } from "../i18n"
import type { Group } from "../types/identity"
import AnchoredPopover from "./AnchoredPopover.vue"

const props = defineProps<{ modelValue: string[]; groups: Group[] }>()
const emit = defineEmits<{ "update:modelValue": [value: string[]] }>()
const { t } = useI18n()
const open = ref(false)
const query = ref("")
const trigger = ref<HTMLButtonElement | null>(null)
const root = ref<HTMLElement | null>(null)
const searchInput = ref<HTMLInputElement | null>(null)
const listId = `pool-groups-${useId()}`
const hintId = `${listId}-hint`
const searchable = computed(() => props.groups.length > 6)
const selected = computed(() =>
  props.groups.filter((group) => props.modelValue.includes(group.id)),
)
const filtered = computed(() => {
  const value = query.value.trim().toLocaleLowerCase()
  return props.groups.filter((group) => group.name.toLocaleLowerCase().includes(value))
})

function close(restoreFocus = false): void {
  open.value = false
  if (restoreFocus) void nextTick(() => trigger.value?.focus({ preventScroll: true }))
}
function show(): void {
  if (props.groups.length < 2) return
  query.value = ""
  open.value = true
}
function options(): HTMLButtonElement[] {
  return Array.from(root.value?.querySelectorAll<HTMLButtonElement>("[role=option]") ?? [])
}
function focusMenu(): void {
  if (searchable.value) searchInput.value?.focus({ preventScroll: true })
  else options()[0]?.focus({ preventScroll: true })
}
function toggle(group: Group): void {
  const chosen = props.modelValue.includes(group.id)
  if (chosen && props.modelValue.length === 1) return
  emit(
    "update:modelValue",
    chosen ? props.modelValue.filter((id) => id !== group.id) : [...props.modelValue, group.id],
  )
}
function onKeydown(event: KeyboardEvent): void {
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault()
    const items = options()
    const current = items.indexOf(document.activeElement as HTMLButtonElement)
    const next =
      current < 0
        ? event.key === "ArrowDown"
          ? 0
          : items.length - 1
        : (current + (event.key === "ArrowDown" ? 1 : -1) + items.length) % items.length
    items[next]?.focus({ preventScroll: true })
  } else if (event.key === "Tab") {
    trigger.value?.focus({ preventScroll: true })
    close()
  }
}

function onTriggerEscape(event: KeyboardEvent): void {
  if (!open.value) return
  event.preventDefault()
  event.stopPropagation()
  close(true)
}
</script>

<template>
  <div ref="root" class="field field--span group-field">
    <span :id="`${listId}-label`">{{ t("identity.groups") }}</span>
    <button
      ref="trigger"
      class="group-field__trigger"
      type="button"
      role="combobox"
      aria-haspopup="listbox"
      :aria-expanded="open"
      :aria-controls="listId"
      :aria-labelledby="`${listId}-label`"
      :aria-describedby="hintId"
      :aria-disabled="groups.length < 2"
      @click="open ? close() : show()"
      @keydown.down.prevent="show"
      @keydown.up.prevent="show"
      @keydown.esc="onTriggerEscape"
    >
      <Layers :size="17" aria-hidden="true" />
      <span
        class="group-field__summary"
        :title="selected.map((group) => group.name).join(', ')"
        >{{ selected[0]?.name ?? t("common.select") }}</span
      >
      <span v-if="selected.length > 1" class="group-field__count"
        >+{{ selected.length - 1 }}</span
      >
      <ChevronDown v-if="groups.length > 1" :size="16" aria-hidden="true" />
    </button>
    <small :id="hintId">{{ t("identity.poolGroupHint") }}</small>
    <AnchoredPopover
      :open="open"
      :anchor="trigger"
      :max-height="320"
      class="group-field__popover"
      @opened="focusMenu"
      @close="close"
      @keydown="onKeydown"
    >
      <div v-if="searchable" class="group-field__search">
        <Search :size="15" aria-hidden="true" />
        <input
          ref="searchInput"
          v-model="query"
          type="search"
          :placeholder="t('identity.searchGroups')"
          :aria-label="t('identity.searchGroups')"
          autocomplete="off"
        />
      </div>
      <div class="group-field__menu-heading">
        <span>{{ t("identity.selectGroups") }}</span
        ><span>{{ t("identity.selectedGroups", { count: modelValue.length }) }}</span>
      </div>
      <div
        :id="listId"
        class="group-field__options"
        role="listbox"
        aria-multiselectable="true"
        :aria-label="t('identity.groups')"
      >
        <button
          v-for="group in filtered"
          :key="group.id"
          type="button"
          role="option"
          :aria-label="group.name"
          :aria-selected="modelValue.includes(group.id)"
          :aria-disabled="modelValue.length === 1 && modelValue.includes(group.id)"
          @click="toggle(group)"
        >
          <span class="group-field__check" aria-hidden="true"
            ><Check v-if="modelValue.includes(group.id)" :size="13"
          /></span>
          <span class="group-field__name">{{ group.name }}</span>
          <span
            v-if="group.is_default && group.name !== t('identity.defaultLabel')"
            class="group-field__default"
            >{{ t("identity.defaultLabel") }}</span
          >
        </button>
        <p v-if="!filtered.length" class="group-field__empty">
          {{ t("identity.noMatchingGroups") }}
        </p>
      </div>
    </AnchoredPopover>
  </div>
</template>
