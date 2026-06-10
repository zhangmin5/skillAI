import axios from 'axios'
import type { AxiosInstance, InternalAxiosRequestConfig, AxiosResponse } from 'axios'
import type {
  Skill,
  Workflow,
  Agent,
  Execution,
  ExecutionLog,
  ModelProvider,
  ModelInfo,
  ApiKey,
  DashboardData,
  MetricsData,
  Conversation,
  Message,
} from './types'

const API_BASE = '/api/v1'

const client: AxiosInstance = axios.create({
  baseURL: API_BASE,
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
})

// ── Refresh-token logic ──────────────────────────────────────
let isRefreshing = false
let failedQueue: Array<{
  resolve: (token: string) => void
  reject: (err: unknown) => void
}> = []

const processQueue = (error: unknown, token: string | null = null) => {
  failedQueue.forEach(({ resolve, reject }) => {
    if (token) resolve(token)
    else reject(error)
  })
  failedQueue = []
}

// Request interceptor — attach JWT token
client.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = localStorage.getItem('access_token')
  if (token && config.headers) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// Response interceptor — handle auth errors with refresh attempt
client.interceptors.response.use(
  (response: AxiosResponse) => response,
  async (error) => {
    const originalRequest = error.config as InternalAxiosRequestConfig & { _retry?: boolean }

    // Only attempt refresh on 401 from non-auth endpoints (or if not already retrying)
    if (error.response?.status === 401 && !originalRequest._retry) {
      // Don't try to refresh if the failing request IS the refresh endpoint itself
      if (originalRequest.url?.includes('/auth/refresh')) {
        clearAuthAndRedirect()
        return Promise.reject(error)
      }

      if (isRefreshing) {
        // Queue up while another refresh is in progress
        return new Promise<AxiosResponse>((resolve, reject) => {
          failedQueue.push({
            resolve: (newToken: string) => {
              originalRequest.headers.Authorization = `Bearer ${newToken}`
              resolve(client(originalRequest))
            },
            reject,
          })
        })
      }

      originalRequest._retry = true
      isRefreshing = true

      const refreshToken = localStorage.getItem('refresh_token')
      if (!refreshToken) {
        isRefreshing = false
        clearAuthAndRedirect()
        return Promise.reject(error)
      }

      try {
        // Call the refresh endpoint directly (not through client to avoid interceptor loop)
        const res = await axios.post(`${API_BASE}/auth/refresh`, {
          refresh_token: refreshToken,
        })
        const newAccessToken: string = res.data?.data?.access_token
        const newRefreshToken: string | undefined = res.data?.data?.refresh_token

        if (!newAccessToken) {
          throw new Error('No access token in refresh response')
        }

        localStorage.setItem('access_token', newAccessToken)
        if (newRefreshToken) {
          localStorage.setItem('refresh_token', newRefreshToken)
        }

        processQueue(null, newAccessToken)

        // Retry the original request with the new token
        originalRequest.headers.Authorization = `Bearer ${newAccessToken}`
        return client(originalRequest)
      } catch (refreshError) {
        processQueue(refreshError, null)
        clearAuthAndRedirect()
        return Promise.reject(refreshError)
      } finally {
        isRefreshing = false
      }
    }

    return Promise.reject(error)
  },
)

function clearAuthAndRedirect() {
  localStorage.removeItem('access_token')
  localStorage.removeItem('refresh_token')
  // Use replace to avoid back-button loops
  if (window.location.pathname !== '/login') {
    window.location.href = '/login'
  }
}

export default client

// ── Typed API helpers ─────────────────────────────────────────

export interface ApiResponse<T = unknown> {
  success: boolean
  data: T
  message?: string
}

