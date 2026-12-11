<script setup>
import { ref, onMounted, watch, computed } from 'vue'
import MapboxDraw from '@mapbox/mapbox-gl-draw'
import '@mapbox/mapbox-gl-draw/dist/mapbox-gl-draw.css'

const emit = defineEmits(['bbox-updated'])

const props = defineProps({
  selectedTracks: {
    type: Array,
    default: () => [],
  },
  bboxMode: {
    type: Boolean,
    default: false,
  },
  sidebarOpen: {
    type: Boolean,
    default: true,
  },
})

const mapContainer = ref(null)
const mapError = ref(null)
const drawMode = ref(null)
const hasDrawing = ref(false)
const circleRadius = ref(0.5)
const mapZoom = ref(6)
let map = null
let draw = null
let circles = [] // Llista de cercles
let debounceTimer = null
let isZoomBoxActive = false
let zoomBoxStart = null
let shiftKeyPressed = false

// Debounce helper
const debounce = (func, delay) => {
  return (...args) => {
    clearTimeout(debounceTimer)
    debounceTimer = setTimeout(() => {
      func(...args)
    }, delay)
  }
}

onMounted(() => {
  if (!mapContainer.value) return

  if (!window.maplibregl) {
    mapError.value = 'MapLibre GL no carregat'
    return
  }

  try {
    // Usem CartoDB Voyager (basat en OSM) per evitar el bloqueig 403 de tile.openstreetmap.org en producció
    const osmBase = 'https://basemaps.cartocdn.com/rastertiles/voyager/'

    map = new window.maplibregl.Map({
      container: mapContainer.value,
      style: {
        version: 8,
        sources: {
          'raster-tiles': {
            type: 'raster',
            tiles: [`${osmBase}{z}/{x}/{y}.png`],
            tileSize: 256,
            minzoom: 0,
            maxzoom: 19,
            attribution: '© OpenStreetMap contributors',
          },
        },
        layers: [
          {
            id: 'simple-tiles',
            type: 'raster',
            source: 'raster-tiles',
          },
        ],
      },
      center: [2.5, 42.0],
      zoom: 6,
    })

    map.on('load', () => {
      console.log('Mapa carregat correctament')

      draw = new MapboxDraw({
        displayControlsDefault: false,
      })

      map.addControl(draw)

      map.on('draw.create', () => {
        if (drawMode.value === 'rectangle') {
          handleRectangleComplete()
        } else {
          updateSearchBbox()
        }
      })

      map.on('draw.update', () => {
        if (drawMode.value !== 'rectangle') {
          updateSearchBbox()
        }
      })

      map.on('draw.delete', updateSearchBbox)

      map.on('zoom', () => {
        mapZoom.value = Math.round(map.getZoom())
      })

      // Zoom box amb Shift + arrossegar
      mapContainer.value.addEventListener('mousedown', (e) => {
        if (drawMode.value === null && shiftKeyPressed && e.button === 0) {
          isZoomBoxActive = true
          zoomBoxStart = { x: e.clientX, y: e.clientY }
        }
      })

      mapContainer.value.addEventListener('mouseup', (e) => {
        if (isZoomBoxActive && zoomBoxStart) {
          const end = { x: e.clientX, y: e.clientY }
          handleZoomBox(zoomBoxStart, end)
          isZoomBoxActive = false
          zoomBoxStart = null
        }
      })

      window.addEventListener('keydown', (e) => {
        if (e.key === 'Shift') {
          shiftKeyPressed = true
          if (mapContainer.value) mapContainer.value.style.cursor = 'crosshair'
        }
      })

      window.addEventListener('keyup', (e) => {
        if (e.key === 'Shift') {
          shiftKeyPressed = false
          if (mapContainer.value && drawMode.value === null) {
            mapContainer.value.style.cursor = 'grab'
          }
        }
      })

      mapError.value = null
    })

    map.on('error', (e) => {
      console.error('Map error event:', e)
      if (!map.isStyleLoaded()) {
        mapError.value = 'Error carregant el mapa'
      }
    })
  } catch (error) {
    console.error('Error initializing map:', error)
    mapError.value = 'Error inicialitzant el mapa: ' + error.message
  }
})

