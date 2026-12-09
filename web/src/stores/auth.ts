import { defineStore } from "pinia"
import { computed, ref } from "vue"

import { api } from "../api/client"
import type { Actor } from "../types/identity"

export const useAuthStore = defineStore("auth", () => {
  const authenticated = ref(false)
  const checked = ref(false)
  const actor = ref<Actor | null>(null)
  const isAdmin = computed(() => actor.value?.scope === "ADMIN")
  const canEdit = computed(
    () => actor.value?.scope === "ADMIN" || actor.value?.scope === "USER",
  )

  async function check(): Promise<boolean> {
    try {
      actor.value = (await api.get<{ actor: Actor }>("/auth/me")).data.actor
      authenticated.value = true
    } catch {
      actor.value = null
      authenticated.value = false
    } finally {
      checked.value = true
    }
    return authenticated.value
  }

  async function login(secret: string, remember: boolean): Promise<void> {
    await api.post("/auth/login", { secret, remember })
    await check()
  }

  async function logout(): Promise<void> {
    try {
      await api.post("/auth/logout")
    } finally {
      authenticated.value = false
      actor.value = null
      checked.value = true
    }
  }

  return { authenticated, checked, actor, isAdmin, canEdit, check, login, logout }
})