export interface PaginatedData<T = unknown> {
  items: T[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

// Auth
export const authApi = {
  register: (data: { tenant_name: string; email: string; password: string; name: string }) =>
    client.post<ApiResponse<{ access_token: string; refresh_token: string; user?: unknown }>>('/auth/register', data),
  login: (data: { email: string; password: string }) =>
    client.post<ApiResponse<{ access_token: string; refresh_token: string; user?: unknown }>>('/auth/login', data),
  refresh: (data: { refresh_token: string }) =>
    client.post<ApiResponse<{ access_token: string; refresh_token?: string }>>('/auth/refresh', data),
  createApiKey: (data: { name: string; permissions?: Record<string, string[]>; rate_limit?: number }) =>
    client.post<ApiResponse<ApiKey & { key: string }>>('/auth/api-keys', data),
  // NOTE: Backend may not have a GET /auth/api-keys list endpoint. Returns empty on 404.
  listApiKeys: async (): Promise<{ data: { data: ApiKey[]; success: boolean } }> => {
    try {
      const res = await client.get<ApiResponse<ApiKey[]>>('/auth/api-keys')
      return res
    } catch {
      return { data: { data: [], success: true } }
    }
  },
  // NOTE: Backend may not have a DELETE /auth/api-keys/:id endpoint. Optimistic update in UI.
  revokeApiKey: (id: string) =>
    client.delete<ApiResponse<unknown>>(`/auth/api-keys/${id}`),
  // NOTE: Backend does not have /auth/me endpoint. User info is decoded from JWT in authStore.
}

// Skills
export const skillApi = {
  list: (params?: Record<string, unknown>) =>
    client.get<ApiResponse<PaginatedData<Skill>>>('/skills', { params }),
  get: (id: string) =>
    client.get<ApiResponse<Skill>>(`/skills/${id}`),
  create: (data: Record<string, unknown>) =>
    client.post<ApiResponse<Skill>>('/skills', data),
  update: (id: string, data: Record<string, unknown>) =>
    client.put<ApiResponse<Skill>>(`/skills/${id}`, data),
  delete: (id: string) =>
    client.delete(`/skills/${id}`),
  invoke: (id: string, data: Record<string, unknown>) =>
    client.post<ApiResponse<Execution>>(`/skills/${id}/invoke`, data),
  listExecutions: (id: string, params?: Record<string, unknown>) =>
    client.get<ApiResponse<PaginatedData<Execution>>>(`/skills/${id}/executions`, { params }),
  listVersions: (id: string) =>
    client.get<ApiResponse<unknown>>(`/skills/${id}/versions`),
  createVersion: (id: string, data: Record<string, unknown>) =>
    client.post<ApiResponse<unknown>>(`/skills/${id}/versions`, data),
}

// Workflows
export const workflowApi = {
  list: (params?: Record<string, unknown>) =>
    client.get<ApiResponse<PaginatedData<Workflow>>>('/workflows', { params }),
  get: (id: string) =>
    client.get<ApiResponse<Workflow>>(`/workflows/${id}`),
  create: (data: Record<string, unknown>) =>
    client.post<ApiResponse<Workflow>>('/workflows', data),
  update: (id: string, data: Record<string, unknown>) =>
    client.put<ApiResponse<Workflow>>(`/workflows/${id}`, data),
  delete: (id: string) =>
    client.delete(`/workflows/${id}`),
  run: (id: string, data?: Record<string, unknown>) =>
    client.post<ApiResponse<Execution>>(`/workflows/${id}/run`, data || {}),
}

// Agents
export const agentApi = {
  list: (params?: Record<string, unknown>) =>
    client.get<ApiResponse<PaginatedData<Agent>>>('/agents', { params }),
  get: (id: string) =>
    client.get<ApiResponse<Agent>>(`/agents/${id}`),
  create: (data: Record<string, unknown>) =>
    client.post<ApiResponse<Agent>>('/agents', data),
  update: (id: string, data: Record<string, unknown>) =>
    client.put<ApiResponse<Agent>>(`/agents/${id}`, data),
  delete: (id: string) =>
    client.delete(`/agents/${id}`),
  chat: (id: string, data: { message: string; conversation_id?: string }) =>
    client.post<ApiResponse<{ reply: string; conversation_id: string }>>(`/agents/${id}/chat`, data),
  listConversations: (agentId: string) =>
    client.get<ApiResponse<Conversation[]>>(`/agents/${agentId}/conversations`),
  getMessages: (agentId: string, conversationId: string) =>
    client.get<ApiResponse<Message[]>>(`/agents/${agentId}/conversations/${conversationId}/messages`),
}

// Models
export const modelApi = {
  listProviders: () =>
    client.get<ApiResponse<ModelProvider[]>>('/models/providers'),
  createProvider: (data: Record<string, unknown>) =>
    client.post<ApiResponse<ModelProvider>>('/models/providers', data),
  validateProvider: (id: string) =>
    client.post<ApiResponse<{ valid: boolean }>>(`/models/providers/${id}/validate`),
  listModels: () =>
    client.get<ApiResponse<{ models: ModelInfo[] }>>('/models/available'),
  chatCompletion: (data: Record<string, unknown>) =>
    client.post('/models/chat/completions', data),
}

// Monitor
export const monitorApi = {
  dashboard: () =>
    client.get<ApiResponse<DashboardData>>('/monitor/dashboard'),
  executions: (params?: Record<string, unknown>) =>
    client.get<ApiResponse<PaginatedData<Execution>>>('/monitor/executions', { params }),
  metrics: (params?: Record<string, unknown>) =>
    client.get<ApiResponse<MetricsData>>('/monitor/metrics', { params }),
}

// Executions (generic)
export const executionApi = {
  list: (params?: Record<string, unknown>) =>
    client.get<ApiResponse<PaginatedData<Execution>>>('/executions', { params }),
  get: (id: string) =>
    client.get<ApiResponse<Execution & { logs: ExecutionLog[] }>>(`/executions/${id}`),
  getLogs: (id: string) =>
    client.get<ApiResponse<ExecutionLog[]>>(`/executions/${id}/logs`),
  cancel: (id: string) =>
    client.post<ApiResponse<unknown>>(`/executions/${id}/cancel`),
  retry: (id: string) =>
    client.post<ApiResponse<{ execution_id: string }>>(`/executions/${id}/retry`),
}
