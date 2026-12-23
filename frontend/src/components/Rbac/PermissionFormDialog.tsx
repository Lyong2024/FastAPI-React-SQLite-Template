import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import {
  type PermissionCreate,
  type PermissionNode,
  type PermissionPublic,
  PermissionsService,
} from "@/client"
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
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import useCustomToast from "@/hooks/useCustomToast"
import { invalidateMe } from "@/hooks/usePermissions"
import { handleError } from "@/utils"

const formSchema = z.object({
  code: z.string().min(1, { message: "Code is required" }),
  name: z.string().min(1, { message: "Name is required" }),
  type: z.enum(["directory", "menu", "button"]),
  parent_id: z.string().optional(),
  sort_order: z.string().optional(),
  path: z.string().optional(),
  icon: z.string().optional(),
  description: z.string().optional(),
  is_visible: z.boolean().optional(),
})

type FormData = z.infer<typeof formSchema>

const PARENT_FILTER: Record<string, (n: PermissionNode) => boolean> = {
  directory: () => false,
  menu: (n) => n.type === "directory",
  button: (n) => n.type === "menu" || n.type === "button",
}

interface PermissionFormDialogProps {
  permission?: PermissionPublic
  tree: PermissionNode[]
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function PermissionFormDialog({
  permission,
  tree,
  open,
  onOpenChange,
}: PermissionFormDialogProps) {
  const isEdit = !!permission
  const isSystem = permission?.is_system ?? false
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [watchType, setWatchType] = useState(permission?.type ?? "menu")

  const form = useForm<FormData, any, FormData>({
    resolver: zodResolver(formSchema),
    defaultValues: permission
      ? {
          code: permission.code,
          name: permission.name,
          type: permission.type as FormData["type"],
          parent_id: permission.parent_id ?? undefined,
          sort_order: String(permission.sort_order),
          path: permission.path ?? undefined,
          icon: permission.icon ?? undefined,
          description: permission.description ?? undefined,
          is_visible: permission.is_visible,
        }
      : {
          code: "",
          name: "",
          type: "menu",
          parent_id: undefined,
          sort_order: "0",
          path: undefined,
          icon: undefined,
          description: undefined,
          is_visible: true,
        },
  })

  const mutation = useMutation({
    mutationFn: (data: FormData) => {
      const payload: PermissionCreate = {
        ...data,
        parent_id: data.parent_id || null,
        sort_order: Number(data.sort_order ?? 0),
        path: data.path || null,
        icon: data.icon || null,
        description: data.description || null,
        is_visible: data.is_visible ?? true,
      }
      if (isEdit && permission) {
        return PermissionsService.updatePermission({
          path: { permission_id: permission.id },
          body: payload,
        })
      }
      return PermissionsService.createPermission({ body: payload })
    },
    onSuccess: () => {
      showSuccessToast(isEdit ? "Permission updated" : "Permission created")
      queryClient.invalidateQueries({ queryKey: ["permissions"] })
      queryClient.invalidateQueries({ queryKey: ["permission-tree"] })
      invalidateMe(queryClient)
      onOpenChange(false)
    },
    onError: handleError.bind(showErrorToast),
  })

  const candidates = tree.filter(PARENT_FILTER[watchType])

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {isEdit ? "Edit permission" : "New permission"}
          </DialogTitle>
          <DialogDescription>
            {isSystem
              ? "系统权限：结构字段（code/type/parent）不可修改。"
              : "层级规则：directory 父为空；menu 父为 directory；button 父为 menu/button。"}
          </DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form
            className="flex flex-col gap-3"
            onSubmit={form.handleSubmit((data) => mutation.mutate(data))}
          >
            <FormField
              control={form.control}
              name="code"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Code</FormLabel>
                  <FormControl>
                    <Input {...field} disabled={isSystem} />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
            <FormField
              control={form.control}
              name="name"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Name</FormLabel>
                  <FormControl>
                    <Input {...field} />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
            <FormField
              control={form.control}
              name="type"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Type</FormLabel>
                  <FormControl>
                    <Select
                      value={field.value}
                      disabled={isSystem}
                      onValueChange={(value) => {
                        field.onChange(value)
                        setWatchType(value)
                        form.setValue("parent_id", undefined)
                      }}
                    >
                      <SelectTrigger className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="directory">directory</SelectItem>
                        <SelectItem value="menu">menu</SelectItem>
                        <SelectItem value="button">button</SelectItem>
                      </SelectContent>
                    </Select>
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
            <FormField
              control={form.control}
              name="parent_id"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Parent</FormLabel>
                  <FormControl>
                    <Select
                      value={field.value}
                      disabled={isSystem}
                      onValueChange={(value) =>
                        field.onChange(value || undefined)
                      }
                    >
                      <SelectTrigger className="w-full">
                        <SelectValue placeholder="(root)" />
                      </SelectTrigger>
                      <SelectContent>
                        {candidates
                          .filter((n) => n.id !== permission?.id)
                          .map((n) => (
                            <SelectItem key={n.id} value={n.id}>
                              {n.name} ({n.code})
                            </SelectItem>
                          ))}
                      </SelectContent>
                    </Select>
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
            <FormField
              control={form.control}
              name="sort_order"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Sort order</FormLabel>
                  <FormControl>
                    <Input type="number" {...field} />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
            <FormField
              control={form.control}
              name="path"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Route path</FormLabel>
                  <FormControl>
                    <Input placeholder="/rbac/example" {...field} />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
            <FormField
              control={form.control}
              name="icon"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Icon (lucide name)</FormLabel>
                  <FormControl>
                    <Input placeholder="ShieldCheck" {...field} />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />
            <FormField
              control={form.control}
              name="is_visible"
              render={({ field }) => (
                <FormItem className="flex items-center gap-2">
                  <FormControl>
                    <Checkbox
                      checked={field.value ?? true}
                      onCheckedChange={(v) => field.onChange(v === true)}
                    />
                  </FormControl>
                  <FormLabel>Visible in menu</FormLabel>
                  <FormMessage />
                </FormItem>
              )}
            />
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => onOpenChange(false)}
              >
                Cancel
              </Button>
              <LoadingButton type="submit" loading={mutation.isPending}>
                {isEdit ? "Save" : "Create"}
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}
