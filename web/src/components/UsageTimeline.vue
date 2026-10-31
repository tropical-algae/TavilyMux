<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue"

import { currentLocale, useI18n } from "../i18n"
import type { TavilyKey, UsageTimeline } from "../types/api"
import { formatDate, formatNumber } from "../utils/format"
import {
  buildTimelineScale,
  nearestTimelineIndex,
  sampleTimelineTimes,
  scaleTimelineTime,
  scaleTimelineValue,
  timelineTickCount,
} from "../utils/timeline"

const { t } = useI18n()

const props = defineProps<{
  timeline: UsageTimeline | null
  currentKey: TavilyKey | null
}>()

const chartWidth = 1000
const chartHeight = 240
const chartTop = 12
const chartBottom = 228
const plotElement = ref<HTMLElement | null>(null)
const plotWidth = ref(0)
const activeIndex = ref<number | null>(null)
let resizeObserver: ResizeObserver | null = null
let activePointerId: number | null = null
let pointerFrame: number | null = null
let pendingClientX: number | null = null

const plottedSnapshots = computed(() =>
  (props.timeline?.points ?? [])
    .map((snapshot) => ({ snapshot, timestamp: new Date(snapshot.captured_at).getTime() }))
    .filter(
      (
        entry,
      ): entry is {
        snapshot: { captured_at: string; effective_remaining: number }
        timestamp: number
      } => entry.snapshot.effective_remaining !== null && Number.isFinite(entry.timestamp),
    )
    .sort((left, right) => left.timestamp - right.timestamp),
)

const scale = computed(() =>
  buildTimelineScale(
    plottedSnapshots.value.map(({ snapshot }) => snapshot.effective_remaining),
  ),
)

const windowBounds = computed(() => {
  if (!props.timeline) return null
  const startsAt = new Date(props.timeline.starts_at).getTime()
  const endsAt = new Date(props.timeline.ends_at).getTime()
  if (!Number.isFinite(startsAt) || !Number.isFinite(endsAt)) return null
  return { startsAt, endsAt }
})

function xPosition(timestamp: number): number {
  if (!windowBounds.value) return 0
  return scaleTimelineTime(
    timestamp,
    windowBounds.value.startsAt,
    windowBounds.value.endsAt,
    chartWidth,
  )
}

const coordinates = computed(() => {
  const currentScale = scale.value
  if (!currentScale) return []
  return plottedSnapshots.value.map(({ snapshot, timestamp }) => {
    const x = xPosition(timestamp)
    const y = scaleTimelineValue(
      snapshot.effective_remaining,
      currentScale,
      chartTop,
      chartBottom,
    )
    return { snapshot, timestamp, x, y }
  })
})

const points = computed(() => {
  if (coordinates.value.length === 1) {
    const [{ x, y }] = coordinates.value
    return `${Math.max(0, x - 3)},${y} ${Math.min(chartWidth, x + 3)},${y}`
  }
  return coordinates.value.map(({ x, y }) => `${x},${y}`).join(" ")
})

const yTicks = computed(() =>
  (scale.value?.ticks ?? []).map((value) => ({
    value,
    position: scale.value
      ? scaleTimelineValue(value, scale.value, chartTop, chartBottom)
      : chartBottom,
  })),
)

const xTicks = computed(() =>
  windowBounds.value
    ? sampleTimelineTimes(
        windowBounds.value.startsAt,
        windowBounds.value.endsAt,
        timelineTickCount(plotWidth.value),
      ).map((timestamp) => ({
        timestamp,
        position: xPosition(timestamp),
        label: formatTimelineDate(new Date(timestamp).toISOString()),
      }))
    : [],
)

const snapshotTimestamps = computed(() =>
  plottedSnapshots.value.map(({ timestamp }) => timestamp),
)

const activePoint = computed(() =>
  activeIndex.value === null ? null : (coordinates.value[activeIndex.value] ?? null),
)

const activePointStyle = computed(() => {
  if (!activePoint.value) return undefined
  return {
    left: `${(activePoint.value.x / chartWidth) * 100}%`,
    top: `${(activePoint.value.y / chartHeight) * 100}%`,
  }
})

const activePointClasses = computed(() => {
  if (!activePoint.value) return {}
  return {
    "usage-chart__tooltip--start": activePoint.value.x < chartWidth * 0.18,
    "usage-chart__tooltip--end": activePoint.value.x > chartWidth * 0.82,
    "usage-chart__tooltip--below": activePoint.value.y < chartHeight * 0.3,
  }
})

const activePointAnnouncement = computed(() => {
  if (!activePoint.value) return ""
  return t("timeline.pointAria", {
    time: formatInspectionDate(activePoint.value.snapshot.captured_at),
    value: formatNumber(activePoint.value.snapshot.effective_remaining),
  })
})

