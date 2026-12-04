"""生活三件套模块服务器装配(博客/日程/记账)

- 装配模式与既有模块一致: 先定义子应用并挂载, controller 自行 import
  module_app 挂载路由(本文件只触发导入, 不引用 controller 符号, 避免循环导入)
"""

from common.config.server import app
from common.utils.fastapi_ex.exceptions import BizFastAPI

module_app = BizFastAPI()

app.mount("/life", module_app)

# 触发 controller 挂载(必须在 module_app 定义之后导入)
from module_life.controller import blog, schedule, account, baby_name, group  # noqa: F401, E402 (自挂载)
