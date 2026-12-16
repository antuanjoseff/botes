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
  hoverPoint: {
    type: Object,
    default: null,
  },
  hideTopRightWidgets: {
    type: Boolean,
    default: false,
  },
  colorBySlope: {
    type: Boolean,
    default: false,
  },
})

const mapContainer = ref(null)
const mapError = ref(null)
const drawMode = ref(null)
const hasDrawing = ref(false)
const circleRadius = ref(0.5)
const mapZoom = ref(6)
const mapBearing = ref(0)
const scaleWidthPx = ref(60)
const scaleLabel = ref('10 km')

const SCALE_VALUES_M = [
  10, 50, 100, 200, 300, 500, 800, 1000, 2000, 5000, 10000, 50000, 100000, 1000000, 2000000, 50000000,
]

const updateScaleAndBearing = () => {
  if (!map) return
  mapBearing.value = map.getBearing()
  const zoom = map.getZoom()
  const lat = map.getCenter().lat
  const metersPerPx = (40075016.686 * Math.cos((lat * Math.PI) / 180)) / (512 * Math.pow(2, zoom))
  const maxWidthPx = 110

  let chosen = SCALE_VALUES_M[0]
  for (const val of SCALE_VALUES_M) {
    if (val / metersPerPx <= maxWidthPx) {
      chosen = val
    } else {
      break
    }
  }

  scaleWidthPx.value = Math.max(24, Math.round(chosen / metersPerPx))
  scaleLabel.value = chosen >= 1000 ? `${chosen / 1000} km` : `${chosen} m`
}

