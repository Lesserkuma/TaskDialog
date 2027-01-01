from PySide6 import QtCore, QtWidgets, QtGui

from .style import STYLE_EVENTS, AccentColor, DialogStyle, HeadingFont, Metric

class LinkLabel(QtWidgets.QLabel):
	"""Allow a path or other unbroken word to wrap within the available width."""

	mnemonicText = ""
	WRAP_FLAGS = QtCore.Qt.TextWordWrap | QtCore.Qt.TextWrapAnywhere

	def minimumSizeHint(self):
		return QtCore.QSize(0, super().minimumSizeHint().height())

	def heightForWidth(self, width):
		if width >= super().minimumSizeHint().width(): return super().heightForWidth(width)
		bounds = QtCore.QRect(0, 0, max(1, width), 16777215)
		return self.fontMetrics().boundingRect(bounds, self.WRAP_FLAGS, self.text()).height()

	def paintEvent(self, event):
		wrap = self.width() < super().minimumSizeHint().width()
		underline = self.mnemonicText and self.style().styleHint(QtWidgets.QStyle.SH_UnderlineShortcut, None, self)
		if not wrap and not underline: return super().paintEvent(event)
		flags = int(self.alignment()) | (self.WRAP_FLAGS if wrap else QtCore.Qt.TextWordWrap)
		if underline: flags |= QtCore.Qt.TextShowMnemonic
		palette = self.palette()
		role = self.foregroundRole()
		if self.testAttribute(QtCore.Qt.WA_StyleSheetTarget) and palette.isBrushSet(palette.currentColorGroup(), QtGui.QPalette.WindowText):
			role = QtGui.QPalette.WindowText
		with QtWidgets.QStylePainter(self) as painter:
			painter.setPen(palette.color(role))
			painter.drawText(self.rect(), flags, self.mnemonicText if underline else self.text())

