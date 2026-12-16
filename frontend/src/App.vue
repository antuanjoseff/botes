<script setup>
import { ref, onMounted, computed } from 'vue'
import MapComponent from './components/MapComponent.vue'
import FilterPanel from './components/FilterPanel.vue'
import ElevationChart from './components/ElevationChart.vue'
import {
  fetchTracks,
  fetchTrackDetail,
  getTrackGpxUrl,
  fetchGroups,
  fetchGroupDetail,
  createGroup,
  deleteGroup,
  addRouteToGroup,
  removeRouteFromGroup,
} from './api/kmsApi'

// Paleta de colors per diferenciar rutes simultànies al mapa i al sidebar
const TRACK_COLORS = [
  '#2563eb', // blau
  '#dc2626', // vermell
  '#059669', // verd
  '#7c3aed', // lila
  '#d97706', // taronja
  '#0891b2', // cian
  '#db2777', // rosa
  '#4f46e5', // indi
  '#0d9488', // turquesa
  '#ea580c', // taronja fosc
  '#65a30d', // llima
  '#9333ea', // porpra
  '#e11d48', // carmesí
  '#0284c7', // blau cel
]

const filteredTracks = ref([])
const totalCount = ref(0)
const currentPage = ref(1)
const hasMore = ref(false)
const loadingMore = ref(false)
const loading = ref(false)
const error = ref(null)
const selectedTracks = ref([])
const bboxMode = ref(false)
const sidebarOpen = ref(true)
const mapRef = ref(null)
const hoverPoint = ref(null)
const chartDismissed = ref(false)
const colorBySlope = ref(false)

// Estat dels grups de rutes
const activeTab = ref('routes') // 'routes' | 'groups'
const groups = ref([])
const activeGroupId = ref(null)
const activeGroupName = ref('')
const activeGroupRoutes = ref([])
const focusedGroupRouteId = ref(null)
const newGroupName = ref('')
const newGroupParent = ref('')
const groupLoading = ref(false)

const buildCombinedGroupTrack = (name, routes) => {
  const allCoords = []
  const allElevs = []
  for (const r of routes) {
    const geom = r.geojson?.geometry
    const coords =
      geom?.type === 'MultiLineString'
        ? geom.coordinates.flat()
        : geom?.type === 'LineString'
          ? geom.coordinates
          : []
    const elevs = r.elevations || []
    const len = Math.min(coords.length, elevs.length)
    if (len < 2) continue
    allCoords.push(coords.slice(0, len))
    for (let i = 0; i < len; i++) {
      allElevs.push(elevs[i])
    }
  }
  if (allElevs.filter((e) => e !== null).length < 2) return null
  return {
    id: `group-${activeGroupId.value}`,
    ruta: `${name} (${routes.length} etapes)`,
    color: '#2563eb',
    geojson: {
      type: 'Feature',
      geometry: { type: 'MultiLineString', coordinates: allCoords },
    },
    elevations: allElevs,
  }
}

const activeChartTrack = computed(() => {
  if (chartDismissed.value) return null

  if (activeGroupId.value !== null && activeGroupRoutes.value.length > 0) {
    if (focusedGroupRouteId.value !== null) {
      const idx = activeGroupRoutes.value.findIndex((r) => r.id === focusedGroupRouteId.value)
      if (idx !== -1) {
        const r = activeGroupRoutes.value[idx]
        if (r.elevations && r.elevations.filter((e) => e !== null).length >= 2) {
          return { ...r, color: TRACK_COLORS[idx % TRACK_COLORS.length] }
        }
      }
    }
    return buildCombinedGroupTrack(activeGroupName.value, activeGroupRoutes.value)
  }

  for (let i = selectedTracks.value.length - 1; i >= 0; i--) {
    const t = selectedTracks.value[i]
    if (t.elevations && t.elevations.filter((e) => e !== null).length >= 2) {
      return t
    }
  }
  return null
})
// Estat del bottom sheet en mòbil: 'collapsed' | 'half' | 'full'
const bottomSheetState = ref('collapsed')

let touchStartY = 0
let touchEndY = 0

const handleSheetTouchStart = (e) => {
  touchStartY = e.touches[0].clientY
  touchEndY = touchStartY
}

const handleSheetTouchMove = (e) => {
  touchEndY = e.touches[0].clientY
}

const handleSheetTouchEnd = () => {
  const deltaY = touchEndY - touchStartY
  if (Math.abs(deltaY) < 10) return

  if (deltaY < -40) {
    // Lliscar cap amunt
    if (bottomSheetState.value === 'collapsed') bottomSheetState.value = 'half'
    else if (bottomSheetState.value === 'half') bottomSheetState.value = 'full'
  } else if (deltaY > 40) {
    // Lliscar cap avall
    if (bottomSheetState.value === 'full') bottomSheetState.value = 'half'
    else if (bottomSheetState.value === 'half') bottomSheetState.value = 'collapsed'
  }
}

const toggleBottomSheet = () => {
  bottomSheetState.value = bottomSheetState.value === 'collapsed' ? 'half' : 'collapsed'
}

const stepSheetUp = () => {
  if (bottomSheetState.value === 'collapsed') bottomSheetState.value = 'half'
  else if (bottomSheetState.value === 'half') bottomSheetState.value = 'full'
}

