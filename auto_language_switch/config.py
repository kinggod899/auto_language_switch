"""自动简繁切换插件的配置。

保存目标游戏语言与目标画质档位。原始设置快照存放在 plugin_data/auto_language_switch/snapshot.yml。
"""

from one_dragon.base.operation.application.application_config import ApplicationConfig

from . import const


class AutoLanguageSwitchConfig(ApplicationConfig):

    def __init__(self, instance_idx: int, group_id: str) -> None:
        ApplicationConfig.__init__(
            self,
            app_id=const.APP_ID,
            instance_idx=instance_idx,
            group_id=group_id,
        )

    @property
    def target_language(self) -> str:
        """目标游戏语言，默认切到简体中文；空串表示不切换。"""
        val = self.get('target_language', '简体中文')
        if val == '繁体中文':
            return '繁體中文'
        if val == '簡體中文':
            return '简体中文'
        return val

    @target_language.setter
    def target_language(self, new_value: str) -> None:
        self.update('target_language', new_value)

    @property
    def target_fps(self) -> str:
        """目标帧率，取值必须和游戏下拉框文字一致。"""
        return self.get('target_fps', '30')

    @target_fps.setter
    def target_fps(self, new_value: str) -> None:
        self.update('target_fps', new_value)

    @property
    def target_render_scale(self) -> str:
        """目标渲染精度。"""
        return self.get('target_render_scale', '0.8')

    @target_render_scale.setter
    def target_render_scale(self, new_value: str) -> None:
        self.update('target_render_scale', new_value)

    @property
    def target_antialias(self) -> str:
        """目标抗锯齿。"""
        return self.get('target_antialias', '关闭')

    @target_antialias.setter
    def target_antialias(self, new_value: str) -> None:
        self.update('target_antialias', new_value)

    @property
    def target_font(self) -> str:
        """「其他」页的目标字体，取值必须和游戏下拉框文字一致。"""
        return self.get('target_font', '全局细体')

    @target_font.setter
    def target_font(self, new_value: str) -> None:
        self.update('target_font', new_value)
