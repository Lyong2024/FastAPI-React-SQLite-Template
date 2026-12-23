import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { type RoleCreate, type RoleDetail, RolesService } from "@/client"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Dialog,
  DialogClose,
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
import { handleError } from "@/utils"
import DataScopeSelect from "./DataScopeSelect"
import DepartmentTreeSelect from "./DepartmentTreeSelect"

const NO_PARENT = "__no_parent__"

const formSchema = z.object({
  code: z.string().min(1, "Code is required"),
  name: z.string().min(1, "Name is required"),
  description: z.string().optional(),
  data_scope: z.string(),
  parent_id: z.string(),
  is_active: z.boolean(),
  department_ids: z.array(z.string()),
})

type FormData = z.infer<typeof formSchema>

interface RoleFormDialogProps {
  role?: RoleDetail
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function RoleFormDialog({
  role,
  open,
  onOpenChange,
}: RoleFormDialogProps) {
  const isEdit = !!role
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [departmentsOpen, setDepartmentsOpen] = useState(false)

  const rolesQuery = useQuery({
    queryKey: ["roles"],
    queryFn: async () =>
      (await RolesService.readRoles({ query: { skip: 0, limit: 100 } })).data,
  })

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onBlur",
    criteriaMode: "all",
    values: {
      code: role?.code ?? "",
      name: role?.name ?? "",
      description: role?.description ?? "",
      data_scope: role?.data_scope ?? "SELF",
      parent_id: role?.parent_id ?? NO_PARENT,
      is_active: role?.is_active ?? true,
      department_ids: role?.department_ids ?? [],
    },
  })

  const dataScope = form.watch("data_scope")

  const mutation = useMutation({
    mutationFn: async (data: FormData) => {
      if (isEdit && role) {
        await RolesService.updateRole({
          path: { role_id: role.id },
          body: {
            name: data.name,
            description: data.description || null,
            data_scope: data.data_scope,
            parent_id: data.parent_id === NO_PARENT ? null : data.parent_id,
            is_active: data.is_active,
          },
        })
        if (data.data_scope === "CUSTOM") {
          await RolesService.updateRoleDataScope({
            path: { role_id: role.id },
            body: {
              data_scope: data.data_scope,
              department_ids: data.department_ids,
            },
          })
        }
        return
      }
      const body: RoleCreate = {
        code: data.code,
        name: data.name,
        description: data.description || null,
        data_scope: data.data_scope,
        parent_id: data.parent_id === NO_PARENT ? null : data.parent_id,
        department_ids: data.data_scope === "CUSTOM" ? data.department_ids : [],
      }
      await RolesService.createRole({ body })
    },
    onSuccess: () => {
      showSuccessToast(
        isEdit ? "Role updated successfully" : "Role created successfully",
      )
      form.reset()
      onOpenChange(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["rbac", "me"] })
      queryClient.invalidateQueries({ queryKey: ["roles"] })
      queryClient.invalidateQueries({ queryKey: ["role"] })
    },
  })

  const parentOptions = (rolesQuery.data?.data ?? []).filter(
    (r) => r.id !== role?.id,
  )

  const onSubmit = (data: FormData) => {
    mutation.mutate(data)
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{isEdit ? "Edit Role" : "New Role"}</DialogTitle>
          <DialogDescription>
            {isEdit
              ? "Update the role settings below."
              : "Fill in the form below to create a new role."}
          </DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)}>
            <div className="grid gap-4 py-4">
              <FormField
                control={form.control}
                name="code"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>
                      Code <span className="text-destructive">*</span>
                    </FormLabel>
                    <FormControl>
                      <Input
                        placeholder="role-code"
                        type="text"
                        disabled={isEdit && role?.is_system}
                        {...field}
                      />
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
                    <FormLabel>
                      Name <span className="text-destructive">*</span>
                    </FormLabel>
                    <FormControl>
                      <Input placeholder="Role name" type="text" {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
              <FormField
                control={form.control}
                name="description"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Description</FormLabel>
                    <FormControl>
                      <Input placeholder="Description" type="text" {...field} />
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
                    <FormLabel>Parent Role</FormLabel>
                    <Select
                      value={field.value}
                      onValueChange={field.onChange}
                      disabled={field.disabled}
                    >
                      <FormControl>
                        <SelectTrigger className="w-full">
                          <SelectValue placeholder="No parent" />
                        </SelectTrigger>
                      </FormControl>
                      <SelectContent>
                        <SelectItem value={NO_PARENT}>No parent</SelectItem>
                        {parentOptions.map((r) => (
                          <SelectItem key={r.id} value={r.id}>
                            {r.name} ({r.code})
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <FormMessage />
                  </FormItem>
                )}
              />
              <FormField
                control={form.control}
                name="data_scope"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Data Scope</FormLabel>
                    <FormControl>
                      <DataScopeSelect
                        value={field.value}
                        onChange={field.onChange}
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
              {dataScope === "CUSTOM" && (
                <FormField
                  control={form.control}
                  name="department_ids"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>Departments</FormLabel>
                      <FormControl>
                        <DepartmentTreeSelect
                          value={field.value ?? []}
                          onChange={field.onChange}
                          open={departmentsOpen}
                          onOpenChange={setDepartmentsOpen}
                        />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />
              )}
              <FormField
                control={form.control}
                name="is_active"
                render={({ field }) => (
                  <FormItem className="flex items-center gap-3 space-y-0">
                    <FormControl>
                      <Checkbox
                        checked={field.value}
                        disabled={isEdit && role?.code === "super_admin"}
                        onCheckedChange={field.onChange}
                      />
                    </FormControl>
                    <FormLabel className="font-normal">Is active?</FormLabel>
                  </FormItem>
                )}
              />
            </div>
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline" disabled={mutation.isPending}>
                  Cancel
                </Button>
              </DialogClose>
              <LoadingButton type="submit" loading={mutation.isPending}>
                Save
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}

export default RoleFormDialog
