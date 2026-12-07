"""给主程序 EnterGame 挂载繁体中文登录与大世界识别补丁。

在「自动简繁切换」插件被导入 / 工厂初始化时自动安装，使一条龙在游戏处于
繁體中文界面启动时也能识别「按一下進入遊戲」、加载/弹窗文本以及繁体大世界/勘域，
顺利进入大世界。

设计原则：
- 只包装 EnterGame 内的普通辅助方法，不改动 @operation_node 节点函数的注解图，
  与「防登录卡死」等接管节点的方法补丁天然正交、互不冲突。
- 原方法先执行：简体中文环境下零额外 OCR 开销，仅在原逻辑未命中时启用繁体兜底。
- 在 EnterGame 类上保存原始未包装方法引用，热重载插件时不会多层套娃。
"""

from __future__ import annotations

import functools
import time
from collections.abc import Callable
from typing import TYPE_CHECKING

import numpy as np
from one_dragon.base.geometry.rectangle import Rect
from one_dragon.base.matcher.match_result import MatchResult, MatchResultList
from one_dragon.base.matcher.ocr import ocr_utils
from one_dragon.base.operation.operation_round_result import OperationRoundResult
from one_dragon.utils import cv2_utils, str_utils
from one_dragon.utils.log_utils import log

if TYPE_CHECKING:
    from cv2.typing import MatLike

_STATE_ATTR: str = '_auto_lang_switch_enter_game_patch_state'
_PATCH_MARK_ATTR: str = '_auto_lang_switch_login_patched'

# 大世界 / 勘域左下角操控提示区（1080p）与右侧勘域信标区（1080p）
_WORLD_HUD_BOTTOM_LEFT_RECT: Rect = Rect(0, 860, 420, 1080)
_WORLD_HUD_BEACON_RECT: Rect = Rect(1620, 240, 1920, 480)
_HUD_MIN_P995_BRIGHTNESS: float = 150.0

_CAMERA_KEYWORDS: tuple[str, ...] = ('相機', '相机')
_WHEEL_KEYWORDS: tuple[str, ...] = ('快捷輪盤', '快捷轮盘', '快捷翰盘', '快捷輪盘', '快捷轮盤')
_BEACON_KEYWORDS: tuple[str, ...] = ('裂隙信標', '裂隙信标')

_ENTER_CLICK_KEYWORDS: tuple[str, ...] = (
    '按一下進入遊戲',
    '按一下进入游戏',
    '點擊進入遊戲',
    '点击进入游戏',
)

# 按原版 check_enter_click_status_text 优先级映射繁体状态文本到规范简体状态名
_STATUS_KEYWORD_MAPPING: tuple[tuple[str, tuple[str, ...]], ...] = (
    ('加载配置数据中', ('載入設定資料中', '載入配置數據中', '加載配置數據中', '載入設定數據中', '讀取設定資料中', '載入配置資料中', '設定資料', '配置數據', '配置資料')),
    ('版本校对中', ('版本校對中', '版本校對')),
    ('登录游戏服务器中', ('登入遊戲伺服器中', '登錄遊戲服務器中', '登入伺服器中', '遊戲伺服器', '遊戲服務器')),
    ('登录成功', ('登入成功', '登錄成功')),
    ('资源下载中', ('資源下載中', '資源下載')),
)


def _match_keywords(text: str, keywords: tuple[str, ...], percent: float = 0.75) -> bool:
    cleaned = text.replace(' ', '').strip()
    if not cleaned:
        return False
    for kw in keywords:
        if kw in cleaned:
            return True
        if str_utils.find_by_lcs(kw, cleaned, percent=percent):
            return True
    return False


def _find_ocr_match_in_area(
    op,
    screen: MatLike,
    screen_name: str,
    area_name: str,
    keywords: tuple[str, ...],
    percent: float = 0.75,
) -> MatchResult | None:
    area = op.ctx.screen_loader.get_area(screen_name, area_name)
    if area is None:
        return None
    matches = op.ctx.ocr_service.get_ocr_result_list(
        screen, rect=area.rect, crop_first=True,
    )
    for match in matches:
        if _match_keywords(match.data, keywords, percent=percent):
            return MatchResult(
                match.confidence,
                match.x,
                match.y,
                match.w,
                match.h,
                data=match.data,
            )
    return None


