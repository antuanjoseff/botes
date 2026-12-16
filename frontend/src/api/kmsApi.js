import axios from 'axios'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api'

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
})

export const fetchTracks = async (filters = {}) => {
  try {
    const params = new URLSearchParams()
    
    if (filters.ruta) params.append('ruta', filters.ruta)
    if (filters.distance_min) params.append('distance_min', filters.distance_min)
    if (filters.distance_max) params.append('distance_max', filters.distance_max)
    if (filters.date_from) params.append('date_from', filters.date_from)
    if (filters.date_to) params.append('date_to', filters.date_to)
    if (filters.bbox) {
      const bboxVal = Array.isArray(filters.bbox) ? filters.bbox.join(';') : filters.bbox
      if (bboxVal) params.append('bbox', bboxVal)
    }
    if (filters.page) params.append('page', filters.page)
    if (filters.ordering) params.append('ordering', filters.ordering)
    if (filters.limit) params.append('limit', filters.limit)
    
    const response = await apiClient.get('/kms/', { params })
    return {
      results: response.data.results || [],
      count: response.data.count || 0,
      next: response.data.next || null,
      previous: response.data.previous || null,
    }
  } catch (error) {
    console.error('Error fetching tracks:', error)
    throw error
  }
}

export const fetchTrackDetail = async (trackId) => {
  try {
    const response = await apiClient.get(`/kms/${trackId}/`)
    return response.data
  } catch (error) {
    console.error('Error fetching track detail:', error)
    throw error
  }
}

export const fetchTracksGeoJSON = async (filters = {}) => {
  try {
    const params = new URLSearchParams()
    
    if (filters.ruta) params.append('ruta', filters.ruta)
    if (filters.distance_min) params.append('distance_min', filters.distance_min)
    if (filters.distance_max) params.append('distance_max', filters.distance_max)
    if (filters.date_from) params.append('date_from', filters.date_from)
    if (filters.date_to) params.append('date_to', filters.date_to)
    if (filters.bbox) {
      const bboxVal = Array.isArray(filters.bbox) ? filters.bbox.join(';') : filters.bbox
      if (bboxVal) params.append('bbox', bboxVal)
    }
    
    const response = await apiClient.get('/kms/geojson_all/', { params })
    return response.data
  } catch (error) {
    console.error('Error fetching GeoJSON tracks:', error)
    throw error
  }
}

export const fetchStats = async (filters = {}) => {
  try {
    const params = new URLSearchParams()
    
    if (filters.distance_min) params.append('distance_min', filters.distance_min)
    if (filters.distance_max) params.append('distance_max', filters.distance_max)
    if (filters.date_from) params.append('date_from', filters.date_from)
    if (filters.date_to) params.append('date_to', filters.date_to)
    
    const response = await apiClient.get('/kms/stats/', { params })
    return response.data
  } catch (error) {
    console.error('Error fetching stats:', error)
    throw error
  }
}

export const getTrackGpxUrl = (id) => `${API_BASE_URL}/kms/${id}/gpx/`

// API de grups de rutes
export const fetchGroups = async () => {
  const response = await apiClient.get('/groups/')
  return response.data.results ?? response.data
}

export const fetchGroupDetail = async (id) => {
  const response = await apiClient.get(`/groups/${id}/`)
  return response.data
}

export const createGroup = async (name, description = '', parent = null) => {
  const response = await apiClient.post('/groups/', { name, description, parent })
  return response.data
}

export const deleteGroup = async (id) => {
  await apiClient.delete(`/groups/${id}/`)
}

export const addRouteToGroup = async (groupId, routeId) => {
  const response = await apiClient.post(`/groups/${groupId}/add_route/`, { route_id: routeId })
  return response.data
}

export const removeRouteFromGroup = async (groupId, routeId) => {
  const response = await apiClient.post(`/groups/${groupId}/remove_route/`, { route_id: routeId })
  return response.data
}
