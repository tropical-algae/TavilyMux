import assert from "node:assert/strict"
import test from "node:test"

import {
  buildTimelineScale,
  nearestTimelineIndex,
  sampleTimelineTimes,
  scaleTimelineTime,
  scaleTimelineValue,
  timelineTickCount,
} from "../src/utils/timeline.ts"

test("scales quota changes to the visible data range", () => {
  const scale = buildTimelineScale([1000, 980])

  assert.deepEqual(scale, {
    minimum: 950,
    maximum: 1000,
    ticks: [1000, 975, 950],
  })
  assert.equal(scaleTimelineValue(1000, scale!, 12, 228), 12)
  assert.equal(scaleTimelineValue(950, scale!, 12, 228), 228)
})

test("keeps a useful range when quota values do not change", () => {
  assert.deepEqual(buildTimelineScale([1000, 1000]), {
    minimum: 950,
    maximum: 1000,
    ticks: [1000, 975, 950],
  })
})

test("positions points by elapsed time inside the requested window", () => {
  const hour = 60 * 60 * 1000

  assert.equal(scaleTimelineTime(hour / 4, 0, hour, 1000), 250)
  assert.equal(scaleTimelineTime(-hour, 0, hour, 1000), 0)
  assert.equal(scaleTimelineTime(hour * 2, 0, hour, 1000), 1000)
})

test("samples timeline labels across the complete requested window", () => {
  assert.deepEqual(sampleTimelineTimes(0, 60, 4), [0, 20, 40, 60])
  assert.deepEqual(sampleTimelineTimes(0, 60, 1), [0])
})

test("adapts timeline labels to the available plot width", () => {
  assert.equal(timelineTickCount(320), 4)
  assert.equal(timelineTickCount(560), 5)
  assert.equal(timelineTickCount(840), 6)
})

test("finds the nearest real timeline snapshot", () => {
  const timestamps = [100, 300, 900]

  assert.equal(nearestTimelineIndex([], 200), null)
  assert.equal(nearestTimelineIndex(timestamps, 0), 0)
  assert.equal(nearestTimelineIndex(timestamps, 190), 0)
  assert.equal(nearestTimelineIndex(timestamps, 200), 0)
  assert.equal(nearestTimelineIndex(timestamps, 201), 1)
  assert.equal(nearestTimelineIndex(timestamps, 800), 2)
  assert.equal(nearestTimelineIndex(timestamps, 1200), 2)
})