function quotaPair(usage: number | null, limit: number | null, unlimited = false): string {
  if (usage === null && limit === null) return t("common.notSynced")
  const used = formatNumber(usage)
  return `${used} / ${limit === null && unlimited ? t("common.unlimited") : formatNumber(limit)}`
}

const showPaygo = computed(
  () =>
    props.currentKey !== null &&
    (props.currentKey.paygo_limit !== null || (props.currentKey.paygo_usage ?? 0) > 0),
)

function formatTimelineDate(value: string | null): string {
  if (!value) return "—"
  const rangeMinutes = props.timeline?.range_minutes ?? 1440
  const useCompactTime =
    rangeMinutes <= 60 || (plotWidth.value > 0 && plotWidth.value < 560 && rangeMinutes <= 1440)
  const options: Intl.DateTimeFormatOptions = useCompactTime
    ? { hour: "2-digit", minute: "2-digit", hour12: false }
    : rangeMinutes <= 1440
      ? {
          month: "2-digit",
          day: "2-digit",
          hour: "2-digit",
          minute: "2-digit",
          hour12: false,
        }
      : { month: "2-digit", day: "2-digit" }
  return new Intl.DateTimeFormat(currentLocale(), options)
    .format(new Date(value))
    .replace(" ", "\u00a0")
}

function formatInspectionDate(value: string): string {
  return new Intl.DateTimeFormat(currentLocale(), {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(new Date(value))
}

function activateAtClientX(clientX: number): void {
  const element = plotElement.value
  const bounds = windowBounds.value
  if (!element || !bounds) return

  const rect = element.getBoundingClientRect()
  if (rect.width <= 0) return
  const progress = Math.min(Math.max((clientX - rect.left) / rect.width, 0), 1)
  const target = bounds.startsAt + (bounds.endsAt - bounds.startsAt) * progress
  activeIndex.value = nearestTimelineIndex(snapshotTimestamps.value, target)
}

function schedulePointerActivation(clientX: number): void {
  pendingClientX = clientX
  if (pointerFrame !== null) return
  pointerFrame = requestAnimationFrame(() => {
    pointerFrame = null
    if (pendingClientX !== null) activateAtClientX(pendingClientX)
    pendingClientX = null
  })
}

function clearPointerFrame(): void {
  if (pointerFrame !== null) cancelAnimationFrame(pointerFrame)
  pointerFrame = null
  pendingClientX = null
}

function clearActivePoint(): void {
  clearPointerFrame()
  activeIndex.value = null
}

function handlePointerDown(event: PointerEvent): void {
  activateAtClientX(event.clientX)
  if (event.pointerType === "mouse") return
  activePointerId = event.pointerId
  plotElement.value?.setPointerCapture(event.pointerId)
}

function handlePointerMove(event: PointerEvent): void {
  if (event.pointerType !== "mouse" && activePointerId !== event.pointerId) return
  schedulePointerActivation(event.clientX)
}

function handlePointerEnd(event: PointerEvent): void {
  if (activePointerId !== event.pointerId) return
  if (plotElement.value?.hasPointerCapture(event.pointerId)) {
    plotElement.value.releasePointerCapture(event.pointerId)
  }
  activePointerId = null
  clearActivePoint()
}

function handlePointerLeave(event: PointerEvent): void {
  if (event.pointerType === "mouse") clearActivePoint()
}

function handleKeydown(event: KeyboardEvent): void {
  const lastIndex = coordinates.value.length - 1
  if (lastIndex < 0) return

  if (event.key === "ArrowLeft") {
    activeIndex.value = Math.max(0, (activeIndex.value ?? coordinates.value.length) - 1)
  } else if (event.key === "ArrowRight") {
    activeIndex.value = Math.min(lastIndex, (activeIndex.value ?? -1) + 1)
  } else if (event.key === "Home") {
    activeIndex.value = 0
  } else if (event.key === "End") {
    activeIndex.value = lastIndex
  } else if (event.key === "Escape") {
    activeIndex.value = null
  } else {
    return
  }
  event.preventDefault()
}

function handleFocus(): void {
  if (activeIndex.value === null && coordinates.value.length > 0) {
    activeIndex.value = coordinates.value.length - 1
  }
}

watch(
  plotElement,
  (element) => {
    resizeObserver?.disconnect()
    if (!element) return
    plotWidth.value = element.clientWidth
    resizeObserver ??= new ResizeObserver(([entry]) => {
      if (entry) plotWidth.value = entry.contentRect.width
    })
    resizeObserver.observe(element)
  },
  { flush: "post" },
)

watch(
  () => props.timeline,
  () => {
    activePointerId = null
    clearActivePoint()
  },
)

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  clearPointerFrame()
})
</script>