const resetNorth = () => {
  if (!map) return
  map.easeTo({ bearing: 0, pitch: 0 })
}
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
    const osmBase = 'https://tile.' + 'openstreetmap.org/'

    map = new window.maplibregl.Map({
      container: mapContainer.value,
      style: {
        version: 8,
        glyphs: `${window.location.origin}${window.location.pathname.endsWith('/') ? window.location.pathname : window.location.pathname + '/'}glyphs/{fontstack}/{range}.pbf`,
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
        updateScaleAndBearing()
        map.on('rotate', () => {
          mapBearing.value = map.getBearing()
        })
        map.on('move', updateScaleAndBearing)
        map.on('zoom', updateScaleAndBearing)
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

const createCircleGeoJSON = (center, radiusKm) => {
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

  return {
    type: 'Feature',
    geometry: {
      type: 'Polygon',
      coordinates: [points],
    },
  }
}

const updatePreviewCircle = () => {
  if (!map || !map.isStyleLoaded() || drawMode.value !== 'circle') return
  const center = map.getCenter()
  const preview = {
    id: 'preview-circle',
    center: [center.lng, center.lat],
    radius: circleRadius.value,
  }
  const geojson = createCircleGeoJSON(preview.center, preview.radius)
  if (map.getSource('preview-circle-source')) {
    map.getSource('preview-circle-source').setData(geojson)
  } else {
    map.addSource('preview-circle-source', { type: 'geojson', data: geojson })
    map.addLayer({
      id: 'preview-circle-fill',
      type: 'fill',
      source: 'preview-circle-source',
      paint: { 'fill-color': '#2563eb', 'fill-opacity': 0.12 },
    })
    map.addLayer({
      id: 'preview-circle-line',
      type: 'line',
      source: 'preview-circle-source',
      paint: { 'line-color': '#2563eb', 'line-width': 2.5, 'line-dasharray': [3, 2] },
    })
  }
}

const removePreviewCircle = () => {
  if (!map) return
  if (map.getLayer('preview-circle-fill')) map.removeLayer('preview-circle-fill')
  if (map.getLayer('preview-circle-line')) map.removeLayer('preview-circle-line')
  if (map.getSource('preview-circle-source')) map.removeSource('preview-circle-source')
}

const TARGET_RADIUS_PX = 70

const getTargetRadiusKm = () => {
  if (!map) return 0.5
  const center = map.getCenter()
  const centerPx = map.project(center)
  const edge = map.unproject([centerPx.x + TARGET_RADIUS_PX, centerPx.y])
  const dLat = (edge.lat - center.lat) * Math.PI / 180
  const dLon = (edge.lng - center.lng) * Math.PI / 180
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(center.lat * Math.PI / 180) * Math.cos(edge.lat * Math.PI / 180) * Math.sin(dLon / 2) ** 2
  return 6371 * 2 * Math.asin(Math.min(1.0, Math.sqrt(a)))
}

const pendingDeleteCircleId = ref(null)

const confirmAndRemoveCircle = (circleId) => {
  if (pendingDeleteCircleId.value !== null) return
  pendingDeleteCircleId.value = circleId
}

const executeDeleteCircle = () => {
  if (pendingDeleteCircleId.value !== null) {
    const id = pendingDeleteCircleId.value
    pendingDeleteCircleId.value = null
    removeCircle(id)
  }
}

const cancelDeleteCircle = () => {
  pendingDeleteCircleId.value = null
}

const removeCircle = (circleId) => {
  const idx = circles.findIndex((c) => c.id === circleId)
  if (idx === -1) return

  const circle = circles[idx]
  if (circle.marker) {
    circle.marker.remove()
  }

  const layerId = `circle-layer-${circleId}`
  const fillLayerId = `circle-fill-${circleId}`
  const sourceId = `circle-source-${circleId}`
  const closeTextId = `circle-close-text-${circleId}`
  const closeBgId = `circle-close-bg-${circleId}`
  const closeSourceId = `circle-close-source-${circleId}`

  if (map) {
    if (map.getLayer(closeTextId)) map.removeLayer(closeTextId)
    if (map.getLayer(closeBgId)) map.removeLayer(closeBgId)
    if (map.getSource(closeSourceId)) map.removeSource(closeSourceId)
    if (map.getSource(`circle-close-x-source-${circleId}`)) map.removeSource(`circle-close-x-source-${circleId}`)
    if (map.getLayer(fillLayerId)) map.removeLayer(fillLayerId)
    if (map.getLayer(layerId)) map.removeLayer(layerId)
    if (map.getSource(sourceId)) map.removeSource(sourceId)
  }

  circles.splice(idx, 1)
  hasDrawing.value = circles.length > 0 || (draw && draw.getAll().features.length > 0)
  updateSearchBbox()
}

const addCircleCloseMarker = (circle) => {
  if (!map) return
  const earthRadiusKm = 6371
  const angularRadius = circle.radius / earthRadiusKm
  const angle = Math.PI / 4
  const lat1 = circle.center[1] * Math.PI / 180
  const lon1 = circle.center[0] * Math.PI / 180

  const lat2 = Math.asin(
    Math.sin(lat1) * Math.cos(angularRadius) +
    Math.cos(lat1) * Math.sin(angularRadius) * Math.cos(angle)
  )
  const lon2 = lon1 + Math.atan2(
    Math.sin(angle) * Math.sin(angularRadius) * Math.cos(lat1),
    Math.cos(angularRadius) - Math.sin(lat1) * Math.sin(lat2)
  )

  const closeSourceId = `circle-close-source-${circle.id}`
  const closeBgId = `circle-close-bg-${circle.id}`
  const closeTextId = `circle-close-text-${circle.id}`

  map.addSource(closeSourceId, {
    type: 'geojson',
    data: {
      type: 'Feature',
      geometry: {
        type: 'Point',
        coordinates: [lon2 * 180 / Math.PI, lat2 * 180 / Math.PI],
      },
    },
  })

  map.addLayer({
    id: closeBgId,
    type: 'circle',
    source: closeSourceId,
    paint: {
      'circle-radius': 10,
      'circle-color': '#dc2626',
      'circle-stroke-width': 2.5,
      'circle-stroke-color': '#ffffff',
    },
  })

  map.addLayer({
    id: closeTextId,
    type: 'symbol',
    source: closeSourceId,
    layout: {
      'text-field': 'X',
      'text-font': ['Noto Sans Bold'],
      'text-size': 12,
      'text-anchor': 'center',
      'text-allow-overlap': true,
      'text-ignore-placement': true,
    },
    paint: {
      'text-color': '#ffffff',
    },
  })

  const onCloseClick = () => confirmAndRemoveCircle(circle.id)
  map.on('click', closeBgId, onCloseClick)
  map.on('click', closeTextId, onCloseClick)
  map.on('touchend', closeBgId, onCloseClick)
  map.on('touchend', closeTextId, onCloseClick)
  map.on('mouseenter', closeBgId, () => { map.getCanvas().style.cursor = 'pointer' })
  map.on('mouseleave', closeBgId, () => { map.getCanvas().style.cursor = '' })
}

const confirmCircleZone = () => {
  if (!map || drawMode.value !== 'circle') return
  const center = map.getCenter()
  const newCircle = {
    id: `circle-${Date.now()}`,
    center: [center.lng, center.lat],
    radius: getTargetRadiusKm(),
  }
  circles.push(newCircle)
  drawCircle(newCircle)
  addCircleCloseMarker(newCircle)
  hasDrawing.value = true
  drawMode.value = null
  updateSearchBbox()
}

const toggleDrawMode = (mode) => {
  if (!draw || !map.isStyleLoaded()) return

  if (mode !== 'rectangle') {
    if (mapZoom.value <= 8) {
      mapError.value = `Zoom insuficient. Aproxima a zoom 9+ per dibuixar (actual: ${mapZoom.value})`
      setTimeout(() => { mapError.value = null }, 3000)
      return
    }
  }

  if (drawMode.value === mode) {
    // Cancel·lar mode
    if (mode === 'circle') {
      drawMode.value = null
    } else {
      draw.changeMode('simple_select')
      drawMode.value = null
    }
  } else {
    // Activar mode
    if (mode === 'circle') {
      drawMode.value = mode
    } else if (mode === 'rectangle') {
      draw.changeMode('draw_rectangle')
      drawMode.value = mode
    } else if (mode === 'polygon') {
      draw.changeMode(`draw_${mode}`)
      drawMode.value = mode
    }
  }
}

const isDrawEnabled = computed(() => mapZoom.value > 8)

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
    if (circle.marker) {
      circle.marker.remove()
    }
    const closeTextId = `circle-close-text-${circle.id}`
    const closeBgId = `circle-close-bg-${circle.id}`
    const closeSourceId = `circle-close-source-${circle.id}`
    if (map.getLayer(closeTextId)) map.removeLayer(closeTextId)
    if (map.getLayer(closeBgId)) map.removeLayer(closeBgId)
    if (map.getSource(closeSourceId)) map.removeSource(closeSourceId)
    if (map.getSource(`circle-close-x-source-${circle.id}`)) map.removeSource(`circle-close-x-source-${circle.id}`)
    const sourceId = `circle-source-${circle.id}`
    const layerId = `circle-layer-${circle.id}`
    const fillLayerId = `circle-fill-${circle.id}`

    if (map.getLayer(fillLayerId)) {
      map.removeLayer(fillLayerId)
    }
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
  if (drawMode.value === 'circle') {
    updatePreviewCircle()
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

  const feature = createCircleGeoJSON(center, radiusKm)

  const sourceId = `circle-source-${id}`
  const layerId = `circle-layer-${id}`
  const fillLayerId = `circle-fill-${id}`

  if (map.getSource(sourceId)) {
    map.getSource(sourceId).setData(feature)
  } else {
    map.addSource(sourceId, {
      type: 'geojson',
      data: feature
    })

    map.addLayer({
      id: fillLayerId,
      type: 'fill',
      source: sourceId,
      paint: {
        'fill-color': '#f59e0b',
        'fill-opacity': 0.12,
      },
    })

    map.on('click', fillLayerId, () => confirmAndRemoveCircle(id))
    map.on('mouseenter', fillLayerId, () => { map.getCanvas().style.cursor = 'pointer' })
    map.on('mouseleave', fillLayerId, () => { map.getCanvas().style.cursor = '' })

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

const SLOPE_COLOR_EXPR = [
  'step',
  ['get', 'slope'],
  '#2563eb', // < -2% (baixada: blau)
  -2, '#16a34a', // -2% a 3% (pla: verd)
  3, '#eab308',  // 3% a 7% (moderat: groc)
  7, '#f97316',  // 7% a 11% (exigent: taronja)
  11, '#dc2626', // >= 11% (rampa dura: vermell)
]

const buildSlopeGeoJSON = (track) => {
  const elevs = track.elevations
  const geom = track.geojson?.geometry
  if (!elevs || elevs.length < 2 || !geom) return null

  const coords =
    geom.type === 'MultiLineString'
      ? geom.coordinates.flat()
      : geom.type === 'LineString'
        ? geom.coordinates
        : []
  if (coords.length < 2) return null

  const len = Math.min(elevs.length, coords.length)
  const pts = []
  let dist = 0
  let prev = null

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
      dist += 6371000 * 2 * Math.asin(Math.min(1, Math.sqrt(a)))
    }
    if (c) prev = c
    if (e != null && c) {
      pts.push({ coord: [c[0], c[1]], elev: Number(e), dist })
    }
  }
  if (pts.length < 2) return null

  // Suavitzat ràpid amb finestra de ±25 m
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

  // Agrupar en segments de ~35 m
  const features = []
  let segStart = 0
  for (let i = 1; i < n; i++) {
    const segDist = pts[i].dist - pts[segStart].dist
    if (segDist >= 35 || i === n - 1) {
      const slope = segDist > 1 ? ((smoothed[i] - smoothed[segStart]) / segDist) * 100 : 0
      const segCoords = []
      for (let j = segStart; j <= i; j++) segCoords.push(pts[j].coord)
      features.push({
        type: 'Feature',
        properties: { slope: Math.max(-25, Math.min(25, slope)) },
        geometry: { type: 'LineString', coordinates: segCoords },
      })
      segStart = i
    }
  }

  return { type: 'FeatureCollection', features }
}

const applyTrackColorMode = (track) => {
  if (!map) return
  const sourceId = `track-source-${track.id}`
  const layerId = `track-layer-${track.id}`
  if (!map.getSource(sourceId) || !map.getLayer(layerId)) return

  if (props.colorBySlope && track.elevations && track.elevations.length >= 2) {
    const slopeData = buildSlopeGeoJSON(track)
    if (slopeData) {
      map.getSource(sourceId).setData(slopeData)
      map.setPaintProperty(layerId, 'line-color', SLOPE_COLOR_EXPR)
      return
    }
  }
  map.getSource(sourceId).setData(track.geojson)
  map.setPaintProperty(layerId, 'line-color', track.color || '#2563eb')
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
    const newlyAddedGeojsons = []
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
        if (props.colorBySlope) {
          applyTrackColorMode(track)
        }
        newlyAddedGeojsons.push(track.geojson)
      }
    }

    if (newlyAddedGeojsons.length > 0) {
      fitMapToTracks(newlyAddedGeojsons)
    }
    mapError.value = null
  } catch (error) {
    console.error('Error syncing tracks on map:', error)
    mapError.value = 'Error mostrant les rutes: ' + error.message
  }
}

