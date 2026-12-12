<script setup>
import { ref, computed } from 'vue'

const props = defineProps({
  track: {
    type: Object,
    required: true,
  },
  sidebarOpen: {
    type: Boolean,
    default: true,
  },
  colorBySlope: {
    type: Boolean,
    default: false,
  },
})

const emit = defineEmits(['hover-point', 'hover-leave', 'close', 'toggle-slope'])

const svgRef = ref(null)
const hoverIndex = ref(null)

const getSlopeColor = (slope) => {
  if (slope < -2) return '#2563eb'
  if (slope < 3) return '#16a34a'
  if (slope < 7) return '#eab308'
  if (slope < 11) return '#f97316'
  return '#dc2626'
}

// Construeix la sèrie de punts (lon, lat, elev, distMeters, slope, slopeColor)
const series = computed(() => {
  const elevs = props.track?.elevations
  const coords = props.track?.geojson?.geometry?.coordinates?.flat() || []
  if (!elevs || elevs.length < 2 || coords.length === 0) return []

  const pts = []
  let totalDist = 0
  let prev = null

  const len = Math.min(elevs.length, coords.length)
  for (let i = 0; i < len; i++) {
    const c = coords[i]
    const e = elevs[i]
    if (prev && c) {
      const lon1 = (prev[0] * Math.PI) / 180
      const lat1 = (prev[1] * Math.PI) / 180
      const lon2 = (c[0] * Math.PI) / 180
      const lat2 = (c[1] * Math.PI) / 180
      const dlat = lat2 - lat1
      const dlon = lon2 - lon1
      const a = Math.sin(dlat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dlon / 2) ** 2
      totalDist += 6371000 * 2 * Math.asin(Math.min(1, Math.sqrt(a)))
    }
    if (c) prev = c
    if (e != null && c) {
      pts.push({ lon: c[0], lat: c[1], elev: Number(e), dist: totalDist })
    }
  }
  if (pts.length < 2) return []

  // Suavitzat ±25 m per calcular el pendent (%)
  const n = pts.length
  const smoothed = new Array(n)
  let left = 0
  let right = 0
  let sum = 0
  for (let i = 0; i < n; i++) {
    const d = pts[i].dist
    while (right < n && pts[right].dist <= d + 25) { sum += pts[right].elev; right++ }
    while (left < n && pts[left].dist < d - 25) { sum -= pts[left].elev; left++ }
    smoothed[i] = sum / (right - left)
  }

  for (let i = 0; i < n; i++) {
    const prevIdx = Math.max(0, i - 1)
    const nextIdx = Math.min(n - 1, i + 1)
    const dd = pts[nextIdx].dist - pts[prevIdx].dist
    const slope = dd > 1 ? ((smoothed[nextIdx] - smoothed[prevIdx]) / dd) * 100 : 0
    pts[i].slope = Math.max(-25, Math.min(25, slope))
    pts[i].slopeColor = getSlopeColor(pts[i].slope)
  }

  // Submostrejar a màxim 180 punts per rendiment suau
  if (pts.length <= 180) return pts
  const sampled = []
  const step = (pts.length - 1) / 179
  for (let i = 0; i < 180; i++) {
    sampled.push(pts[Math.round(i * step)])
  }
  return sampled
})

const slopeGradientStops = computed(() => {
  const pts = series.value
  const distMax = totalDist.value || 1
  return pts.map((p) => ({
    offset: `${((p.dist / distMax) * 100).toFixed(2)}%`,
    color: p.slopeColor,
  }))
})

const minElev = computed(() => (series.value.length ? Math.min(...series.value.map((p) => p.elev)) : 0))
const maxElev = computed(() => (series.value.length ? Math.max(...series.value.map((p) => p.elev)) : 100))
const totalDist = computed(() => (series.value.length ? series.value[series.value.length - 1].dist : 0))

const svgPaths = computed(() => {
  const pts = series.value
  if (pts.length < 2) return { line: '', area: '' }
  const w = 600
  const h = 90
  const padY = 8
  const range = maxElev.value - minElev.value || 1
  const distMax = totalDist.value || 1

  const coords = pts.map((p) => {
    const x = (p.dist / distMax) * w
    const y = h - padY - ((p.elev - minElev.value) / range) * (h - padY * 2)
    return `${x.toFixed(1)},${y.toFixed(1)}`
  })

  const line = `M ${coords.join(' L ')}`
  const area = `${line} L ${w},${h} L 0,${h} Z`
  return { line, area }
})

const activePoint = computed(() => {
  if (hoverIndex.value === null || !series.value[hoverIndex.value]) return null
  const p = series.value[hoverIndex.value]
  const w = 600
  const h = 90
  const padY = 8
  const range = maxElev.value - minElev.value || 1
  const distMax = totalDist.value || 1
  return {
    ...p,
    x: (p.dist / distMax) * w,
    y: h - padY - ((p.elev - minElev.value) / range) * (h - padY * 2),
  }
})

