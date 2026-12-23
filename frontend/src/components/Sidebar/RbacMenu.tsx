import { Link as RouterLink, useRouterState } from "@tanstack/react-router"
import {
  Circle,
  KeyRound,
  type LucideIcon,
  Network,
  Settings,
  ShieldCheck,
  UserCog,
} from "lucide-react"

import type { MenuNode } from "@/client"
import {
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar"
import { usePermissions } from "@/hooks/usePermissions"

const iconMap: Record<string, LucideIcon> = {
  Settings,
  ShieldCheck,
  KeyRound,
  Network,
  UserCog,
}

function collectLeaves(nodes: MenuNode[]): MenuNode[] {
  return nodes.flatMap((node) =>
    node.children && node.children.length > 0
      ? collectLeaves(node.children)
      : [node],
  )
}

export function RbacMenu() {
  const { menus } = usePermissions()
  const { isMobile, setOpenMobile } = useSidebar()
  const router = useRouterState()
  const currentPath = router.location.pathname

  if (!menus || menus.length === 0) {
    return null
  }

  const leaves = collectLeaves(menus)

  const handleMenuClick = () => {
    if (isMobile) {
      setOpenMobile(false)
    }
  }

  return (
    <SidebarGroup>
      <SidebarGroupLabel>{menus[0].name ?? "System"}</SidebarGroupLabel>
      <SidebarGroupContent>
        <SidebarMenu>
          {leaves.map((item) => {
            const Icon = iconMap[item.icon ?? ""] ?? Circle
            const isActive = item.path ? currentPath === item.path : false

            return (
              <SidebarMenuItem key={item.code}>
                <SidebarMenuButton
                  tooltip={item.name}
                  isActive={isActive}
                  asChild
                >
                  <RouterLink to={item.path ?? "/"} onClick={handleMenuClick}>
                    <Icon />
                    <span>{item.name}</span>
                  </RouterLink>
                </SidebarMenuButton>
              </SidebarMenuItem>
            )
          })}
        </SidebarMenu>
      </SidebarGroupContent>
    </SidebarGroup>
  )
}

export default RbacMenu
