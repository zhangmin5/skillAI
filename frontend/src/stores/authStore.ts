import { create } from 'zustand'
import { authApi } from '../api/client'
import type { User } from '../api/types'

interface AuthState {
  token: string | null
  refreshToken: string | null
  user: User | null
  isAuthenticated: boolean
  loading: boolean

  login: (email: string, password: string) => Promise<void>
  register: (data: { tenant_name: string; email: string; password: string; name: string }) => Promise<void>
  logout: () => void
  hydrate: () => void
}

function decodeJwtPayload(token: string): Record<string, unknown> | null {
  try {
    const parts = token.split('.')
    if (parts.length !== 3) return null
    const base64 = parts[1].replace(/-/g, '+').replace(/_/g, '/')
    const json = decodeURIComponent(
      atob(base64)
        .split('')
        .map((c) => '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2))
        .join(''),
    )
    const payload = JSON.parse(json)
    if (payload.exp && typeof payload.exp === 'number') {
      const now = Math.floor(Date.now() / 1000)
      if (payload.exp < now) return null
    }
    return payload
  } catch {
    return null
  }
}

function userFromJwt(token: string): User | null {
  const payload = decodeJwtPayload(token)
  if (!payload) return null
  return {
    id: (payload.sub as string) || '',
    tenant_id: (payload.tenant_id as string) || '',
    email: (payload.email as string) || '',
    name: (payload.name as string) || '',
    role: (payload.role as string) || '',
    avatar_url: (payload.avatar_url as string) || null,
  }
}

function extractUser(data: { access_token: string; refresh_token: string; user?: unknown }): User | null {
  if (data.user && typeof data.user === 'object') {
    return data.user as User
  }
  return userFromJwt(data.access_token)
}

export const useAuthStore = create<AuthState>((set) => ({
  token: null,
  refreshToken: null,
  user: null,
  isAuthenticated: false,
  loading: false,

  login: async (email, password) => {
    set({ loading: true })
    try {
      const res = await authApi.login({ email, password })
      const data = res.data.data
      localStorage.setItem('access_token', data.access_token)
      localStorage.setItem('refresh_token', data.refresh_token)
      set({
        token: data.access_token,
        refreshToken: data.refresh_token,
        user: extractUser(data),
        isAuthenticated: true,
        loading: false,
      })
    } catch (e) {
      set({ loading: false })
      throw e
    }
  },

  register: async (data) => {
    set({ loading: true })
    try {
      const res = await authApi.register(data)
      const d = res.data.data
      localStorage.setItem('access_token', d.access_token)
      localStorage.setItem('refresh_token', d.refresh_token)
      set({
        token: d.access_token,
        refreshToken: d.refresh_token,
        user: extractUser(d),
        isAuthenticated: true,
        loading: false,
      })
    } catch (e) {
      set({ loading: false })
      throw e
    }
  },

  logout: () => {
    localStorage.removeItem('access_token')
    localStorage.removeItem('refresh_token')
    set({ token: null, refreshToken: null, user: null, isAuthenticated: false })
  },

  hydrate: () => {
    const token = localStorage.getItem('access_token')
    const refreshToken = localStorage.getItem('refresh_token')
    if (!token) return

    const user = userFromJwt(token)
    if (!user) {
      localStorage.removeItem('access_token')
      localStorage.removeItem('refresh_token')
      set({ token: null, refreshToken: null, user: null, isAuthenticated: false })
      return
    }

    set({
      token,
      refreshToken,
      user,
      isAuthenticated: true,
    })
  },
}))