const getMapPadding = () => {
  const basePadding = 60
  if (window.innerWidth <= 768) {
    const sidebarEl = document.querySelector('.sidebar')
    const sheetHeight = sidebarEl ? sidebarEl.offsetHeight : 82
    return {
      top: basePadding,
      bottom: Math.min(sheetHeight + 20, window.innerHeight * 0.65),
      left: 30,
      right: 30,
    }
  }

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

const fitMapToTracks = (geojsons) => {
  try {
    let minLon = Infinity
    let minLat = Infinity
    let maxLon = -Infinity
    let maxLat = -Infinity

    for (const geojson of geojsons) {
      const geom = geojson?.geometry
      if (!geom) continue
      const coords =
        geom.type === 'MultiLineString'
          ? geom.coordinates.flat()
          : geom.type === 'LineString'
            ? geom.coordinates
            : []
      for (const coord of coords) {
        if (coord[0] < minLon) minLon = coord[0]
        if (coord[1] < minLat) minLat = coord[1]
        if (coord[0] > maxLon) maxLon = coord[0]
        if (coord[1] > maxLat) maxLat = coord[1]
      }
    }

    if (minLon !== Infinity && maxLon !== -Infinity) {
      map.fitBounds(
        [
          [minLon, minLat],
          [maxLon, maxLat],
        ],
        { padding: getMapPadding() }
      )
    }
  } catch (error) {
    console.error('Error fitting bounds:', error)
  }
}

const fitMapToTrack = (geojson) => {
  fitMapToTracks([geojson])
}


watch(() => props.colorBySlope, () => {
  if (!map) return
  for (const track of props.selectedTracks || []) {
    applyTrackColorMode(track)
  }
})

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

const ensureHoverArrowImage = () => {
  if (!map || map.hasImage('hover-arrow-icon')) return
  const size = 32
  const canvas = document.createElement('canvas')
  canvas.width = size
  canvas.height = size
  const ctx = canvas.getContext('2d')

  // Fletxa vertical de nord a sud (↓) amb contorn blanc i interior blau
  ctx.lineCap = 'round'
  ctx.lineJoin = 'round'

  // Contorn blanc
  ctx.beginPath()
  ctx.moveTo(16, 4)
  ctx.lineTo(16, 26)
  ctx.moveTo(8, 18)
  ctx.lineTo(16, 28)
  ctx.lineTo(24, 18)
  ctx.lineWidth = 8.5
  ctx.strokeStyle = '#ffffff'
  ctx.stroke()

  // Interior blau
  ctx.beginPath()
  ctx.moveTo(16, 4)
  ctx.lineTo(16, 26)
  ctx.moveTo(8, 18)
  ctx.lineTo(16, 28)
  ctx.lineTo(24, 18)
  ctx.lineWidth = 4.5
  ctx.strokeStyle = '#2563eb'
  ctx.stroke()

  const imageData = ctx.getImageData(0, 0, size, size)
  map.addImage('hover-arrow-icon', {
    width: size,
    height: size,
    data: new Uint8Array(imageData.data.buffer),
  })
}

let hoverElevMarker = null
let hoverDistMarker = null

watch(() => props.hoverPoint, (pt) => {
  if (!map) return
  const sourceId = 'hover-point-source'
  const layerId = 'hover-point-layer'

  if (!pt || !pt.coords || pt.coords.length < 2) {
    if (hoverElevMarker) { hoverElevMarker.remove(); hoverElevMarker = null }
    if (hoverDistMarker) { hoverDistMarker.remove(); hoverDistMarker = null }
    if (map.getLayer(layerId)) map.removeLayer(layerId)
    if (map.getSource(sourceId)) map.removeSource(sourceId)
    return
  }

  const geojson = {
    type: 'Feature',
    geometry: { type: 'Point', coordinates: pt.coords },
  }

  if (map.getSource(sourceId)) {
    map.getSource(sourceId).setData(geojson)
  } else {
    map.addSource(sourceId, { type: 'geojson', data: geojson })
    map.addLayer({
      id: layerId,
      type: 'circle',
      source: sourceId,
      paint: {
        'circle-radius': 8,
        'circle-color': '#ec4899',
        'circle-stroke-width': 2.5,
        'circle-stroke-color': '#ffffff',
      },
    })
  }

  if (!hoverElevMarker && window.maplibregl) {
    const el = document.createElement('div')
    el.className = 'map-hover-pill'
    hoverElevMarker = new window.maplibregl.Marker({ element: el, anchor: 'bottom', offset: [0, -14] })
      .setLngLat(pt.coords)
      .addTo(map)
  }
  if (hoverElevMarker) {
    hoverElevMarker.getElement().textContent = pt.elevLabel || ''
    hoverElevMarker.setLngLat(pt.coords)
  }

  if (!hoverDistMarker && window.maplibregl) {
    const el = document.createElement('div')
    el.className = 'map-hover-pill'
    hoverDistMarker = new window.maplibregl.Marker({ element: el, anchor: 'top', offset: [0, 14] })
      .setLngLat(pt.coords)
      .addTo(map)
  }
  if (hoverDistMarker) {
    hoverDistMarker.getElement().textContent = pt.distLabel || ''
    hoverDistMarker.setLngLat(pt.coords)
  }
})

defineExpose({
  toggleDrawMode,
  drawMode,
  isDrawEnabled,
})
</script>

<template>
  <div class="map-wrapper">
    <div v-if="mapError" class="map-error">{{ mapError }}</div>

    <!-- Controls superior dreta: brúixola + escala gràfica unificats -->
    <div v-if="!hideTopRightWidgets" class="map-top-right-widgets">
      <button
        type="button"
        class="compass-btn"
        @click="resetNorth"
        title="Restablir nord"
      >
        <div class="compass-rotator" :style="{ transform: `rotate(${-mapBearing}deg)` }">
          <span class="compass-n">N</span>
          <svg width="14" height="18" viewBox="0 0 16 20">
            <polygon points="8,1 12.5,10 8,8.5 3.5,10" fill="#ef4444" />
            <polygon points="8,19 12.5,10 8,11.5 3.5,10" fill="#94a3b8" />
            <circle cx="8" cy="10" r="1.5" fill="#ffffff" />
          </svg>
        </div>
      </button>

      <div class="widget-divider"></div>

      <div class="scale-widget" title="Escala del mapa">
        <span class="scale-label">{{ scaleLabel }}</span>
        <div class="scale-ibeam" :style="{ width: scaleWidthPx + 'px' }">
          <span class="scale-tick"></span>
          <span class="scale-line"></span>
          <span class="scale-tick"></span>
        </div>
      </div>
    </div>



    <!-- Cercle fix al centre del mapa en mode Zona de pas -->
    <div v-if="drawMode === 'circle' && mapZoom > 8" class="targeting-circle"></div>
    <button
      v-if="drawMode === 'circle' && mapZoom > 8"
      class="btn-confirm-zone"
      @click="confirmCircleZone"
      title="Acceptar zona de pas"
    >
      ✓ Acceptar
    </button>

    <div ref="mapContainer" class="map-container"></div>
    <!-- Modal de confirmació per eliminar zona de pas -->
    <div v-if="pendingDeleteCircleId !== null" class="confirm-modal-backdrop" @click.self="cancelDeleteCircle">
      <div class="confirm-modal" role="dialog" aria-modal="true">
        <div class="confirm-modal-icon">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
            stroke-linecap="round" stroke-linejoin="round">
            <polyline points="3 6 5 6 21 6"></polyline>
            <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
          </svg>
        </div>
        <h4 class="confirm-modal-title">Eliminar zona de pas</h4>
        <p class="confirm-modal-text">Vols eliminar aquesta zona de pas del filtre?</p>
        <div class="confirm-modal-actions">
          <button type="button" class="btn-modal-cancel" @click="cancelDeleteCircle">Cancel·lar</button>
          <button type="button" class="btn-modal-delete" @click="executeDeleteCircle">Eliminar</button>
        </div>
      </div>
    </div>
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
  flex-wrap: wrap;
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

:global(.btn-circle-close) {
  padding: 4px 10px;
  border-radius: 999px;
  border: 2px solid #ffffff;
  background: rgba(15, 23, 42, 0.85);
  color: #ffffff;
  font-size: 12px;
  font-weight: 600;
  line-height: 1;
  white-space: nowrap;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.3);
  transition: transform 0.15s ease, background-color 0.15s ease;
}

