import { useQuery } from "@tanstack/react-query"
import { useState } from "react"

import { type DepartmentNode, DepartmentsService } from "@/client"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"

interface DepartmentTreeSelectProps {
  tree?: DepartmentNode[]
  value: string[]
  onChange: (ids: string[]) => void
  disabled?: boolean
  open?: boolean
  onOpenChange?: (open: boolean) => void
}

function CheckRow({
  node,
  checkedIds,
  onToggle,
  depth = 0,
}: {
  node: DepartmentNode
  checkedIds: ReadonlySet<string>
  onToggle: (id: string, checked: boolean) => void
  depth?: number
}) {
  return (
    <div className="flex flex-col gap-1">
      <div
        className="flex items-center gap-2"
        style={{ paddingLeft: `${depth * 20}px` }}
      >
        <Checkbox
          checked={checkedIds.has(node.id)}
          onCheckedChange={(v) => onToggle(node.id, v === true)}
        />
        <span className="text-sm">
          {node.name}
          <span className="ml-1 font-mono text-xs text-muted-foreground">
            {node.code}
          </span>
        </span>
      </div>
      {(node.children ?? []).map((child) => (
        <CheckRow
          key={child.id}
          node={child}
          checkedIds={checkedIds}
          onToggle={onToggle}
          depth={depth + 1}
        />
      ))}
    </div>
  )
}

export function DepartmentTreeSelect({
  tree,
  value,
  onChange,
  disabled,
  open: controlledOpen,
  onOpenChange: controlledOnOpenChange,
}: DepartmentTreeSelectProps) {
  const [draft, setDraft] = useState<ReadonlySet<string>>(new Set(value))
  const [internalOpen, setInternalOpen] = useState(false)
  const open = controlledOpen ?? internalOpen
  const setOpen = controlledOnOpenChange ?? setInternalOpen

  const treeQuery = useQuery({
    queryKey: ["department-tree"],
    queryFn: async () => (await DepartmentsService.readDepartmentTree()).data,
    enabled: tree === undefined,
  })
  const nodes = tree ?? treeQuery.data?.data ?? []

  const openDialog = () => {
    setDraft(new Set(value))
    setOpen(true)
  }

  const toggle = (id: string, checked: boolean) => {
    const next = new Set(draft)
    if (checked) {
      next.add(id)
    } else {
      next.delete(id)
    }
    setDraft(next)
  }

  const selectedNames = nodes
    .flatMap((n) => [n, ...(n.children ?? [])])
    .filter((n) => value.includes(n.id))
    .map((n) => n.name)

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button
          type="button"
          variant="outline"
          className="w-full justify-start"
          disabled={disabled}
          onClick={openDialog}
        >
          {selectedNames.length
            ? selectedNames.join(", ")
            : "Select departments…"}
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>选择部门（CUSTOM 数据范围）</DialogTitle>
          <DialogDescription>
            勾选的部门集合将作为该角色的自定义数据范围（不含子部门，如需子树请显式勾选）。
          </DialogDescription>
        </DialogHeader>
        <div className="max-h-80 overflow-y-auto">
          {nodes.map((node) => (
            <CheckRow
              key={node.id}
              node={node}
              checkedIds={draft}
              onToggle={toggle}
            />
          ))}
        </div>
        <DialogFooter>
          <Button
            type="button"
            variant="outline"
            onClick={() => setOpen(false)}
          >
            Cancel
          </Button>
          <Button
            type="button"
            onClick={() => {
              onChange([...draft])
              setOpen(false)
            }}
          >
            OK
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export default DepartmentTreeSelect
