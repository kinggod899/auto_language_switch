"""自动简繁切换插件的应用工厂。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from one_dragon.base.operation.application.application_config import ApplicationConfig
from one_dragon.base.operation.application.application_factory import ApplicationFactory
from one_dragon.base.operation.application_base import Application
from one_dragon.utils.log_utils import log

from . import const
from .app import AutoLanguageSwitchApp
from .config import AutoLanguageSwitchConfig
from .login_patch import apply_login_patch

if TYPE_CHECKING:
    from one_dragon.base.operation.application.application_run_record import (
        AppRunRecord,
    )
    from zzz_od.context.zzz_context import ZContext


def _try_apply_login_patch() -> None:
    """挂载繁体登录与大世界识别补丁；异常只记日志，不阻止插件注册。"""
    try:
        apply_login_patch()
    except Exception:  # noqa: BLE001
        log.warning('自动简繁切换：繁体登录识别补丁挂载失败，登录阶段将回退原版逻辑', exc_info=True)


class AutoLanguageSwitchFactory(ApplicationFactory):

    def __init__(self, ctx: ZContext) -> None:
        ApplicationFactory.__init__(self, const)
        self.ctx: ZContext = ctx
        _try_apply_login_patch()

    def create_application(self, instance_idx: int, group_id: str) -> Application:
        return AutoLanguageSwitchApp(self.ctx)

    def create_config(self, instance_idx: int, group_id: str) -> ApplicationConfig:
        return AutoLanguageSwitchConfig(instance_idx=instance_idx, group_id=group_id)

    def create_run_record(self, instance_idx: int) -> AppRunRecord | None:
        """不创建每日运行记录，一条龙每次运行都会执行本应用。"""
        return None
