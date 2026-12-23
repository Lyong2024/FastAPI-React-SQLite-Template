import type { PermissionNode } from "@/client"
import { Badge } from "@/components/ui/badge"
import { Checkbox } from "@/components/ui/checkbox"

export function collectSubtreeIds(node: PermissionNode): string[] {
  return [
    node.id,
    ...(node.children ?? []).flatMap((child) => collectSubtreeIds(child)),
  ]
}

interface PermissionTreeCheckboxProps {
  node: PermissionNode
  checkedIds: ReadonlySet<string>
  onToggle: (nodeId: string, checked: boolean) => void
  disabled?: boolean
  depth?: number
  inheritedCodes?: ReadonlySet<string>
}

export function PermissionTreeCheckbox({
  node,
  checkedIds,
  onToggle,
  disabled,
  depth = 0,
  inheritedCodes,
}: PermissionTreeCheckboxProps) {
  const subtreeIds = collectSubtreeIds(node)
  const checkedCount = subtreeIds.filter((id) => checkedIds.has(id)).length
  const checked = checkedCount === subtreeIds.length
  const indeterminate = checkedCount > 0 && !checked
  const isInherited = inheritedCodes?.has(node.code) ?? false

  return (
    <div className="flex flex-col gap-1.5">
      <div
        className="flex items-center gap-2"
        style={{ paddingLeft: `${depth * 20}px` }}
      >
        <Checkbox
          checked={indeterminate ? "indeterminate" : checked}
          disabled={disabled}
          onCheckedChange={(value) => onToggle(node.id, value === true)}
        />
        <span className="text-sm font-medium">{node.name}</span>
        <span className="text-xs text-muted-foreground">{node.code}</span>
        {isInherited && (
          <Badge variant="outline" className="text-xs">
            inherited
          </Badge>
        )}
      </div>
      {(node.children ?? []).map((child) => (
        <PermissionTreeCheckbox
          key={child.id}
          node={child}
          checkedIds={checkedIds}
          onToggle={onToggle}
          disabled={disabled}
          depth={depth + 1}
          inheritedCodes={inheritedCodes}
        />
      ))}
    </div>
  )
}

export default PermissionTreeCheckbox
