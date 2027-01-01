import ctypes, os, sys
from dataclasses import dataclass
from enum import Enum, auto
from functools import cache
from pathlib import Path

from PySide6 import QtWidgets, QtGui

class TaskDialogStandardIcon(Enum):
	"""Standard message symbols and colored banners."""

	None_ = auto()  #: Omit the icon.
	Information = auto()  #: Information symbol.
	Warning = auto()  #: Warning symbol.
	Error = auto()  #: Error symbol.
	Question = auto()  #: Question mark.
	Success = auto()  #: Success symbol.
	Shield = auto()  #: Elevation shield.
	ShieldBlueBar = auto()  #: Blue shield banner.
	ShieldGrayBar = auto()  #: Gray shield banner.
	ShieldWarningYellowBar = auto()  #: Yellow warning banner.
	ShieldErrorRedBar = auto()  #: Red error banner.
	ShieldSuccessGreenBar = auto()  #: Green success banner.
	LightBlueBar = auto()  #: Light blue banner.

class TaskDialogSvg(Enum):
	"""SVG images bundled with TaskDialog."""

	Information = auto()
	Warning = auto()
	Error = auto()
	Question = auto()
	Success = auto()
	Shield = auto()
	Lock = auto()
	LockWhite = auto()
	ShieldLock = auto()
	ShieldLockWhite = auto()
	Expander = auto()
	ExpanderWhite = auto()
	ShieldWarningYellowBar = auto()
	ShieldErrorRedBar = auto()
	ShieldSuccessGreenBar = auto()

ImageSource = TaskDialogSvg | str | Path | QtGui.QIcon | QtGui.QPixmap

@dataclass(frozen=True)
class TaskDialogIcon:
	"""Light and dark image variants with an optional banner.

	Each image source can be a TaskDialogSvg, a file path, a QIcon or a QPixmap.
	"""

	#: Image for a light background.
	light: ImageSource | None = None
	#: Image for a dark background.
	dark: ImageSource | None = None
	#: Optional banner behind the heading.
	banner: TaskDialogStandardIcon | None = None

Icon = TaskDialogStandardIcon | ImageSource | TaskDialogIcon | None
IconOverrides = dict[TaskDialogStandardIcon, ImageSource | TaskDialogIcon]

ICON_DIR = Path(__file__).parent / "res"
_VISTA = {TaskDialogStandardIcon.Information: 81, TaskDialogStandardIcon.Warning: 84, TaskDialogStandardIcon.Error: 98}
_STANDARD = {
	TaskDialogStandardIcon.Information: QtWidgets.QStyle.SP_MessageBoxInformation,
	TaskDialogStandardIcon.Warning: QtWidgets.QStyle.SP_MessageBoxWarning,
	TaskDialogStandardIcon.Error: QtWidgets.QStyle.SP_MessageBoxCritical,
	TaskDialogStandardIcon.Question: None if sys.platform == "darwin" else QtWidgets.QStyle.SP_MessageBoxQuestion,
	TaskDialogStandardIcon.Success: None if sys.platform in ("darwin", "win32") else QtWidgets.QStyle.SP_DialogApplyButton,
	TaskDialogStandardIcon.Shield: None if sys.platform == "linux" else QtWidgets.QStyle.SP_VistaShield,
}
# Windows resource ID and the two ends of the banner gradient.
BANNERS = {
	TaskDialogStandardIcon.LightBlueBar: (None, (219, 228, 243), (0, 43, 85)),
	TaskDialogStandardIcon.ShieldBlueBar: (None, (4, 80, 130), (29, 121, 134)),
	TaskDialogStandardIcon.ShieldGrayBar: (78, (157, 143, 133), (165, 153, 145)),
	TaskDialogStandardIcon.ShieldWarningYellowBar: (107, (242, 177, 0), (255, 206, 73)),
	TaskDialogStandardIcon.ShieldErrorRedBar: (105, (172, 1, 0), (228, 1, 0)),
	TaskDialogStandardIcon.ShieldSuccessGreenBar: (106, (21, 118, 21), (58, 151, 64)),
}

