<script setup lang="ts">
import { computed } from "vue"

import { QUOTA_TIMELINE_RANGES } from "../composables/useQuotaTimeline"
import { useI18n } from "../i18n"
import type { PaginatedLogs, Pool, TavilyKey, UsageTimeline as Timeline } from "../types/api"
import { formatDate, formatLatency, formatNumber } from "../utils/format"
import EmptyState from "./EmptyState.vue"
import LoadingSkeleton from "./LoadingSkeleton.vue"
import SelectControl from "./SelectControl.vue"
import UiButton from "./UiButton.vue"
import UsageTimeline from "./UsageTimeline.vue"

const { t } = useI18n()

const props = defineProps<{
  pool: Pool
  keys: TavilyKey[]
  logs: PaginatedLogs | null
  timeline: Timeline | null
  timelineRangeMinutes: number
  timelineError: string
  selectedKeyId: string
  showUsageSkeleton: boolean
}>()

const emit = defineEmits<{
  "update:selectedKeyId": [value: string]
  "update:timelineRangeMinutes": [value: number]
  retryTimeline: []
}>()

const keyOptions = computed(() => props.keys.map((key) => ({ value: key.id, label: key.name })))
const currentKey = computed(
  () => props.keys.find((key) => key.id === props.selectedKeyId) ?? null,
)
const rangeOptions = computed(() =>
  QUOTA_TIMELINE_RANGES.map((value) => ({
    value,
    label: t(`timeline.range${value}`),
  })),
)
</script>

<template>
  <section class="telemetry-rail telemetry-rail--compact">
    <div>
      <span>{{ t("pool.overview.availableKeys") }}</span
      ><strong>{{ pool.available_key_count }} / {{ pool.key_count }}</strong>
    </div>
    <div>
      <span>{{ t("pool.overview.highestQuota") }}</span
      ><strong>{{ formatNumber(pool.estimated_remaining) }}</strong>
    </div>
    <div>
      <span>{{ t("pool.overview.routing") }}</span
      ><strong>{{
        pool.strategy === "random" ? t("form.routingRandom") : t("form.routingMaxRemaining")
      }}</strong>
    </div>
    <div>
      <span>{{ t("pool.overview.maxAttempts") }}</span
      ><strong>{{ t("pool.overview.maxAttemptsValue", { count: pool.max_attempts }) }}</strong>
    </div>
  </section>

  <section class="panel">
    <div class="section-heading section-heading--timeline">
      <div>
        <h2>{{ t("pool.overview.timelineTitle") }}</h2>
        <p>{{ t("pool.overview.timelineDescription") }}</p>
      </div>
      <div v-if="keys.length" class="timeline-toolbar">
        <div class="segmented timeline-range" :aria-label="t('timeline.rangeLabel')">
          <button
            v-for="option in rangeOptions"
            :key="option.value"
            type="button"
            :class="{ active: timelineRangeMinutes === option.value }"
            :aria-pressed="timelineRangeMinutes === option.value"
            @click="emit('update:timelineRangeMinutes', option.value)"
          >
            {{ option.label }}
          </button>
        </div>
        <SelectControl
          :model-value="selectedKeyId"
          :options="keyOptions"
          :aria-label="t('pool.overview.selectKey')"
          @update:model-value="emit('update:selectedKeyId', $event)"
        />
      </div>
    </div>
    <LoadingSkeleton v-if="showUsageSkeleton" class="skeleton--embedded" :rows="3" />
    <div v-else-if="timelineError" class="inline-error inline-error--embedded">
      <p>{{ timelineError }}</p>
      <UiButton size="small" @click="emit('retryTimeline')">{{ t("common.retry") }}</UiButton>
    </div>
    <UsageTimeline v-else :timeline="timeline" :current-key="currentKey" />
  </section>

  <section class="panel">
    <div class="section-heading">
      <div>
        <h2>{{ t("pool.overview.recentTitle") }}</h2>
        <p>{{ t("pool.overview.recentDescription") }}</p>
      </div>
    </div>
    <EmptyState
      v-if="!logs?.items.length"
      :title="t('pool.overview.recentEmpty')"
      :description="t('pool.overview.recentEmptyDescription')"
    />
    <div v-else class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>{{ t("pool.overview.tableTime") }}</th>
            <th>{{ t("pool.overview.tableStatus") }}</th>
            <th>{{ t("pool.overview.tableAttempts") }}</th>
            <th>{{ t("pool.overview.tableLatency") }}</th>
            <th>{{ t("pool.overview.tableRequestId") }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="log in logs.items" :key="log.id">
            <td>{{ formatDate(log.created_at) }}</td>
            <td>
              <span
                class="http-status"
                :class="{ 'http-status--error': !log.status_code || log.status_code >= 400 }"
                >{{ log.status_code ?? "ERR" }}</span
              >
            </td>
            <td>{{ log.attempt_count }}</td>
            <td>{{ formatLatency(log.latency_ms) }}</td>
            <td>
              <code>{{ log.id.slice(0, 12) }}</code>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
