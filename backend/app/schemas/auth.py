"""认证相关 DTO。

对应规划文档 §5.1/§6.1/§8.2：
- `Token` 响应体保持 `{access_token, token_type: "bearer"}`（新增 claims 在 JWT 内部，不影响响应）。
- `TokenPayload` 保持模板原字段 `sub: str | None = None`，并按 §5.1 扩展
  `exp/jti/ver`（全部可空，缺省兼容旧 token 解析；`ver` 缺省视为 0）。
- `NewPassword` 沿用模板密码长度规则（8..128）。
"""

from pydantic import BaseModel, Field


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenPayload(BaseModel):
    sub: str | None = None
    exp: int | None = None
    jti: str | None = None
    ver: int | None = None


class NewPassword(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)