@cache
def WindowsIcon(group):
	icon = QtGui.QIcon()
	root = os.getenv("SYSTEMROOT")
	if sys.platform == "win32" and root:
		path = str(Path(root) / "SystemResources" / "imageres.dll.mun")
		for size in (256, 64, 48, 40, 32, 24, 20, 16):
			handle = ctypes.c_void_p()
			ctypes.windll.shell32.SHDefExtractIconW(path, -group, 0, ctypes.byref(handle), None, size)
			if handle.value:
				try:
					icon.addPixmap(QtGui.QPixmap.fromImage(QtGui.QImage.fromHICON(handle.value)))
				finally:
					ctypes.windll.user32.DestroyIcon(handle)
	return icon

@cache
def svgIcon(svg: TaskDialogSvg) -> QtGui.QIcon:
	return QtGui.QIcon(str(ICON_DIR / f"{svg.name}.svg"))

def bannerSymbol(icon: Icon) -> TaskDialogStandardIcon | None:
	if isinstance(icon, TaskDialogIcon): icon = icon.banner
	elif isinstance(icon, TaskDialogSvg):
		icon = TaskDialogStandardIcon.__members__.get(icon.name)
	return icon if isinstance(icon, TaskDialogStandardIcon) and icon in BANNERS else None

def fallbackSvg(symbol: TaskDialogStandardIcon, dark: bool = False) -> TaskDialogSvg:
	lock = sys.platform in ("linux", "darwin")
	if lock and symbol == TaskDialogStandardIcon.Shield:
		return TaskDialogSvg.LockWhite if dark else TaskDialogSvg.Lock
	if symbol == TaskDialogStandardIcon.ShieldBlueBar:
		return TaskDialogSvg.ShieldLockWhite if lock else TaskDialogSvg.Shield
	if symbol == TaskDialogStandardIcon.ShieldGrayBar:
		return TaskDialogSvg.ShieldLock if lock else TaskDialogSvg.Shield
	return TaskDialogSvg[symbol.name]

def resolveIcon(dialog, icon: Icon) -> QtGui.QIcon:
	if icon is None or icon in (TaskDialogStandardIcon.None_, TaskDialogStandardIcon.LightBlueBar): return QtGui.QIcon()
	dark = dialog.palette().window().color().lightness() < 128
	symbol = icon if isinstance(icon, TaskDialogStandardIcon) else None
	if symbol: icon = dialog.iconOverrides.get(symbol, symbol)
	if isinstance(icon, TaskDialogIcon):
		variant = icon.dark if dark else icon.light
		icon = variant or symbol or icon.light or icon.dark
	if isinstance(icon, TaskDialogSvg): return QtGui.QIcon(svgIcon(icon))
	if isinstance(icon, (str, Path)):
		image = QtGui.QIcon(str(icon))
		icon = symbol if image.pixmap(16).isNull() else image
	if not isinstance(icon, TaskDialogStandardIcon):
		return QtGui.QIcon(icon) if icon is not None else QtGui.QIcon()

	fallback = svgIcon(fallbackSvg(icon, dark))
	if dialog.useFallbackIcons: return QtGui.QIcon(fallback)
	if icon == TaskDialogStandardIcon.Shield and sys.platform == "darwin":
		return QtGui.QIcon.fromTheme("lock.fill", fallback)
	style = dialog.style()
	if icon in BANNERS or (icon in _VISTA and style.objectName() == "windowsvista"):
		group = BANNERS[icon][0] if icon in BANNERS else _VISTA[icon]
		image = WindowsIcon(group) if group else fallback
	else:
		standard = _STANDARD[icon]
		image = style.standardIcon(standard, None, dialog) if standard else fallback
	return QtGui.QIcon(fallback if image.isNull() else image)
