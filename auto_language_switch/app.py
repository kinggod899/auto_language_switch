"""自动简繁切换应用（包含「降低游戏画质」全部功能）。

执行链路：双语传送录像店 → 回到大世界 → 点左上「菜单」开暂停菜单 → 点底部「设置 / 設定」
→（若开启了语言切换）切到「语言 / 語言」页签 → 记录原始语言 → 切换目标游戏语言
→ 确认停在「画面 / 畫面」页签 → 记录原始档位 → 逐项改帧率 / 渲染精度 / 抗锯齿
→ 切到「其他」页签 → 记录原始字体 → 改字体选项 → 连点两次返回回到大世界。

原始设置快照保存在 plugin_data/auto_language_switch/snapshot.yml，供
「恢复游戏画质 (>= 1.5.0)」在结束时恢复。游戏内修改设置即时生效，无确认弹窗。
"""

from __future__ import annotations

import time
from datetime import datetime
from typing import TYPE_CHECKING

from one_dragon.base.operation.application import application_const
from one_dragon.base.operation.operation_edge import node_from
from one_dragon.base.operation.operation_node import operation_node
from one_dragon.base.operation.operation_round_result import OperationRoundResult
from one_dragon.utils import str_utils
from one_dragon.utils.log_utils import log
from zzz_od.application.zzz_application import ZApplication
from zzz_od.operation.back_to_normal_world import BackToNormalWorld

from . import const
from . import screen as lang_screen
from .config import AutoLanguageSwitchConfig
from .screen import GraphicsRow
from .snapshot import SnapshotConfig
from .transport import BilingualTransportToVideoStore

if TYPE_CHECKING:
    from numpy import ndarray
    from one_dragon.base.geometry.point import Point
    from one_dragon.base.geometry.rectangle import Rect
    from zzz_od.context.zzz_context import ZContext