const toggleDrawMode = (mode) => {
  if (!draw || !map.isStyleLoaded()) return

  if (mode !== 'rectangle') {
    if (mapZoom.value < 10) {
      mapError.value = `Zoom insuficient. Aproxima a zoom 10+ per dibuixar (actual: ${mapZoom.value})`
      setTimeout(() => { mapError.value = null }, 3000)
      return
    }
  }

  if (drawMode.value === mode) {
    // Desactivar modo
    if (mode === 'circle') {
      drawMode.value = null
    } else {
      draw.changeMode('simple_select')
      drawMode.value = null
    }
  } else {
    // Activar modo
    if (mode === 'circle') {
      // Afegir cercle al centre del mapa
      const center = map.getCenter()
      const circleId = `circle-${Date.now()}`
      const newCircle = {
        id: circleId,
        center: [center.lng, center.lat],
        radius: circleRadius.value
      }
      circles.push(newCircle)
      drawCircle(newCircle)
      hasDrawing.value = true
      drawMode.value = mode

      // Emitir bbox de tots els cercles i polígons
      updateSearchBbox()
    } else if (mode === 'rectangle') {
      draw.changeMode('draw_rectangle')
      drawMode.value = mode
    } else if (mode === 'polygon') {
      draw.changeMode(`draw_${mode}`)
      drawMode.value = mode
    }
  }
}

const isDrawEnabled = computed(() => mapZoom.value >= 10)

const handleZoomBox = (start, end) => {
  if (!map) return

  const minDrag = 10
  const dragDistance = Math.sqrt(
    Math.pow(end.x - start.x, 2) + Math.pow(end.y - start.y, 2)
  )

  if (dragDistance < minDrag) return

  const startLatlng = map.unproject([start.x, start.y])
  const endLatlng = map.unproject([end.x, end.y])

  const minLon = Math.min(startLatlng.lng, endLatlng.lng)
  const maxLon = Math.max(startLatlng.lng, endLatlng.lng)
  const minLat = Math.min(startLatlng.lat, endLatlng.lat)
  const maxLat = Math.max(startLatlng.lat, endLatlng.lat)

  map.fitBounds([[minLon, minLat], [maxLon, maxLat]], {
    padding: 50,
    maxZoom: 20
  })
}

const clearCircleLayer = () => {
  if (!map) return

  circles.forEach(circle => {
    const sourceId = `circle-source-${circle.id}`
    const layerId = `circle-layer-${circle.id}`

    if (map.getLayer(layerId)) {
      map.removeLayer(layerId)
    }
    if (map.getSource(sourceId)) {
      map.removeSource(sourceId)
    }
  })

  circles = []
}

const updateCircleRadius = () => {
  if (drawMode.value === 'circle' && circles.length > 0) {
    circles.forEach(circle => {
      circle.radius = circleRadius.value
      drawCircle(circle)
    })
    updateSearchBbox()
  }
}

const updateSearchBbox = () => {
  let allBboxes = []

  // Afegir bboxes dels cercles
  circles.forEach(circle => {
    const bbox = calculateCircleBbox(circle.center, circle.radius)
    allBboxes.push(bbox)
  })

  // Afegir bboxes dels polígons de MapboxDraw
  if (draw) {
    const data = draw.getAll()
    const polygons = data.features.filter(f => f.geometry.type === 'Polygon')
    polygons.forEach(polygon => {
      const coords = polygon.geometry.coordinates[0]
      const lons = coords.map(c => c[0])
      const lats = coords.map(c => c[1])
      const bbox = `${Math.min(...lons)},${Math.min(...lats)},${Math.max(...lons)},${Math.max(...lats)}`
      allBboxes.push(bbox)
    })
  }

  if (allBboxes.length > 0) {
    hasDrawing.value = true
    // Enviar tots els bboxes com a array
    debouncedEmit(allBboxes)
  } else {
    hasDrawing.value = false
    debouncedEmit(null)
  }
}

