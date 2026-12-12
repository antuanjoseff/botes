<script setup>
import { ref, computed, onUnmounted } from 'vue'

const emit = defineEmits(['filter-change', 'toggle-bbox-mode', 'toggle-circle-mode'])

const props = defineProps({
  loading: Boolean,
  bboxActive: Boolean,
  circleModeActive: Boolean,
  drawEnabled: Boolean,
})

const filters = ref({
  ruta: '',
  distance_min: 0,
  distance_max: 200,
  date_from: null,
  date_to: null,
  bbox: null,
})

const dateFilterOpen = ref(false)
const distanceFilterOpen = ref(typeof window !== 'undefined' ? window.innerWidth > 768 : true)

const toggleDistanceFilter = () => {
  distanceFilterOpen.value = !distanceFilterOpen.value
  if (distanceFilterOpen.value) {
    dateFilterOpen.value = false
  }
}

const toggleDateFilter = () => {
  dateFilterOpen.value = !dateFilterOpen.value
  if (dateFilterOpen.value) {
    distanceFilterOpen.value = false
  }
}
// Temporitzador per aplicar debounce al cercador de noms i al slider de distància
let nameSearchTimer = null
let distanceTimer = null

const hasActiveFilters = computed(() => {
  return (
    filters.value.ruta.trim() !== '' ||
    filters.value.distance_min > 0 ||
    filters.value.distance_max < 200 ||
    !!filters.value.date_from ||
    !!filters.value.date_to
  )
})

const minLabelPercent = computed(() => {
  const minP = ((filters.value.distance_min || 0) / 200) * 100
  const maxP = ((filters.value.distance_max ?? 200) / 200) * 100
  if (maxP - minP < 18) {
    const mid = (minP + maxP) / 2
    return Math.max(6, Math.min(82, mid - 9))
  }
  return Math.max(6, Math.min(94, minP))
})

const maxLabelPercent = computed(() => {
  const minP = ((filters.value.distance_min || 0) / 200) * 100
  const maxP = ((filters.value.distance_max ?? 200) / 200) * 100
  if (maxP - minP < 18) {
    const mid = (minP + maxP) / 2
    return Math.min(94, Math.max(18, mid + 9))
  }
  return Math.max(6, Math.min(94, maxP))
})

const applyFilters = () => {
  emit('filter-change', filters.value)
}

const resetFilters = () => {
  clearTimeout(nameSearchTimer)
  clearTimeout(distanceTimer)
  filters.value = {
    ruta: '',
    distance_min: 0,
    distance_max: 200,
    date_from: null,
    date_to: null,
    bbox: null,
  }
  emit('filter-change', filters.value)
}

const handleNameSearchInput = () => {
  clearTimeout(nameSearchTimer)
  nameSearchTimer = setTimeout(() => {
    applyFilters()
  }, 400)
}

const handleDistanceInput = () => {
  if (filters.value.distance_min > filters.value.distance_max) {
    [filters.value.distance_min, filters.value.distance_max] =
      [filters.value.distance_max, filters.value.distance_min]
  }
  clearTimeout(distanceTimer)
  distanceTimer = setTimeout(() => {
    applyFilters()
  }, 350)
}

onUnmounted(() => {
  clearTimeout(nameSearchTimer)
  clearTimeout(distanceTimer)
})

const handleInputChange = () => {
  // Assegurar que min no sigui major que max
  if (filters.value.distance_min > filters.value.distance_max) {
    [filters.value.distance_min, filters.value.distance_max] = 
    [filters.value.distance_max, filters.value.distance_min]
  }
  applyFilters()
}
</script>