<template>
  <div class="usage-timeline">
    <div v-if="currentKey" class="usage-timeline__summary">
      <div>
        <span>{{ t("timeline.remaining") }}</span>
        <strong>{{ formatNumber(currentKey.estimated_remaining) }}</strong>
      </div>
      <div>
        <span>{{ t("timeline.token") }}</span
        ><strong>{{ quotaPair(currentKey.usage, currentKey.usage_limit, true) }}</strong>
      </div>
      <div>
        <span>{{ t("timeline.account") }}</span
        ><strong>{{
          quotaPair(currentKey.account_plan_usage, currentKey.account_plan_limit)
        }}</strong>
      </div>
      <div v-if="showPaygo">
        <span>{{ t("timeline.paygo") }}</span
        ><strong>{{ quotaPair(currentKey.paygo_usage, currentKey.paygo_limit) }}</strong>
      </div>
      <div>
        <span>{{ t("timeline.lastCheck") }}</span
        ><strong>{{ formatDate(currentKey.last_checked_at) }}</strong>
      </div>
    </div>
    <div
      v-if="points"
      class="usage-chart"
      role="group"
      :aria-label="
        t('timeline.aria', {
          maximum: formatNumber(scale?.maximum ?? null),
          minimum: formatNumber(scale?.minimum ?? null),
        })
      "
    >
      <div class="usage-chart__y-axis" aria-hidden="true">
        <span
          v-for="tick in yTicks"
          :key="tick.value"
          :style="{ top: `${(tick.position / chartHeight) * 100}%` }"
        >
          {{ formatNumber(tick.value) }}
        </span>
      </div>
      <div
        ref="plotElement"
        class="usage-chart__plot"
        role="group"
        tabindex="0"
        :aria-label="t('timeline.interactionHint')"
        @blur="clearActivePoint"
        @focus="handleFocus"
        @keydown="handleKeydown"
        @pointercancel="handlePointerEnd"
        @pointerdown="handlePointerDown"
        @pointerleave="handlePointerLeave"
        @pointermove="handlePointerMove"
        @pointerup="handlePointerEnd"
      >
        <svg
          :viewBox="`0 0 ${chartWidth} ${chartHeight}`"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <line
            v-for="tick in yTicks"
            :key="`y-${tick.value}`"
            x1="0"
            :y1="tick.position"
            :x2="chartWidth"
            :y2="tick.position"
          />
          <line
            v-for="tick in xTicks"
            :key="`x-${tick.timestamp}`"
            :x1="tick.position"
            :y1="chartTop"
            :x2="tick.position"
            :y2="chartBottom"
          />
          <polyline :points="points" />
        </svg>
        <template v-if="activePoint">
          <span
            class="usage-chart__guide"
            :style="{ left: activePointStyle?.left }"
            aria-hidden="true"
          ></span>
          <span class="usage-chart__marker" :style="activePointStyle" aria-hidden="true"></span>
          <div
            class="usage-chart__tooltip"
            :class="activePointClasses"
            :style="activePointStyle"
            aria-hidden="true"
          >
            <time :datetime="activePoint.snapshot.captured_at">
              {{ formatInspectionDate(activePoint.snapshot.captured_at) }}
            </time>
            <span class="usage-chart__tooltip-value">
              <span>{{ t("timeline.tooltipRemaining") }}</span>
              <strong>{{ formatNumber(activePoint.snapshot.effective_remaining) }}</strong>
            </span>
          </div>
        </template>
        <span class="usage-chart__live" aria-live="polite">{{ activePointAnnouncement }}</span>
      </div>
      <div aria-hidden="true"></div>
      <div class="usage-chart__x-axis" aria-hidden="true">
        <time
          v-for="(tick, index) in xTicks"
          :key="tick.timestamp"
          :class="{
            'usage-chart__x-label--first': index === 0,
            'usage-chart__x-label--last': index === xTicks.length - 1,
          }"
          :style="{ left: `${(tick.position / chartWidth) * 100}%` }"
          :datetime="new Date(tick.timestamp).toISOString()"
        >
          {{ tick.label }}
        </time>
      </div>
      <span class="usage-chart__axis-title usage-chart__axis-title--y">{{
        t("timeline.axisQuota")
      }}</span>
      <span class="usage-chart__axis-title usage-chart__axis-title--x">{{
        t("timeline.axisTime")
      }}</span>
    </div>
    <p v-else-if="timeline?.points.length" class="usage-timeline__unknown">
      {{ t("timeline.unknown") }}
    </p>
    <div v-else class="chart-empty">
      <p>{{ t("timeline.empty") }}</p>
      <span>{{ t("timeline.emptyHint") }}</span>
    </div>
  </div>
</template>