const emitBbox = (bbox) => {
  emit('bbox-updated', bbox)
}

const debouncedEmit = debounce(emitBbox, 500)

const handleRectangleComplete = () => {
  if (!draw) return

  const data = draw.getAll()
  const rectangles = data.features.filter(f => f.geometry.type === 'Polygon')

  if (rectangles.length === 0) return

  const rect = rectangles[rectangles.length - 1]
  const coords = rect.geometry.coordinates[0]

  const lons = coords.map(c => c[0])
  const lats = coords.map(c => c[1])

  const minLon = Math.min(...lons)
  const maxLon = Math.max(...lons)
  const minLat = Math.min(...lats)
  const maxLat = Math.max(...lats)

  map.fitBounds([[minLon, minLat], [maxLon, maxLat]], {
    padding: 50,
    maxZoom: 20
  })

  draw.deleteAll()
  drawMode.value = null
  hasDrawing.value = false
}

const drawCircle = (circle) => {
  if (!map || !map.isStyleLoaded()) return

  const { id, center, radius: radiusKm } = circle
  const points = []
  const steps = 64
  const earthRadiusKm = 6371
  const angularRadius = radiusKm / earthRadiusKm

  for (let i = 0; i < steps; i++) {
    const angle = (i / steps) * Math.PI * 2
    const lat = Math.asin(
      Math.sin(center[1] * Math.PI / 180) * Math.cos(angularRadius) +
      Math.cos(center[1] * Math.PI / 180) * Math.sin(angularRadius) * Math.cos(angle)
    ) * 180 / Math.PI

    const lon = center[0] + Math.atan2(
      Math.sin(angle) * Math.sin(angularRadius) * Math.cos(center[1] * Math.PI / 180),
      Math.cos(angularRadius) - Math.sin(center[1] * Math.PI / 180) * Math.sin(lat * Math.PI / 180)
    ) * 180 / Math.PI

    points.push([lon, lat])
  }

  points.push(points[0])

  const feature = {
    type: 'Feature',
    geometry: {
      type: 'LineString',
      coordinates: points
    }
  }

  const sourceId = `circle-source-${id}`
  const layerId = `circle-layer-${id}`

  if (map.getSource(sourceId)) {
    map.getSource(sourceId).setData(feature)
  } else {
    map.addSource(sourceId, {
      type: 'geojson',
      data: feature
    })

    map.addLayer({
      id: layerId,
      type: 'line',
      source: sourceId,
      paint: {
        'line-color': '#ff7043',
        'line-width': 2,
        'line-opacity': 0.7,
      }
    })
  }
}

const calculateCircleBbox = (center, radiusKm) => {
  const earthRadiusKm = 6371
  const latChange = (radiusKm / earthRadiusKm) * (180 / Math.PI)
  const lonChange = latChange / Math.cos(center[1] * Math.PI / 180)

  const minLon = center[0] - lonChange
  const maxLon = center[0] + lonChange
  const minLat = center[1] - latChange
  const maxLat = center[1] + latChange

  return `${minLon},${minLat},${maxLon},${maxLat}`
}

const clearDrawing = () => {
  if (draw) {
    draw.deleteAll()
  }
  clearCircleLayer()
  drawMode.value = null
  hasDrawing.value = false
  emit('bbox-updated', null)
}

const renderedTrackIds = new Set()

