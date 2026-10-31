import axios from "axios"
import { onBeforeUnmount, ref } from "vue"

import { api, errorMessage } from "../api/client"
import { useI18n } from "../i18n"
import type { UsageTimeline } from "../types/api"
import { useLoadingBoundary } from "./useLoadingBoundary"

export const QUOTA_TIMELINE_RANGES = [60, 720, 1_440, 10_080] as const
export const DEFAULT_QUOTA_TIMELINE_RANGE = 1_440

export function useQuotaTimeline() {
  const { t } = useI18n()
  const timeline = ref<UsageTimeline | null>(null)
  const rangeMinutes = ref(DEFAULT_QUOTA_TIMELINE_RANGE)
  const error = ref("")
  const { run, showSkeleton } = useLoadingBoundary({ skeletonOnRefresh: true })

  let activeController: AbortController | null = null
  let requestVersion = 0

  async function load(poolId: string, keyId: string): Promise<void> {
    const version = ++requestVersion
    activeController?.abort()
    error.value = ""

    if (!keyId) {
      activeController = null
      timeline.value = null
      return
    }

    const controller = new AbortController()
    activeController = controller
    await run(async () => {
      try {
        const response = await api.get<UsageTimeline>(`/pools/${poolId}/keys/${keyId}/usage`, {
          params: { range_minutes: rangeMinutes.value },
          signal: controller.signal,
        })
        if (version !== requestVersion) return
        timeline.value = response.data
      } catch (cause) {
        if (axios.isCancel(cause) || version !== requestVersion) return
        timeline.value = null
        error.value = errorMessage(cause, t("timeline.loadError"))
      }
    })
  }

  function setRange(value: number): void {
    if (!QUOTA_TIMELINE_RANGES.includes(value as (typeof QUOTA_TIMELINE_RANGES)[number])) {
      return
    }
    rangeMinutes.value = value
  }

  onBeforeUnmount(() => activeController?.abort())

  return {
    error,
    load,
    rangeMinutes,
    setRange,
    showSkeleton,
    timeline,
  }
}
