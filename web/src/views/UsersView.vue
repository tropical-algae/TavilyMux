<script setup lang="ts">
import { Copy, Pencil, Plus, RefreshCw, Trash2 } from "lucide-vue-next"
import { computed, onMounted, reactive, ref } from "vue"

import { api, errorMessage } from "../api/client"
import BaseModal from "../components/BaseModal.vue"
import EmptyState from "../components/EmptyState.vue"
import LoadingSkeleton from "../components/LoadingSkeleton.vue"
import PageHeader from "../components/PageHeader.vue"
import SelectControl from "../components/SelectControl.vue"
import StatusBadge from "../components/StatusBadge.vue"
import UiButton from "../components/UiButton.vue"
import { useLoadingBoundary } from "../composables/useLoadingBoundary"
import { useI18n } from "../i18n"
import { useToastStore } from "../stores/toasts"
import type { CreatedUser, Group, User } from "../types/identity"

type Dialog = "user" | "group" | "deleteUser" | "deleteGroup" | "reset" | null
const { t } = useI18n()
const toasts = useToastStore()
const { loading, showSkeleton, initialized, run } = useLoadingBoundary()
const users = ref<User[]>([])
const groups = ref<Group[]>([])
const tab = ref<"users" | "groups">("users")
const dialog = ref<Dialog>(null)
const selectedUser = ref<User | null>(null)
const selectedGroup = ref<Group | null>(null)
const busy = ref(false)
const error = ref("")
const dialogError = ref("")
const secret = ref("")
const userForm = reactive({
  name: "",
  group_id: "",
  scope: "GUEST" as "USER" | "GUEST",
  enabled: true,
})
const groupForm = reactive({ name: "", description: "" })
const migration = reactive({ users_target_id: "", pools_target_id: "" })
const groupOptions = computed(() =>
  groups.value.map((group) => ({ value: group.id, label: group.name })),
)
const targetOptions = computed(() =>
  groupOptions.value.filter((group) => group.value !== selectedGroup.value?.id),
)
const scopeOptions = computed(() => [
  { value: "USER", label: t("identity.editor") },
  { value: "GUEST", label: t("identity.viewer") },
])
const dialogTitle = computed(() => {
  if (dialog.value === "user")
    return t(selectedUser.value ? "identity.editUser" : "identity.createUser")
  if (dialog.value === "group")
    return t(selectedGroup.value ? "identity.editGroup" : "identity.createGroup")
  if (dialog.value === "deleteGroup") return t("identity.deleteGroup")
  if (dialog.value === "reset") return t("identity.resetSecret")
  return t("identity.deleteUser")
})

async function load(): Promise<void> {
  await run(async () => {
    try {
      const [userResponse, groupResponse] = await Promise.all([
        api.get<User[]>("/users"),
        api.get<Group[]>("/groups"),
      ])
      users.value = userResponse.data
      groups.value = groupResponse.data
      error.value = ""
    } catch (cause) {
      error.value = errorMessage(cause, t("identity.loadError"))
    }
  })
}

function openUser(user: User | null = null): void {
  selectedUser.value = user
  Object.assign(
    userForm,
    user ?? {
      name: "",
      group_id: groups.value.find((group) => group.is_default)?.id ?? groups.value[0]?.id ?? "",
      scope: "GUEST",
      enabled: true,
    },
  )
  dialogError.value = ""
  dialog.value = "user"
}

function openGroup(group: Group | null = null): void {
  selectedGroup.value = group
  Object.assign(groupForm, { name: group?.name ?? "", description: group?.description ?? "" })
  dialogError.value = ""
  dialog.value = "group"
}

function confirmUser(user: User, action: "deleteUser" | "reset"): void {
  selectedUser.value = user
  dialogError.value = ""
  dialog.value = action
}

function confirmGroup(group: Group): void {
  selectedGroup.value = group
  const target = groups.value.find((item) => item.is_default)?.id ?? ""
  Object.assign(migration, { users_target_id: target, pools_target_id: target })
  dialogError.value = ""
  dialog.value = "deleteGroup"
}