class CommandLinkButton(QtWidgets.QPushButton):
	"""A keyboard-accessible command link with a wrapping title and optional description."""

	_styledDescription = False

	def __init__(self, text: str = "", descriptionText: str = "", parent: QtWidgets.QWidget | None = None,
		*, arrow: bool = True, descriptionItalic: bool = False) -> None:
		super().__init__(parent, autoDefault=False, focusPolicy=QtCore.Qt.StrongFocus)
		self.setAttribute(QtCore.Qt.WA_Hover)
		self.setAttribute(QtCore.Qt.WA_MacShowFocusRect, False)
		self.setAttribute(QtCore.Qt.WA_LayoutUsesWidgetRect)
		self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
		layout = QtWidgets.QGridLayout(self)
		self._lblSymbol = QtWidgets.QLabel(objectName="symbol")
		self._lblTitle = LinkLabel(objectName="title", wordWrap=True)
		self._lblDescription = LinkLabel(objectName="description", wordWrap=True)
		for label in (self._lblSymbol, self._lblTitle, self._lblDescription):
			label.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
			label.setTextFormat(QtCore.Qt.PlainText)
			label.setForegroundRole(QtGui.QPalette.Text)
		layout.addWidget(self._lblSymbol, 0, 0, QtCore.Qt.AlignVCenter)
		layout.addWidget(self._lblTitle, 0, 1)
		layout.addWidget(self._lblDescription, 1, 1)
		layout.setColumnStretch(1, 1)
		self._SHOW_ARROW = arrow
		self.setText(text)
		if descriptionItalic: self.setDescriptionItalic(True)
		self.setDescriptionText(descriptionText)

	def setText(self, text: str) -> None:
		"""Set the command link title."""
		super().setText(text)
		# Keep the mnemonic on the button, but display && as a literal ampersand.
		title = "&".join(part.replace("&", "") for part in text.split("&&"))
		self._lblTitle.mnemonicText = text if title != text else ""
		self._lblTitle.setText(title)
		self._lblTitle.update()
		self.setAccessibleName(title)

	def setDescriptionText(self, text: str) -> None:
		"""Set the second line of text below the title."""
		self.setAccessibleDescription(text)
		self._lblDescription.setVisible(bool(text))
		self._Refresh()

	def setDescriptionItalic(self, italic: bool) -> None:
		"""Use italics for the description."""
		font = self._lblDescription.font()
		font.setItalic(italic)
		self._lblDescription.setFont(font)

	def setDefault(self, default):
		super().setDefault(default)
		if DialogStyle(self): self._Refresh()

	def titleWidth(self) -> int:
		"""Return the width of the longest title line in pixels."""
		metrics = self._lblTitle.fontMetrics()
		return max(map(metrics.horizontalAdvance, self._lblTitle.text().splitlines()), default=0)

	def sizeHint(self):
		return self.layout().sizeHint()

	def minimumSizeHint(self):
		return self.layout().minimumSize()

	def isArrowVisible(self) -> bool:
		"""Return whether the command link uses an arrow."""
		return self._SHOW_ARROW

	def setArrowVisible(self, visible: bool) -> None:
		"""Show or hide the arrow."""
		self._SHOW_ARROW = visible
		self._Refresh()

	def setIcon(self, icon: QtGui.QIcon) -> None:
		"""Replace the arrow with a custom icon."""
		super().setIcon(icon)
		self._Refresh()

	def _Refresh(self):
		icon = self.icon()
		size = self.fontMetrics().height()
		symbol = self._SHOW_ARROW or not icon.isNull()
		windows = self.style().objectName() == "windowsvista"
		description = self.accessibleDescription()
		shift = int(not description)
		layout = self.layout()
		theme = DialogStyle(self)
		self._lblTitle.setFont(theme.font(self.font(), "command") if theme else HeadingFont(self.font()))
		if theme or self._styledDescription:
			font = theme.font(self.font(), "secondary") if theme else QtGui.QFont()
			font.setItalic(self._lblDescription.font().italic())
			self._lblDescription.setFont(font)
			self._styledDescription = bool(theme)
		line = self._lblTitle.fontMetrics().height() + shift
		if theme:
			size, inset = theme.linkIcon, theme.linkInset
			top = bottom = theme.linkPadding
			line, spacing, gap = theme.linkLine, theme.descriptionGap, theme.linkIconGap
		elif windows:
			inset = size // 4 if symbol else 7
			top = Metric(size, 10, 11, 10, 11) - shift
			bottom = 10 + (shift if size == 32 else 0)
			spacing, gap = Metric(size, 0, 1, 2, 2), 13
		else:
			inset = top = bottom = gap = size // 2
			spacing = size // 6
		layout.setContentsMargins(inset, top, inset, bottom)
		layout.setHorizontalSpacing(gap)
		layout.setRowMinimumHeight(0, line)
		layout.setVerticalSpacing(spacing)
		self._lblSymbol.setFixedSize(size, size)
		self._lblSymbol.setVisible(symbol)
		self._lblSymbol.setPixmap(icon.pixmap(self._lblSymbol.size(), self.devicePixelRatioF()))
		palette = self.palette()
		light_windows = windows and palette.base().color().lightness() > 128
		disabled = QtGui.QColor("#7e859c") if light_windows else palette.color(QtGui.QPalette.Disabled, QtGui.QPalette.Text)
		if theme:
			title, detail = theme.commandColor(palette, self.isDefault()), theme.secondary(palette)
		else:
			title = QtGui.QColor("#0078d7") if light_windows else AccentColor(palette)
			detail = title if windows else None
		rtl = self.isRightToLeft()
		self._lblDescription.setText("\u200f" + description if rtl and description else description)
		for label, color in ((self._lblTitle, title), (self._lblDescription, detail)):
			label.setAlignment(QtCore.Qt.AlignAbsolute | QtCore.Qt.AlignVCenter | (QtCore.Qt.AlignRight if rtl else QtCore.Qt.AlignLeft))
			if label.testAttribute(QtCore.Qt.WA_StyleSheetTarget): continue
			colors = self.palette()
			if color is not None:
				colors.setColor(QtGui.QPalette.Text, color)
				colors.setColor(QtGui.QPalette.Disabled, QtGui.QPalette.Text, disabled)
			label.setPalette(colors)
		self.update()

	def changeEvent(self, event):
		super().changeEvent(event)
		if hasattr(self, "_SHOW_ARROW") and event.type() in STYLE_EVENTS: self._Refresh()

	def paintEvent(self, event):
		painter = QtWidgets.QStylePainter(self)
		painter.setRenderHint(QtWidgets.QStylePainter.Antialiasing)
		theme = DialogStyle(self)
		active = self.underMouse() or self.isDown()
		if self.testAttribute(QtCore.Qt.WA_StyleSheetTarget):
			option = QtWidgets.QStyleOptionButton()
			self.initStyleOption(option)
			painter.drawControl(QtWidgets.QStyle.CE_PushButtonBevel, option)
		elif theme:
			theme.drawCommandLink(painter, self)
		elif self.isEnabled() and (active or self.hasFocus() or self.isDefault()):
			color = self._lblTitle.palette().text().color()
			windows = self.style().objectName() == "windowsvista"
			if active:
				color.setAlphaF(.14 if self.isDown() else .06)
				painter.setBrush(color)
			color.setAlphaF(.55 if active or (not windows and self.hasFocus()) else .25)
			edge = 1 / self.devicePixelRatioF() if windows else 1
			painter.setPen(QtGui.QPen(color, edge))
			radius = 0 if windows else self.fontMetrics().height() / 3
			painter.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(edge / 2, edge / 2, -edge / 2, -edge / 2),
				radius, radius)
		if self.icon().isNull() and self._SHOW_ARROW:
			rect = self._lblSymbol.geometry()
			title = self._lblTitle
			metrics = title.fontMetrics()
			top = title.y() + (title.height() - title.heightForWidth(title.width())) / 2
			painter.translate(rect.center().x() + .5, top + metrics.ascent() - metrics.capHeight() / 2)
			if self.isRightToLeft(): painter.scale(-1, 1)
			if theme:
				theme.drawCommandArrow(painter, self)
			else:
				scale = rect.width() / 20
				painter.scale(scale, scale)
				color = self._lblTitle.palette().text().color()
				painter.setPen(QtGui.QPen(color, 1.4, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap, QtCore.Qt.RoundJoin))
				painter.drawLine(-8, 0, 8, 0)
				painter.drawLine(3, -5, 8, 0)
				painter.drawLine(3, 5, 8, 0)
		painter.end()
