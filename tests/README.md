# 项目级功能测试（Root-Level Functional Tests）

本目录是仓库根级的**功能测试**套件，按特性（feature）组织，验证"整个系统作为一个产品"是否工作：

| 特性 | 目录 | 覆盖内容 |
| --- | --- | --- |
| `backend` | `tests/backend/features/` | 以真实 FastAPI 应用（TestClient + 临时 SQLite）验证：认证与令牌撤销、RBAC 角色/权限树/部门/用户角色、防提权、Items 数据范围、模板兼容契约（错误文案、OpenAPI operationId、健康检查） |
| `frontend` | `tests/frontend/features/` | 验证 `bun run build` 产物、FastAPI 同源托管 SPA 深链（`/rbac/*`）、生成客户端契约（RBAC 服务、PUT 动词）、生产 bundle 不固化绝对 API 源 |
| `deploy` | `tests/deploy/features/` | 验证部署配置：`.env.example` 与 `Settings` 默认值（`sqlite:///./database/app.db`）、`backend/deploy/compose*.yml`、`Dockerfile` / `Dockerfile.dockerignore`、脚本、仓库布局与开源元数据文件、文档链接 |

> 与 `backend/tests` 的区别：`backend/tests` 是实现级的单元/集成测试（service/repository/API 细节、覆盖率门禁）；本目录的测试是**特性级验收**——按用户旅程与可交付契约断言，不依赖内部实现细节。

## 运行

```bash
# 仓库根目录；全部特性
python tests/run.py

# 指定特性（可多个）
python tests/run.py backend
python tests/run.py frontend deploy

# 列出特性
python tests/run.py --list

# 透传 pytest 参数（`--` 之后）
python tests/run.py backend -- -k rbac -x

# 或直接调用 pytest（复用 backend 的 venv）
uv run --project backend pytest tests/backend -q
```

- 测试使用 `uv run --project backend` 复用 `backend` 的 Python 环境（pytest / httpx / pyyaml 等），**无需**在根目录另建虚拟环境。
- `frontend` 特性会自动执行一次 `bun run build`（未安装 Bun 时自动 skip）。
- 后端功能测试在**临时 SQLite 库**上执行迁移与种子，不会触碰 `backend/database/app.db`；也不会发送真实邮件。

## 代码变更 ⇄ 测试同步规则（必须遵守）

**任何功能/行为变更都必须同步更新本目录对应特性的测试**，与代码改动在同一个提交中交付：

| 变更位置 | 必须同步的测试 |
| --- | --- |
| 后端 API（路由、守卫、错误文案、响应字段） | `tests/backend/features/` 对应文件 + `backend/tests/` |
| RBAC 规则（权限码、内置角色矩阵、数据范围、继承） | `tests/backend/features/test_rbac_*.py`、`test_items_data_scope.py` |
| 前端构建/路由/客户端生成 | `tests/frontend/features/`（并重新 `bun run build`） |
| `backend/deploy/**`、`backend/Dockerfile*`、`backend/.env.example`、`backend/scripts/**` | `tests/deploy/features/` |
| 仓库布局 / 开源元数据文件（README、LICENSE、CLAUDE.md、AGENTS.md 等） | `tests/deploy/features/test_repo_layout.py` |

完成定义（DoD）包含：`python tests/run.py all` 全绿 + `backend` 自身质量门禁（见 `AGENTS.md`）。