async function submit(): Promise<void> {
  if (busy.value) return
  busy.value = true
  dialogError.value = ""
  let generatedSecret = ""
  try {
    if (dialog.value === "user") {
      if (selectedUser.value) await api.patch(`/users/${selectedUser.value.id}`, userForm)
      else generatedSecret = (await api.post<CreatedUser>("/users", userForm)).data.secret
    } else if (dialog.value === "group") {
      if (selectedGroup.value) await api.patch(`/groups/${selectedGroup.value.id}`, groupForm)
      else await api.post("/groups", groupForm)
    } else if (dialog.value === "deleteUser" && selectedUser.value) {
      await api.delete(`/users/${selectedUser.value.id}`)
    } else if (dialog.value === "reset" && selectedUser.value) {
      generatedSecret = (
        await api.post<{ secret: string }>(`/users/${selectedUser.value.id}/reset-secret`)
      ).data.secret
    } else if (dialog.value === "deleteGroup" && selectedGroup.value) {
      await api.post(`/groups/${selectedGroup.value.id}/delete`, {
        users_target_id: selectedGroup.value.user_count ? migration.users_target_id : null,
        pools_target_id: selectedGroup.value.pool_count ? migration.pools_target_id : null,
      })
    }
    dialog.value = null
    secret.value = generatedSecret
    toasts.show(t("identity.saved"), "success")
    await load()
  } catch (cause) {
    dialogError.value = errorMessage(cause, t("identity.saveError"))
  } finally {
    busy.value = false
  }
}

async function copySecret(): Promise<void> {
  try {
    await navigator.clipboard.writeText(secret.value)
    toasts.show(t("dashboard.copied"), "success")
  } catch {
    toasts.show(t("common.copyFailed"), "error")
  }
}

onMounted(load)
</script>

