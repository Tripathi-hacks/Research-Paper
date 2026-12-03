const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

export function apiRequest(path, options = {}) {
  const headers = new Headers(options.headers || {})
  const token = localStorage.getItem('accessToken')
  if (token) headers.set('Authorization', `Bearer ${token}`)
  return fetch(`${API_URL}${path}`, { ...options, headers })
}