const clampedPercent = computed(() => {
  if (!activePoint.value) return 50
  const raw = (activePoint.value.x / 600) * 100
  return Math.max(10, Math.min(90, raw))
})

const formatDistance = (meters) => {
  const km = Math.floor(meters / 1000)
  const m = Math.round(meters % 1000)
  return `${km} km ${m} m`
}

const updateHoverFromClientX = (clientX) => {
  if (!svgRef.value || series.value.length < 2) return
  const rect = svgRef.value.getBoundingClientRect()
  const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width))
  const targetDist = ratio * (totalDist.value || 1)

  let bestIdx = 0
  let bestDiff = Infinity
  for (let i = 0; i < series.value.length; i++) {
    const diff = Math.abs(series.value[i].dist - targetDist)
    if (diff < bestDiff) {
      bestDiff = diff
      bestIdx = i
    }
  }

  hoverIndex.value = bestIdx
  const pt = series.value[bestIdx]
  const nextPt = series.value[Math.min(bestIdx + 1, series.value.length - 1)]
  const prevPt = series.value[Math.max(bestIdx - 1, 0)]
  const p1 = bestIdx < series.value.length - 1 ? pt : prevPt
  const p2 = bestIdx < series.value.length - 1 ? nextPt : pt

  const lat1 = (p1.lat * Math.PI) / 180
  const lat2 = (p2.lat * Math.PI) / 180
  const dLon = ((p2.lon - p1.lon) * Math.PI) / 180
  const y = Math.sin(dLon) * Math.cos(lat2)
  const x = Math.cos(lat1) * Math.sin(lat2) - Math.sin(lat1) * Math.cos(lat2) * Math.cos(dLon)
  const bearing = ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360

  emit('hover-point', {
    coords: [pt.lon, pt.lat],
    bearing,
    elevLabel: `${Math.round(pt.elev)} m`,
    distLabel: formatDistance(pt.dist),
  })
}

const onMouseMove = (e) => updateHoverFromClientX(e.clientX)
const onTouchMove = (e) => {
  if (e.touches.length > 0) {
    updateHoverFromClientX(e.touches[0].clientX)
  }
}
const onLeave = () => {
  hoverIndex.value = null
  emit('hover-leave')
}
</script>

<template>
  <div v-if="series.length >= 2" class="elevation-chart-card" :class="{ 'sidebar-open': sidebarOpen }">
    <div class="chart-header">
      <div class="chart-title">
        <span class="chart-dot" :style="{ backgroundColor: track.color || '#2563eb' }"></span>
        <span class="chart-name">{{ track.ruta }}</span>
      </div>
      <div class="chart-readout">
        <button
          type="button"
          class="btn-slope-toggle"
          :class="{ active: colorBySlope }"
          @click="$emit('toggle-slope')"
          title="Pintar ruta per pendent (%)"
        >
          Pendent %
        </button>
        <button type="button" class="btn-close-chart" @click="$emit('close')" title="Tancar perfil">✕</button>
      </div>
    </div>

    <!-- Mini llegenda de pendents quan està actiu -->
    <div v-if="colorBySlope" class="slope-legend">
      <span class="legend-item"><i style="background:#2563eb"></i>&lt;-2%</span>
      <span class="legend-item"><i style="background:#16a34a"></i>-2..3%</span>
      <span class="legend-item"><i style="background:#eab308"></i>3..7%</span>
      <span class="legend-item"><i style="background:#f97316"></i>7..11%</span>
      <span class="legend-item"><i style="background:#dc2626"></i>&gt;11%</span>
    </div>

    <!-- Alçada a la part superior del gràfic -->
    <div class="chart-floating-row">
      <span
        v-if="activePoint"
        class="readout-badge elev floating-badge"
        :style="{ left: clampedPercent + '%' }"
      >
        {{ Math.round(activePoint.elev) }} m<template v-if="colorBySlope"> ({{ activePoint.slope > 0 ? '+' : '' }}{{ activePoint.slope.toFixed(1) }}%)</template>
      </span>
    </div>

    <div class="chart-svg-wrapper">
      <svg
        ref="svgRef"
        class="chart-svg"
        viewBox="0 0 600 90"
        preserveAspectRatio="none"
        @mousemove="onMouseMove"
        @mouseleave="onLeave"
        @touchstart.passive="onTouchMove"
        @touchmove.passive="onTouchMove"
        @touchend="onLeave"
      >
        <defs v-if="colorBySlope">
          <linearGradient id="elevation-slope-grad" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop
              v-for="(stop, idx) in slopeGradientStops"
              :key="idx"
              :offset="stop.offset"
              :stop-color="stop.color"
            />
          </linearGradient>
        </defs>
        <path
          :d="svgPaths.area"
          :fill="colorBySlope ? 'url(#elevation-slope-grad)' : (track.color || '#2563eb')"
          :fill-opacity="colorBySlope ? 0.24 : 0.16"
        />
        <path
          :d="svgPaths.line"
          fill="none"
          :stroke="colorBySlope ? 'url(#elevation-slope-grad)' : (track.color || '#2563eb')"
          stroke-width="2"
          stroke-linejoin="round"
        />
        <line
          v-if="activePoint"
          :x1="activePoint.x"
          y1="0"
          :x2="activePoint.x"
          y2="90"
          stroke="#475569"
          stroke-width="1.2"
          stroke-dasharray="3 2"
        />
      </svg>
      <div
        v-if="activePoint"
        class="chart-hover-dot"
        :style="{
          left: (activePoint.x / 600) * 100 + '%',
          top: (activePoint.y / 90) * 100 + '%',
          backgroundColor: colorBySlope ? activePoint.slopeColor : (track.color || '#2563eb'),
        }"
      ></div>
    </div>

    <!-- Distància a la part inferior del gràfic -->
    <div class="chart-floating-row">
      <span
        v-if="activePoint"
        class="readout-badge floating-badge"
        :style="{ left: clampedPercent + '%' }"
      >
        {{ formatDistance(activePoint.dist) }}
      </span>
    </div>
  </div>
