import { type QueryClient, useQuery } from "@tanstack/react-query"

import { RbacService } from "@/client"

export const meQueryKey = ["rbac", "me"] as const

export const meQueryOptions = () => ({
  queryKey: meQueryKey,
  queryFn: async () => (await RbacService.readMe()).data,
})

export const invalidateMe = (queryClient: QueryClient) =>
  queryClient.invalidateQueries({ queryKey: meQueryKey })

export function usePermissions() {
  const { data, refetch } = useQuery(meQueryOptions())
  const isSuperuser = data?.user.is_superuser ?? false

  const hasPermission = (code: string | string[]) => {
    if (isSuperuser) {
      return true
    }
    const codes = Array.isArray(code) ? code : [code]
    const permissions = data?.permissions ?? []
    return codes.some((c) => permissions.includes(c))
  }

  return {
    user: data?.user,
    roles: data?.roles,
    permissions: data?.permissions,
    menus: data?.menus,
    hasPermission,
    isSuperuser,
    refetch,
  }
}
