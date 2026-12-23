import type { ColumnDef } from "@tanstack/react-table"
import { ShieldCheck } from "lucide-react"
import type { RolePublic } from "@/client"
import type { DataTableFeatures } from "@/components/Common/DataTable"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"

export type RoleTableData = RolePublic & {
  parentName?: string
}

export function roleColumns({
  onEdit,
  onDelete,
  onAssign,
  canEdit,
  canDelete,
  canAssign,
}: {
  onEdit: (role: RoleTableData) => void
  onDelete: (role: RoleTableData) => void
  onAssign: (role: RoleTableData) => void
  canEdit: boolean
  canDelete: boolean
  canAssign: boolean
}): ColumnDef<DataTableFeatures, RoleTableData>[] {
  return [
    {
      accessorKey: "code",
      header: "Code",
      cell: ({ getValue }) => getValue() as string,
    },
    {
      accessorKey: "name",
      header: "Name",
      cell: ({ getValue }) => getValue() as string,
    },
    {
      accessorKey: "data_scope",
      header: "Data scope",
      cell: ({ getValue }) => (
        <Badge variant="outline">{getValue() as string}</Badge>
      ),
    },
    {
      accessorKey: "parentName",
      header: "Parent",
      cell: ({ getValue }) => (getValue() as string | undefined) ?? "—",
    },
    {
      accessorKey: "is_system",
      header: "System",
      cell: ({ getValue }) =>
        getValue() ? <Badge variant="secondary">system</Badge> : null,
    },
    {
      id: "actions",
      header: () => <ShieldCheck className="h-4 w-4" />,
      cell: ({ row }) => {
        const role = row.original
        return (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="icon" aria-label="Role actions">
                <ShieldCheck className="h-4 w-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              {canAssign && (
                <DropdownMenuItem onClick={() => onAssign(role)}>
                  Assign permissions
                </DropdownMenuItem>
              )}
              {canEdit && (
                <DropdownMenuItem onClick={() => onEdit(role)}>
                  Edit
                </DropdownMenuItem>
              )}
              {canDelete && !role.is_system && (
                <DropdownMenuItem
                  variant="destructive"
                  onClick={() => onDelete(role)}
                >
                  Delete
                </DropdownMenuItem>
              )}
            </DropdownMenuContent>
          </DropdownMenu>
        )
      },
    },
  ]
}