const syncTracksOnMap = (tracks) => {
  if (!map || !map.isStyleLoaded()) {
    console.warn('Mapa no preparat')
    return
  }

  try {
    const incomingIds = new Set(tracks.map((t) => t.id))

    // Eliminar rutes que ja no estan seleccionades
    for (const id of renderedTrackIds) {
      if (!incomingIds.has(id)) {
        const layerId = `track-layer-${id}`
        const sourceId = `track-source-${id}`
        if (map.getLayer(layerId)) map.removeLayer(layerId)
        if (map.getSource(sourceId)) map.removeSource(sourceId)
        renderedTrackIds.delete(id)
      }
    }

    // Afegir rutes noves
    let lastAddedGeojson = null
    for (const track of tracks) {
      if (!track.geojson) continue
      const layerId = `track-layer-${track.id}`
      const sourceId = `track-source-${track.id}`

      if (!renderedTrackIds.has(track.id)) {
        map.addSource(sourceId, {
          type: 'geojson',
          data: track.geojson,
        })

        map.addLayer({
          id: layerId,
          type: 'line',
          source: sourceId,
          paint: {
            'line-color': track.color || '#2563eb',
            'line-width': 3.5,
            'line-opacity': 0.95,
          },
        })

        renderedTrackIds.add(track.id)
        lastAddedGeojson = track.geojson
      }
    }

    if (lastAddedGeojson) {
      fitMapToTrack(lastAddedGeojson)
    }
    mapError.value = null
  } catch (error) {
    console.error('Error syncing tracks on map:', error)
    mapError.value = 'Error mostrant les rutes: ' + error.message
  }
}

const getMapPadding = () => {
  const basePadding = 60
  if (!props.sidebarOpen) {
    return { top: basePadding, bottom: basePadding, left: basePadding, right: basePadding }
  }

  // Llegeix l'amplada real del sidebar (+ 10px del margin-left)
  const sidebarEl = document.querySelector('.sidebar')
  const sidebarWidth = sidebarEl ? sidebarEl.offsetWidth + 10 : 410

  return {
    top: basePadding,
    bottom: basePadding,
    left: sidebarWidth + basePadding,
    right: basePadding,
  }
}

const fitMapToTrack = (geojson) => {
  try {
    const coords = geojson.geometry.coordinates.flat()
    if (coords.length === 0) return

    const bbox = coords.reduce(
      (acc, coord) => [
        [Math.min(acc[0][0], coord[0]), Math.min(acc[0][1], coord[1])],
        [Math.max(acc[1][0], coord[0]), Math.max(acc[1][1], coord[1])],
      ],
      [[Infinity, Infinity], [-Infinity, -Infinity]]
    )

    if (bbox[0][0] !== Infinity && bbox[1][0] !== -Infinity) {
      map.fitBounds(bbox, { padding: getMapPadding() })
    }
  } catch (error) {
    console.error('Error fitting bounds:', error)
  }
}


watch(() => props.selectedTracks, (newTracks) => {
  if (map) {
    syncTracksOnMap(newTracks || [])
  }
}, { deep: true })

watch(() => props.bboxMode, (isActive) => {
  if (!isActive) {
    clearDrawing()
  }
})

watch(() => props.sidebarOpen, () => {
  const lastTrack = props.selectedTracks?.[props.selectedTracks.length - 1]
  if (lastTrack?.geojson && map) {
    fitMapToTrack(lastTrack.geojson)
  }
})

</script>