def _wrap_check_login_related(original: Callable) -> Callable:
    from one_dragon.base.config.game_account_config import GameRegionEnum

    @functools.wraps(original)
    def patched(self, screen: MatLike) -> OperationRoundResult | None:
        result = original(self, screen)
        if result is not None:
            return result

        # 1. 繁体「退出登录」确认框
        if _find_ocr_match_in_area(
            self, screen, '打开游戏', '标题-退出登录', ('退出登入', '退出登錄', '退出登录'),
        ) is not None:
            confirm_match = _find_ocr_match_in_area(
                self, screen, '打开游戏', '按钮-退出登录-确定', ('確定', '确定'), percent=1.0,
            )
            if confirm_match is not None:
                self.ctx.controller.click(confirm_match.center)
                return self.round_wait('按钮-退出登录-确定', wait=1)

        # 2. 繁体标题页「按一下進入遊戲」/「點擊進入遊戲」
        if _find_ocr_match_in_area(
            self, screen, '打开游戏', '点击进入游戏', _ENTER_CLICK_KEYWORDS, percent=0.75,
        ) is not None:
            self.resource_download_start_time = None
            return self.round_success('点击进入游戏', wait=1)

        # 3. 繁体账号密码 / 登录其他账号入口
        for area_name, keywords in (
            ('国服-账号密码', ('帳號密碼', '账号密码')),
            ('国服-账号密码-新', ('帳號密碼', '账号密码')),
        ):
            match = _find_ocr_match_in_area(self, screen, '打开游戏', area_name, keywords)
            if match is not None:
                self.ctx.controller.click(match.center)
                return self.round_success(area_name, wait=1)

        other_match = _find_ocr_match_in_area(
            self, screen, '打开游戏', '按钮-登陆其他账号', ('登入其他帳號', '登錄其他帳號', '登陆其他账号'),
        )
        if other_match is not None:
            self.ctx.controller.click(other_match.center)
            return self.round_wait('按钮-登陆其他账号', wait=1)

        # 4. 国际服繁体登录入口
        if self.ctx.game_account_config.game_region not in (
            GameRegionEnum.CN.value.value,
            GameRegionEnum.CNB.value.value,
        ):
            intl_match = _find_ocr_match_in_area(
                self, screen, '打开游戏', '国际服-点击登录', ('按一下登入', '點擊登入', '點擊登錄', '点击登录'),
            )
            if intl_match is not None:
                time.sleep(2)
                self.ctx.controller.click(intl_match.center)
                return self.round_wait('国际服-点击登录', wait=1)

        return None

    setattr(patched, _PATCH_MARK_ATTR, True)
    return patched


def _wrap_check_enter_click_status_text(original: Callable) -> Callable:
    @functools.wraps(original)
    def patched(
        self,
        screen: MatLike,
        include_enter_click: bool = False,
    ) -> tuple[str | None, MatchResultList | None]:
        word, mrl = original(self, screen, include_enter_click=include_enter_click)
        if word is not None:
            return word, mrl

        area = self.ctx.screen_loader.get_area('打开游戏', '进入游戏点击后状态')
        if area is None:
            return None, None

        matches = self.ctx.ocr_service.get_ocr_result_list(
            screen,
            rect=area.rect,
            color_range=area.color_range,
            crop_first=True,
        )
        if not matches:
            return None, None

        candidates: list[tuple[str, tuple[str, ...]]] = list(_STATUS_KEYWORD_MAPPING)
        if include_enter_click:
            candidates.insert(0, ('点击进入游戏', _ENTER_CLICK_KEYWORDS))

        for canonical_status, keywords in candidates:
            for match in matches:
                if _match_keywords(match.data, keywords, percent=0.75):
                    matched_list = MatchResultList(only_best=False)
                    matched_list.append(
                        MatchResult(
                            match.confidence,
                            match.x,
                            match.y,
                            match.w,
                            match.h,
                            data=match.data,
                        )
                    )
                    return canonical_status, matched_list

        return None, None

    setattr(patched, _PATCH_MARK_ATTR, True)
    return patched


