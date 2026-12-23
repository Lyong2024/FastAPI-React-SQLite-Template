import { KeyRound } from "lucide-react"

import type { PermissionNode, PermissionPublic } from "@/client"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"

const TYPE_LABEL: Record<string, string> = {
  directory: "directory",
  menu: "menu",
  button: "button",
}

interface PermissionTreeTableProps {
  nodes: PermissionNode[]
  onEdit: (node: PermissionPublic) => void
  onDelete: (node: PermissionPublic) => void
  canEdit: boolean
  canDelete: boolean
}

function flatten(
  nodes: PermissionNode[],
  depth = 0,
): (PermissionNode & { depth: number })[] {
  return nodes.flatMap((node) => [
    { ...node, depth },
    ...flatten(node.children ?? [], depth + 1),
  ])
}

export function PermissionTreeTable({
  nodes,
  onEdit,
  onDelete,
  canEdit,
  canDelete,
}: PermissionTreeTableProps) {
  const rows = flatten(nodes)
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Name</TableHead>
          <TableHead>Code</TableHead>
          <TableHead>Type</TableHead>
          <TableHead>Sort</TableHead>
          <TableHead>Visible</TableHead>
          <TableHead className="text-right">Actions</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((node) => (
          <TableRow key={node.id}>
            <TableCell>
              <span
                className="flex items-center gap-2"
                style={{ paddingLeft: `${node.depth * 20}px` }}
              >
                {node.depth > 0 && (
                  <span className="text-muted-foreground">└</span>
                )}
                {node.name}
                {node.is_system && <Badge variant="secondary">system</Badge>}
              </span>
            </TableCell>
            <TableCell className="font-mono text-xs">{node.code}</TableCell>
            <TableCell>
              <Badge variant="outline">
                {TYPE_LABEL[node.type] ?? node.type}
              </Badge>
            </TableCell>
            <TableCell>{node.sort_order}</TableCell>
            <TableCell>{node.is_visible ? "yes" : "no"}</TableCell>
            <TableCell className="text-right">
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label="Permission actions"
                  >
                    <KeyRound className="h-4 w-4" />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  {canEdit && (
                    <DropdownMenuItem onClick={() => onEdit(node)}>
                      Edit
                    </DropdownMenuItem>
                  )}
                  {canDelete && !node.is_system && (
                    <DropdownMenuItem
                      variant="destructive"
                      onClick={() => onDelete(node)}
                    >
                      Delete
                    </DropdownMenuItem>
                  )}
                </DropdownMenuContent>
              </DropdownMenu>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
