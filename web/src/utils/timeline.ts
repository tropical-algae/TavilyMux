export interface TimelineScale {
  minimum: number
  maximum: number
  ticks: number[]
}

const QUOTA_STEP = 50

export function buildTimelineScale(values: number[]): TimelineScale | null {
  if (values.length === 0) return null

  const minimumValue = Math.min(...values)
  const maximum = Math.max(...values)
  const minimum =
    Math.floor((minimumValue - Number.EPSILON * Math.max(1, minimumValue)) / QUOTA_STEP) *
    QUOTA_STEP
  const midpoint = minimum + (maximum - minimum) / 2

  return {
    minimum,
    maximum,
    ticks: [maximum, midpoint, minimum],
  }
}

export function scaleTimelineValue(
  value: number,
  scale: TimelineScale,
  top: number,
  bottom: number,
): number {
  const range = scale.maximum - scale.minimum
  if (range === 0) return top + (bottom - top) / 2
  return top + ((scale.maximum - value) / range) * (bottom - top)
}

export function scaleTimelineTime(
  timestamp: number,
  startsAt: number,
  endsAt: number,
  width: number,
): number {
  const duration = endsAt - startsAt
  if (duration <= 0) return width
  const progress = Math.min(Math.max((timestamp - startsAt) / duration, 0), 1)
  return progress * width
}

export function sampleTimelineTimes(
  startsAt: number,
  endsAt: number,
  maximumTicks = 4,
): number[] {
  if (maximumTicks <= 0 || endsAt < startsAt) return []
  if (maximumTicks === 1 || endsAt === startsAt) return [startsAt]
  return Array.from(
    { length: maximumTicks },
    (_, index) => startsAt + ((endsAt - startsAt) * index) / (maximumTicks - 1),
  )
}

export function timelineTickCount(width: number): number {
  if (width >= 840) return 6
  if (width >= 560) return 5
  return 4
}

export function nearestTimelineIndex(timestamps: number[], target: number): number | null {
  if (timestamps.length === 0) return null
  if (target <= timestamps[0]) return 0

  const lastIndex = timestamps.length - 1
  if (target >= timestamps[lastIndex]) return lastIndex

  let low = 0
  let high = lastIndex
  while (low < high) {
    const middle = Math.floor((low + high) / 2)
    if (timestamps[middle] < target) low = middle + 1
    else high = middle
  }

  const nextIndex = low
  const previousIndex = nextIndex - 1
  return target - timestamps[previousIndex] <= timestamps[nextIndex] - target
    ? previousIndex
    : nextIndex
}