const stepSheetDown = () => {
  if (bottomSheetState.value === 'full') bottomSheetState.value = 'half'
  else if (bottomSheetState.value === 'half') bottomSheetState.value = 'collapsed'
}
const bboxList = ref([])
const filters = ref({
  ruta: '',
  distance_min: null,
  distance_max: null,
  date_from: null,
  date_to: null,
  bbox: null,
  ordering: '-date',
})

const totalDistance = computed(() => {
  return filteredTracks.value.reduce((sum, track) => sum + (track.distancia || 0), 0)
})

const averageDistance = computed(() => {
  return filteredTracks.value.length > 0
    ? totalDistance.value / filteredTracks.value.length
    : 0
})

const formatDate = (date) => {
  return new Date(date).toLocaleDateString('ca-ES')
}

onMounted(async () => {
  console.log('App montada, carregant últimes rutes...')
  await Promise.all([loadLatestTracks(), loadGroups()])
})

const loadGroups = async () => {
  try {
    groups.value = await fetchGroups()
  } catch (err) {
    console.error('Error carregant grups:', err)
  }
}

const sortedGroups = computed(() => {
  const byParent = new Map()
  for (const g of groups.value) {
    const key = g.parent || null
    if (!byParent.has(key)) byParent.set(key, [])
    byParent.get(key).push(g)
  }
  const result = []
  const visit = (parentId, depth) => {
    const list = (byParent.get(parentId) || []).slice().sort((a, b) => a.name.localeCompare(b.name))
    for (const item of list) {
      result.push({ ...item, _depth: depth })
      visit(item.id, depth + 1)
    }
  }
  visit(null, 0)
  return result
})

const handleCreateGroup = async () => {
  const name = newGroupName.value.trim()
  if (!name) return
  try {
    await createGroup(name, '', newGroupParent.value ? Number(newGroupParent.value) : null)
    newGroupName.value = ''
    newGroupParent.value = ''
    await loadGroups()
  } catch (err) {
    console.error('Error creant grup:', err)
    alert('No s\'ha pogut crear el grup (potser ja existeix un grup amb aquest nom).')
  }
}

const handleDeleteGroup = async (group) => {
  if (!window.confirm(`Vols eliminar el grup "${group.name}"? (Les rutes no s'eliminaran)`)) return
  try {
    await deleteGroup(group.id)
    if (activeGroupId.value === group.id) {
      activeGroupId.value = null
      activeGroupRoutes.value = []
      selectedTracks.value = []
    }
    await loadGroups()
  } catch (err) {
    console.error('Error eliminant grup:', err)
  }
}

const selectGroup = async (group) => {
  if (activeGroupId.value === group.id) {
    activeGroupId.value = null
    activeGroupName.value = ''
    activeGroupRoutes.value = []
    focusedGroupRouteId.value = null
    selectedTracks.value = []
    return
  }
  groupLoading.value = true
  try {
    const detail = await fetchGroupDetail(group.id)
    activeGroupId.value = group.id
    activeGroupName.value = detail.name || group.name
    activeGroupRoutes.value = detail.routes || []
    focusedGroupRouteId.value = null
    chartDismissed.value = false
    selectedTracks.value = (detail.routes || []).map((t, idx) => ({
      ...t,
      color: TRACK_COLORS[idx % TRACK_COLORS.length],
    }))
    if (typeof window !== 'undefined' && window.innerWidth <= 768 && bottomSheetState.value !== 'collapsed') {
      bottomSheetState.value = 'collapsed'
    }
  } catch (err) {
    console.error('Error carregant grup:', err)
  } finally {
    groupLoading.value = false
  }
}

const focusGroupRoute = (route) => {
  chartDismissed.value = false
  focusedGroupRouteId.value = focusedGroupRouteId.value === route.id ? null : route.id
  if (typeof window !== 'undefined' && window.innerWidth <= 768 && bottomSheetState.value !== 'collapsed') {
    bottomSheetState.value = 'collapsed'
  }
}

const handleRemoveRouteFromGroup = async (groupId, routeId) => {
  try {
    await removeRouteFromGroup(groupId, routeId)
    activeGroupRoutes.value = activeGroupRoutes.value.filter((r) => r.id !== routeId)
    selectedTracks.value = selectedTracks.value.filter((r) => r.id !== routeId)
    await loadGroups()
  } catch (err) {
    console.error('Error traient ruta del grup:', err)
  }
}

const handleAddRouteToGroup = async (track, event) => {
  const groupId = Number(event.target.value)
  if (!groupId) return
  try {
    await addRouteToGroup(groupId, track.id)
    await loadGroups()
  } catch (err) {
    console.error('Error afegint ruta al grup:', err)
  } finally {
    event.target.value = ''
  }
}

const loadTracks = async () => {
  loading.value = true
  error.value = null
  try {
    console.log('Carregant rutes amb filtres:', filters.value)
    const data = await fetchTracks(filters.value)
    console.log('Resposta API:', data)

    if (data && data.results) {
      filteredTracks.value = data.results
      totalCount.value = data.count ?? data.results.length
      currentPage.value = 1
      hasMore.value = Boolean(data.next)
      console.log('Rutes carregades:', data.results.length)
    } else {
      console.error('Resposta API inesperada:', data)
      error.value = 'Format de resposta incorrect'
    }
  } catch (err) {
    console.error('Error carregant rutes:', err)
    error.value = 'Error carregant les rutes: ' + err.message
  } finally {
    loading.value = false
  }
}

