"""通用响应 DTO。

对应规划文档 §6.1/§8.2：`Message` 结构与模板原样一致（`{"message": str}`），
供删除成功、密码修改成功、登出成功等端点复用。
"""

from pydantic import BaseModel


class Message(BaseModel):
    message: str
