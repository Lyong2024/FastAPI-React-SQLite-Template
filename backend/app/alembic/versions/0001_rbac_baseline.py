"""RBAC 基线：8 张表的可移植 DDL（规划文档 §4.2 / D-12）。

手写审核版：不用方言专属类型/ENUM；Uuid 用通用 sa.Uuid
（PG→原生 UUID，SQLite/MySQL→CHAR(32)）；索引/FK/PK 命名与
`persistence/sql/tables.py` 的 naming_convention 完全一致。

Revision ID: 0001_rbac_baseline
Revises:
Create Date: 2026-12-20

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "0001_rbac_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    # 1. department（自引用树，物化路径）
    op.create_table(
        "department",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("path", sa.String(length=512), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_department"),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["department.id"],
            name="fk_department_parent_id_department",
            ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_department_code", "department", ["code"], unique=True)
    op.create_index("ix_department_path", "department", ["path"])
    op.create_index("ix_department_parent_id", "department", ["parent_id"])

    # 2. role（单父链继承）
    op.create_table(
        "role",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("data_scope", sa.String(length=20), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("is_system", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_role"),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["role.id"],
            name="fk_role_parent_id_role",
            ondelete="SET NULL",
        ),
    )
    op.create_index("ix_role_code", "role", ["code"], unique=True)
    op.create_index("ix_role_parent_id", "role", ["parent_id"])

    # 3. permission（权限目录/菜单/按钮树）
    op.create_table(
        "permission",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("path", sa.String(length=255), nullable=True),
        sa.Column("component", sa.String(length=255), nullable=True),
        sa.Column("icon", sa.String(length=100), nullable=True),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("is_visible", sa.Boolean(), nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_permission"),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["permission.id"],
            name="fk_permission_parent_id_permission",
            ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_permission_code", "permission", ["code"], unique=True)
    op.create_index("ix_permission_parent_id", "permission", ["parent_id"])

    # 4. user（模板原表 + department_id/token_version）
    op.create_table(
        "user",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_superuser", sa.Boolean(), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=True),
        sa.Column("department_id", sa.Uuid(), nullable=True),
        sa.Column("token_version", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_user"),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["department.id"],
            name="fk_user_department_id_department",
            ondelete="SET NULL",
        ),
    )
    op.create_index("ix_user_email", "user", ["email"], unique=True)
    op.create_index("ix_user_department_id", "user", ["department_id"])

    # 5. user_role（复合主键；用户/角色删除级联）
    op.create_table(
        "user_role",
        sa.Column(
            "user_id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("user_id", "role_id", name="pk_user_role"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user.id"],
            name="fk_user_role_user_id_user",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["role.id"],
            name="fk_user_role_role_id_role",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_user_role_role_id", "user_role", ["role_id"])

    # 6. role_permission（复合主键；权限删除级联）
    op.create_table(
        "role_permission",
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("permission_id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint(
            "role_id", "permission_id", name="pk_role_permission"
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["role.id"],
            name="fk_role_permission_role_id_role",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["permission_id"],
            ["permission.id"],
            name="fk_role_permission_permission_id_permission",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_role_permission_permission_id", "role_permission", ["permission_id"]
    )

    # 7. role_department（复合主键；CUSTOM 数据范围）
    op.create_table(
        "role_department",
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint(
            "role_id", "department_id", name="pk_role_department"
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["role.id"],
            name="fk_role_department_role_id_role",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["department.id"],
            name="fk_role_department_department_id_department",
            ondelete="CASCADE",
        ),
    )

    # 8. item（模板原表 + department_id 数据范围列）
    op.create_table(
        "item",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_item"),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["user.id"],
            name="fk_item_owner_id_user",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["department.id"],
            name="fk_item_department_id_department",
            ondelete="SET NULL",
        ),
    )
    op.create_index("ix_item_owner_id", "item", ["owner_id"])
    op.create_index("ix_item_department_id", "item", ["department_id"])


def downgrade():
    # 与 upgrade 对称：按依赖逆序删除
    op.drop_index("ix_item_department_id", table_name="item")
    op.drop_index("ix_item_owner_id", table_name="item")
    op.drop_table("item")
    op.drop_table("role_department")
    op.drop_index(
        "ix_role_permission_permission_id", table_name="role_permission"
    )
    op.drop_table("role_permission")
    op.drop_index("ix_user_role_role_id", table_name="user_role")
    op.drop_table("user_role")
    op.drop_index("ix_user_department_id", table_name="user")
    op.drop_index("ix_user_email", table_name="user")
    op.drop_table("user")
    op.drop_index("ix_permission_parent_id", table_name="permission")
    op.drop_index("ix_permission_code", table_name="permission")
    op.drop_table("permission")
    op.drop_index("ix_role_parent_id", table_name="role")
    op.drop_index("ix_role_code", table_name="role")
    op.drop_table("role")
    op.drop_index("ix_department_parent_id", table_name="department")
    op.drop_index("ix_department_path", table_name="department")
    op.drop_index("ix_department_code", table_name="department")
    op.drop_table("department")