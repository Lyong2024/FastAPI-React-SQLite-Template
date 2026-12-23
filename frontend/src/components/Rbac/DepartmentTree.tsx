import { Network } from "lucide-react"
import { useState } from "react"

import type { DepartmentNode, DepartmentPublic } from "@/client"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"

interface DepartmentTreeProps {
  nodes: DepartmentNode[]
  onEdit: (dept: DepartmentPublic) => void
  onDelete: (dept: DepartmentPublic) => void
  canEdit: boolean
  canDelete: boolean
}

interface RowProps {
  node: DepartmentNode
  onEdit: (dept: DepartmentPublic) => void
  onDelete: (dept: DepartmentPublic) => void
  canEdit: boolean
  canDelete: boolean
}

function DepartmentRow({
  node,
  onEdit,
  onDelete,
  canEdit,
  canDelete,
}: RowProps) {
  const [expanded, setExpanded] = useState(true)
  const hasChildren = (node.children ?? []).length > 0
  return (
    <div className="flex flex-col">
      <div className="flex items-center gap-2 rounded-md px-2 py-1.5 hover:bg-muted">
        <Button
          variant="ghost"
          size="sm"
          className="w-6 px-0"
          disabled={!hasChildren}
          onClick={() => setExpanded((v) => !v)}
        >
          {hasChildren ? (expanded ? "▾" : "▸") : "·"}
        </Button>
        <Network className="h-4 w-4 text-muted-foreground" />
        <span className="text-sm font-medium">{node.name}</span>
        <span className="font-mono text-xs text-muted-foreground">
          {node.code}
        </span>
        {!node.is_active && <Badge variant="outline">disabled</Badge>}
        <div className="ml-auto">
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                variant="ghost"
                size="icon"
                aria-label="Department actions"
              >
                <Network className="h-4 w-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              {canEdit && (
                <DropdownMenuItem onClick={() => onEdit(node)}>
                  Edit
                </DropdownMenuItem>
              )}
              {canDelete && (
                <DropdownMenuItem
                  variant="destructive"
                  onClick={() => onDelete(node)}
                >
                  Delete
                </DropdownMenuItem>
              )}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>
      {expanded && (
        <div className="ml-6">
          {(node.children ?? []).map((child) => (
            <DepartmentRow
              key={child.id}
              node={child}
              onEdit={onEdit}
              onDelete={onDelete}
              canEdit={canEdit}
              canDelete={canDelete}
            />
          ))}
        </div>
      )}
    </div>
  )
}

export function DepartmentTree({
  nodes,
  onEdit,
  onDelete,
  canEdit,
  canDelete,
}: DepartmentTreeProps) {
  return (
    <div className="flex flex-col gap-1">
      {nodes.map((node) => (
        <DepartmentRow
          key={node.id}
          node={node}
          onEdit={onEdit}
          onDelete={onDelete}
          canEdit={canEdit}
          canDelete={canDelete}
        />
      ))}
    </div>
  )
}