:global(.btn-circle-close:hover) {
  background: #dc2626;
  transform: scale(1.1);
}

.targeting-circle {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: 140px;
  height: 140px;
  border: 2.5px dashed #2563eb;
  background: rgba(37, 99, 235, 0.12);
  border-radius: 50%;
  pointer-events: none;
  z-index: 15;
}

.btn-confirm-zone {
  position: absolute;
  top: calc(50% + 82px);
  left: 50%;
  transform: translateX(-50%);
  z-index: 20;
  padding: 0.4rem 0.9rem;
  border: 2px solid #ffffff;
  border-radius: 999px;
  background: #2563eb;
  color: #ffffff;
  font-size: 0.8rem;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  box-shadow: 0 3px 10px rgba(37, 99, 235, 0.35);
  transition: background-color 0.15s ease, transform 0.15s ease;
}

.btn-confirm-zone:hover {
  background: #1d4ed8;
  transform: translateX(-50%) scale(1.04);
}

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

:global(.btn-circle-close) {
  padding: 4px 10px;
  border-radius: 999px;
  border: 2px solid #ffffff;
  background: rgba(15, 23, 42, 0.85);
  color: #ffffff;
  font-size: 12px;
  font-weight: 600;
  line-height: 1;
  white-space: nowrap;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.3);
  transition: transform 0.15s ease, background-color 0.15s ease;
}

