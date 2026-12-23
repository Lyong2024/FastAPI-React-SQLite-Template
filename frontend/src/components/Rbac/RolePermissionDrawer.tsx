import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"

import { PermissionsService, type RoleDetail, RolesService } from "@/client"
import { PermissionTreeCheckbox } from "@/components/Rbac/PermissionTreeCheckbox"
import { Badge } from "@/components/ui/badge"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet"
import useCustomToast from "@/hooks/useCustomToast"
import { invalidateMe } from "@/hooks/usePermissions"
import { handleError } from "@/utils"

interface RolePermissionDrawerProps {
  role: RoleDetail | null
  onClose: () => void
}

export function RolePermissionDrawer({
  role,
  onClose,
}: RolePermissionDrawerProps) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const treeQuery = useQuery({
    queryKey: ["permission-tree"],
    queryFn: async () => (await PermissionsService.readPermissionTree()).data,
  })

  const detailQuery = useQuery({
    queryKey: ["role", role?.id, "permissions"],
    queryFn: async () =>
      role
        ? (
            await RolesService.readRolePermissions({
              path: { role_id: role.id },
            })
          ).data
        : null,
    enabled: !!role,
  })

  const [checkedIds, setCheckedIds] = useState<ReadonlySet<string>>(new Set())

  // 同步已选集合（抽屉打开/详情变化时重置）
  const [lastRoleId, setLastRoleId] = useState<string | null>(null)
  if (role && role.id !== lastRoleId) {
    setLastRoleId(role.id)
    setCheckedIds(new Set())
  }
  const selectedIds = checkedIds.size
    ? checkedIds
    : new Set(detailQuery.data?.permission_ids ?? [])
  const inheritedCodes = new Set(
    detailQuery.data?.effective_permission_ids ?? [],
  )

  const mutation = useMutation({
    mutationFn: (permission_ids: string[]) =>
      RolesService.updateRolePermissions({
        path: { role_id: role!.id },
        body: { permission_ids },
      }),
    onSuccess: () => {
      showSuccessToast("Permissions updated")
      queryClient.invalidateQueries({ queryKey: ["roles"] })
      queryClient.invalidateQueries({ queryKey: ["role"] })
      queryClient.invalidateQueries({ queryKey: ["permissions"] })
      invalidateMe(queryClient)
      onClose()
    },
    onError: handleError.bind(showErrorToast),
  })

  const toggle = (nodeId: string, checked: boolean) => {
    const next = new Set(selectedIds)
    if (checked) {
      next.add(nodeId)
    } else {
      next.delete(nodeId)
    }
    setCheckedIds(next)
  }

  const isSuperAdmin = role?.code === "super_admin"

  return (
    <Sheet open={!!role} onOpenChange={(open) => !open && onClose()}>
      <SheetContent side="right" className="overflow-y-auto">
        <SheetHeader>
          <SheetTitle>Assign permissions — {role?.name}</SheetTitle>
          <SheetDescription>
            Inherited permissions are marked and cannot be unchecked here.
          </SheetDescription>
        </SheetHeader>
        <div className="flex flex-col gap-4 py-4">
          {isSuperAdmin && (
            <Badge variant="secondary">
              super_admin 权限不可修改（系统保护）
            </Badge>
          )}
          {(treeQuery.data?.data ?? []).map((node) => (
            <PermissionTreeCheckbox
              key={node.id}
              node={node}
              checkedIds={selectedIds}
              onToggle={toggle}
              disabled={isSuperAdmin}
              inheritedCodes={inheritedCodes}
            />
          ))}
          <LoadingButton
            loading={mutation.isPending}
            disabled={isSuperAdmin || checkedIds.size === 0}
            onClick={() => mutation.mutate([...selectedIds])}
          >
            Save
          </LoadingButton>
        </div>
      </SheetContent>
    </Sheet>
  )
}