<template>
  <div class="filter-panel">
    <!-- Input de búsqueda -->
    <div class="search-box">
      <input
        v-model="filters.ruta"
        type="text"
        placeholder="🔍 Buscar ruta per nom..."
        @input="handleNameSearchInput"
      />
    </div>

    <!-- Fila de botons de filtre -->
    <div class="filter-actions-row">
      <button
        type="button"
        class="filter-pill-btn"
        :class="{ active: circleModeActive }"
        :disabled="!drawEnabled"
        @click="$emit('toggle-circle-mode')"
        :title="drawEnabled ? 'Afegir zona de pas' : 'Aproxima el mapa a zoom 9+'"
      >
        <span>Zona de pas</span>
      </button>

      <button
        type="button"
        class="filter-pill-btn"
        :class="{ active: distanceFilterOpen }"
        :aria-expanded="distanceFilterOpen"
        @click="toggleDistanceFilter"
      >
        <span>Distància</span>
        <svg
          class="toggle-icon"
          :class="{ open: distanceFilterOpen }"
          width="12"
          height="12"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <polyline points="6 9 12 15 18 9"></polyline>
        </svg>
      </button>

      <button
        type="button"
        class="filter-pill-btn"
        :class="{ active: dateFilterOpen }"
        :aria-expanded="dateFilterOpen"
        @click="toggleDateFilter"
      >
        <span>Data</span>
        <svg
          class="toggle-icon"
          :class="{ open: dateFilterOpen }"
          width="12"
          height="12"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <polyline points="6 9 12 15 18 9"></polyline>
        </svg>
      </button>

      <button v-if="hasActiveFilters" type="button" class="btn-reset" @click="resetFilters" title="Reiniciar filtres">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
          stroke-linecap="round" stroke-linejoin="round">
          <path d="M13.013 3H2l8 9.46V19l4 2v-8.54l.9-1.055"></path>
          <path d="m22 3-5 5"></path>
          <path d="m17 3 5 5"></path>
        </svg>
      </button>
    </div>

    <!-- Slider de distància -->
    <div v-if="distanceFilterOpen" class="dual-slider-wrapper">
      <div class="slider-floating-values">
        <span class="slider-thumb-label" :style="{ left: minLabelPercent + '%' }">
          {{ filters.distance_min || 0 }} km
        </span>
        <span class="slider-thumb-label" :style="{ left: maxLabelPercent + '%' }">
          {{ filters.distance_max ?? 200 }} km
        </span>
      </div>
      <div class="dual-slider">
        <input
          v-model.number="filters.distance_min"
          type="range"
          min="0"
          max="200"
          @input="handleDistanceInput"
          class="slider slider-min"
        />
        <input
          v-model.number="filters.distance_max"
          type="range"
          min="0"
          max="200"
          @input="handleDistanceInput"
          class="slider slider-max"
        />
        <div class="slider-track">
          <div class="slider-track-active"></div>
        </div>
      </div>
    </div>

    <!-- Rang de dates -->
    <div v-if="dateFilterOpen" class="date-range">
      <input
        v-model="filters.date_from"
        type="date"
        @input="handleInputChange"
        class="date-input"
      />
      <span class="date-separator">-</span>
      <input
        v-model="filters.date_to"
        type="date"
        @input="handleInputChange"
        class="date-input"
      />
    </div>
  </div>
</template>

<style scoped>
.filter-panel {
  padding: 0.8rem 0.8rem;
  display: flex;
  flex-direction: column;
  gap: 0.8rem;
  background: white;
}

.search-box {
  margin-bottom: 0.5rem;
}

.search-box input {
  width: 100%;
  padding: 0.7rem 1rem;
  border: 1px solid #ddd;
  border-radius: 6px;
  font-size: 0.9rem;
  transition: all 0.2s;
}

.search-box input:focus {
  outline: none;
  border-color: #667eea;
  box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1);
}

.filter-group {
  display: flex;
  flex-direction: column;
  gap: 0.6rem;
}

.filter-label {
  font-size: 0.75rem;
  font-weight: 700;
  color: #333;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.slider-floating-values {
  position: relative;
  height: 14px;
  margin-bottom: -8px;
}

