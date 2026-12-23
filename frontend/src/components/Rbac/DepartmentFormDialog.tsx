import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useForm } from "react-hook-form"
import { z } from "zod"

import {
  type DepartmentCreate,
  type DepartmentNode,
  type DepartmentPublic,
  DepartmentsService,
} from "@/client"
import { Button } from "@/components/ui/button"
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
import { handleError } from "@/utils"

const formSchema = z.object({
  name: z.string().min(1, { message: "Name is required" }),
  code: z.string().min(2, { message: "Code must be at least 2 characters" }),
  parent_id: z.string().optional(),
  sort_order: z.string().optional(),
  is_active: z.boolean().optional(),
})

type FormData = z.infer<typeof formSchema>

interface DepartmentFormDialogProps {
  department?: DepartmentPublic
  tree: DepartmentNode[]
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function DepartmentFormDialog({
  department,
  tree,
  open,
  onOpenChange,
}: DepartmentFormDialogProps) {
  const isEdit = !!department
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const form = useForm<FormData, any, FormData>({
    resolver: zodResolver(formSchema),
    defaultValues: department
      ? {
          name: department.name,
          code: department.code,
          parent_id: department.parent_id ?? undefined,
          sort_order: String(department.sort_order),
          is_active: department.is_active,
        }
      : {
          name: "",
          code: "",
          parent_id: undefined,
          sort_order: "0",
          is_active: true,
        },
  })

  const mutation = useMutation({
    mutationFn: (data: FormData) => {
      const payload: DepartmentCreate = {
        ...data,
        parent_id: data.parent_id || null,
        sort_order: Number(data.sort_order ?? 0),
      }
      if (isEdit && department) {
        return DepartmentsService.updateDepartment({
          path: { department_id: department.id },
          body: payload,
        })
      }
      return DepartmentsService.createDepartment({ body: payload })
    },
    onSuccess: () => {
      showSuccessToast(isEdit ? "Department updated" : "Department created")
      queryClient.invalidateQueries({ queryKey: ["departments"] })
      queryClient.invalidateQueries({ queryKey: ["department-tree"] })
      queryClient.invalidateQueries({ queryKey: ["users"] })
      onOpenChange(false)
    },
    onError: handleError.bind(showErrorToast),
  })

  // 父级候选：排除自身及其子树
  const isDescendant = (node: DepartmentNode): boolean => {
    if (!department) return false
    if (node.id === department.id) return true
    return (node.children ?? []).some(isDescendant)
  }
  const candidates = tree.filter((n) => !isDescendant(n))

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {isEdit ? "Edit department" : "New department"}
          </DialogTitle>
          <DialogDescription>
            移动部门时整棵子树路径会自动重写；不能移入自身子树。
          </DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form
            className="flex flex-col gap-3"
            onSubmit={form.handleSubmit((data) => mutation.mutate(data))}
          >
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
              name="code"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Code</FormLabel>
                  <FormControl>
                    <Input {...field} />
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
                      onValueChange={(value) =>
                        field.onChange(value || undefined)
                      }
                    >
                      <SelectTrigger className="w-full">
                        <SelectValue placeholder="(root)" />
                      </SelectTrigger>
                      <SelectContent>
                        {candidates.map((n) => (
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