</template>

<style scoped>
.elevation-chart-card {
  position: absolute;
  bottom: 16px;
  left: 16px;
  right: 16px;
  z-index: 90;
  background: rgba(255, 255, 255, 0.96);
  backdrop-filter: blur(8px);
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  padding: 0.2rem 0.85rem 0.4rem;
  box-shadow: 0 4px 18px rgba(15, 23, 42, 0.14);
  transition: left 0.3s ease;
}

.elevation-chart-card.sidebar-open {
  left: calc(min(33.33vw, 400px) + 28px);
}

.chart-header {
  position: absolute;
  bottom: 100%;
  left: 0;
  right: 0;
  margin-bottom: 6px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  background: rgba(255, 255, 255, 0.94);
  backdrop-filter: blur(6px);
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 0.3rem 0.65rem;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.1);
}

.chart-title {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  min-width: 0;
}

.chart-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.chart-name {
  font-size: 0.8rem;
  font-weight: 600;
  color: #1e293b;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.chart-readout {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  flex-shrink: 0;
}

.readout-badge {
  padding: 0.15rem 0.45rem;
  background: #eff6ff;
  color: #1d4ed8;
  border-radius: 6px;
  font-size: 0.74rem;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.readout-badge.elev {
  background: #f1f5f9;
  color: #334155;
}

.readout-hint {
  font-size: 0.72rem;
  color: #94a3b8;
}

.btn-slope-toggle {
  padding: 0.16rem 0.48rem;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  background: #ffffff;
  color: #334155;
  font-size: 0.7rem;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.15s ease;
}

.btn-slope-toggle:hover {
  background: #f8fafc;
}

.btn-slope-toggle.active {
  background: #2563eb;
  border-color: #1d4ed8;
  color: #ffffff;
}

.slope-legend {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 0.5rem;
  margin-bottom: 2px;
  font-size: 0.65rem;
  font-weight: 600;
  color: #475569;
}

.legend-item {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}

.legend-item i {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.btn-close-chart {
  border: none;
  background: transparent;
  color: #64748b;
  font-size: 0.85rem;
  cursor: pointer;
  padding: 2px 4px;
  border-radius: 4px;
}

.btn-close-chart:hover {
  background: #f1f5f9;
  color: #0f172a;
}

.chart-floating-row {
  position: relative;
  height: 24px;
  margin: 2px 0;
}

.floating-badge {
  position: absolute;
  top: 0;
  transform: translateX(-50%);
  white-space: nowrap;
  pointer-events: none;
}

.chart-svg-wrapper {
  position: relative;
}

.chart-hover-dot {
  position: absolute;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  border: 2px solid #ffffff;
  transform: translate(-50%, -50%);
  pointer-events: none;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.3);
}

.chart-svg {
  width: 100%;
  height: 80px;
  display: block;
  cursor: crosshair;
  touch-action: none;
}

@media (max-width: 768px) {
  .elevation-chart-card,
  .elevation-chart-card.sidebar-open {
    left: 10px;
    right: 10px;
    bottom: calc(36px + env(safe-area-inset-bottom, 0px));
    padding: 0.2rem 0.65rem 0.35rem;
  }

  .readout-hint {
    display: none;
  }

  .chart-floating-row {
  position: relative;
  height: 24px;
  margin: 2px 0;
}

.floating-badge {
  position: absolute;
  top: 0;
  transform: translateX(-50%);
  white-space: nowrap;
  pointer-events: none;
}

.chart-svg-wrapper {
  position: relative;
}

.chart-hover-dot {
  position: absolute;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  border: 2px solid #ffffff;
  transform: translate(-50%, -50%);
  pointer-events: none;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.3);
}

.chart-svg {
    height: 64px;
  }
}
</style>
