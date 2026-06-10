// ── Core domain types for the SkillAI platform ──────────────

export interface User {
  id: string
  tenant_id: string
  email: string
  name: string
  role: string
  avatar_url: string | null
}

export interface Skill {
  id: string
  tenant_id: string
  name: string
  description: string
  skill_type: string
  type: string
  config: Record<string, unknown>
  version: string
  status: string
  category?: string
  visibility?: string
  current_version?: number
  created_at: string
  updated_at: string
}

export interface Workflow {
  id: string
  tenant_id: string
  name: string
  description: string
  dag_config: {
    nodes: WorkflowNode[]
    edges: WorkflowEdge[]
  }
  version: string
  status: string
  trigger_type?: string
  current_version?: number
  created_at: string
  updated_at: string
}

export interface WorkflowNode {
  id: string
  type: string
  position: { x: number; y: number }
  config: Record<string, unknown>
}

export interface WorkflowEdge {
  id: string
  source: string
  target: string
}

export interface Agent {
  id: string
  tenant_id: string
  name: string
  description: string
  system_prompt: string
  model_id: string
  model_config: Record<string, any>
  tools: string[]
  status: string
  created_at: string
  updated_at: string
}

export interface Execution {
  id: string
  tenant_id: string
  target_type: string
  target_id: string
  trigger_type: string
  status: string
  input_data: Record<string, unknown>
  output_data: Record<string, unknown> | null
  error: string | null | undefined
  tokens_used: number
  cost: number
  duration_ms: number
  retry_count: number
  config_snapshot: Record<string, unknown> | null
  started_at: string
  finished_at: string | null
  created_by: string | null
}

export interface ExecutionLog {
  id: string
  execution_id: string
  node_id: string | null
  level: string
  message: string
  data: Record<string, unknown> | null
  timestamp: string
}

export interface ModelProvider {
  id: string
  name: string
  provider_type: string
  api_key_set: boolean
  base_url: string | null
  priority: number
  status: string
  last_validated_at: string | null
  created_at: string
}

export interface ModelInfo {
  id: string
  model_id: string
  display_name: string
  provider_type: string
  context_window: number
  max_tokens?: number
  capabilities: Record<string, boolean>
}

export interface ApiKey {
  id: string
  name: string
  key_prefix: string
  permissions: Record<string, string[]>
  rate_limit: number
  status: string
  created_at: string
}

export interface DashboardData {
  total_calls: number
  total_tokens: number
  total_cost: number
  success_rate: number
  calls_today: number
  tokens_today: number
  cost_today: number
  active_skills: number
  active_workflows: number
  active_agents: number
}

export interface MetricsData {
  timestamps: string[]
  calls: number[]
  tokens: number[]
  costs: number[]
  success: number[]
  errors: number[]
}

export interface Conversation {
  id: string
  agent_id: string
  title: string
  created_at: string
}

export interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  created_at: string
}