<template>
  <div class="view-stack">
    <PageHeader :title="t('identity.title')" :description="t('identity.description')">
      <template #actions>
        <UiButton :disabled="loading" @click="load"
          ><RefreshCw :size="16" :class="{ spin: loading }" />{{
            t("common.refresh")
          }}</UiButton
        >
        <UiButton
          variant="primary"
          :disabled="!initialized || !!error"
          @click="tab === 'users' ? openUser() : openGroup()"
        >
          <Plus :size="17" />{{
            t(tab === "users" ? "identity.createUser" : "identity.createGroup")
          }}
        </UiButton>
      </template>
    </PageHeader>
    <nav class="tabs" :aria-label="t('identity.title')">
      <button
        type="button"
        :class="{ active: tab === 'users' }"
        :aria-pressed="tab === 'users'"
        @click="tab = 'users'"
      >
        {{ t("identity.users") }}
      </button>
      <button
        type="button"
        :class="{ active: tab === 'groups' }"
        :aria-pressed="tab === 'groups'"
        @click="tab = 'groups'"
      >
        {{ t("identity.groups") }}
      </button>
    </nav>
    <LoadingSkeleton v-if="showSkeleton" :rows="5" />
    <div v-else-if="error" class="inline-error" role="alert">
      <p>{{ error }}</p>
      <UiButton @click="load">{{ t("common.retry") }}</UiButton>
    </div>
    <template v-else-if="initialized">
      <template v-if="tab === 'users'">
        <p class="identity-note">{{ t("identity.adminHint") }}</p>
        <EmptyState
          v-if="!users.length"
          :title="t('identity.usersEmpty')"
          :description="t('identity.usersEmptyHint')"
        />
        <section v-else class="table-surface">
          <div class="table-wrap">
            <table class="identity-table">
              <thead>
                <tr>
                  <th>{{ t("identity.name") }}</th>
                  <th>{{ t("identity.group") }}</th>
                  <th>{{ t("identity.permission") }}</th>
                  <th>{{ t("pool.key.status") }}</th>
                  <th>{{ t("pool.key.operations") }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="user in users" :key="user.id">
                  <td>
                    <strong>{{ user.name }}</strong>
                  </td>
                  <td>{{ groups.find((group) => group.id === user.group_id)?.name }}</td>
                  <td>
                    {{ t(user.scope === "USER" ? "identity.editor" : "identity.viewer") }}
                  </td>
                  <td><StatusBadge :status="user.enabled ? 'available' : 'disabled'" /></td>
                  <td>
                    <div class="row-actions">
                      <UiButton size="small" @click="openUser(user)"
                        ><Pencil :size="14" />{{ t("identity.edit") }}</UiButton
                      >
                      <UiButton size="small" @click="confirmUser(user, 'reset')">{{
                        t("identity.resetSecret")
                      }}</UiButton>
                      <button
                        class="icon-button icon-button--danger"
                        type="button"
                        :aria-label="t('identity.deleteNamed', { name: user.name })"
                        @click="confirmUser(user, 'deleteUser')"
                      >
                        <Trash2 :size="16" />
                      </button>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </template>
      <section v-else class="table-surface">
        <div class="table-wrap">
          <table class="identity-table">
            <thead>
              <tr>
                <th>{{ t("identity.name") }}</th>
                <th>{{ t("form.description") }}</th>
                <th>{{ t("identity.users") }}</th>
                <th>{{ t("nav.pools") }}</th>
                <th>{{ t("pool.key.operations") }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="group in groups" :key="group.id">
                <td>
                  <strong>{{ group.name }}</strong
                  ><small v-if="group.is_default" class="identity-default">{{
                    t("identity.defaultGroup")
                  }}</small>
                </td>
                <td>
                  <span class="identity-description" :title="group.description ?? ''">{{
                    group.description || "—"
                  }}</span>
                </td>
                <td>{{ group.user_count }}</td>
                <td>{{ group.pool_count }}</td>
                <td>
                  <div class="row-actions">
                    <UiButton size="small" @click="openGroup(group)"
                      ><Pencil :size="14" />{{ t("identity.edit") }}</UiButton
                    >
                    <button
                      v-if="!group.is_default"
                      class="icon-button icon-button--danger"
                      type="button"
                      :aria-label="t('identity.deleteNamed', { name: group.name })"
                      @click="confirmGroup(group)"
                    >
                      <Trash2 :size="16" />
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>

    <BaseModal
      :open="dialog !== null"
      :title="dialogTitle"
      :dismissible="!busy"
      size="small"
      @close="dialog = null"
    >
      <form id="identity-form" class="form-panel" @submit.prevent="submit">
        <template v-if="dialog === 'user'">
          <label class="field"
            ><span>{{ t("identity.name") }}</span
            ><input v-model.trim="userForm.name" required maxlength="100" autocomplete="off"
          /></label>
          <div class="field">
            <span>{{ t("identity.group") }}</span
            ><SelectControl
              v-model="userForm.group_id"
              :options="groupOptions"
              :aria-label="t('identity.group')"
            />
          </div>
          <div class="field">
            <span>{{ t("identity.permission") }}</span
            ><SelectControl
              v-model="userForm.scope"
              :options="scopeOptions"
              :aria-label="t('identity.permission')"
            /><small>{{ t("identity.permissionHint") }}</small>
          </div>
          <label v-if="selectedUser" class="check-field"
            ><input v-model="userForm.enabled" type="checkbox" />{{
              t("identity.enabled")
            }}</label
          >
        </template>
        <template v-else-if="dialog === 'group'">
          <label class="field"
            ><span>{{ t("identity.name") }}</span
            ><input v-model.trim="groupForm.name" required maxlength="100"
          /></label>
          <label class="field"
            ><span>{{ t("form.description") }}</span
            ><textarea v-model="groupForm.description" rows="3" maxlength="2000" />
          </label>
        </template>
        <template v-else-if="dialog === 'deleteGroup' && selectedGroup">
          <p>{{ t("identity.migrationHint", { name: selectedGroup.name }) }}</p>
          <div v-if="selectedGroup.user_count" class="field">
            <span>{{ t("identity.moveUsers", { count: selectedGroup.user_count }) }}</span
            ><SelectControl
              v-model="migration.users_target_id"
              :options="targetOptions"
              :aria-label="t('identity.group')"
            />
          </div>
          <div v-if="selectedGroup.pool_count" class="field">
            <span>{{ t("identity.movePools", { count: selectedGroup.pool_count }) }}</span
            ><SelectControl
              v-model="migration.pools_target_id"
              :options="targetOptions"
              :aria-label="t('identity.group')"
            /><small>{{ t("identity.migrationPoolHint") }}</small>
          </div>
        </template>
        <p v-else-if="dialog === 'reset'">
          {{ t("identity.resetHint", { name: selectedUser?.name ?? "" }) }}
        </p>
        <p v-else-if="dialog === 'deleteUser'">
          {{ t("identity.deleteUserHint", { name: selectedUser?.name ?? "" }) }}
        </p>
        <p v-if="dialogError" class="form-error" role="alert">{{ dialogError }}</p>
      </form>
      <template #footer>
        <UiButton variant="ghost" :disabled="busy" @click="dialog = null">{{
          t("common.cancel")
        }}</UiButton>
        <UiButton
          type="submit"
          form="identity-form"
          :variant="dialog === 'deleteUser' || dialog === 'deleteGroup' ? 'danger' : 'primary'"
          :disabled="busy"
        >
          {{
            busy
              ? t("common.processing")
              : dialog === "deleteGroup"
                ? t("identity.migrateDelete")
                : dialog === "deleteUser"
                  ? t("identity.deleteUser")
                  : dialog === "reset"
                    ? t("identity.resetSecret")
                    : t("identity.save")
          }}
        </UiButton>
      </template>
    </BaseModal>
    <BaseModal
      :open="!!secret"
      :title="t('identity.secretTitle')"
      :description="t('identity.secretHint')"
      size="small"
      @close="secret = ''"
    >
      <code class="identity-secret">{{ secret }}</code>
      <template #footer
        ><UiButton @click="copySecret"><Copy :size="16" />{{ t("common.copy") }}</UiButton
        ><UiButton variant="primary" @click="secret = ''">{{
          t("pool.access.saved")
        }}</UiButton></template
      >
    </BaseModal>
  </div>
</template>