const loadLatestTracks = async () => {
  loading.value = true
  error.value = null
  try {
    console.log('Carregant les últimes rutes...')
    const data = await fetchTracks({
      ruta: '',
      distance_min: null,
      distance_max: null,
      date_from: null,
      date_to: null,
      bbox: null,
      ordering: filters.value.ordering || '-date',
      limit: 6
    })
    console.log('Resposta API (últimes rutes):', data)

    if (data && data.results) {
      filteredTracks.value = data.results
      totalCount.value = data.count ?? data.results.length
      currentPage.value = 1
      hasMore.value = Boolean(data.next)
      console.log('Últimes rutes carregades:', data.results.length)
    } else {
      console.error('Resposta API inesperada:', data)
      error.value = 'Format de resposta incorrect'
    }
  } catch (err) {
    console.error('Error carregant rutes:', err)
    error.value = 'Error carregant les rutes: ' + err.message
  } finally {
    loading.value = false
  }
}

const loadMoreTracks = async () => {
  if (!hasMore.value || loadingMore.value) return
  loadingMore.value = true
  try {
    const nextPage = currentPage.value + 1
    const data = await fetchTracks({ ...filters.value, page: nextPage })
    if (data && data.results) {
      filteredTracks.value.push(...data.results)
      currentPage.value = nextPage
      hasMore.value = Boolean(data.next)
    }
  } catch (err) {
    console.error('Error carregant més rutes:', err)
  } finally {
    loadingMore.value = false
  }
}

const handleSortChange = async () => {
  await loadTracks()
}

const handleFilterChange = async (newFilters) => {
  console.log('Filtres canviats:', newFilters)
  filters.value = { ...newFilters, ordering: filters.value.ordering }
  selectedTracks.value = []
  await loadTracks()
}

const handleToggleCircleMode = () => {
  mapRef.value?.toggleDrawMode('circle')
  if (typeof window !== 'undefined' && window.innerWidth <= 768 && mapRef.value?.drawMode === 'circle') {
    bottomSheetState.value = 'collapsed'
  }
}

const handleToggleBboxMode = () => {
  bboxMode.value = !bboxMode.value
  if (!bboxMode.value) {
    filters.value.bbox = null
  }
}

const handleBboxUpdated = (bbox) => {
  console.log('BBox actualitzat:', bbox)

  if (bbox) {
    // Agregar o reemplazar bbox en la lista
    bboxList.value = [bbox]
    filters.value.bbox = bbox
  } else {
    bboxList.value = []
    filters.value.bbox = null
  }

  if (bbox) {
    loadTracks()
  } else {
    // Si no hay bbox, cargar rutes latest
    loadLatestTracks()
  }
}

const getSelectedTrack = (trackId) => {
  return selectedTracks.value.find((t) => t.id === trackId) || null
}

const getTrackColor = (track, index) => {
  return TRACK_COLORS[index % TRACK_COLORS.length]
}

const toggleTrack = async (track, index) => {
  const existingIndex = selectedTracks.value.findIndex((t) => t.id === track.id)
  if (existingIndex !== -1) {
    selectedTracks.value.splice(existingIndex, 1)
    return
  }

  try {
    const trackDetail = await fetchTrackDetail(track.id)
    chartDismissed.value = false
    selectedTracks.value.push({
      ...trackDetail,
      color: getTrackColor(track, index),
    })
    if (typeof window !== 'undefined' && window.innerWidth <= 768 && bottomSheetState.value !== 'collapsed') {
      bottomSheetState.value = 'collapsed'
    }
  } catch (err) {
    console.error('Error carregant detall de la ruta:', err)
    error.value = 'Error carregant detall de la ruta'
  }
}

/**
 * Genera els paths SVG (línia i àrea) normalitzats per al mini perfil d'elevació.
 */
const getElevationSvgPaths = (profile) => {
  if (!profile || profile.length < 2) return null
  const w = 68
  const h = 24
  const pad = 2
  const min = Math.min(...profile)
  const max = Math.max(...profile)
  const range = max - min || 1

  const pts = profile.map((val, i) => {
    const x = (i / (profile.length - 1)) * w
    const y = h - pad - ((val - min) / range) * (h - pad * 2)
    return `${x.toFixed(1)},${y.toFixed(1)}`
  })

  const line = `M ${pts.join(' L ')}`
  const area = `${line} L ${w},${h} L 0,${h} Z`
  return { line, area }
}

const downloadGPX = async (track) => {
  if (!track || !track.id) return

  try {
    const response = await fetch(getTrackGpxUrl(track.id))

    if (!response.ok) {
      const errData = await response.json().catch(() => ({}))
      alert(errData.detail || 'No s\'ha pogut descarregar el GPX')
      return
    }

    const blob = await response.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url

    const safeName = track.ruta ? track.ruta.replace(/\s+/g, '_') : `ruta-${track.id}`
    a.download = `${safeName}.gpx`

    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  } catch (err) {
    console.error('Error descarregant GPX:', err)
    alert('Error de connexió en descarregar el fitxer GPX')
  }
}
</script>


