# FastAPI-Template（RBAC 权限系统版）

[English](README.md) | 简体中文

在 [full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template) 基础上扩展的全栈脚手架：内置完整的 **RBAC 权限系统**（角色 / 权限 / 部门 / 数据范围 / 角色继承 / 前端权限树）与**可插拔持久化层**（默认 SQLite，可选 PostgreSQL / MySQL / Redis）。

## 特性

- **RBAC 权限系统** — 27 条系统权限码（`resource:action`）、内置角色（`super_admin` / `admin` / `user`）、角色层级继承（单父链 + 防环）、数据范围（`ALL` / `DEPT_AND_BELOW` / `DEPT` / `SELF` / `CUSTOM`）、动态菜单、路由级与按钮级鉴权。
- **可插拔持久化** — `PersistenceProvider` SPI 按 URL scheme 路由；SQLite / PostgreSQL / MySQL 共用 SQLAlchemy 内核，Redis 为独立 KV Provider。新增数据库 = 新增一个 Provider 类（或经 `DB_PROVIDER_PLUGINS` 加载第三方插件）。
- **可选安全设施** — Redis 提供权限缓存、JWT 登出黑名单、登录限流；未配置时自动降级，不阻塞主流程。
- **可撤销 JWT** — 令牌含 `jti` / `ver`；改密 / 停用 / 删除即全局失效。
- **前端** — React 19 + TypeScript + Vite + TanStack Router/Query + Tailwind CSS 4 + shadcn/ui，构建产物由 FastAPI 同源托管（深链安全）。
- **以 backend 为主体的目录结构** — 后端代码、环境文件、脚本与部署（Docker Compose / Dockerfile）全部位于 `backend/` 下；仓库根保持精简，并承载跨栈的功能测试 `tests/`。
- **质量门禁** — pytest 测试套件（后端实现级测试 + 根级功能测试）、覆盖率 ≥ 90%、ruff、mypy（strict）、`ty`、import-linter 架构契约、Biome、TypeScript、Playwright E2E。

## 技术栈

