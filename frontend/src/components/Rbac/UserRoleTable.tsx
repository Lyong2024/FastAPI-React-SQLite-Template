import type { ColumnDef } from "@tanstack/react-table"
import { UserCog } from "lucide-react"
import type { UserPublic } from "@/client"
import type { DataTableFeatures } from "@/components/Common/DataTable"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"

export function userRoleColumns({
  onAssign,
  canAssign,
  canUpdateDepartment,
  onEditDepartment,
}: {
  onAssign: (user: UserPublic) => void
  canAssign: boolean
  canUpdateDepartment: boolean
  onEditDepartment: (user: UserPublic) => void
}): ColumnDef<DataTableFeatures, UserPublic>[] {
  return [
    {
      accessorKey: "email",
      header: "Email",
      cell: ({ getValue }) => getValue() as string,
    },
    {
      accessorKey: "full_name",
      header: "Full name",
      cell: ({ getValue }) => (getValue() as string | undefined) ?? "—",
    },
    {
      accessorKey: "is_active",
      header: "Active",
      cell: ({ getValue }) =>
        getValue() ? "yes" : <Badge variant="outline">no</Badge>,
    },
    {
      accessorKey: "is_superuser",
      header: "Superuser",
      cell: ({ getValue }) =>
        getValue() ? <Badge variant="secondary">superuser</Badge> : null,
    },
    {
      accessorKey: "department_id",
      header: "Department",
      cell: ({ getValue }) => (getValue() as string | undefined) ?? "—",
    },
    {
      id: "actions",
      header: () => <UserCog className="h-4 w-4" />,
      cell: ({ row }) => {
        const user = row.original
        return (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                variant="ghost"
                size="icon"
                aria-label="User role actions"
              >
                <UserCog className="h-4 w-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              {canAssign && (
                <DropdownMenuItem onClick={() => onAssign(user)}>
                  Assign roles
                </DropdownMenuItem>
              )}
              {canUpdateDepartment && (
                <DropdownMenuItem onClick={() => onEditDepartment(user)}>
                  Edit department
                </DropdownMenuItem>
              )}
            </DropdownMenuContent>
          </DropdownMenu>
        )
      },
    },
  ]
}