def _wrap_check_game_data_updated(original: Callable) -> Callable:
    @functools.wraps(original)
    def patched(self, screen: MatLike, back_to_check_screen: bool) -> OperationRoundResult | None:
        result = original(self, screen, back_to_check_screen=back_to_check_screen)
        if result is not None:
            return result

        if _find_ocr_match_in_area(
            self,
            screen,
            '打开游戏',
            '游戏数据更新提示',
            ('遊戲資料已更新', '遊戲數據已更新', '游戏数据已更新'),
        ) is None:
            return None

        confirm_match = _find_ocr_match_in_area(
            self, screen, '打开游戏', '游戏数据更新-确定', ('確定', '确定'), percent=1.0,
        )
        if confirm_match is None:
            return self.round_retry('未找到游戏数据更新确认按钮', wait=1)

        self.ctx.controller.click(confirm_match.center)
        self.after_second_enter_click = False
        self.resource_download_start_time = None
        if back_to_check_screen:
            return self.round_success('游戏数据已更新', wait=3)
        return self.round_wait('游戏数据已更新', wait=3)

    setattr(patched, _PATCH_MARK_ATTR, True)
    return patched


def _wrap_match_login_error(original: Callable) -> Callable:
    @functools.wraps(original)
    def patched(self, screen: MatLike) -> OperationRoundResult | None:
        result = original(self, screen)
        if result is not None:
            return result

        ocr_result_map = self.ctx.ocr.run_ocr(screen)
        match_word, match_mrl = ocr_utils.match_word_list_by_priority(
            ocr_result_map,
            ['確定', '重試'],
        )
        if match_word is not None and match_mrl is not None and match_mrl.max is not None:
            time.sleep(0.5)
            self.ctx.controller.click(match_mrl.max.center)
            return self.round_wait(status=match_word, wait=1)
        return None

    setattr(patched, _PATCH_MARK_ATTR, True)
    return patched


def _has_bright_hud_crop(screen: MatLike, rect: Rect) -> bool:
    """检查目标 HUD 区域是否存在高亮界面文字，排除被半透明弹窗黑幕遮挡的情况。"""
    crop = cv2_utils.crop_image_only(screen, rect)
    if crop is None or crop.size == 0 or crop.ndim < 3:
        return False
    return float(np.percentile(crop, 99.5)) >= _HUD_MIN_P995_BRIGHTNESS


def _is_wheel_text(text: str) -> bool:
    cleaned = text.replace(' ', '').strip()
    if _match_keywords(cleaned, _WHEEL_KEYWORDS, percent=0.75):
        return True
    return len(cleaned) >= 4 and '快捷' in cleaned and ('輪' in cleaned or '盤' in cleaned or '盘' in cleaned)


def detect_traditional_big_world(ctx, screen: MatLike) -> str | None:
    """用繁简通用大世界 HUD 文本兜底识别「大世界-普通 / 大世界-勘域」。"""
    if screen is None or screen.ndim < 3:
        return None

    beacon_hit = False
    if _has_bright_hud_crop(screen, _WORLD_HUD_BEACON_RECT):
        beacon_matches = ctx.ocr_service.get_ocr_result_list(
            screen, rect=_WORLD_HUD_BEACON_RECT, crop_first=True,
        )
        beacon_hit = any(_match_keywords(m.data, _BEACON_KEYWORDS, percent=0.75) for m in beacon_matches)
        if beacon_hit:
            return '大世界-勘域'

    if _has_bright_hud_crop(screen, _WORLD_HUD_BOTTOM_LEFT_RECT):
        left_matches = ctx.ocr_service.get_ocr_result_list(
            screen, rect=_WORLD_HUD_BOTTOM_LEFT_RECT, crop_first=True,
        )
        has_camera = any(_match_keywords(m.data, _CAMERA_KEYWORDS, percent=1.0) for m in left_matches)
        has_wheel = any(_is_wheel_text(m.data) for m in left_matches)
        if has_camera and has_wheel:
            return '大世界-勘域' if beacon_hit else '大世界-普通'

    return None


