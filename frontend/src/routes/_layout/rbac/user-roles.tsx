import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, redirect } from "@tanstack/react-router"
import { Suspense, useState } from "react"

import { RbacService, type UserPublic, UsersService } from "@/client"
import { DataTable } from "@/components/Common/DataTable"
import PendingUsers from "@/components/Pending/PendingUsers"
import { UserRoleAssignDialog } from "@/components/Rbac/UserRoleAssignDialog"
import { userRoleColumns } from "@/components/Rbac/UserRoleTable"
import { Input } from "@/components/ui/input"
import { usePermissions } from "@/hooks/usePermissions"

function getUsersQueryOptions() {
  return {
    queryFn: async () =>
      (await UsersService.readUsers({ query: { skip: 0, limit: 100 } })).data,
    queryKey: ["users"],
  }
}

export const Route = createFileRoute("/_layout/rbac/user-roles")({
  component: UserRoles,
  beforeLoad: async () => {
    const me = (await RbacService.readMe()).data
    const codes = new Set(me.permissions)
    if (
      !(
        codes.has("menu:user-grant") ||
        codes.has("user:assign-role") ||
        codes.has("user:read")
      )
    ) {
      throw redirect({ to: "/" })
    }
  },
  head: () => ({ meta: [{ title: "User roles - FastAPI Template" }] }),
})

function UserRolesContent() {
  const { data: usersData } = useSuspenseQuery(getUsersQueryOptions())
  const { hasPermission, isSuperuser } = usePermissions()
  const [assignUser, setAssignUser] = useState<UserPublic | null>(null)
  const [query, setQuery] = useState("")

  const filtered = query
    ? usersData.data.filter(
        (u) =>
          u.email.toLowerCase().includes(query.toLowerCase()) ||
          (u.full_name ?? "").toLowerCase().includes(query.toLowerCase()),
      )
    : usersData.data

  return (
    <div className="flex flex-col gap-4 p-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">User roles</h1>
          <p className="text-sm text-muted-foreground">
            用户授权：分配角色（super_admin 仅 superuser 可操作）
          </p>
        </div>
        <Input
          className="max-w-72"
          placeholder="Search email / full name…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </div>
      <DataTable
        columns={userRoleColumns({
          onAssign: (user) => setAssignUser(user),
          canAssign: hasPermission("user:assign-role"),
          canUpdateDepartment: hasPermission("user:update"),
          onEditDepartment: () => undefined,
        })}
        data={filtered}
      />
      <UserRoleAssignDialog
        user={assignUser}
        isSuperuser={isSuperuser}
        onClose={() => setAssignUser(null)}
      />
    </div>
  )
}

function UserRoles() {
  return (
    <Suspense fallback={<PendingUsers />}>
      <UserRolesContent />
    </Suspense>
  )
}