- ⚡ [FastAPI](https://fastapi.tiangolo.com)（Python ≥ 3.14），搭配 [SQLModel](https://sqlmodel.tiangolo.com)、[Pydantic v2](https://docs.pydantic.dev)、[Alembic](https://alembic.sqlalchemy.org)、[PyJWT](https://pyjwt.readthedocs.io)、[pwdlib](https://pwdlib.org)（Argon2 + Bcrypt）、[Sentry](https://sentry.io)、[emails](https://emails.readthedocs.io) + Jinja2 邮件模板。
- 🚀 [React](https://react.dev) 19 + [TypeScript](https://www.typescriptlang.org) + [Vite](https://vitejs.dev) + [TanStack Router](https://tanstack.com/router) + [TanStack Query](https://tanstack.com/query) + [Tailwind CSS](https://tailwindcss.com) + [shadcn/ui](https://ui.shadcn.com)；API 客户端由 OpenAPI 自动生成（[@hey-api/openapi-ts](https://heyapi.dev)）。
- 🧪 [Pytest](https://pytest.org) + [Playwright](https://playwright.dev)。
- 🐋 [Docker Compose](https://www.docker.com)，[Traefik](https://traefik.io) 反向代理 + 自动 HTTPS。
- 📬 [Mailpit](https://mailpit.axllent.org) 本地邮件测试。

## 快速开始（默认 SQLite，零外部依赖）

```bash
# 1) 后端（Windows / Linux / macOS 通用）—— 在 backend/ 目录执行
cd backend
cp .env.example .env               # 本地配置（已 gitignore）；部署前务必修改密钥
uv sync                            # 仅 SQLite；可选 --extra postgres / mysql / redis / all
uv run bash scripts/prestart.sh    # alembic upgrade head + 幂等种子（27 权限 + 3 内置角色 + 超管）
uv run fastapi dev                 # http://localhost:8000（Swagger 见 /docs）

# 2) 前端（构建产物由 FastAPI 同源托管；/rbac/* 深链可用）
cd ../frontend
bun install
bun run build                      # → backend/app/frontend

# 3) 登录
#    admin@example.com / changethis（backend/.env 的 FIRST_SUPERUSER*，部署前必须修改）
```

- 默认数据库文件：`backend/database/app.db`（`DATABASE_URL=sqlite:///./database/app.db`，相对 `backend/` 目录）。
- 前端开发态（热更新）：`bun run dev`（Vite dev server :5173，经 CORS 直连后端，见 `frontend/.env`）。

## 多数据库切换

| 数据库 | `DATABASE_URL` | 安装 |
| --- | --- | --- |
| SQLite（默认） | `sqlite:///./database/app.db` | 无需额外依赖 |
| PostgreSQL | `postgresql://user:pass@host:5432/app`（或 `postgres://` 别名） | `uv sync --extra postgres` |
| MySQL / MariaDB | `mysql://user:pass@host:3306/app`（自动规范化为 `mysql+pymysql://`，utf8mb4） | `uv sync --extra mysql` |
| Redis（可选加速/安全设施） | `REDIS_URL=redis://host:6379/0`（不配置自动降级） | `uv sync --extra redis` |

完整配置参考：[`backend/.env.example`](backend/.env.example)。

## RBAC 能力

- **权限码** — 27 条系统权限（1 目录 + 4 菜单 + 22 按钮码），`/rbac/permissions` 管理。
- **内置角色** — `super_admin`（ALL）/ `admin`（DEPT_AND_BELOW）/ `user`（SELF，新用户默认）。
- **角色层级** — 单父链继承 + 防环校验。
- **数据范围** — ALL / DEPT_AND_BELOW / DEPT / SELF / CUSTOM，作用于列表查询。
- **端点** — `/api/v1/roles`、`/permissions`、`/departments`、`/rbac/me`（菜单 + 权限）、`/users/{id}/roles`。
- **前端页面** — `/rbac/roles`、`/rbac/permissions`、`/rbac/departments`、`/rbac/user-roles`，动态侧边栏与按钮级鉴权。

## 测试与质量门禁

### 根级功能测试（`tests/`）

面向整个系统的特性级验收 —— 在仓库根目录运行：

```bash
python tests/run.py                  # 全部特性：backend + frontend + deploy
python tests/run.py backend          # 认证 / RBAC / 数据范围 / 兼容性契约（真实 FastAPI 应用）
python tests/run.py frontend         # SPA 构建产物、深链托管、生成客户端契约
python tests/run.py deploy           # 环境变量样例、Compose、Dockerfile、脚本、仓库布局与文档链接
python tests/run.py --list           # 列出可用特性
```

特性矩阵与**「代码变更 ⇄ 测试同步」规则**见 [`tests/README.md`](tests/README.md)：功能行为变更必须在同一提交中更新对应的特性测试。

### 后端实现级测试与门禁（在 `backend/` 执行）

```bash
uv run pytest tests/                                      # 单元 + 集成；多库/Redis 用例无服务时自动 skip
uv run ruff check app tests && uv run ruff format app tests --check
uv run mypy app tests
uv run lint-imports                                       # 7 条架构契约（设计文档 AC-DB-07）
uv run coverage run -m pytest tests -q && uv run coverage report   # 总覆盖率 ≥ 90%
```

### 前端（在 `frontend/` 执行）

```bash
bun run lint && bun run build                             # Biome + tsc + vite 零错误
bunx playwright test                                      # E2E（需要 Docker Compose 栈或 PLAYWRIGHT_BASE_URL）
```

后端 API 变更后重新生成客户端：`bash backend/scripts/generate-client.sh`。

> 说明：部分机器上后端全量 `pytest tests/` 可能中途停滞（模块级 `TestClient` runtime 间的 SQLite WAL 竞争），按目录分批运行（`uv run pytest tests/services tests/persistence tests/api ...`）更稳定。

## 部署

全部部署资产位于 [`backend/deploy/`](backend/deploy/)（详见 [`backend/deploy/README.md`](backend/deploy/README.md)）。

### Docker Compose（自托管）

```bash
cp backend/.env.example backend/.env    # 然后修改 SECRET_KEY / FIRST_SUPERUSER* / POSTGRES_PASSWORD
cd backend/deploy
docker compose --env-file ../.env up -d            # 默认：SQLite 数据卷，无外部服务
# 可选 profile：
docker compose --env-file ../.env --profile postgres up -d
docker compose --env-file ../.env --profile redis up -d
docker compose --env-file ../.env --profile mailpit up -d
```

### 生产（Traefik + Let's Encrypt）

```bash
cd backend/deploy
DOMAIN=example.com docker compose --env-file ../.env -f compose.yml -f compose.deploy.yml up -d
```

### Docker 构建说明

- 构建上下文 = 仓库根目录（compose 中 `build.context: ../..`），Dockerfile = `backend/Dockerfile`。
- `.dockerignore` 采用 Dockerfile 作用域写法：`backend/Dockerfile.dockerignore`（BuildKit 会读取 Dockerfile 同名的 `.dockerignore`），因此仓库根目录不放置任何部署文件。

## 项目结构

```
.
├── backend/                       # 主体应用目录
│   ├── app/                       # FastAPI 应用（Python 3.14）
│   │   ├── api/                   # 路由 + 依赖注入（不直接访问 DB）
│   │   ├── services/              # 业务逻辑（不直接访问 DB）
│   │   ├── domain/                # 纯领域模型：权限、角色、数据范围
│   │   ├── repositories/          # 端口接口 + SQL 实现
│   │   ├── persistence/           # Provider SPI：sqlite / postgresql / mysql / kv
│   │   ├── cache/                 # 可选 Redis 设施（权限缓存、黑名单、限流）
│   │   ├── core/                  # 配置、安全、异常
│   │   ├── schemas/               # API DTO
│   │   ├── alembic/               # 数据库迁移
│   │   └── frontend/              # 前端构建产物（生成物）
│   ├── tests/                     # 后端实现级测试（单元 / 集成）
│   ├── scripts/                   # prestart / test / lint / format / generate-client
│   ├── deploy/                    # 部署：compose*.yml + scripts/docker-e2e.sh + README
│   ├── database/                  # 默认 SQLite 数据目录（app.db 已 gitignore）
│   ├── Dockerfile                 # 多阶段构建（上下文 = 仓库根）
│   ├── Dockerfile.dockerignore    # Dockerfile 专属忽略文件（BuildKit）
│   ├── .env.example               # 配置模板（复制为 backend/.env）
│   ├── pyproject.toml / uv.lock   # 独立 uv 项目
│   └── alembic.ini
├── frontend/                      # 自包含 Bun 工程：React SPA（Vite 构建 → backend/app/frontend）
│   ├── src/client/                # 自动生成的 OpenAPI 客户端（勿手改）
│   ├── src/routes/                # 文件路由（TanStack Router）
│   ├── tests/                     # Playwright E2E
│   ├── packages/react-email/      # React Email 邮件模板源码（workspace 包）
│   ├── package.json / bun.lock    # 前端自己的 Bun workspace 清单与锁文件
│   ├── .env                       # 开发态 API 目标（bun run dev）
│   └── .env.production            # 同源构建（VITE_API_URL 留空）
├── tests/                         # 根级功能测试（backend / frontend / deploy）
│   ├── run.py                     # 特性运行器：python tests/run.py [backend|frontend|deploy|all]
│   ├── backend/features/          # 认证、RBAC 角色/权限/部门/用户角色、Items、兼容性
│   ├── frontend/features/         # SPA 托管与生成客户端契约
│   └── deploy/features/           # 环境变量 / Compose / Dockerfile / 布局与文档契约
├── README.md / README.zh-CN.md    # 中英文文档
├── CLAUDE.md / AGENTS.md          # AI 代理协作指南
├── CONTRIBUTING.md / SECURITY.md / LICENSE (MIT)
```

## 贡献

见 [`CONTRIBUTING.md`](CONTRIBUTING.md)。安全问题见 [`SECURITY.md`](SECURITY.md)。

## 许可证

基于 MIT 许可证发布 —— 见 [`LICENSE`](LICENSE)。

基于 [full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template)（MIT License），© Sebastián Ramírez 及其贡献者。