:global(.btn-circle-close:hover) {
  background: #dc2626;
  transform: scale(1.1);
}

.targeting-circle {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: 140px;
  height: 140px;
  border: 2.5px dashed #2563eb;
  background: rgba(37, 99, 235, 0.12);
  border-radius: 50%;
  pointer-events: none;
  z-index: 15;
}

.btn-confirm-zone {
  position: absolute;
  top: calc(50% + 82px);
  left: 50%;
  transform: translateX(-50%);
  z-index: 20;
  padding: 0.4rem 0.9rem;
  border: 2px solid #ffffff;
  border-radius: 999px;
  background: #2563eb;
  color: #ffffff;
  font-size: 0.8rem;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  box-shadow: 0 3px 10px rgba(37, 99, 235, 0.35);
  transition: background-color 0.15s ease, transform 0.15s ease;
}

.btn-confirm-zone:hover {
  background: #1d4ed8;
  transform: translateX(-50%) scale(1.04);
}

.btn-delete {
  padding: 0 10px;
  color: #6b7280;
}

.btn-draw {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.35rem 0.75rem;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: #ffffff;
  color: #1e293b;
  font-size: 0.8rem;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.05);
  transition: all 0.15s ease;
}

.btn-draw:hover:not(:disabled) {
  background: #f8fafc;
  border-color: #94a3b8;
  color: #0f172a;
}

