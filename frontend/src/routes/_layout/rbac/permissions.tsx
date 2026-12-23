import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { createFileRoute, redirect } from "@tanstack/react-router"
import { Plus } from "lucide-react"
import { Suspense, useState } from "react"

import {
  type PermissionPublic,
  PermissionsService,
  RbacService,
} from "@/client"
import PendingUsers from "@/components/Pending/PendingUsers"
import { PermissionFormDialog } from "@/components/Rbac/PermissionFormDialog"
import { PermissionTreeTable } from "@/components/Rbac/PermissionTreeTable"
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

function getTreeQueryOptions() {
  return {
    queryFn: async () => (await PermissionsService.readPermissionTree()).data,
    queryKey: ["permission-tree"],
  }
}

export const Route = createFileRoute("/_layout/rbac/permissions")({
  component: Permissions,
  beforeLoad: async () => {
    const me = (await RbacService.readMe()).data
    const codes = new Set(me.permissions)
    if (!(codes.has("menu:permission") || codes.has("permission:read"))) {
      throw redirect({ to: "/" })
    }
  },
  head: () => ({ meta: [{ title: "Permissions - FastAPI Template" }] }),
})

function PermissionsContent() {
  const { data: treeData } = useSuspenseQuery(getTreeQueryOptions())
  const { hasPermission } = usePermissions()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const [formOpen, setFormOpen] = useState(false)
  const [editPermission, setEditPermission] = useState<
    PermissionPublic | undefined
  >()
  const [deletePermission, setDeletePermission] =
    useState<PermissionPublic | null>(null)

  const deleteMutation = useMutation({
    mutationFn: (permissionId: string) =>
      PermissionsService.deletePermission({
        path: { permission_id: permissionId },
      }),
    onSuccess: () => {
      showSuccessToast("Permission deleted")
      queryClient.invalidateQueries({ queryKey: ["permissions"] })
      queryClient.invalidateQueries({ queryKey: ["permission-tree"] })
      setDeletePermission(null)
    },
    onError: handleError.bind(showErrorToast),
  })

  return (
    <div className="flex flex-col gap-4 p-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Permissions</h1>
          <p className="text-sm text-muted-foreground">
            权限树：系统节点结构只读，自定义节点完整 CRUD
          </p>
        </div>
        {hasPermission("permission:create") && (
          <Button
            onClick={() => {
              setEditPermission(undefined)
              setFormOpen(true)
            }}
          >
            <Plus className="mr-1 h-4 w-4" /> New permission
          </Button>
        )}
      </div>
      <PermissionTreeTable
        nodes={treeData.data}
        onEdit={(node) => {
          setEditPermission(node)
          setFormOpen(true)
        }}
        onDelete={(node) => setDeletePermission(node)}
        canEdit={hasPermission("permission:update")}
        canDelete={hasPermission("permission:delete")}
      />
      <PermissionFormDialog
        permission={editPermission}
        tree={treeData.data}
        open={formOpen}
        onOpenChange={setFormOpen}
      />
      <Dialog
        open={!!deletePermission}
        onOpenChange={(open) => !open && setDeletePermission(null)}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete permission?</DialogTitle>
            <DialogDescription>
              删除 <span className="font-medium">{deletePermission?.name}</span>{" "}
              将级联清理角色授权。
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDeletePermission(null)}>
              Cancel
            </Button>
            <LoadingButton
              variant="destructive"
              loading={deleteMutation.isPending}
              onClick={() =>
                deletePermission && deleteMutation.mutate(deletePermission.id)
              }
            >
              Delete
            </LoadingButton>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}

function Permissions() {
  return (
    <Suspense fallback={<PendingUsers />}>
      <PermissionsContent />
    </Suspense>
  )
}
