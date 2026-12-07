"""自动简繁切换插件。

加载时自动在内存中为一条龙本体 EnterGame 挂载繁体中文登录与大世界识别补丁
（不改动主程序磁盘源码文件），使游戏处于繁體中文界面启动时也能顺利进入大世界并
切换为简体中文执行后续一条龙流程。
"""

from one_dragon.utils.log_utils import log

try:
    from .login_patch import apply_login_patch

    apply_login_patch()
except Exception:  # noqa: BLE001
    log.warning('自动简繁切换：繁体登录识别补丁挂载失败，登录阶段将回退原版逻辑', exc_info=True)