def _wrap_check_screen_to_interact(original: Callable) -> Callable:
    _TARGET_WORDS: list[str] = [
        '取消',
        '確認',
        '確定',
        '領取01', '已領取01',
        '領取02', '已領取02',
        '領取03', '已領取03',
        '領取60', '已領取60',
        '領取120', '已領取120',
        '01', '02', '03', '04', '05', '06', '07',
        '領取', '已領取', '待領取',
        '今日到帳',
        '驚喜補給',
        '繼續連線', '繼續連接',
    ]
    _BASE_IGNORE: list[str] = [
        '已領取', '待領取',
        '已領取01', '已領取02', '已領取03', '已領取60', '已領取120',
        '01', '02', '03', '04', '05', '06', '07',
    ]

    @functools.wraps(original)
    def patched(self, screen: MatLike) -> OperationRoundResult | None:
        captured_ocr_map: dict | None = None
        ocr_obj = getattr(self.ctx, 'ocr', None)
        orig_run_ocr = getattr(ocr_obj, 'run_ocr', None)

        if callable(orig_run_ocr):
            def _capture_run_ocr(img, *args, **kwargs):
                nonlocal captured_ocr_map
                res = orig_run_ocr(img, *args, **kwargs)
                if img is screen:
                    captured_ocr_map = res
                return res

            ocr_obj.run_ocr = _capture_run_ocr
            try:
                result = original(self, screen)
            finally:
                ocr_obj.run_ocr = orig_run_ocr
        else:
            result = original(self, screen)

        if result is not None:
            return result

        ocr_result_map = captured_ocr_map if captured_ocr_map is not None else self.ctx.ocr.run_ocr(screen)
        ignore_list = _BASE_IGNORE + self.interact_ignore_word_list
        match_word, match_mrl = ocr_utils.match_word_list_by_priority(
            ocr_result_map,
            _TARGET_WORDS,
            ignore_list=ignore_list,
        )
        if match_word is not None and match_mrl is not None and match_mrl.max is not None:
            if '領取' in match_word:
                self.interact_ignore_word_list.append(match_word)
            time.sleep(0.5)
            self.ctx.controller.click(match_mrl.max.center)
            return self.round_wait(status=match_word, wait=1)

        return None

    setattr(patched, _PATCH_MARK_ATTR, True)
    return patched


def _wrap_is_in_big_world(original: Callable) -> Callable:
    @functools.wraps(original)
    def patched(self, screen: MatLike) -> OperationRoundResult | None:
        result = original(self, screen)
        if result is not None:
            return result

        detected = detect_traditional_big_world(self.ctx, screen)
        if detected is not None:
            self.ctx.screen_loader.update_current_screen_name(detected)
            return self.round_success('大世界', wait=1)

        return None

    setattr(patched, _PATCH_MARK_ATTR, True)
    return patched


_WRAPPERS: dict[str, Callable[[Callable], Callable]] = {
    'check_login_related': _wrap_check_login_related,
    'check_enter_click_status_text': _wrap_check_enter_click_status_text,
    'check_game_data_updated': _wrap_check_game_data_updated,
    'match_login_error': _wrap_match_login_error,
    'check_screen_to_interact': _wrap_check_screen_to_interact,
    'is_in_big_world': _wrap_is_in_big_world,
}


def apply_login_patch() -> bool:
    """为 EnterGame 挂载繁体登录与大世界识别补丁；重复或热重载调用不会重复叠加包裹。"""
    from zzz_od.operation.enter_game.enter_game import EnterGame

    state: dict[str, Callable] = getattr(EnterGame, _STATE_ATTR, None) or {}
    setattr(EnterGame, _STATE_ATTR, state)

    applied: list[str] = []
    for name, wrapper in _WRAPPERS.items():
        if name not in state:
            fn = getattr(EnterGame, name, None)
            if fn is None:
                log.warning('繁体登录识别补丁：EnterGame 缺少方法 %s，跳过', name)
                continue
            # 若已是自身遗留包装，避免记录包装器导致套娃
            if getattr(fn, _PATCH_MARK_ATTR, False):
                continue
            state[name] = fn

        original = state[name]
        setattr(EnterGame, name, wrapper(original))
        applied.append(name)

    if not applied:
        return False
    log.info('自动简繁切换：繁体登录识别补丁已生效：%s', ', '.join(applied))
    return True