<template>
  <div class="app-container">
    <div class="app-layout">
      <!-- Botó toggle (fuera del sidebar para siempre visible) -->
      <button class="btn-toggle-sidebar-fixed" :class="{ 'is-open': sidebarOpen }" @click="sidebarOpen = !sidebarOpen"
        :title="sidebarOpen ? 'Tancar sidebar' : 'Obrir sidebar'">
        {{ sidebarOpen ? '◀' : '▶' }}
      </button>


      <!-- Controls flotants del bottom sheet en mòbil -->
      <div
        class="mobile-sheet-controls"
        :class="{
          'sheet-half': bottomSheetState === 'half',
          'sheet-full': bottomSheetState === 'full',
          'has-chart': !!activeChartTrack && bottomSheetState === 'collapsed',
        }"
      >
        <button
          type="button"
          class="btn-sheet-step"
          :disabled="bottomSheetState === 'full'"
          @click="stepSheetUp"
          title="Pujar"
        >
          ▲
        </button>
        <button
          type="button"
          class="btn-sheet-step"
          :disabled="bottomSheetState === 'collapsed'"
          @click="stepSheetDown"
          title="Baixar"
        >
          ▼
        </button>
      </div>

      <!-- Sidebar flotant -->
      <aside
        class="sidebar"
        :class="{
          closed: !sidebarOpen,
          'sheet-half': bottomSheetState === 'half',
          'sheet-full': bottomSheetState === 'full',
        }"
      >
        <div class="sidebar-header">
          <div class="header-content">
            <h1>🗺️ iTracks</h1>
            <p class="subtitle">Explorador de Rutes</p>
          </div>
        </div>

        <!-- Pestanyes Rutes / Grups -->
        <div class="sidebar-tabs">
          <button
            type="button"
            class="sidebar-tab"
            :class="{ active: activeTab === 'routes' }"
            @click="activeTab = 'routes'"
          >
            Rutes ({{ totalCount || filteredTracks.length }})
          </button>
          <button
            type="button"
            class="sidebar-tab"
            :class="{ active: activeTab === 'groups' }"
            @click="activeTab = 'groups'"
          >
            Grups ({{ groups.length }})
          </button>
        </div>

        <!-- Filtres (només a la pestanya Rutes) -->
        <FilterPanel
          v-if="activeTab === 'routes'"
          @filter-change="handleFilterChange"
          @toggle-bbox-mode="handleToggleBboxMode"
          @toggle-circle-mode="handleToggleCircleMode"
          :loading="loading"
          :bbox-active="bboxMode"
          :circle-mode-active="mapRef?.drawMode === 'circle'"
          :draw-enabled="mapRef?.isDrawEnabled ?? false"
          class="filters-section"
        />

        <!-- Panell de Grups -->
        <div v-if="activeTab === 'groups'" class="groups-panel">
          <form class="group-create-form" @submit.prevent="handleCreateGroup">
            <input
              v-model="newGroupName"
              type="text"
              placeholder="Nou grup (ex: GR-11)..."
              class="group-input"
            />
            <select v-if="groups.length > 0" v-model="newGroupParent" class="group-parent-select" title="Grup pare (opcional)">
              <option value="">Arrel</option>
              <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
            </select>
            <button type="submit" class="btn-create-group" :disabled="!newGroupName.trim()">+ Crear</button>
          </form>

          <div v-if="groupLoading" class="list-status">Carregant grup...</div>
          <div v-else-if="groups.length === 0" class="list-status">No hi ha grups creats</div>
          <ul v-else class="track-list">
            <li
              v-for="group in sortedGroups"
              :key="group.id"
              class="track-card group-card"
              :class="{ active: activeGroupId === group.id, 'is-subgroup': group._depth > 0 }"
              :style="group._depth > 0 ? { marginLeft: group._depth * 14 + 'px' } : {}"
              @click="selectGroup(group)"
            >
              <div class="group-card-header">
                <div class="group-card-info">
                  <span class="track-name">
                    <span v-if="group.parent_name" class="group-parent-prefix">{{ group.parent_name }} / </span>{{ group.name }}
                  </span>
                  <span class="group-count-badge">{{ group.route_count }} rutes</span>
                  <span v-if="group.subgroup_count > 0" class="group-sub-badge">{{ group.subgroup_count }} sub</span>
                </div>
                <button
                  type="button"
                  class="btn-delete-group"
                  @click.stop="handleDeleteGroup(group)"
                  title="Eliminar grup"
                >
                  ✕
                </button>
              </div>

              <ul v-if="activeGroupId === group.id && activeGroupRoutes.length" class="group-routes-sublist" @click.stop>
                <li
                  v-for="(r, idx) in activeGroupRoutes"
                  :key="r.id"
                  class="track-card group-route-card"
                  :class="{ active: focusedGroupRouteId === r.id }"
                  :style="{ borderLeftColor: TRACK_COLORS[idx % TRACK_COLORS.length] }"
                  @click="focusGroupRoute(r)"
                >
                  <div class="track-card-main">
                    <div class="track-card-top">
                      <div class="track-name-row">
                        <span
                          class="track-color-dot"
                          :style="{ backgroundColor: TRACK_COLORS[idx % TRACK_COLORS.length] }"
                        ></span>
                        <span class="track-name">{{ r.ruta }}</span>
                        <button
                          class="btn-download"
                          @click.stop="downloadGPX(r)"
                          title="Descarregar GPX"
                        >
                          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
                            <polyline points="7 10 12 15 17 10"></polyline>
                            <line x1="12" y1="15" x2="12" y2="3"></line>
                          </svg>
                        </button>
                        <button
                          type="button"
                          class="btn-remove-from-group"
                          @click.stop="handleRemoveRouteFromGroup(group.id, r.id)"
                          title="Treure aquesta ruta del grup"
                        >
                          ✕
                        </button>
                      </div>
                      <svg
                        v-if="r.elevation_profile && getElevationSvgPaths(r.elevation_profile)"
                        class="elevation-sparkline"
                        viewBox="0 0 68 24"
                        preserveAspectRatio="none"
                      >
                        <path
                          :d="getElevationSvgPaths(r.elevation_profile).area"
                          :fill="TRACK_COLORS[idx % TRACK_COLORS.length]"
                          fill-opacity="0.18"
                        />
                        <path
                          :d="getElevationSvgPaths(r.elevation_profile).line"
                          fill="none"
                          :stroke="TRACK_COLORS[idx % TRACK_COLORS.length]"
                          stroke-width="1.5"
                          stroke-linecap="round"
                          stroke-linejoin="round"
                        />
                      </svg>
                    </div>
                    <div class="track-card-bottom">
                      <div class="track-pills-group">
                        <span
                          class="track-stat-pill"
                          :style="{ backgroundColor: TRACK_COLORS[idx % TRACK_COLORS.length] + '1a' }"
                        >
                          ↔ {{ r.distancia }} km
                        </span>
                        <span
                          v-if="r.elevation_gain != null"
                          class="track-stat-pill"
                          :style="{ backgroundColor: TRACK_COLORS[idx % TRACK_COLORS.length] + '1a' }"
                        >
                          ↗ {{ r.elevation_gain }} m
                        </span>
                        <span
                          v-if="r.duration"
                          class="track-stat-pill"
                          :style="{ backgroundColor: TRACK_COLORS[idx % TRACK_COLORS.length] + '1a' }"
                        >
                          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"
                            stroke-linecap="round" stroke-linejoin="round">
                            <circle cx="12" cy="12" r="10"></circle>
                            <polyline points="12 6 12 12 16 14"></polyline>
                          </svg>
                          {{ r.duration }}
                        </span>
                      </div>
                      <div class="track-right-meta">
                        <span class="date">{{ formatDate(r.date) }}</span>
                      </div>
                    </div>
                  </div>
                </li>
              </ul>
            </li>
          </ul>
        </div>

        <!-- Llista de rutes -->
        <div v-else class="track-list-container">
          <div
            class="list-header"
            @click="toggleBottomSheet"
            @touchstart.passive="handleSheetTouchStart"
            @touchmove.passive="handleSheetTouchMove"
            @touchend="handleSheetTouchEnd"
          >
            <div class="list-header-row">
              <h3>Rutes ({{ totalCount || filteredTracks.length }})</h3>
              <select
                v-model="filters.ordering"
                class="sort-select"
                @change="handleSortChange"
                @click.stop
                title="Ordenar rutes"
              >
                <option value="-date">Data ↓</option>
                <option value="date">Data ↑</option>
                <option value="-distancia">Distància ↓</option>
                <option value="distancia">Distància ↑</option>
                <option value="-elevation_gain">Desnivell ↓</option>
                <option value="elevation_gain">Desnivell ↑</option>
              </select>
            </div>
          </div>

          <div v-if="loading" class="list-status">Carregant...</div>
          <div v-else-if="error" class="list-status error">{{ error }}</div>
          <div v-else-if="filteredTracks.length === 0" class="list-status">
            No hi ha rutes
          </div>
          <ul v-else class="track-list">
            <li
              v-for="(track, index) in filteredTracks"
              :key="track.id"
              class="track-card"
              :class="{ active: !!getSelectedTrack(track.id) }"
              :style="getSelectedTrack(track.id) ? { borderLeftColor: getSelectedTrack(track.id).color } : {}"
              @click="toggleTrack(track, index)"
            >
              <div class="track-card-main">
                <div class="track-card-top">
                  <div class="track-name-row">
                    <span
                      v-if="getSelectedTrack(track.id)"
                      class="track-color-dot"
                      :style="{ backgroundColor: getSelectedTrack(track.id).color }"
                    ></span>
                    <span class="track-name">{{ track.ruta }}</span>
                    <button
                      class="btn-download"
                      @click.stop="downloadGPX(track)"
                      title="Descarregar GPX"
                    >
                      <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
                        <polyline points="7 10 12 15 17 10"></polyline>
                        <line x1="12" y1="15" x2="12" y2="3"></line>
                      </svg>
                    </button>
                    <select
                      v-if="groups.length > 0"
                      class="add-to-group-select"
                      @click.stop
                      @change="handleAddRouteToGroup(track, $event)"
                      title="Afegir a un grup"
                    >
                      <option value="">+</option>
                      <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
                    </select>
                  </div>
                  <svg
                    v-if="track.elevation_profile && getElevationSvgPaths(track.elevation_profile)"
                    class="elevation-sparkline"
                    viewBox="0 0 68 24"
                    preserveAspectRatio="none"
                  >
                    <path
                      :d="getElevationSvgPaths(track.elevation_profile).area"
                      :fill="getTrackColor(track, index)"
                      fill-opacity="0.18"
                    />
                    <path
                      :d="getElevationSvgPaths(track.elevation_profile).line"
                      fill="none"
                      :stroke="getTrackColor(track, index)"
                      stroke-width="1.5"
                      stroke-linecap="round"
                      stroke-linejoin="round"
                    />
                  </svg>
                </div>
                <div class="track-card-bottom">
                  <div class="track-pills-group">
                    <span
                      class="track-stat-pill"
                      :style="{ backgroundColor: getTrackColor(track, index) + '1a' }"
                    >
                      ↔ {{ track.distancia }} km
                    </span>
                    <span
                      v-if="track.elevation_gain != null"
                      class="track-stat-pill"
                      :style="{ backgroundColor: getTrackColor(track, index) + '1a' }"
                    >
                      ↗ {{ track.elevation_gain }} m
                    </span>
                    <span
                      v-if="track.duration"
                      class="track-stat-pill"
                      :style="{ backgroundColor: getTrackColor(track, index) + '1a' }"
                    >
                      <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"
                        stroke-linecap="round" stroke-linejoin="round">
                        <circle cx="12" cy="12" r="10"></circle>
                        <polyline points="12 6 12 12 16 14"></polyline>
                      </svg>
                      {{ track.duration }}
                    </span>
                  </div>
                  <div class="track-right-meta">
                    <span class="date">{{ formatDate(track.date) }}</span>
                  </div>
                </div>
              </div>
            </li>
            <li v-if="hasMore" class="load-more-item">
              <button
                type="button"
                class="btn-load-more"
                :disabled="loadingMore"
                @click="loadMoreTracks"
              >
                {{ loadingMore ? 'Carregant...' : `Carregar més rutes (${filteredTracks.length} / ${totalCount})` }}
              </button>
            </li>
          </ul>
        </div>
      </aside>

      <!-- Mapa -->
      <div class="main-area">
        <MapComponent
          ref="mapRef"
          :selected-tracks="selectedTracks"
          :bbox-mode="bboxMode"
          :sidebar-open="sidebarOpen"
          :hover-point="hoverPoint"
          :color-by-slope="colorBySlope"
          :hide-top-right-widgets="bottomSheetState === 'full'"
          @bbox-updated="handleBboxUpdated"
        />
        <ElevationChart
          v-if="activeChartTrack && bottomSheetState === 'collapsed'"
          :track="activeChartTrack"
          :sidebar-open="sidebarOpen"
          :color-by-slope="colorBySlope"
          @hover-point="hoverPoint = $event"
          @hover-leave="hoverPoint = null"
          @toggle-slope="colorBySlope = !colorBySlope"
          @close="chartDismissed = true; hoverPoint = null"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

