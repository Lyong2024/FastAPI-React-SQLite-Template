import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"

const DATA_SCOPE_OPTIONS = [
  { value: "ALL", label: "All data" },
  { value: "DEPT_AND_BELOW", label: "Department and below" },
  { value: "DEPT", label: "Department" },
  { value: "SELF", label: "Self only" },
  { value: "CUSTOM", label: "Custom departments" },
] as const

interface DataScopeSelectProps {
  value?: string | null
  onChange: (value: string) => void
  disabled?: boolean
}

export function DataScopeSelect({
  value,
  onChange,
  disabled,
}: DataScopeSelectProps) {
  return (
    <Select
      value={value ?? undefined}
      onValueChange={onChange}
      disabled={disabled}
    >
      <SelectTrigger className="w-full">
        <SelectValue placeholder="Select data scope" />
      </SelectTrigger>
      <SelectContent>
        {DATA_SCOPE_OPTIONS.map((option) => (
          <SelectItem key={option.value} value={option.value}>
            {option.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

export default DataScopeSelect
