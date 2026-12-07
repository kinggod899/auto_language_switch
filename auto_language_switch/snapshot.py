"""原始设置快照的读写。

快照明文存放在 plugin_data/auto_language_switch/snapshot.yml（全局一份，不按实例拆分），
与主程序 config/ 目录完全隔离。供「恢复游戏画质 (>= 1.5.0)」在结束时读取还原。
"""

from __future__ import annotations

from pathlib import Path

from one_dragon.base.config.yaml_operator import YamlOperator

FILE_NAME: str = 'snapshot.yml'


class SnapshotConfig(YamlOperator):
    """保存第一次改动前游戏里的原始语言、画质与字体。"""

    def __init__(self, data_dir: Path) -> None:
        path = Path(data_dir) / FILE_NAME
        path.parent.mkdir(parents=True, exist_ok=True)
        YamlOperator.__init__(self, str(path))

    @property
    def original_language(self) -> str:
        """记录的原始游戏语言，空串表示还没记录。"""
        return self.get('original_language', '')

    @original_language.setter
    def original_language(self, value: str) -> None:
        self.update('original_language', value)

    @property
    def original_fps(self) -> str:
        """记录的原始帧率，空串表示还没记录。"""
        return self.get('original_fps', '')

    @original_fps.setter
    def original_fps(self, value: str) -> None:
        self.update('original_fps', value)

    @property
    def original_render_scale(self) -> str:
        """记录的原始渲染精度。"""
        return self.get('original_render_scale', '')

    @original_render_scale.setter
    def original_render_scale(self, value: str) -> None:
        self.update('original_render_scale', value)

    @property
    def original_antialias(self) -> str:
        """记录的原始抗锯齿。"""
        return self.get('original_antialias', '')

    @original_antialias.setter
    def original_antialias(self, value: str) -> None:
        self.update('original_antialias', value)

    @property
    def original_font(self) -> str:
        """记录的原始字体，空串表示还没记录。"""
        return self.get('original_font', '')

    @original_font.setter
    def original_font(self, value: str) -> None:
        self.update('original_font', value)

    @property
    def snapshot_date(self) -> str:
        """记录日期（YYYY-MM-DD），只在设置页展示。"""
        return self.get('snapshot_date', '')

    @snapshot_date.setter
    def snapshot_date(self, value: str) -> None:
        self.update('snapshot_date', value)

    @property
    def has_snapshot(self) -> bool:
        """是否已经记录过原始设置（画质或语言任一非空）。"""
        return self.original_fps != '' or self.original_language != ''

    def clear(self) -> None:
        """清空快照，让下一次运行重新记录。"""
        self.update('original_fps', '')
        self.update('original_render_scale', '')
        self.update('original_antialias', '')
        self.update('original_font', '')
        self.update('original_language', '')
        self.update('snapshot_date', '')
