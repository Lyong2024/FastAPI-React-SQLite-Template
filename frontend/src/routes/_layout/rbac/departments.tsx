import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { createFileRoute, redirect } from "@tanstack/react-router"
import { Plus } from "lucide-react"
import { Suspense, useState } from "react"

import {
  type DepartmentPublic,
  DepartmentsService,
  RbacService,
} from "@/client"
import PendingUsers from "@/components/Pending/PendingUsers"
import { DepartmentFormDialog } from "@/components/Rbac/DepartmentFormDialog"
import { DepartmentTree } from "@/components/Rbac/DepartmentTree"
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
    queryFn: async () => (await DepartmentsService.readDepartmentTree()).data,
    queryKey: ["department-tree"],
  }
}

export const Route = createFileRoute("/_layout/rbac/departments")({
  component: Departments,
  beforeLoad: async () => {
    const me = (await RbacService.readMe()).data
    const codes = new Set(me.permissions)
    if (!(codes.has("menu:department") || codes.has("department:read"))) {
      throw redirect({ to: "/" })
    }
  },
  head: () => ({ meta: [{ title: "Departments - FastAPI Template" }] }),
})

function DepartmentsContent() {
  const { data: treeData } = useSuspenseQuery(getTreeQueryOptions())
  const { hasPermission } = usePermissions()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const [formOpen, setFormOpen] = useState(false)
  const [editDepartment, setEditDepartment] = useState<
    DepartmentPublic | undefined
  >()
  const [deleteDepartment, setDeleteDepartment] =
    useState<DepartmentPublic | null>(null)

  const deleteMutation = useMutation({
    mutationFn: (departmentId: string) =>
      DepartmentsService.deleteDepartment({
        path: { department_id: departmentId },
      }),
    onSuccess: () => {
      showSuccessToast("Department deleted")
      queryClient.invalidateQueries({ queryKey: ["departments"] })
      queryClient.invalidateQueries({ queryKey: ["department-tree"] })
      setDeleteDepartment(null)
    },
    onError: handleError.bind(showErrorToast),
  })

  return (
    <div className="flex flex-col gap-4 p-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Departments</h1>
          <p className="text-sm text-muted-foreground">
            部门树：移动自动重写子树路径；有子部门或用户的部门不可删除
          </p>
        </div>
        {hasPermission("department:create") && (
          <Button
            onClick={() => {
              setEditDepartment(undefined)
              setFormOpen(true)
            }}
          >
            <Plus className="mr-1 h-4 w-4" /> New department
          </Button>
        )}
      </div>
      <DepartmentTree
        nodes={treeData.data}
        onEdit={(dept) => {
          setEditDepartment(dept)
          setFormOpen(true)
        }}
        onDelete={(dept) => setDeleteDepartment(dept)}
        canEdit={hasPermission("department:update")}
        canDelete={hasPermission("department:delete")}
      />
      <DepartmentFormDialog
        department={editDepartment}
        tree={treeData.data}
        open={formOpen}
        onOpenChange={setFormOpen}
      />
      <Dialog
        open={!!deleteDepartment}
        onOpenChange={(open) => !open && setDeleteDepartment(null)}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete department?</DialogTitle>
            <DialogDescription>
              删除 <span className="font-medium">{deleteDepartment?.name}</span>{" "}
              会清理角色自定义范围引用。
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDeleteDepartment(null)}>
              Cancel
            </Button>
            <LoadingButton
              variant="destructive"
              loading={deleteMutation.isPending}
              onClick={() =>
                deleteDepartment && deleteMutation.mutate(deleteDepartment.id)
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

function Departments() {
  return (
    <Suspense fallback={<PendingUsers />}>
      <DepartmentsContent />
    </Suspense>
  )
}
