import { expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"
import { randomEmail, randomPassword } from "./utils/random"
import { logInUser } from "./utils/user"

test.describe("RBAC 系统管理（§9.3 / AC-FE-03/04）", () => {
  test("superuser 登录可见系统管理菜单并可完成角色创建流程", async ({
    page,
  }) => {
    await logInUser(page, firstSuperuser, firstSuperuserPassword)
    // 侧边栏出现「系统管理」目录与 4 个子菜单
    await expect(page.getByText("系统管理")).toBeVisible()
    await expect(page.getByRole("link", { name: "角色管理" })).toBeVisible()
    await expect(page.getByRole("link", { name: "权限管理" })).toBeVisible()
    await expect(page.getByRole("link", { name: "部门管理" })).toBeVisible()
    await expect(page.getByRole("link", { name: "用户授权" })).toBeVisible()

    // 角色页：新建角色
    await page.getByRole("link", { name: "角色管理" }).click()
    await expect(page.getByRole("heading", { name: "Roles" })).toBeVisible()
    await page.getByRole("button", { name: "New role" }).click()
    await page.getByLabel("Code").fill(`e2e-role-${Date.now()}`)
    await page.getByLabel("Name").fill("E2E 角色")
    await page.getByRole("button", { name: "Create" }).click()
    await expect(page.getByText("E2E 角色")).toBeVisible()
  })

  test("普通用户无系统管理菜单且直链被重定向", async ({ page }) => {
    const email = randomEmail()
    const password = randomPassword()
    // 注册新用户（后端自动绑定 user 角色）
    await page.goto("/signup")
    await page.getByPlaceholder("User").fill(email)
    await page.getByPlaceholder("user@example.com").fill(email)
    await page.getByPlaceholder("Password").fill(password)
    await page.getByPlaceholder("Confirm Password").fill(password)
    await page.getByRole("button", { name: "Sign Up" }).click()
    await page.waitForURL("/login")

    await logInUser(page, email, password)
    await expect(page.getByText("系统管理")).not.toBeVisible()

    // 直链访问 RBAC 页面 → 重定向到首页
    await page.goto("/rbac/roles")
    await expect(page).not.toHaveURL(/\/rbac\/roles/)
    await expect(page).toHaveURL(/\/$/)
  })
})
