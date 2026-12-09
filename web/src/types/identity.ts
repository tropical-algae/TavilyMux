export type ScopeType = "ADMIN" | "USER" | "GUEST"

export interface Actor {
  id: string
  name: string
  scope: ScopeType
  group_id: string | null
}

export interface Group {
  id: string
  name: string
  description: string | null
  is_default: boolean
  user_count: number
  pool_count: number
}

export interface User {
  id: string
  name: string
  group_id: string
  scope: "USER" | "GUEST"
  enabled: boolean
  created_at: string
}

export interface CreatedUser extends User {
  secret: string
}
