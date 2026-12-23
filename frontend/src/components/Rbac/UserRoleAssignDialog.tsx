import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"

import { RolesService, type UserPublic, UsersService } from "@/client"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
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
import { invalidateMe } from "@/hooks/usePermissions"
import { handleError } from "@/utils"

interface UserRoleAssignDialogProps {
  user: UserPublic | null
  isSuperuser: boolean
  onClose: () => void
}

export function UserRoleAssignDialog({
  user,
  isSuperuser,
  onClose,
}: UserRoleAssignDialogProps) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [draft, setDraft] = useState<ReadonlySet<string>>(new Set())

  const rolesQuery = useQuery({
    queryKey: ["roles"],
    queryFn: async () =>
      (await RolesService.readRoles({ query: { skip: 0, limit: 100 } })).data,
  })

  const userRolesQuery = useQuery({
    queryKey: ["user-roles", user?.id],
    queryFn: async () =>
      user
        ? (await UsersService.readUserRoles({ path: { user_id: user.id } }))
            .data
        : null,
    enabled: !!user,
  })

  // 同步草稿（打开新用户时重置）
  const [lastUserId, setLastUserId] = useState<string | null>(null)
  if (user && user.id !== lastUserId) {
    setLastUserId(user.id)
    setDraft(new Set(userRolesQuery.data?.roles.map((r) => r.id) ?? []))
  }
  const selected = draft.size
    ? draft
    : new Set(userRolesQuery.data?.roles.map((r) => r.id) ?? [])

  const mutation = useMutation({
    mutationFn: (role_ids: string[]) =>
      UsersService.updateUserRoles({
        path: { user_id: user!.id },
        body: { role_ids },
      }),
    onSuccess: () => {
      showSuccessToast("Roles updated")
      queryClient.invalidateQueries({ queryKey: ["users"] })
      queryClient.invalidateQueries({ queryKey: ["user-roles"] })
      invalidateMe(queryClient)
      onClose()
    },
    onError: handleError.bind(showErrorToast),
  })

  return (
    <Dialog open={!!user} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Assign roles — {user?.email}</DialogTitle>
          <DialogDescription>
            非 superuser 无法分配或移除 super_admin 角色。
          </DialogDescription>
        </DialogHeader>
        <div className="flex flex-col gap-2">
          {(rolesQuery.data?.data ?? []).map((role) => {
            const isSuperAdmin = role.code === "super_admin"
            const disabled = isSuperAdmin && !isSuperuser
            return (
              <div key={role.id} className="flex items-center gap-2">
                <Checkbox
                  checked={selected.has(role.id)}
                  disabled={disabled}
                  onCheckedChange={(v) => {
                    const next = new Set(selected)
                    if (v === true) {
                      next.add(role.id)
                    } else {
                      next.delete(role.id)
                    }
                    setDraft(next)
                  }}
                />
                <span className="text-sm font-medium">{role.name}</span>
                <span className="font-mono text-xs text-muted-foreground">
                  {role.code}
                </span>
                {isSuperAdmin && !isSuperuser && (
                  <span className="text-xs text-muted-foreground">
                    (仅 superuser)
                  </span>
                )}
              </div>
            )
          })}
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <LoadingButton
            loading={mutation.isPending}
            onClick={() => mutation.mutate([...selected])}
          >
            Save
          </LoadingButton>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
