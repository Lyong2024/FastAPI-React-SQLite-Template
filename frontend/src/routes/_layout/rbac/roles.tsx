import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { createFileRoute, redirect } from "@tanstack/react-router"
import { Plus } from "lucide-react"
import { Suspense, useState } from "react"

import { RbacService, type RoleDetail, RolesService } from "@/client"
import { DataTable } from "@/components/Common/DataTable"
import PendingUsers from "@/components/Pending/PendingUsers"
import { RoleFormDialog } from "@/components/Rbac/RoleFormDialog"
import { RolePermissionDrawer } from "@/components/Rbac/RolePermissionDrawer"
import { type RoleTableData, roleColumns } from "@/components/Rbac/RoleTable"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { usePermissions } from "@/hooks/usePermissions"
import { handleError } from "@/utils"

function getRolesQueryOptions() {
  return {
    queryFn: async () =>
      (await RolesService.readRoles({ query: { skip: 0, limit: 100 } })).data,
    queryKey: ["roles"],
  }
}

export const Route = createFileRoute("/_layout/rbac/roles")({
  component: Roles,
  beforeLoad: async () => {
    const me = (await RbacService.readMe()).data
    const codes = new Set(me.permissions)
    if (!(codes.has("menu:role") || codes.has("role:read"))) {
      throw redirect({ to: "/" })
    }
  },
  head: () => ({ meta: [{ title: "Roles - FastAPI Template" }] }),
})

function RolesContent() {
  const { data: rolesData } = useSuspenseQuery(getRolesQueryOptions())
  const { hasPermission } = usePermissions()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const [formOpen, setFormOpen] = useState(false)
  const [editRole, setEditRole] = useState<RoleDetail | undefined>()
  const [assignRole, setAssignRole] = useState<RoleDetail | null>(null)
  const [deleteRole, setDeleteRole] = useState<RoleTableData | null>(null)

  // 父角色名 lookup
  const roleNameById = new Map(rolesData.data.map((r) => [r.id, r.name]))
  const tableData: RoleTableData[] = rolesData.data.map((r) => ({
    ...r,
    parentName: r.parent_id ? roleNameById.get(r.parent_id) : undefined,
  }))

  const openEdit = async (role: RoleTableData) => {
    const detail = (await RolesService.readRole({ path: { role_id: role.id } }))
      .data
    setEditRole(detail)
    setFormOpen(true)
  }

  const openAssign = async (role: RoleTableData) => {
    const detail = (await RolesService.readRole({ path: { role_id: role.id } }))
      .data
    setAssignRole(detail)
  }

  const deleteMutation = useMutation({
    mutationFn: (roleId: string) =>
      RolesService.deleteRole({ path: { role_id: roleId } }),
    onSuccess: () => {
      showSuccessToast("Role deleted")
      queryClient.invalidateQueries({ queryKey: ["roles"] })
      setDeleteRole(null)
    },
    onError: handleError.bind(showErrorToast),
  })

  return (
    <div className="flex flex-col gap-4 p-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Roles</h1>
          <p className="text-sm text-muted-foreground">
            角色管理：数据范围、继承父级与权限分配
          </p>
        </div>
        {hasPermission("role:create") && (
          <Button
            onClick={() => {
              setEditRole(undefined)
              setFormOpen(true)
            }}
          >
            <Plus className="mr-1 h-4 w-4" /> New role
          </Button>
        )}
      </div>
      <DataTable
        columns={roleColumns({
          onEdit: (role) => void openEdit(role),
          onDelete: (role) => setDeleteRole(role),
          onAssign: (role) => void openAssign(role),
          canEdit: hasPermission("role:update"),
          canDelete: hasPermission("role:delete"),
          canAssign: hasPermission("role:assign-permission"),
        })}
        data={tableData}
      />
      <RoleFormDialog
        role={editRole}
        open={formOpen}
        onOpenChange={setFormOpen}
      />
      <RolePermissionDrawer
        role={assignRole}
        onClose={() => setAssignRole(null)}
      />
      <Dialog
        open={!!deleteRole}
        onOpenChange={(open) => !open && setDeleteRole(null)}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete role?</DialogTitle>
            <DialogDescription>
              删除角色 <span className="font-medium">{deleteRole?.name}</span>{" "}
              后，用户绑定与权限授权将被清理。
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDeleteRole(null)}>
              Cancel
            </Button>
            <LoadingButton
              variant="destructive"
              loading={deleteMutation.isPending}
              onClick={() => deleteRole && deleteMutation.mutate(deleteRole.id)}
            >
              Delete
            </LoadingButton>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}

function Roles() {
  return (
    <Suspense fallback={<PendingUsers />}>
      <RolesContent />
    </Suspense>
  )
}
