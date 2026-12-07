"""设置界面的 1080p 坐标与双语关键字常量（自动简繁切换用），「画面」「其他」「语言」页共用。

这里的坐标全部是 1080p 基准下的实机测量值。框架在截图时会把任意 16:9 分辨率的
画面拉伸到 1920x1080 再识别，点击时又按实际窗口尺寸换算回去，所以只需要维护一套
1080p 坐标，2K / 4K 无需单独适配。
"""

from one_dragon.base.geometry.point import Point
from one_dragon.base.geometry.rectangle import Rect
from one_dragon.utils import str_utils


class GraphicsRow:
    """设置页签里的一行下拉选项。

    一行 = 一个标签 + 一个当前值 + 展开后的一列候选项。
    支持简繁双语展示文字和常见 OCR 变体映射到统一规范值。
    """

    def __init__(
        self,
        config_key: str,
        label: str,
        row_cy: int,
        options: tuple[str, ...],
        aliases: dict[str, tuple[str, ...]] | None = None,
        label_keywords: tuple[str, ...] = (),
    ) -> None:
        self.config_key: str = config_key
        self.label: str = label
        self.row_cy: int = row_cy
        self.options: tuple[str, ...] = options
        self.label_keywords: tuple[str, ...] = label_keywords
        self._option_candidates: dict[str, tuple[str, ...]] = {}
        self._alias_to_canonical: dict[str, str] = {}

        alias_map = aliases or {}
        for option in self.options:
            variants: list[str] = [option]
            for alias in alias_map.get(option, ()):
                if alias not in variants:
                    variants.append(alias)
            self._option_candidates[option] = tuple(variants)
            for variant in variants:
                self._alias_to_canonical[variant] = option

    def normalize(self, option: str) -> str:
        """把配置值、快照值或识别文本映射成规范选项值，未知返回空串。"""
        cleaned = option.replace(' ', '').strip()
        if not cleaned:
            return ''
        return self._alias_to_canonical.get(cleaned, '')

    def option_index(self, option: str) -> int:
        """返回选项在游戏下拉框里的下标，未知选项返回 -1。"""
        canonical = self.normalize(option)
        if not canonical:
            return -1
        try:
            return self.options.index(canonical)
        except ValueError:
            return -1

    def value_point(self, row_cy: int | None = None) -> Point:
        """当前值区域的点击点，点这里会展开下拉框。"""
        cy = self.row_cy if row_cy is None else row_cy
        return Point(VALUE_CENTER_X, cy)

    def value_rect(self, row_cy: int | None = None) -> Rect:
        """读取当前值的 OCR 区域。"""
        cy = self.row_cy if row_cy is None else row_cy
        return Rect(VALUE_LEFT, cy - VALUE_HALF_HEIGHT,
                    VALUE_RIGHT, cy + VALUE_HALF_HEIGHT)

    def dropdown_point(self, option: str, row_cy: int | None = None) -> Point | None:
        """展开后某个候选项的点击点，未知选项返回 None。"""
        idx = self.option_index(option)
        if idx < 0:
            return None
        cy = self.row_cy if row_cy is None else row_cy
        return Point(DROPDOWN_ITEM_X, cy + DROPDOWN_OFFSET_Y + DROPDOWN_ROW_HEIGHT * idx)

    def match_ocr_text(self, text: str) -> str:
        """根据值区 OCR 文本识别规范选项值，认不出返回空串。"""
        cleaned = text.replace(' ', '').strip()
        if not cleaned:
            return ''
        for option in self.options:
            for candidate in self._option_candidates[option]:
                if candidate in cleaned:
                    return option
        for option in self.options:
            for candidate in self._option_candidates[option]:
                if str_utils.find_by_lcs(candidate, cleaned, percent=1.0):
                    return option
        return ''


# 大世界画面与暂停菜单入口（兼容普通大世界与勘域）
WORLD_SCREEN_NAME: str = '大世界-普通'
WORLD_MENU_BUTTON_AREA: str = '按钮-菜单'
INVESTIGATION_WORLD_SCREEN_NAME: str = '大世界-勘域'
INVESTIGATION_MENU_BUTTON_AREA: str = '勘域-菜单'
# 暂停菜单底部 tab 条，实机里「设置 / 設定」就在这条带上
PAUSE_BOTTOM_BAR: Rect = Rect(200, 924, 1728, 1058)
PAUSE_MENU_KEYWORDS: tuple[str, ...] = ('设置', '設定', '設置')

