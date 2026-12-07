"""繁简双语传送到「录像店 - 房间」（「錄影帶店 - 房間」）。

用于在进入设置切换语言或画质前，先把角色从勘域等场景安全传回录像店室内，
避免在勘域内直接修改游戏语言触发弹窗退回登录界面。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

import numpy as np
from one_dragon.base.geometry.point import Point
from one_dragon.base.geometry.rectangle import Rect
from one_dragon.base.operation.operation_edge import node_from
from one_dragon.base.operation.operation_node import operation_node
from one_dragon.base.operation.operation_round_result import OperationRoundResult
from one_dragon.utils import cv2_utils, str_utils
from zzz_od.operation.back_to_normal_world import BackToNormalWorld
from zzz_od.operation.zzz_operation import ZOperation

if TYPE_CHECKING:
    from cv2.typing import MatLike
    from zzz_od.context.zzz_context import ZContext


# 地图画面 1080p 区域与关键词常量（同时覆盖简体中文与繁體中文）
MAP_SCREEN_NAME: str = '地图'
MAP_BACK_AREA: str = '左上角返回'
MAP_MAIN_AREA_RECT: Rect = Rect(0, 90, 1920, 930)
MAP_TP_RECT: Rect = Rect(70, 1000, 1848, 1058)
MAP_CONFIRM_RECT: Rect = Rect(1024, 600, 1232, 708)

WORLD_HUD_BOTTOM_LEFT_RECT: Rect = Rect(0, 860, 420, 1080)
WORLD_HUD_BEACON_RECT: Rect = Rect(1620, 240, 1920, 480)
HUD_MIN_P995_BRIGHTNESS: float = 150.0
CAMERA_KEYWORDS: tuple[str, ...] = ('相機', '相机')
WHEEL_KEYWORDS: tuple[str, ...] = ('快捷輪盤', '快捷轮盘', '快捷翰盘', '快捷輪盘', '快捷轮盤')
BEACON_KEYWORDS: tuple[str, ...] = ('裂隙信標', '裂隙信标')

TARGET_AREA_KEYWORDS: tuple[str, ...] = ('录像店', '錄影帶店', '錄影带店', '录影带店')
TARGET_AREA_EXCLUDE: tuple[str, ...] = ('营业', '營業')
TARGET_TP_KEYWORDS: tuple[str, ...] = ('房间', '房間', '房閒')
CONFIRM_KEYWORDS: tuple[str, ...] = ('确认', '確認', '确認', '確认')

# 录像店下其他已知传送点（用于判断是否已经切到录像店底部列表）
VIDEO_STORE_TP_KEYWORDS: tuple[str, ...] = (
    'HDD', 'H.D.D.', '影像档案架', '影像檔案架', '柜台', '櫃台', '檀台', '房间', '房間', '车库', '車庫',
)

# 已知主区域有序参考表（用于判断地图横滑方向，覆盖简体、繁体与常见新版区域）
ORDERED_AREA_GROUPS: tuple[tuple[str, ...], ...] = (
    ('布亚斯特城区', '布亞斯特城區'),
    ('[管制区]布亚斯特', '[管制區]布亞斯特'),
    ('[管制区]维尔乌姆', '[管制區]維爾烏姆'),
    ('[空洞]斯卡莫空洞', '[空洞]斯卡莫空洞'),
    ('奥蒙德研究站', '奧蒙德研究站'),
    ('澄辉坪', '澄輝坪'),
    ('[管制区]宁息屿', '[管制區]寧息嶼'),
    ('[空洞]航天城', '[空洞]航天城'),
    ('录像店', '錄影帶店', '錄影带店', '录影带店'),
    ('六分街', '六分街'),
    ('热望角', '熱望角'),
    ('HIA俱乐部', 'HIA俱樂部', 'HIA'),
    ('斯科特哨站', 'SCOTT OUTPOST', 'SCOT OUTPOST', 'OUTPOST'),
    ('光映广场', '光映廣場'),
    ('绮梦度假村', '綺夢度假村'),
    ('黑雁工地旧址', '黑雁工地舊址'),
    ('芭莱大厦前', '芭萊大廈前'),
    ('野火镇', '野火鎮'),
    ('HAND总部', 'HAND總部'),
    ('厄匹斯港', '厄匹斯港'),
    ('星环', '星環'),
)

TARGET_AREA_ORDER_INDEX: int = 8  # ('录像店', '錄影帶店') 在 ORDERED_AREA_GROUPS 中的下标

# 用于判定当前画面的确是地图页的已知区域词（防止把其他带红返回按钮的界面误判成地图）
KNOWN_MAP_IDENTIFIERS: tuple[str, ...] = tuple(
    alias for group in ORDERED_AREA_GROUPS for alias in group
) + ('熔光館', '熔光馆', '管制區', '管制区', '空洞')


class BilingualTransportToVideoStore(ZOperation):
    """兼容简体中文与繁体中文的「传送录像店 - 房间」操作。"""

    STATUS_NOT_IN_MAP: ClassVar[str] = '未在地图页面'
    STATUS_IN_WORLD: ClassVar[str] = '已在探索大世界'
    AREA_SEARCH_MAX_TIMES: ClassVar[int] = 2

    def __init__(self, ctx: ZContext) -> None:
        ZOperation.__init__(self, ctx, op_name='传送 录像店 房间')
        self.handle_init()

    def handle_init(self) -> None:
        self._area_search_drag_x: int | None = None
        self._last_area_text_set: frozenset[str] | None = None
        self._same_area_times: int = 0
        self._area_search_reversed: bool = False
        self._area_search_count: int = 0
        self._area_search_started: bool = False

    @staticmethod
    def _clean_text(text: str) -> str:
        return text.replace(' ', '').strip()

    @classmethod
    def _match_keywords(
        cls,
        text: str,
        keywords: tuple[str, ...],
        percent: float = 0.85,
        exclude: tuple[str, ...] = (),
    ) -> bool:
        cleaned = cls._clean_text(text)
        if not cleaned:
            return False
        if any(ex in cleaned for ex in exclude):
            return False
        for kw in keywords:
            kw_clean = cls._clean_text(kw)
            if kw_clean in cleaned:
                return True
            if str_utils.find_by_lcs(kw_clean, cleaned, percent=percent):
                return True
        return False

    @classmethod
    def _find_area_order_index(cls, text: str) -> int | None:
        cleaned = cls._clean_text(text)
        if not cleaned:
            return None
        for idx, aliases in enumerate(ORDERED_AREA_GROUPS):
            for alias in aliases:
                alias_clean = cls._clean_text(alias)
                if alias_clean == cleaned or (len(alias_clean) >= 3 and alias_clean in cleaned):
                    return idx
        return None

    def is_map_screen(self, screen: MatLike) -> bool:
        """判断当前画面是否为地图选择页（兼容简繁界面）。"""
        back_res = self.round_by_find_area(screen, MAP_SCREEN_NAME, MAP_BACK_AREA)
        if not back_res.is_success:
            return False

        matches = self.ctx.ocr_service.get_ocr_result_list(
            screen, rect=MAP_MAIN_AREA_RECT, crop_first=True,
        )
        hit_count = 0
        for match in matches:
            cleaned = self._clean_text(match.data)
            if not cleaned:
                continue
            if self._match_keywords(
                cleaned, TARGET_AREA_KEYWORDS, percent=1.0, exclude=TARGET_AREA_EXCLUDE,
            ):
                return True
            if any(self._clean_text(ident) in cleaned for ident in KNOWN_MAP_IDENTIFIERS):
                hit_count += 1
                if hit_count >= 2:
                    return True
        return False

    @staticmethod
    def _has_bright_hud_crop(screen: MatLike, rect: Rect) -> bool:
        crop = cv2_utils.crop_image_only(screen, rect)
        if crop is None or crop.size == 0 or crop.ndim < 3:
            return False
        return float(np.percentile(crop, 99.5)) >= HUD_MIN_P995_BRIGHTNESS

    def _is_in_big_world_hud(self, screen: MatLike) -> bool:
        """判断是否已处于非遮罩的大世界或勘域探索界面（无需再走 BackToNormalWorld）。"""
        if self.check_and_update_current_screen(screen, ['大世界-普通', '大世界-勘域']) in ('大世界-普通', '大世界-勘域'):
            return True
        if screen is None or screen.ndim < 3:
            return False

        if self._has_bright_hud_crop(screen, WORLD_HUD_BEACON_RECT):
            beacon_matches = self.ctx.ocr_service.get_ocr_result_list(
                screen, rect=WORLD_HUD_BEACON_RECT, crop_first=True,
            )
            if any(self._match_keywords(m.data, BEACON_KEYWORDS, percent=0.75) for m in beacon_matches):
                return True

        if self._has_bright_hud_crop(screen, WORLD_HUD_BOTTOM_LEFT_RECT):
            left_matches = self.ctx.ocr_service.get_ocr_result_list(
                screen, rect=WORLD_HUD_BOTTOM_LEFT_RECT, crop_first=True,
            )
            has_camera = any(self._match_keywords(m.data, CAMERA_KEYWORDS, percent=1.0) for m in left_matches)
            has_wheel = any(
                self._match_keywords(m.data, WHEEL_KEYWORDS, percent=0.75)
                or (
                    len(self._clean_text(m.data)) >= 4
                    and '快捷' in self._clean_text(m.data)
                    and any(ch in self._clean_text(m.data) for ch in ('輪', '盤', '盘'))
                )
                for m in left_matches
            )
            return has_camera and has_wheel
        return False

    def _press_map_shortcut(self) -> bool:
        controller = getattr(self.ctx, 'controller', None)
        if controller is None:
            return False
        if getattr(controller, 'background_mode', False):
            return self.round_by_click_area('大世界', '地图').is_success
        kb = getattr(controller, 'keyboard_controller', None)
        if kb is not None and callable(getattr(kb, 'tap', None)):
            kb.tap('m')
            return True
        return False

    @operation_node(name='画面识别', is_start_node=True)
    def check_screen(self) -> OperationRoundResult:
        if self.is_map_screen(self.last_screenshot):
            return self.round_success()
        if self._is_in_big_world_hud(self.last_screenshot):
            return self.round_success(status=self.STATUS_IN_WORLD)
        return self.round_success(status=self.STATUS_NOT_IN_MAP)

    @node_from(from_name='画面识别', status=STATUS_NOT_IN_MAP)
    @operation_node(name='回到大世界', screenshot_before_round=False)
    def back_to_world(self) -> OperationRoundResult:
        # 必须传 ensure_normal_world=False：不能触发主程序内置的简体 MapTransport
        op = BackToNormalWorld(self.ctx, ensure_normal_world=False)
        return self.round_by_op_result(op.execute())

    @node_from(from_name='画面识别', status=STATUS_IN_WORLD)
    @node_from(from_name='回到大世界')
    @operation_node(name='打开地图', node_max_retry_times=10)
    def open_map(self) -> OperationRoundResult:
        if self.is_map_screen(self.last_screenshot):
            return self.round_success()

        # 若不慎进入 3D 地图，优先尝试点「快捷导航 / 快捷導航」或左上返回
        if self.check_and_update_current_screen(self.last_screenshot, ['3D地图']) == '3D地图':
            nav_area = self.ctx.screen_loader.get_area('3D地图', '按钮-快捷导航')
            if nav_area is not None:
                matches = self.ctx.ocr_service.get_ocr_result_list(
                    self.last_screenshot, rect=nav_area.rect, crop_first=True,
                )
                for match in matches:
                    if self._match_keywords(match.data, ('快捷导航', '快捷導航'), percent=0.8):
                        self.ctx.controller.click(match.center)
                        return self.round_wait('点击快捷导航', wait=1.5)
            self.round_by_click_area('3D地图', '菜单-返回')
            return self.round_retry('退出3D地图', wait=1)

        result = self.round_by_find_and_click_area(self.last_screenshot, '大世界', '地图')
        if result.is_success:
            return self.round_wait(status=result.status, wait=2)

        if self._is_in_big_world_hud(self.last_screenshot) and self._press_map_shortcut():
            return self.round_wait('快捷键打开地图', wait=2)

        return self.round_retry(status=result.status, wait=1)

    @node_from(from_name='选择传送点', success=False)
    @node_from(from_name='画面识别')
    @node_from(from_name='打开地图')
    @operation_node(name='选择区域', node_max_retry_times=20)
    def choose_area(self) -> OperationRoundResult:
        if not self._area_search_started:
            if self._area_search_count >= self.AREA_SEARCH_MAX_TIMES:
                return self.round_fail('未找到目标区域录像店')
            self._area_search_count += 1
            self._area_search_started = True
            self._area_search_drag_x = None
            self._last_area_text_set = None
            self._same_area_times = 0
            self._area_search_reversed = False

        matches = self.ctx.ocr_service.get_ocr_result_list(
            self.last_screenshot, rect=MAP_MAIN_AREA_RECT, crop_first=True,
        )
        current_texts: set[str] = set()
        recognized_indices: list[int] = []

        for match in matches:
            cleaned = self._clean_text(match.data)
            if not cleaned:
                continue
            current_texts.add(cleaned)
            if self._match_keywords(
                cleaned, TARGET_AREA_KEYWORDS, percent=1.0, exclude=TARGET_AREA_EXCLUDE,
            ):
                self.ctx.controller.click(match.center)
                self._area_search_started = False
                return self.round_success('已点录像店', wait=1)
            order_idx = self._find_area_order_index(cleaned)
            if order_idx is not None:
                recognized_indices.append(order_idx)

        if not current_texts:
            return self.round_wait('未识别到地图区域', wait=0.5)

        if self._area_search_drag_x is None:
            if recognized_indices:
                last_idx = recognized_indices[-1]
                self._area_search_drag_x = 500 if last_idx > TARGET_AREA_ORDER_INDEX else -500
            else:
                self._area_search_drag_x = -500

        frozen_texts = frozenset(current_texts)
        if frozen_texts == self._last_area_text_set:
            self._same_area_times += 1
        else:
            self._last_area_text_set = frozen_texts
            self._same_area_times = 0

        search_reversed = False
        if self._same_area_times >= 3:
            if self._area_search_reversed:
                return self.round_fail('未找到目标地图区域录像店')
            self._area_search_reversed = True
            self._area_search_drag_x = -self._area_search_drag_x
            self._same_area_times = 0
            search_reversed = True

        start_point = Point(960, 540)
        end_point = start_point + Point(self._area_search_drag_x, 0)
        self.ctx.controller.drag_to(start=start_point, end=end_point)
        if search_reversed:
            return self.round_wait('切换相反方向查找录像店', wait=0.8)
        return self.round_wait('滑动查找录像店', wait=0.8)

    @node_from(from_name='选择区域')
    @operation_node(name='选择传送点', node_max_retry_times=6)
    def choose_tp(self) -> OperationRoundResult:
        matches = self.ctx.ocr_service.get_ocr_result_list(
            self.last_screenshot, rect=MAP_TP_RECT, crop_first=True,
        )
        if not matches:
            return self.round_retry('未识别到底部传送点', wait=1)

        in_video_store = False
        for match in matches:
            cleaned = self._clean_text(match.data)
            if not cleaned:
                continue
            if len(cleaned) <= 4 and self._match_keywords(cleaned, TARGET_TP_KEYWORDS, percent=1.0):
                self.ctx.controller.click(match.center)
                return self.round_success('已点房间', wait=1)
            if self._match_keywords(cleaned, VIDEO_STORE_TP_KEYWORDS, percent=0.8):
                in_video_store = True

        if not in_video_store:
            # 底部传送点不是录像店列表，说明选区点击未生效，回退重新选区
            return self.round_fail('当前底部不是录像店传送点，重新选区')
        return self.round_retry('未识别到房间传送点', wait=1)

    @node_from(from_name='选择传送点')
    @operation_node(name='点击传送确认', node_max_retry_times=5)
    def click_confirm(self) -> OperationRoundResult:
        matches = self.ctx.ocr_service.get_ocr_result_list(
            self.last_screenshot, rect=MAP_CONFIRM_RECT, crop_first=True,
        )
        for match in matches:
            if self._match_keywords(match.data, CONFIRM_KEYWORDS, percent=1.0):
                self.ctx.controller.click(match.center)
                return self.round_success('已确认传送', wait=1.5)
        return self.round_retry('未找到传送确认按钮', wait=1)

    @node_from(from_name='点击传送确认')
    @operation_node(name='等待大世界加载', screenshot_before_round=False)
    def wait_in_world(self) -> OperationRoundResult:
        op = BackToNormalWorld(self.ctx, ensure_normal_world=False)
        return self.round_by_op_result(op.execute())
