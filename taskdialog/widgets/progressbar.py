from PySide6 import QtCore, QtWidgets, QtGui

from ..config import TaskDialogProgressBarState as State

_COLORS = {State.Paused: "#9d5d00", State.Error: "#c42b1c"}

class ProgressBar(QtWidgets.QProgressBar):
	"""A progress bar with normal, paused, error and marquee states."""

	#: Emitted with the new progress state.
	stateChanged = QtCore.Signal(object)
	#: Emitted with the new value, including fractional steps.
	valueChanged = QtCore.Signal(float)

	def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
		super().__init__(parent, objectName="progress", textVisible=False)
		self._minimum = 0
		self._maximum = 100
		self._value = -1
		self._STATE = State.Hidden
		self._POSITION = 0
		self._marqueeTimer = QtCore.QTimer(self, interval=30, timeout=self._Advance)
		self.hide()

	def minimum(self) -> float:
		"""Return the lower bound."""
		return self._minimum

	def maximum(self) -> float:
		"""Return the upper bound."""
		return self._maximum

	def setRange(self, minimum: float, maximum: float) -> None:
		"""Set both bounds, allowing fractional steps."""
		self._minimum = minimum
		self._maximum = max(minimum, maximum)
		if not minimum <= self._value <= self._maximum: self.reset()
		else: self.update()

	def setMinimum(self, minimum: float) -> None:
		"""Set the lower bound."""
		self.setRange(minimum, self._maximum)

	def setMaximum(self, maximum: float) -> None:
		"""Set the upper bound."""
		self.setRange(min(self._minimum, maximum), maximum)

	def reset(self) -> None:
		"""Clear the progress indication."""
		self._value = self._minimum - 1
		self.update()

	def value(self) -> float:
		"""Return the current value in the configured range."""
		return self._value

	def setValue(self, value: float) -> None:
		"""Update the progress together with pending layout changes."""
		if value == self._value or not self._minimum <= value <= self._maximum: return
		self._value = value
		self.update()
		self.valueChanged.emit(value)

	def _ScaledValue(self, scale):
		if self._value < self._minimum: return 0
		if self._value == self._maximum: return scale
		return (self._value - self._minimum) * scale / (self._maximum - self._minimum)

	def text(self) -> str:
		"""Format the value, range and percentage using the progress bar format."""
		if self._value < self._minimum: return ""
		span = self._maximum - self._minimum
		percent = int(self._ScaledValue(100))
		text = self.format().replace("%p", str(percent))
		return text.replace("%v", str(self._value).removesuffix(".0")).replace("%m", str(span).removesuffix(".0"))

	def initStyleOption(self, option):
		super().initStyleOption(option)
		# Qt styles accept only integer progress values.
		option.minimum = 0
		option.maximum = 1_000_000
		option.progress = round(self._ScaledValue(option.maximum))

	def setState(self, state: State) -> None:
		"""Change the display state and emit stateChanged if it changed."""
		if state == self._STATE: return
		if state == State.MarqueePaused and self._STATE != State.Marquee: self._POSITION = 0
		self._STATE = state
		hidden = state == State.Hidden
		if self.isHidden() != hidden: self.setHidden(hidden)
		self._SyncTimer()
		self.update()
		self.stateChanged.emit(state)

	#: The current TaskDialogProgressBarState.
	state = QtCore.Property(object, lambda self: self._STATE, setState, notify=stateChanged)

	def event(self, event):
		if event.type() in (QtCore.QEvent.Show, QtCore.QEvent.Hide): self._SyncTimer()
		return super().event(event)

	def _SyncTimer(self):
		if self.isVisible() and self._STATE == State.Marquee:
			self._marqueeTimer.start()
		else: self._marqueeTimer.stop()

	def _Advance(self):
		self._POSITION += 6
		if self._POSITION >= self.width() + min(self.width(), 120): self._POSITION = 0
		self.update()

	def sizeHint(self):
		hint = super().sizeHint()
		if self.style().objectName() in ("windowsvista", "windows11") and not self.isTextVisible():
			hint.setHeight(round(self.fontMetrics().height() * .94))
		return hint

	minimumSizeHint = sizeHint

	def paintEvent(self, event):
		style = self.style().objectName()
		vista = style == "windowsvista"
		text = self.isTextVisible()
		busy = self._STATE in (State.Marquee, State.MarqueePaused)
		styled = self.testAttribute(QtCore.Qt.WA_StyleSheetTarget)
		if styled and not busy: return super().paintEvent(event)
		if self._STATE == State.Normal and style != "windows11" and (text or not vista):
			return super().paintEvent(event)

		area = QtCore.QRectF(self.rect())
		slim = style == "macos" and not text
		radius = 3 if slim else 0
		if not styled:
			if slim: area.setRect(0, area.center().y() - radius, area.width(), 2 * radius)
			else:
				margin = 1 / self.devicePixelRatioF()
				area.adjust(margin, margin, -margin, -margin)
		if busy:
			width = min(area.width(), 120)
			offset = self._POSITION - width
			if not vista and self._STATE == State.MarqueePaused and not self._POSITION:
				offset = (area.width() - width) / 2
		else:
			width = self._ScaledValue(area.width())
			offset = 0
		if self.isRightToLeft() != self.invertedAppearance(): offset = area.width() - width - offset
		filled = QtCore.QRectF(area.x() + offset, area.y(), width, area.height()).intersected(area)

		if styled:
			option = QtWidgets.QStyleOptionProgressBar()
			self.initStyleOption(option)
			with QtWidgets.QStylePainter(self) as painter:
				painter.drawControl(QtWidgets.QStyle.CE_ProgressBarGroove, option)
				option.minimum, option.maximum, option.progress = 0, 100, 100
				option.rect = filled.toRect()
				painter.drawControl(QtWidgets.QStyle.CE_ProgressBarContents, option)
			return

		palette = self.palette()
		light = palette.base().color().lightness() > 128
		painter = QtWidgets.QStylePainter(self)
		painter.setPen(QtCore.Qt.NoPen)
		if slim:
			painter.setRenderHint(QtWidgets.QStylePainter.Antialiasing)
			painter.setBrush(QtGui.QColor(0, 0, 0, 20) if light else QtGui.QColor(255, 255, 255, 26))
		else:
			painter.fillRect(self.rect(), QtGui.QColor("#bcbcbc") if light else palette.mid())
			painter.setBrush(QtGui.QColor("#e6e6e6") if light else palette.alternateBase())
		painter.drawRoundedRect(area, radius, radius)
		if palette.isBrushSet(QtGui.QPalette.Active, QtGui.QPalette.Highlight):
			color = palette.highlight().color()
		elif (style == "windows11" and self._STATE == State.Normal) or (busy and not vista):
			color = palette.accent().color() if slim or style == "windows11" else palette.highlight().color()
		else:
			color = QtGui.QColor(_COLORS.get(self._STATE, "#0f7b0f"))
			if not light: color = color.lighter(160)
		painter.setBrush(color)
		painter.drawRoundedRect(filled, radius, radius)
		if busy and vista and self._POSITION and light:
			gloss = QtGui.QLinearGradient(0, self.height() - 7, 0, self.height())
			for position, alpha in ((0, 0), (.5, 35), (1, 50)):
				gloss.setColorAt(position, QtGui.QColor(255, 255, 255, alpha))
			painter.fillRect(self.rect(), gloss)
		elif not busy and text:
			painter.setPen(palette.text().color())
			painter.drawText(area, QtCore.Qt.AlignCenter, self.text())
			painter.setClipRect(filled)
			painter.setPen(QtCore.Qt.black if color.lightness() > 140 else QtCore.Qt.white)
			painter.drawText(area, QtCore.Qt.AlignCenter, self.text())
		painter.end()