# 设置界面的左侧页签列与右侧标签列
TAB_COLUMN: Rect = Rect(130, 170, 290, 700)
LABEL_COLUMN: Rect = Rect(400, 140, 800, 990)

RENDER_TAB_KEYWORDS: tuple[str, ...] = ('画面', '畫面')
RENDER_TAB_POINT: Point = Point(206, 206)
RENDER_PANEL_KEYWORDS: tuple[str, ...] = ('渲染精度', '渲染精細度', '渲染精细度')

LANGUAGE_TAB_KEYWORDS: tuple[str, ...] = ('语言', '語言')
LANGUAGE_TAB_POINT: Point = Point(206, 474)
LANGUAGE_PANEL_KEYWORDS: tuple[str, ...] = ('游戏语言', '遊戲語言')

OTHER_TAB_KEYWORDS: tuple[str, ...] = ('其他',)
OTHER_TAB_POINT: Point = Point(206, 610)
OTHER_PANEL_KEYWORDS: tuple[str, ...] = ('字体选项', '字體選項', '字型選項')

# 设置界面公共点击点（返回按钮实测边界 x=68~155, y=23~78，取中心点）
BACK_POINT: Point = Point(110, 48)
BLANK_POINT: Point = Point(900, 160)

# 当前值区域与下拉面板几何（实测公式：条目 y = 行中心 + 76 + 67 * 下标）
VALUE_CENTER_X: int = 1474
VALUE_LEFT: int = 1430
VALUE_RIGHT: int = 1800
VALUE_HALF_HEIGHT: int = 26
DROPDOWN_ITEM_X: int = 1617
DROPDOWN_OFFSET_Y: int = 76
DROPDOWN_ROW_HEIGHT: int = 67

# 各步骤的等待时间（秒），按实机响应速度定的
MENU_WAIT: float = 2.5
DROPDOWN_OPEN_WAIT: float = 1.4
DROPDOWN_PICK_WAIT: float = 1.6
DROPDOWN_CLOSE_WAIT: float = 0.9
BACK_WAIT: float = 1.2

FPS_ROW: GraphicsRow = GraphicsRow(
    'target_fps',
    '帧率',
    444,
    ('30', '60', '无限制'),
    aliases={
        '无限制': ('无限制', '無限制'),
    },
    label_keywords=('FPS', '帧率', '幀率'),
)
RENDER_SCALE_ROW: GraphicsRow = GraphicsRow(
    'target_render_scale',
    '渲染精度',
    610,
    ('0.8', '1.0', '1.2'),
    label_keywords=('渲染精度', '渲染精細度', '渲染精细度'),
)
ANTIALIAS_ROW: GraphicsRow = GraphicsRow(
    'target_antialias',
    '抗锯齿',
    693,
    ('关闭', 'TAA', 'SMAA'),
    aliases={
        '关闭': ('关闭', '關閉', '開閉', '关閉', '開闭'),
    },
    label_keywords=('抗锯齿', '反鋸齒', '反锯齿'),
)

FONT_ROW: GraphicsRow = GraphicsRow(
    'target_font',
    '字体选项',
    479,
    ('推荐方案', '全局粗体', '全局细体'),
    aliases={
        '推荐方案': ('推荐方案', '推薦方案'),
        '全局粗体': ('全局粗体', '全局粗體', '全域性粗體', '全域粗體'),
        '全局细体': ('全局细体', '全局細體', '全域性細體', '全域細體'),
    },
    label_keywords=('字体选项', '字體選項', '字型選項'),
)

LANGUAGE_ROW: GraphicsRow = GraphicsRow(
    'target_language',
    '游戏语言',
    226,
    ('简体中文', '繁體中文'),
    aliases={
        '简体中文': ('简体中文', '簡體中文'),
        '繁體中文': ('繁體中文', '繁体中文'),
    },
    label_keywords=('游戏语言', '遊戲語言'),
)

ROWS: tuple[GraphicsRow, ...] = (FPS_ROW, RENDER_SCALE_ROW, ANTIALIAS_ROW)