class AutoLanguageSwitchApp(ZApplication):
    """在开局把游戏语言切到简体中文并压低画质、字体，同时记录原始设置快照。"""

    def __init__(self, ctx: ZContext) -> None:
        ZApplication.__init__(
            self,
            ctx=ctx,
            app_id=const.APP_ID,
            op_name=const.APP_NAME,
        )
        self.config: AutoLanguageSwitchConfig = self.ctx.run_context.get_config(
            app_id=const.APP_ID,
            instance_idx=self.ctx.current_instance_idx,
            group_id=application_const.DEFAULT_GROUP_ID,
        )
        self.snapshot: SnapshotConfig = SnapshotConfig(self.ctx.get_plugin_data_dir(const.APP_ID))

    # ─── 通用小工具 ────────────────────────────────────────

    def _click_point(self, point: Point, wait: float) -> None:
        """点一个固定坐标并等界面响应。"""
        self.ctx.controller.click(point, press_time=0.1, pc_alt=True)
        time.sleep(wait)

    @staticmethod
    def _match_any_keyword(text: str, keywords: tuple[str, ...], percent: float = 0.8) -> bool:
        """判断 OCR 文本是否匹配关键词集合中的任意一个。"""
        cleaned = text.replace(' ', '').strip()
        if not cleaned:
            return False
        for keyword in keywords:
            if keyword in cleaned:
                return True
            if str_utils.find_by_lcs(keyword, cleaned, percent=percent):
                return True
        return False

    def _find_keyword_center(
        self,
        screen: ndarray,
        rect: Rect,
        keywords: tuple[str, ...],
        percent: float = 0.8,
    ) -> Point | None:
        """在指定区域内 OCR 查找任意关键词，找到返回其中心坐标。"""
        matches = self.ctx.ocr_service.get_ocr_result_list(
            screen, rect=rect, crop_first=True,
        )
        for match in matches:
            if self._match_any_keyword(match.data, keywords, percent=percent):
                return match.center
        return None

    def _click_keywords(
        self,
        screen: ndarray,
        rect: Rect,
        keywords: tuple[str, ...],
        percent: float = 0.8,
    ) -> bool:
        """在指定区域内 OCR 找到关键字就点它，找不到返回 False。"""
        center = self._find_keyword_center(screen, rect, keywords, percent=percent)
        if center is None:
            return False
        self.ctx.controller.click(center, press_time=0.1, pc_alt=True)
        return True

    def _get_label_matches(self, screen: ndarray) -> list:
        """读取设置界面右侧标签列的所有 OCR 结果。"""
        return self.ctx.ocr_service.get_ocr_result_list(
            screen, rect=lang_screen.LABEL_COLUMN, crop_first=True,
        )

    def _has_panel_keyword(
        self,
        screen: ndarray,
        keywords: tuple[str, ...],
        percent: float = 0.8,
        label_matches: list | None = None,
    ) -> bool:
        """右侧标签列里是否有指定关键词，用来确认当前在哪个设置页签。"""
        matches = label_matches if label_matches is not None else self._get_label_matches(screen)
        for match in matches:
            if self._match_any_keyword(match.data, keywords, percent=percent):
                return True
        return False

    def _is_in_settings(self, screen: ndarray) -> bool:
        """判断当前是否已经进入设置界面。"""
        matches = self._get_label_matches(screen)
        return (
            self._has_panel_keyword(screen, lang_screen.RENDER_PANEL_KEYWORDS, label_matches=matches)
            or self._has_panel_keyword(
                screen, lang_screen.LANGUAGE_PANEL_KEYWORDS, percent=1.0, label_matches=matches,
            )
            or self._has_panel_keyword(screen, lang_screen.OTHER_PANEL_KEYWORDS, label_matches=matches)
        )

    def _switch_to_tab(
        self,
        tab_name: str,
        tab_keywords: tuple[str, ...],
        tab_point: Point,
        panel_keywords: tuple[str, ...],
        panel_percent: float = 0.8,
    ) -> OperationRoundResult:
        """切换到指定设置页签并确认右侧已刷新为目标面板。"""
        screen = self.screenshot()
        if self._has_panel_keyword(screen, panel_keywords, percent=panel_percent):
            return self.round_success(f'已在{tab_name}')

        if not self._click_keywords(screen, lang_screen.TAB_COLUMN, tab_keywords, percent=1.0):
            self._click_point(tab_point, lang_screen.MENU_WAIT)
        else:
            time.sleep(lang_screen.MENU_WAIT)

        if self._has_panel_keyword(self.screenshot(), panel_keywords, percent=panel_percent):
            return self.round_success(f'已切到{tab_name}')
        return self.round_retry(f'没切到{tab_name}', wait=1)

    def _resolve_row_cy(
        self,
        screen: ndarray,
        row: GraphicsRow,
        label_matches: list | None = None,
    ) -> int:
        """定位行中心 y 坐标：优先用标签列 OCR 对齐，读不到时回退默认值。"""
        if not row.label_keywords:
            return row.row_cy
        matches = label_matches if label_matches is not None else self._get_label_matches(screen)
        for match in matches:
            if self._match_any_keyword(match.data, row.label_keywords, percent=1.0):
                cy = round(match.center.y)
                if abs(cy - row.row_cy) <= 45:
                    return cy
        return row.row_cy

    def _read_row_value(self, screen: ndarray, row: GraphicsRow, row_cy: int | None = None) -> str:
        """读一行下拉框的当前规范值，读不到或认不出返回空串。"""
        matches = self.ctx.ocr_service.get_ocr_result_list(
            screen, rect=row.value_rect(row_cy), crop_first=True,
        )
        text = ''.join(match.data for match in sorted(matches, key=lambda item: (item.y, item.x)))
        return row.match_ocr_text(text)

    def _apply_row(self, row: GraphicsRow, target: str) -> OperationRoundResult:
        """把一行下拉框改成目标值。"""
        target_norm = row.normalize(target)
        if not target_norm:
            return self.round_fail(status=f'{row.label} 目标值 {target} 不在可选项里')

        screen = self.screenshot()
        row_cy = self._resolve_row_cy(screen, row)
        current = self._read_row_value(screen, row, row_cy)
        if current == target_norm:
            return self.round_success(status=f'{row.label} 已经是 {target_norm}')

        self._click_point(row.value_point(row_cy), lang_screen.DROPDOWN_OPEN_WAIT)
        option_point = row.dropdown_point(target_norm, row_cy)
        if option_point is None:
            return self.round_fail(status=f'{row.label} 找不到选项 {target_norm}')
        self._click_point(option_point, lang_screen.DROPDOWN_PICK_WAIT)
        self._click_point(lang_screen.BLANK_POINT, lang_screen.DROPDOWN_CLOSE_WAIT)

        screen = self.screenshot()
        after = self._read_row_value(screen, row, row_cy)
        if after == target_norm:
            return self.round_success(status=f'{row.label} {current} -> {target_norm}')
        if after == '':
            log.warning(f'{row.label} 改完后读不到当前值，按已改成 {target_norm} 处理')
            return self.round_success(status=f'{row.label} -> {target_norm}')
        return self.round_retry(status=f'{row.label} 改动未生效，当前 {after}')

    # ─── 节点 ─────────────────────────────────────────────

    @operation_node(name='传送录像店', is_start_node=True, screenshot_before_round=False)
    def teleport_to_video_store(self) -> OperationRoundResult:
        """兼容简繁双语传送回录像店房间，避免在勘域中修改语言触发返回登录弹窗。"""
        op = BilingualTransportToVideoStore(self.ctx)
        return self.round_by_op_result(op.execute())

    @node_from(from_name='传送录像店')
    @operation_node(name='回到大世界', screenshot_before_round=False)
    def back_to_world(self) -> OperationRoundResult:
        op = BackToNormalWorld(self.ctx, ensure_normal_world=False)
        return self.round_by_op_result(op.execute())

    @node_from(from_name='回到大世界')
    @operation_node(name='打开暂停菜单', screenshot_before_round=False, node_max_retry_times=5)
    def open_pause_menu(self) -> OperationRoundResult:
        screen = self.screenshot()
        if self._find_keyword_center(
            screen, lang_screen.PAUSE_BOTTOM_BAR, lang_screen.PAUSE_MENU_KEYWORDS,
        ) is not None:
            return self.round_success('已在暂停菜单')

        current_screen = self.check_and_update_current_screen(
            screen,
            [lang_screen.WORLD_SCREEN_NAME, lang_screen.INVESTIGATION_WORLD_SCREEN_NAME],
        )
        if current_screen == lang_screen.INVESTIGATION_WORLD_SCREEN_NAME:
            screen_name = lang_screen.INVESTIGATION_WORLD_SCREEN_NAME
            area_name = lang_screen.INVESTIGATION_MENU_BUTTON_AREA
        else:
            screen_name = lang_screen.WORLD_SCREEN_NAME
            area_name = lang_screen.WORLD_MENU_BUTTON_AREA

        return self.round_by_find_and_click_area(
            screen=screen,
            screen_name=screen_name,
            area_name=area_name,
            success_wait=lang_screen.MENU_WAIT,
            retry_wait=1,
        )

    @node_from(from_name='打开暂停菜单')
    @operation_node(name='点击设置', screenshot_before_round=False, node_max_retry_times=5)
    def click_settings(self) -> OperationRoundResult:
        screen = self.screenshot()
        if self._is_in_settings(screen):
            return self.round_success('已在设置界面')
        if self._click_keywords(
            screen,
            lang_screen.PAUSE_BOTTOM_BAR,
            lang_screen.PAUSE_MENU_KEYWORDS,
        ):
            time.sleep(lang_screen.MENU_WAIT)
            return self.round_success('已点设置')
        return self.round_retry('暂停菜单里没找到设置', wait=1)

    @node_from(from_name='点击设置')
    @operation_node(name='切到语言页签', screenshot_before_round=False, node_max_retry_times=5)
    def switch_to_language_tab(self) -> OperationRoundResult:
        """开启语言切换时先去「语言」页处理语言，让后续画质与一条龙都在目标语言下执行。"""
        if self.config.target_language == '':
            return self.round_success('未开启语言切换，跳过')
        return self._switch_to_tab(
            tab_name='语言页',
            tab_keywords=lang_screen.LANGUAGE_TAB_KEYWORDS,
            tab_point=lang_screen.LANGUAGE_TAB_POINT,
            panel_keywords=lang_screen.LANGUAGE_PANEL_KEYWORDS,
            panel_percent=1.0,
        )

    @node_from(from_name='切到语言页签')
    @operation_node(name='记录原始语言', screenshot_before_round=False, node_max_retry_times=3)
    def snapshot_language(self) -> OperationRoundResult:
        """只在没有记录过原始语言时写入一次，避免把切换后的语言当成原始语言覆盖掉。"""
        if self.config.target_language == '':
            return self.round_success('未开启语言切换，跳过')
        if self.snapshot.original_language != '':
            return self.round_success('已有原始语言记录')

        screen = self.screenshot()
        row_cy = self._resolve_row_cy(screen, lang_screen.LANGUAGE_ROW)
        value = self._read_row_value(screen, lang_screen.LANGUAGE_ROW, row_cy)
        if value == '':
            return self.round_retry('读不到当前游戏语言，稍后重试', wait=0.5)

        self.snapshot.original_language = value
        if self.snapshot.snapshot_date == '':
            self.snapshot.snapshot_date = datetime.now().strftime('%Y-%m-%d')
        log.info(f'记录原始语言 {value}')
        return self.round_success(f'原始语言 {value}')

    @node_from(from_name='记录原始语言')
    @operation_node(name='设置游戏语言', screenshot_before_round=False, node_max_retry_times=3)
    def set_language(self) -> OperationRoundResult:
        if self.config.target_language == '':
            return self.round_success('未开启语言切换，跳过')
        return self._apply_row(lang_screen.LANGUAGE_ROW, self.config.target_language)

    @node_from(from_name='设置游戏语言')
    @operation_node(name='确认画面页', screenshot_before_round=False, node_max_retry_times=5)
    def ensure_render_tab(self) -> OperationRoundResult:
        return self._switch_to_tab(
            tab_name='画面页',
            tab_keywords=lang_screen.RENDER_TAB_KEYWORDS,
            tab_point=lang_screen.RENDER_TAB_POINT,
            panel_keywords=lang_screen.RENDER_PANEL_KEYWORDS,
            panel_percent=0.8,
        )

    @node_from(from_name='确认画面页')
    @operation_node(name='记录原始档位', screenshot_before_round=False, node_max_retry_times=3)
    def snapshot_original(self) -> OperationRoundResult:
        """只在没有记录过的时候写一次，避免把低画质当成原始档位覆盖掉。"""
        if self.snapshot.original_fps != '':
            return self.round_success('已有原始档位记录')

        screen = self.screenshot()
        label_matches = self._get_label_matches(screen)
        values: dict[str, str] = {}
        for row in lang_screen.ROWS:
            row_cy = self._resolve_row_cy(screen, row, label_matches=label_matches)
            values[row.config_key] = self._read_row_value(screen, row, row_cy)

        if all(value == '' for value in values.values()):
            return self.round_retry('读不到当前画质，稍后重试', wait=0.5)
        if any(value == '' for value in values.values()):
            log.warning(f'原始画质只读到一部分 {values}，读不到的项恢复时用兜底档位')

        self.snapshot.original_fps = values.get('target_fps', '')
        self.snapshot.original_render_scale = values.get('target_render_scale', '')
        self.snapshot.original_antialias = values.get('target_antialias', '')
        self.snapshot.snapshot_date = datetime.now().strftime('%Y-%m-%d')
        log.info(f'记录原始画质 {values}')
        return self.round_success(f'原始画质 {values}')

    @node_from(from_name='记录原始档位')
    @operation_node(name='设置帧率', screenshot_before_round=False, node_max_retry_times=3)
    def set_fps(self) -> OperationRoundResult:
        return self._apply_row(lang_screen.FPS_ROW, self.config.target_fps)

    @node_from(from_name='设置帧率')
    @operation_node(name='设置渲染精度', screenshot_before_round=False, node_max_retry_times=3)
    def set_render_scale(self) -> OperationRoundResult:
        return self._apply_row(lang_screen.RENDER_SCALE_ROW, self.config.target_render_scale)

    @node_from(from_name='设置渲染精度')
    @operation_node(name='设置抗锯齿', screenshot_before_round=False, node_max_retry_times=3)
    def set_antialias(self) -> OperationRoundResult:
        return self._apply_row(lang_screen.ANTIALIAS_ROW, self.config.target_antialias)

    @node_from(from_name='设置抗锯齿')
    @operation_node(name='切到其他页签', screenshot_before_round=False, node_max_retry_times=5)
    def switch_to_other_tab(self) -> OperationRoundResult:
        """从「画面」切到最下面的「其他」页，字体选项在这个页里。"""
        return self._switch_to_tab(
            tab_name='其他页',
            tab_keywords=lang_screen.OTHER_TAB_KEYWORDS,
            tab_point=lang_screen.OTHER_TAB_POINT,
            panel_keywords=lang_screen.OTHER_PANEL_KEYWORDS,
            panel_percent=0.8,
        )

    @node_from(from_name='切到其他页签')
    @operation_node(name='记录原始字体', screenshot_before_round=False, node_max_retry_times=3)
    def snapshot_font(self) -> OperationRoundResult:
        """补记原始字体。"""
        if self.snapshot.original_font != '':
            return self.round_success('已有原始字体记录')

        screen = self.screenshot()
        row_cy = self._resolve_row_cy(screen, lang_screen.FONT_ROW)
        value = self._read_row_value(screen, lang_screen.FONT_ROW, row_cy)
        if value == '':
            return self.round_retry('读不到当前字体，稍后重试', wait=0.5)

        self.snapshot.original_font = value
        log.info(f'记录原始字体 {value}')
        return self.round_success(f'原始字体 {value}')

    @node_from(from_name='记录原始字体')
    @operation_node(name='设置字体', screenshot_before_round=False, node_max_retry_times=3)
    def set_font(self) -> OperationRoundResult:
        return self._apply_row(lang_screen.FONT_ROW, self.config.target_font)

    @node_from(from_name='设置字体')
    @operation_node(name='返回大世界', screenshot_before_round=False)
    def back_out(self) -> OperationRoundResult:
        self._click_point(lang_screen.BACK_POINT, lang_screen.BACK_WAIT)
        self._click_point(lang_screen.BACK_POINT, lang_screen.BACK_WAIT)
        op = BackToNormalWorld(self.ctx, ensure_normal_world=False)
        return self.round_by_op_result(op.execute())


def __debug() -> None:
    from zzz_od.context.zzz_context import ZContext

    ctx = ZContext()
    ctx.init()
    ctx.run_context.run_application(
        app_id=const.APP_ID,
        instance_idx=ctx.current_instance_idx,
        group_id=application_const.DEFAULT_GROUP_ID,
    )


if __name__ == '__main__':
    __debug()
