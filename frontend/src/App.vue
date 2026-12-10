<script setup>
import { ref, onMounted, computed } from 'vue'
import MapComponent from './components/MapComponent.vue'
import FilterPanel from './components/FilterPanel.vue'
import { fetchTracks, fetchTrackDetail } from './api/kmsApi'

const filteredTracks = ref([])
const loading = ref(false)
const error = ref(null)
const selectedTrack = ref(null)
const bboxMode = ref(false)
const sidebarOpen = ref(true)
const bboxList = ref([])
const filters = ref({
  ruta: '',
  distance_min: null,
  distance_max: null,
  date_from: null,
  date_to: null,
  bbox: null,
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
  await loadLatestTracks()
})

const loadTracks = async () => {
  loading.value = true
  error.value = null
  try {
    console.log('Carregant rutes amb filtres:', filters.value)
    const data = await fetchTracks(filters.value)
    console.log('Resposta API:', data)

    if (data && data.results) {
      filteredTracks.value = data.results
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
      ordering: '-data_creacio',
      limit: 6
    })
    console.log('Resposta API (últimes rutes):', data)

    if (data && data.results) {
      filteredTracks.value = data.results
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

const handleFilterChange = async (newFilters) => {
  console.log('Filtres canviats:', newFilters)
  filters.value = newFilters
  selectedTrack.value = null
  await loadTracks()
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

const selectTrack = async (track) => {
  try {
    console.log('Seleccionada ruta:', track.id)
    const trackDetail = await fetchTrackDetail(track.id)
    console.log('Detall carregat:', trackDetail)
    selectedTrack.value = trackDetail
  } catch (err) {
    console.error('Error carregant detall de la ruta:', err)
    error.value = 'Error carregant detall de la ruta'
  }
}

const downloadGPX = (track) => {
  if (!track.geojson || !track.geojson.geometry) {
    alert('No hi ha geometria per descarregar')
    return
  }

  const coords = track.geojson.geometry.coordinates

  let trkpts = ''
  coords.forEach(coord => {
    const lon = coord[0]
    const lat = coord[1]
    const ele = coord[2] || 0
    trkpts += `    <trkpt lat="${lat}" lon="${lon}">
      <ele>${ele}</ele>
    </trkpt>
\n`
  })

  const gpxContent = `<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="Trackio"
 xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
 xmlns="http://www.topografix.com/GPX/1/1"
 xsi:schemaLocation="http://www.topografix.com/GPX/1/1 http://www.topografix.com/GPX/1/1/gpx.xsd">
  <metadata>
    <name>${track.ruta}</name>
    <time>${new Date().toISOString()}</time>
  </metadata>
  <trk>
    <name>${track.ruta}</name>
    <trkseg>
${trkpts}    </trkseg>
  </trk>
</gpx>`

  const blob = new Blob([gpxContent], { type: 'application/gpx+xml' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${track.ruta.replace(/\s+/g, '_')}.gpx`
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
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


      <!-- Sidebar flotant -->
      <aside class="sidebar" :class="{ closed: !sidebarOpen }">
        <div class="sidebar-header">
          <div class="header-content">
            <h1>🗺️ Trackio</h1>
            <p class="subtitle">Explorador de Rutes</p>
          </div>
        </div>

        <!-- Filtres -->
        <FilterPanel @filter-change="handleFilterChange" @toggle-bbox-mode="handleToggleBboxMode" :loading="loading"
          :bbox-active="bboxMode" class="filters-section" />

        <!-- Llista de rutes -->
        <div class="track-list-container">
          <div class="list-header">
            <h3>Rutes ({{ filteredTracks.length }})</h3>
          </div>

          <div v-if="loading" class="list-status">Carregant...</div>
          <div v-else-if="error" class="list-status error">{{ error }}</div>
          <div v-else-if="filteredTracks.length === 0" class="list-status">
            No hi ha rutes
          </div>
          <ul v-else class="track-list">
            <li v-for="track in filteredTracks" :key="track.id" :class="{ active: selectedTrack?.id === track.id }">
              <div class="track-item-content" @click="selectTrack(track)">
                <div class="track-name">{{ track.ruta }}</div>
                <div class="track-meta">
                  <span class="distance">{{ track.distancia }}km</span>
                  <span class="date">{{ formatDate(track.date) }}</span>
                </div>
              </div>
              <button class="btn-download" @click="selectedTrack?.id === track.id && downloadGPX(selectedTrack)"
                :disabled="selectedTrack?.id !== track.id" title="Descarregar GPX">
                📥
              </button>
            </li>
          </ul>
        </div>
      </aside>

      <!-- Mapa -->
      <div class="main-area">
        <MapComponent :selected-track="selectedTrack" :bbox-mode="bboxMode" @bbox-updated="handleBboxUpdated" />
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
  background: white;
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
}

.track-list li {
  padding: 0.5rem 0.75rem;
  border-bottom: 1px solid #f0f0f0;
  cursor: pointer;
  transition: all 0.2s;
  border-left: 3px solid transparent;
  display: flex;
  align-items: center;
  gap: 0.5rem;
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

.track-list li:hover .btn-download {
  opacity: 1;
}

.track-list li.active .btn-download {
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
  background: white;
  display: flex;
  flex-direction: column;
  box-shadow: 2px 0 16px rgba(0, 0, 0, 0.15);
  overflow: hidden;
  z-index: 999;
  transition: transform 0.3s ease, box-shadow 0.3s ease;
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