.slider-thumb-label {
  position: absolute;
  top: 0;
  transform: translateX(-50%);
  font-size: 0.72rem;
  font-weight: 600;
  color: #4f46e5;
  white-space: nowrap;
  pointer-events: none;
}

.dual-slider-wrapper {
  display: flex;
  flex-direction: column;
  gap: 0.6rem;
}

.dual-slider {
  position: relative;
  height: 40px;
  display: flex;
  align-items: center;
}

.slider {
  position: absolute;
  width: 100%;
  height: 4px;
  border-radius: 2px;
  background: transparent;
  outline: none;
  -webkit-appearance: none;
  appearance: none;
  cursor: pointer;
  pointer-events: none;
}

.slider::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: white;
  border: 2px solid #667eea;
  cursor: pointer;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.2);
  pointer-events: auto;
}

.slider::-moz-range-thumb {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: white;
  border: 2px solid #667eea;
  cursor: pointer;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.2);
  pointer-events: auto;
}

.slider-min {
  z-index: 5;
}

.slider-max {
  z-index: 4;
}

.slider-track {
  position: absolute;
  left: 0;
  right: 0;
  height: 4px;
  border-radius: 2px;
  background: #e0e0e0;
  z-index: 1;
  pointer-events: none;
}

.slider-track-active {
  position: absolute;
  height: 100%;
  background: linear-gradient(to right, #667eea, #764ba2);
  border-radius: 2px;
  left: 0;
  right: 0;
}

.slider-values {
  display: flex;
  justify-content: space-between;
  font-size: 0.8rem;
  font-weight: 600;
  color: #333;
}

.value-min,
.value-max {
  min-width: 60px;
  text-align: center;
  padding: 4px 8px;
  background: #f5f5f5;
  border-radius: 4px;
  color: #667eea;
}

/* Fila única de botons de filtre */
.filter-actions-row {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  flex-wrap: wrap;
}

.filter-pill-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.25rem 0.6rem;
  border: 1px solid #e2e8f0;
  background: #ffffff;
  color: #334155;
  border-radius: 6px;
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s ease;
}

.filter-pill-btn:hover {
  border-color: #cbd5e1;
  background: #f8fafc;
}

.filter-pill-btn.active {
  border-color: #667eea;
  color: #4f46e5;
  background: #eef2ff;
}

.btn-reset {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  padding: 0;
  border: none;
  border-radius: 50%;
  background: #fee2e2;
  color: #dc2626;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-reset:hover {
  background: #fecaca;
  color: #b91c1c;
}

.btn-reset:hover {
  color: #1e293b;
}

.filter-toggle:hover {
  color: #333;
}

.toggle-icon {
  transition: transform 0.2s ease;
}

.toggle-icon.open {
  transform: rotate(180deg);
}

.date-range {
  display: flex;
  align-items: center;
  gap: 0.6rem;
}

.date-input {
  flex: 1;
  min-width: 80px;
  max-width: 120px;
  padding: 0.5rem 0.75rem;
  border: 1px solid #ddd;
  border-radius: 4px;
  font-size: 0.85rem;
  transition: all 0.2s;
}

.date-input:focus {
  outline: none;
  border-color: #667eea;
  box-shadow: 0 0 0 2px rgba(102, 126, 234, 0.1);
}

.date-separator {
  color: #999;
  font-weight: 500;
}

/* Compactar filtres en mòbil per deixar més espai a la llista de rutes */
@media (max-width: 768px) {
  .filter-panel {
    padding: 0.45rem 0.65rem;
    gap: 0.4rem;
  }

  .search-box input {
    padding: 0.38rem 0.6rem;
    font-size: 0.85rem;
  }

  .filter-group {
    gap: 0.25rem;
  }

  .filter-label {
    font-size: 0.7rem;
  }

  .value-min,
  .value-max {
    padding: 2px 6px;
    font-size: 0.72rem;
  }
}
</style>