.btn-draw.active {
  background: #2563eb;
  border-color: #1d4ed8;
  color: #ffffff;
  box-shadow: 0 2px 6px rgba(37, 99, 235, 0.35);
}

.btn-draw:disabled,
.btn-draw.disabled {
  background: #f1f5f9;
  border-color: #e2e8f0;
  color: #94a3b8;
  box-shadow: none;
  opacity: 0.75;
  cursor: not-allowed;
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
  flex-wrap: wrap;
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

:global(.map-hover-pill) {
  padding: 0;
  background: transparent;
  border: none;
  font-size: 0.68rem;
  font-weight: 700;
  color: #0f172a;
  white-space: nowrap;
  text-shadow: 0 0 4px #ffffff, 0 0 4px #ffffff, 0 0 6px #ffffff;
  -webkit-text-stroke: 3px #ffffff;
  paint-order: stroke fill;
  pointer-events: none;
  font-variant-numeric: tabular-nums;
}

.confirm-modal-backdrop {
  position: absolute;
  inset: 0;
  z-index: 200;
  background: rgba(15, 23, 42, 0.45);
  backdrop-filter: blur(2px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 1rem;
}

.confirm-modal {
  width: 100%;
  max-width: 300px;
  background: #ffffff;
  border-radius: 14px;
  padding: 1.25rem;
  box-shadow: 0 12px 32px rgba(15, 23, 42, 0.22);
  text-align: center;
  border: 1px solid #e2e8f0;
}

.confirm-modal-icon {
  width: 42px;
  height: 42px;
  margin: 0 auto 0.75rem;
  border-radius: 50%;
  background: #fef2f2;
  color: #dc2626;
  display: flex;
  align-items: center;
  justify-content: center;
}

.confirm-modal-title {
  margin: 0 0 0.35rem;
  font-size: 0.95rem;
  font-weight: 700;
  color: #0f172a;
}

.confirm-modal-text {
  margin: 0 0 1.1rem;
  font-size: 0.82rem;
  color: #64748b;
  line-height: 1.4;
}

.confirm-modal-actions {
  display: flex;
  gap: 0.5rem;
}

.btn-modal-cancel,
.btn-modal-delete {
  flex: 1;
  padding: 0.5rem 0.75rem;
  border-radius: 8px;
  font-size: 0.82rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-modal-cancel {
  border: 1px solid #cbd5e1;
  background: #ffffff;
  color: #334155;
}

.btn-modal-cancel:hover {
  background: #f8fafc;
}

.btn-modal-delete {
  border: none;
  background: #dc2626;
  color: #ffffff;
}

.btn-modal-delete:hover {
  background: #b91c1c;
}

.map-top-right-widgets {
  position: absolute;
  top: 12px;
  right: 12px;
  z-index: 100;
  display: flex;
  align-items: center;
  gap: 0.6rem;
  background: rgba(255, 255, 255, 0.92);
  backdrop-filter: blur(6px);
  padding: 5px 14px 5px 10px;
  border-radius: 999px;
  border: 1px solid rgba(226, 232, 240, 0.9);
  box-shadow: 0 2px 10px rgba(15, 23, 42, 0.14);
}

.compass-btn {
  border: none;
  background: transparent;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  padding: 0 2px;
}

.compass-rotator {
  display: flex;
  flex-direction: column;
  align-items: center;
  line-height: 1;
  transition: transform 0.1s linear;
}

.compass-n {
  font-size: 0.62rem;
  font-weight: 700;
  color: #ef4444;
  margin-bottom: -1px;
}

.widget-divider {
  width: 1px;
  height: 24px;
  background: #cbd5e1;
}

.scale-widget {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 3px;
}

.scale-label {
  font-size: 0.78rem;
  font-weight: 600;
  color: #334155;
  line-height: 1;
}

.scale-ibeam {
  display: flex;
  align-items: center;
  transition: width 0.1s ease;
}

.scale-tick {
  width: 2px;
  height: 6px;
  background: #334155;
  flex-shrink: 0;
}

.scale-line {
  flex: 1;
  height: 2px;
  background: #334155;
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