<template>
  <div class="map-wrapper">
    <div v-if="mapError" class="map-error">{{ mapError }}</div>

    <!-- Controls flotants dins del mapa -->
    <div class="map-controls-floating">
      <button class="btn-draw" :class="{ active: drawMode === 'polygon', disabled: !isDrawEnabled }"
        :disabled="!isDrawEnabled" @click="toggleDrawMode('polygon')" title="Dibuixar polígon de cerca">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
          stroke-linecap="round" stroke-linejoin="round">
          <polygon points="12 2 22 8.5 18 21 6 21 2 8.5 12 2"></polygon>
        </svg>
        <span>Zona</span>
      </button>

      <button class="btn-draw" :class="{ active: drawMode === 'circle', disabled: !isDrawEnabled }"
        :disabled="!isDrawEnabled" @click="toggleDrawMode('circle')" title="Cercar per radi">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
          stroke-linecap="round" stroke-linejoin="round">
          <circle cx="12" cy="12" r="9"></circle>
          <circle cx="12" cy="12" r="2"></circle>
        </svg>
        <span>Radi</span>
      </button>

      <div v-if="drawMode === 'circle'" class="radius-control">
        <span class="radius-badge">{{ (circleRadius * 1000).toFixed(0) }} m</span>
        <input v-model.number="circleRadius" type="range" min="0.05" max="0.5" step="0.05"
          @input="updateCircleRadius" />
      </div>

      <div class="controls-divider"></div>

      <button class="btn-delete" :disabled="!hasDrawing" @click="clearDrawing" title="Esborrar selecció">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
          stroke-linecap="round" stroke-linejoin="round">
          <polyline points="3 6 5 6 21 6"></polyline>
          <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
        </svg>
      </button>

      <div v-if="mapZoom < 10" class="zoom-warning">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"
          stroke-linecap="round" stroke-linejoin="round">
          <circle cx="11" cy="11" r="8"></circle>
          <line x1="21" y1="21" x2="16.65" y2="16.65"></line>
          <line x1="11" y1="8" x2="11" y2="14"></line>
          <line x1="8" y1="11" x2="14" y2="11"></line>
        </svg>
        <span>Zoom {{ mapZoom }} (mín. 10)</span>
      </div>
    </div>

    <div ref="mapContainer" class="map-container"></div>
  </div>
</template>

<style scoped>
.map-wrapper {
  width: 100%;
  height: 100%;
  position: relative;
}

.map-wrapper :deep(.mapboxgl-ctrl-group) {
  display: none !important;
}

.map-container {
  width: 100%;
  height: 100%;
}

.map-error {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  background: #fff;
  padding: 2rem;
  border-radius: 8px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  color: #d32f2f;
  z-index: 10;
  text-align: center;
  max-width: 300px;
}

.map-controls-floating {
  position: absolute;
  top: 20px;
  right: 20px;
  z-index: 100;
  display: flex;
  align-items: center;
  gap: 6px;
  background: rgba(255, 255, 255, 0.92);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
  padding: 6px;
  border-radius: 14px;
  border: 1px solid rgba(0, 0, 0, 0.08);
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.08), 0 1px 3px rgba(0, 0, 0, 0.05);
}

.controls-divider {
  width: 1px;
  height: 20px;
  background: #e5e7eb;
  margin: 0 2px;
}

.btn-draw,
.btn-delete {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 34px;
  padding: 0 12px;
  border: none;
  border-radius: 10px;
  background: transparent;
  color: #374151;
  cursor: pointer;
  font-size: 0.85rem;
  font-weight: 500;
  transition: all 0.18s ease;
}

.btn-delete {
  padding: 0 10px;
  color: #6b7280;
}

.btn-draw:hover:not(:disabled) {
  background: #f3f4f6;
  color: #111827;
}

.btn-draw.active {
  background: #667eea;
  color: white;
  box-shadow: 0 2px 6px rgba(102, 126, 234, 0.35);
}

.btn-draw:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.btn-delete:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}

.btn-delete:hover:not(:disabled) {
  background: #fee2e2;
  color: #dc2626;
}

.radius-control {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 8px;
  background: #f8fafc;
  height: 34px;
  border-radius: 10px;
  border: 1px solid #e2e8f0;
}

.radius-badge {
  font-size: 0.78rem;
  color: #667eea;
  font-weight: 600;
  min-width: 44px;
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.radius-control input[type="range"] {
  width: 85px;
  accent-color: #667eea;
  cursor: pointer;
}

.zoom-warning {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 0.75rem;
  color: #d97706;
  background: #fef3c7;
  border: 1px solid #fde68a;
  font-weight: 600;
  padding: 4px 10px;
  border-radius: 8px;
  white-space: nowrap;
  margin-left: 2px;
}

@media (max-width: 768px) {
  .map-controls-floating {
    top: 16px;
    right: 16px;
    flex-wrap: wrap;
    max-width: calc(100vw - 80px);
  }
}
</style>
