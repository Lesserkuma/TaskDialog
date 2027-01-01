import ctypes
import sys
from weakref import proxy

from PySide6 import QtCore, QtWidgets, QtGui

from .icons import resolveIcon
from .widgets.view import DialogView

_DWMWA_NCRENDERING_POLICY = 2
_DWMNCRP_USEWINDOWSTYLE = 0
_DWMNCRP_DISABLED = 1

class DialogWindow(QtWidgets.QDialog):
	"""Apply window options and fit the dialog to its screen."""
	_view: DialogView
	_ORIGINAL_WINDOW_ICON = None

	def _ConfigureWindow(self, config):
		self.config = config
		self.setWindowFlag(QtCore.Qt.MSWindowsFixedSizeDialogHint, not config.resizable)
		self.setWindowFlag(QtCore.Qt.WindowMinimizeButtonHint, config.minimize)
		self.setAttribute(QtCore.Qt.WA_ShowWithoutActivating, config.noForeground)
		self._AUTO_SIZE = None
		self._DPI = self.logicalDpiY()
		self.setMinimumSize(config.minimumWidth, 0)
		self.setMaximumSize(config.maximumWidth, 16777215)
		self.setWindowTitle(config.caption)
		self._ApplyWindowIcon()

	def _ApplyWindowIcon(self):
		icon = resolveIcon(self, self.config.windowIcon)
		if not icon.isNull():
			if self._ORIGINAL_WINDOW_ICON is None: self._ORIGINAL_WINDOW_ICON = self.windowIcon()
			self.setWindowIcon(icon)
		elif self._ORIGINAL_WINDOW_ICON is not None:
			self.setWindowIcon(self._ORIGINAL_WINDOW_ICON)
			self._ORIGINAL_WINDOW_ICON = None

	@QtCore.Slot()
	def open(self) -> None:
		"""Show a modal dialog without blocking. Connect to finished to handle the result."""
		if QtWidgets.QApplication.platformName() != "cocoa": return super().open()
		# A window-modal dialog on macOS is a sheet without its own title bar.
		previous = self.windowModality()
		self.setWindowModality(QtCore.Qt.ApplicationModal)
		dialog = proxy(self)
		self.finished.connect(lambda: dialog.setWindowModality(previous), QtCore.Qt.SingleShotConnection)
		self.setResult(QtWidgets.QDialog.Rejected)
		self.show()

	def _DeferWindowFrame(self, defer):
		if not self.isWindow() or QtWidgets.QApplication.platformName() != "windows": return
		# With a client-side title bar, disabling DWM lets Windows flash a system
		# caption over an unpainted black client area before Qt draws the first frame.
		if self._view.HasCustomTitleBar(): return
		# During ShowWindow, DWM can briefly draw the dialog's border and shadow at (0, 0).
		policy = ctypes.c_int(_DWMNCRP_DISABLED if defer else _DWMNCRP_USEWINDOWSTYLE)
		ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(self.winId()), _DWMWA_NCRENDERING_POLICY,
			ctypes.byref(policy), ctypes.sizeof(policy))

	def _CenterWindow(self):
		area = self.screen().availableGeometry()
		parent = self.parentWidget() if self.config.relative else None
		# Before the first paint, frameGeometry() and move() can still include the
		# system caption even though the custom title bar is inside the client area.
		custom = self._view.HasCustomTitleBar()
		frame = self.rect() if custom else self.frameGeometry()
		frame.moveCenter(parent.window().frameGeometry().center() if parent else area.center())
		x = max(area.left(), min(frame.left(), area.right() - frame.width() + 1))
		y = max(area.top(), min(frame.top(), area.bottom() - frame.height() + 1))
		if custom: self.setGeometry(x, y, frame.width(), frame.height())
		else: self.move(x, y)

	def hasHeightForWidth(self) -> bool:
		"""Standalone windows account for text wrapping in sizeHint() instead."""
		return not self.isWindow() and super().hasHeightForWidth()

	def sizeHint(self) -> QtCore.QSize:
		"""Calculate the preferred size for the content and available screen space."""
		if not hasattr(self, "_view"): return super().sizeHint()
		area = self.screen().availableGeometry()
		layout = self._view.layout()
		minimum = layout.minimumSize()
		config = self.config
		if config.sizeToContent and not config.dialogUnits:
			# Match QMessageBox's wrap threshold, maximum width and title allowance.
			soft = min(area.width() // 2, 420 if sys.platform == "darwin" else 500)
			limit = area.width() if area.width() <= 1024 else min(area.width() - 480, 1000)
			metrics = QtGui.QFontMetrics(QtWidgets.QApplication.font("QMdiSubWindowTitleBar"))
			preferred = max(self._view.ContentWidth(soft), metrics.horizontalAdvance(self.windowTitle()) + 50)
		else:
			preferred = self._view.PreferredWidth()
			limit = int(area.width() * .98)
		limit = min(config.maximumWidth, limit)
		width = min(limit, max(config.minimumWidth, preferred, minimum.width()))
		frame = self.frameGeometry().height() - self.height()
		available = area.height() - max(frame, 2 * self.fontMetrics().height())
		height = layout.totalHeightForWidth(width)
		if height < 0: height = layout.sizeHint().height()
		elif height > available and not config.dialogUnits and not config.sizeToContent:
			# Give wrapped content more room before scrolling individual sections.
			high = min(limit, area.width() * 2 // 3)
			while width < high:
				mid = (width + high) // 2
				if layout.totalHeightForWidth(mid) > available: width = mid + 1
				else: high = mid
			height = layout.totalHeightForWidth(width)
		return QtCore.QSize(width, min(max(height, minimum.height()), available))

	def _FitWindow(self, *, syncWindow=False):
		# macOS can report a fixed-size dialog as zoomed at its own size limit.
		config = self.config
		if not self.isWindow() or (config.resizable and self.isMaximized()):
			self.updateGeometry()
			return
		if self._AUTO_SIZE is None:
			config.minimumWidth, config.maximumWidth = self.minimumWidth(), self.maximumWidth()
		previous = self.size()
		size = self.sizeHint()
		custom = config.resizable and self._AUTO_SIZE is not None and previous != self._AUTO_SIZE
		if syncWindow and not custom and previous.width() != size.width():
			# Let the content wrap at the destination width before resizing the native window.
			self._view.resize(size)
			size = self.sizeHint()
		if config.resizable:
			minimum = self._view.layout().minimumSize()
			minimum.setWidth(max(config.minimumWidth, min(size.width(), minimum.width())))
			self.setMinimumSize(minimum)
			self.resize(previous * (self.logicalDpiY() / self._DPI) if custom else size)
		else: self.setFixedSize(size)
		if self.width() > previous.width() or self.height() > previous.height():
			frame = self.frameGeometry()
			area = self.screen().availableGeometry()
			dx = max(0, frame.right() - area.right())
			dy = max(0, frame.bottom() - area.bottom())
			if dx or dy: self.move(frame.x() - dx, frame.y() - dy)
		self._AUTO_SIZE = size
		self._DPI = self.logicalDpiY()
		# A pending native resize can otherwise override the layout after a DPI change.
		if syncWindow:
			if not config.resizable and self.size() != size: self.resize(size)
			window = self.windowHandle()
			if window and window.size() != self.size(): window.resize(self.size())
		self.updateGeometry()