:global(#app) {
  width: 100% !important;
  max-width: 100% !important;
  margin: 0 !important;
  padding: 0 !important;
  border-inline: none !important;
  min-height: auto !important;
  text-align: left !important;
  display: block !important;
  flex-direction: unset !important;
}

.app-container {
  width: 100vw;
  height: 100vh;
  height: 100dvh;
  overflow: hidden;
  background: #f5f5f5;
  margin: 0;
  padding: 0;
  position: relative;
}

.app-layout {
  display: flex;
  height: 100%;
  gap: 0;
  position: relative;
}

.btn-toggle-sidebar-fixed {
  position: fixed;
  left: 15px;
  top: 20px;
  z-index: 1000;
  width: 36px;
  height: 36px;
  border-radius: 8px;
  background: white;
  border: 1px solid #ddd;
  cursor: pointer;
  font-size: 1rem;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
  transition: left 0.3s ease, background 0.2s, border-color 0.2s;
  padding: 0;
}

/* Quan el sidebar està obert, el botó es desplaça exactament a la seva vora dreta */
.btn-toggle-sidebar-fixed.is-open {
  left: calc(min(33.33vw, 400px) + 20px);
}

.btn-toggle-sidebar-fixed:hover {
  background: #f9f9f9;
  border-color: #667eea;
  box-shadow: 0 4px 12px rgba(102, 126, 234, 0.2);
}

.sidebar-header {
  padding: 1rem 0.75rem;
  border-bottom: 1px solid #f0f0f0;
  background: transparent;
}

.sidebar-header h1 {
  font-size: 1rem;
  color: #333;
  margin-bottom: 0.1rem;
  line-height: 1.2;
}

.subtitle {
  font-size: 0.7rem;
  color: #666;
  margin: 0;
}

.filters-section {
  flex-shrink: 0;
  border-bottom: 1px solid #f0f0f0;
}

.track-list-container {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.list-header {
  padding: 0.5rem 0.75rem;
  border-bottom: 1px solid #f0f0f0;
  flex-shrink: 0;
}

.list-header h3 {
  font-size: 0.8rem;
  color: #333;
  margin: 0;
  font-weight: 600;
}

.track-list {
  flex: 1;
  overflow-y: auto;
  list-style: none;
  padding: 0.5rem 0.65rem;
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
}

.mobile-sheet-controls {
  display: none;
}

.list-header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

/* Disseny responsive per a mòbils (bottom sheet plegable) */
@media (max-width: 768px) {
  .btn-toggle-sidebar-fixed {
    display: none;
  }

  .sidebar,
  .sidebar.closed {
    position: fixed !important;
    left: 0 !important;
    right: 0 !important;
    bottom: 0 !important;
    top: auto !important;
    width: 100% !important;
    min-width: 0 !important;
    max-width: 100% !important;
    height: 0 !important;
    min-height: 0 !important;
    border: none !important;
    box-shadow: none !important;
    margin: 0 !important;
    border-radius: 16px 16px 0 0;
    transform: none !important;
    transition: height 0.25s ease;
    z-index: 1000;
    overflow: hidden;
  }

  .sidebar.sheet-half {
    height: 62vh !important;
    box-shadow: 0 -4px 20px rgba(0, 0, 0, 0.12) !important;
  }

  .sidebar.sheet-full {
    height: calc(100dvh - 54px) !important;
    border-radius: 16px 16px 0 0 !important;
    box-shadow: 0 -4px 20px rgba(0, 0, 0, 0.12) !important;
  }

  .sidebar-header {
    display: none;
  }

  .sidebar:not(.sheet-half):not(.sheet-full) .filters-section {
    display: none;
  }

  .mobile-sheet-controls {
    position: fixed;
    right: 12px;
    bottom: calc(42px + env(safe-area-inset-bottom, 0px));
    z-index: 1001;
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
    transition: bottom 0.25s ease, top 0.25s ease;
  }

  .mobile-sheet-controls.has-chart {
    bottom: calc(222px + env(safe-area-inset-bottom, 0px));
  }

  .mobile-sheet-controls.sheet-half {
    bottom: calc(62vh + 10px);
  }

  .mobile-sheet-controls.sheet-full {
    bottom: auto;
    top: 12px;
  }

  .btn-sheet-step {
    width: 34px;
    height: 34px;
    border: 1px solid #e2e8f0;
    background: rgba(255, 255, 255, 0.95);
    color: #1e293b;
    border-radius: 50%;
    font-size: 0.75rem;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    box-shadow: 0 2px 8px rgba(15, 23, 42, 0.16);
  }

  .btn-sheet-step:disabled {
    opacity: 0.4;
    cursor: default;
  }

  .list-header {
    cursor: pointer;
    padding-top: 0.45rem;
  }
}
.sidebar-tabs {
  display: flex;
  gap: 0.35rem;
  padding: 0.4rem 0.65rem;
  border-bottom: 1px solid #f0f0f0;
  flex-shrink: 0;
}

.sidebar-tab {
  flex: 1;
  padding: 0.32rem 0.5rem;
  border: 1px solid #e2e8f0;
  border-radius: 6px;
  background: #f8fafc;
  color: #475569;
  font-size: 0.76rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s ease;
}

.sidebar-tab.active {
  background: #2563eb;
  border-color: #1d4ed8;
  color: #ffffff;
}

.groups-panel {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.group-create-form {
  display: flex;
  gap: 0.35rem;
  padding: 0.55rem 0.65rem;
  border-bottom: 1px solid #f0f0f0;
}

.group-input {
  flex: 1;
  padding: 0.35rem 0.55rem;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  font-size: 0.78rem;
}

.group-parent-select {
  max-width: 90px;
  padding: 0.3rem 0.35rem;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  font-size: 0.72rem;
  background: #f8fafc;
  color: #334155;
}

.group-parent-prefix {
  color: #64748b;
  font-weight: 500;
}

.group-sub-badge {
  padding: 0.1rem 0.38rem;
  background: #f1f5f9;
  color: #475569;
  border-radius: 999px;
  font-size: 0.68rem;
  font-weight: 600;
  white-space: nowrap;
}

.btn-create-group {
  padding: 0.35rem 0.65rem;
  border: none;
  border-radius: 6px;
  background: #2563eb;
  color: #ffffff;
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
}

.btn-create-group:disabled {
  opacity: 0.5;
  cursor: default;
}

.group-card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.4rem;
}

.group-card-info {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  min-width: 0;
}

.group-count-badge {
  padding: 0.1rem 0.4rem;
  background: #eff6ff;
  color: #1d4ed8;
  border-radius: 999px;
  font-size: 0.7rem;
  font-weight: 600;
  white-space: nowrap;
}

.btn-delete-group {
  border: none;
  background: transparent;
  color: #94a3b8;
  font-size: 0.8rem;
  cursor: pointer;
  padding: 2px 5px;
  border-radius: 4px;
}

.btn-delete-group:hover {
  color: #dc2626;
  background: #fef2f2;
}

.group-routes-sublist {
  list-style: none;
  margin-top: 0.5rem;
  padding-top: 0.45rem;
  border-top: 1px solid #f1f5f9;
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
  max-height: 55vh;
  overflow-y: auto;
}

.group-route-card {
  border-left-width: 3px;
}

.group-route-row {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  font-size: 0.74rem;
  color: #334155;
}

.group-route-name {
  flex: 1;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.btn-remove-from-group {
  border: none;
  background: #f1f5f9;
  color: #64748b;
  width: 18px;
  height: 18px;
  border-radius: 4px;
  font-size: 0.75rem;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.btn-remove-from-group:hover {
  background: #fee2e2;
  color: #dc2626;
}

.add-to-group-select {
  width: 22px;
  height: 18px;
  border: 1px solid #e2e8f0;
  border-radius: 4px;
  background: #f8fafc;
  color: #64748b;
  font-size: 0.7rem;
  cursor: pointer;
  padding: 0;
  text-align: center;
}

.sort-select {
  margin-left: auto;
  padding: 0.2rem 0.45rem;
  border: 1px solid #e2e8f0;
  border-radius: 6px;
  background: #f8fafc;
  color: #334155;
  font-size: 0.72rem;
  font-weight: 600;
  cursor: pointer;
}

.sort-select:focus {
  outline: none;
  border-color: #667eea;
}

.load-more-item {
  padding: 0.35rem 0 0.5rem;
}

.btn-load-more {
  width: 100%;
  padding: 0.55rem 0.75rem;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: #f8fafc;
  color: #334155;
  font-size: 0.8rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-load-more:hover:not(:disabled) {
  background: #f1f5f9;
  border-color: #94a3b8;
}

.btn-load-more:disabled {
  opacity: 0.6;
  cursor: wait;
}

.track-card {
  padding: 0.45rem 0.65rem;
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.18s ease;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04);
}

.track-card:hover {
  border-color: #cbd5e1;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.07);
}

.track-card.active {
  background: #f8fafc;
  border-left-width: 3px;
}

.track-card-main {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.track-card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}

.track-name-row {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  min-width: 0;
  flex: 1;
}

.track-color-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.track-name {
  font-size: 0.85rem;
  font-weight: 600;
  color: #1e293b;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.elevation-sparkline {
  width: 68px;
  height: 24px;
  flex-shrink: 0;
}

.track-card-bottom {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}

.track-pills-group {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  flex-wrap: wrap;
}

/* Càpsula individual de distància, desnivell i temps */
.track-stat-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  padding: 0.18rem 0.48rem;
  border-radius: 6px;
  font-size: 0.74rem;
  font-weight: 500;
  color: #334155;
  white-space: nowrap;
}

/* Botó discret de descàrrega GPX */
.btn-download {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 2px;
  border: none;
  background: transparent;
  color: #94a3b8;
  cursor: pointer;
  border-radius: 4px;
  flex-shrink: 0;
  transition: color 0.15s ease, background-color 0.15s ease;
}

.btn-download:hover {
  color: #2563eb;
  background: #eff6ff;
}

.track-right-meta {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 68px;
  font-size: 0.75rem;
  color: #64748b;
}

.track-item-content {
  flex: 1;
  cursor: pointer;
  min-width: 0;
}

.track-list li:hover {
  background: #f9f9f9;
  border-left-color: #667eea;
}

.track-list li.active {
  background: #e8ebff;
  border-left-color: #667eea;
}

.track-name {
  font-weight: 500;
  font-size: 0.8rem;
  color: #333;
  margin-bottom: 0.15rem;
  word-break: break-word;
  overflow-wrap: break-word;
  line-height: 1.3;
}

.track-list li.active .track-name {
  color: #667eea;
}

.track-meta {
  display: flex;
  justify-content: space-between;
  font-size: 0.7rem;
  color: #999;
}

.distance {
  font-weight: 600;
}

.list-status {
  padding: 2rem 1rem;
  text-align: center;
  font-size: 0.9rem;
  color: #999;
}

.list-status.error {
  color: #d32f2f;
}

/* Botó discret de descàrrega GPX */
.btn-download {
  flex-shrink: 0;
  background: none;
  border: none;
  font-size: 1.1rem;
  cursor: pointer;
  opacity: 0;
  transition: opacity 0.2s;
  padding: 0.4rem;
}

.track-list li:hover /* Botó discret de descàrrega GPX */
.btn-download {
  opacity: 1;
}

.track-list li.active /* Botó discret de descàrrega GPX */
.btn-download {
  opacity: 1;
}

.btn-download:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

.btn-download:not(:disabled):hover {
  transform: scale(1.2);
}

.main-area {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.sidebar {
  position: fixed;
  left: 0;
  top: 0;
  width: min(33.33vw, 400px);
  height: 100vh;
  background: rgba(255, 255, 255, 0.5);
  backdrop-filter: blur(8px);
  display: flex;
  flex-direction: column;
  box-shadow: 2px 0 16px rgba(0, 0, 0, 0.15);
  overflow: hidden;
  z-index: 999;
  transition: transform 0.3s ease, box-sdhadow 0.3s ease;
  border-radius: 0 12px 12px 0;
  margin-top: 10px;
  margin-left: 10px;
  margin-bottom: 10px;
  height: calc(100vh - 20px);
  border-radius: 12px;
}

.sidebar.closed {
  transform: translateX(calc(-100% - 20px));
}

.btn-control {
  padding: 0.6rem 1rem;
  border: 1px solid #ddd;
  border-radius: 24px;
  background: white;
  color: #333;
  cursor: pointer;
  font-size: 0.9rem;
  font-weight: 500;
  transition: all 0.2s;
  white-space: nowrap;
}

.btn-control:hover {
  border-color: #667eea;
  color: #667eea;
  background: #f9f9f9;
}

.btn-control.active {
  background: #667eea;
  color: white;
  border-color: #667eea;
}

@media (max-width: 1200px) {
  .sidebar {
    width: min(33.33vw, 350px);
  }
}

@media (max-width: 768px) {
  .sidebar {
    width: min(50vw, 280px);
  }

  .btn-toggle-sidebar {
    left: 10px;
    top: 10px;
  }
}
</style>
