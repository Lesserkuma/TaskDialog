from math import ceil

from PySide6 import QtCore, QtWidgets, QtGui

from .style import AccentColor, DialogStyle, HeadingFont, SetWrappingPolicy

class TextBlock(QtWidgets.QTextBrowser):
	"""Wrap even long paths and URLs without inserting characters into copied text."""

	rawText = LAYOUT_TEXT = ""

	def __init__(self, name, text, textFormat, parent):
		super().__init__(parent, objectName=name, frameShape=QtWidgets.QFrame.NoFrame, openLinks=False,
			horizontalScrollBarPolicy=QtCore.Qt.ScrollBarAlwaysOff,
			verticalScrollBarPolicy=QtCore.Qt.ScrollBarAsNeeded, tabChangesFocus=True)
		self.verticalScrollBar().rangeChanged.connect(self.CheckScroll, QtCore.Qt.QueuedConnection)
		self.viewport().setAutoFillBackground(False)
		self.document().setDocumentMargin(0)
		SetWrappingPolicy(self, QtWidgets.QSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred))
		self.TEXT_FORMAT = textFormat
		self.HAS_LINK = False
		self.SIZES = {}
		if name == "heading": self.setFont(HeadingFont(parent.font()))
		if text: self.setText(text)
		else: self.setFocusPolicy(QtCore.Qt.NoFocus)

	def setText(self, text, *, resize=True):
		self.rawText = text
		markdown = self.TEXT_FORMAT == QtCore.Qt.MarkdownText
		may_have_links = markdown or (self.TEXT_FORMAT != QtCore.Qt.PlainText and "href" in text.lower())
		rtl = self.isRightToLeft()
		if may_have_links:
			palette = self.palette()
			lightness = palette.window().color().lightness()
			color = palette.link().color().name()
			if not palette.isBrushSet(QtGui.QPalette.Active, QtGui.QPalette.Link):
				if lightness < 128: color = AccentColor(palette).name()
				elif lightness > 200: color = "#0066cc"
			self.document().setDefaultStyleSheet(f"a {{ color: {color}; }}")
			if rtl and not markdown: text = text.replace("<A ", "\u200f<A ").replace("<a ", "\u200f<a ")
		# A replacement must not inherit the previous cursor's link or formatting.
		self.setCurrentCharFormat(QtGui.QTextCharFormat())
		if markdown: self.setMarkdown(text)
		elif self.TEXT_FORMAT == QtCore.Qt.PlainText: self.setPlainText(text)
		elif self.TEXT_FORMAT == QtCore.Qt.RichText: self.setHtml(text)
		else: super().setText(text)
		self.HAS_LINK = may_have_links and any(f.stringProperty(QtGui.QTextFormat.AnchorHref) for f in self.document().allFormats())
		if rtl:
			cursor = QtGui.QTextCursor(self.document())
			cursor.select(QtGui.QTextCursor.Document)
			block = QtGui.QTextBlockFormat()
			block.setLayoutDirection(QtCore.Qt.RightToLeft)
			block.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignAbsolute)
			cursor.mergeBlockFormat(block)
		if resize:
			self.LAYOUT_TEXT = self.rawText
			self.LAYOUT_DOCUMENT = self.CopyDocument()
			self.SIZES.clear()
			self.updateGeometry()
		self.setFocusPolicy(QtCore.Qt.TabFocus if self.HAS_LINK else QtCore.Qt.NoFocus)

	def CopyDocument(self, source=None):
		source = source or self.document()
		document = source.clone()
		document.setDocumentMargin(source.documentMargin())
		document.documentLayout().setPaintDevice(self.viewport())
		return document

	def SetDocumentMargin(self, margin):
		if self.document().documentMargin() == margin: return
		self.document().setDocumentMargin(margin)
		if self.LAYOUT_TEXT: self.LAYOUT_DOCUMENT.setDocumentMargin(margin)
		self.SIZES.clear()
		self.updateGeometry()

	@QtCore.Slot()
	def CheckScroll(self):
		# A scrollbar left over from a narrower layout can itself keep the text wrapped.
		bar = self.verticalScrollBar()
		if not self.rawText or not bar.maximum(): return
		available = self.maximumViewportSize()
		document = self.LAYOUT_DOCUMENT if self.rawText == self.LAYOUT_TEXT else self.CopyDocument()
		document.setTextWidth(available.width())
		if document.size().toSize().height() <= available.height(): bar.setRange(0, 0)

	def viewportEvent(self, event):
		handled = super().viewportEvent(event)
		# QTextBrowser resets the cursor on link activation and triple-click.
		if event.type() in (QtCore.QEvent.MouseMove, QtCore.QEvent.MouseButtonRelease):
			link = self.HAS_LINK and self.anchorAt(event.position().toPoint())
			shape = QtCore.Qt.PointingHandCursor if link else QtCore.Qt.ArrowCursor
			if self.viewport().cursor().shape() != shape: self.viewport().setCursor(shape)
		return handled

	def paintEvent(self, event):
		if self.objectName() == "details":
			theme = DialogStyle(self)
			if theme:
				with QtGui.QPainter(self.viewport()) as painter:
					theme.drawDetails(painter, self.viewport().rect(), self.palette())
		super().paintEvent(event)

	def focusInEvent(self, event):
		super().focusInEvent(event)
		if self.HAS_LINK and event.reason() in (QtCore.Qt.TabFocusReason, QtCore.Qt.BacktabFocusReason):
			self.focusNextPrevChild(event.reason() == QtCore.Qt.TabFocusReason)

	def changeEvent(self, event):
		super().changeEvent(event)
		kind = event.type()
		if self.LAYOUT_TEXT and kind in (QtCore.QEvent.FontChange, QtCore.QEvent.LayoutDirectionChange,
			QtCore.QEvent.StyleChange, QtCore.QEvent.DevicePixelRatioChange):
			# Measure the reserved text with the new font, even during a live update.
			current = self.rawText
			self.setText(self.LAYOUT_TEXT)
			if current != self.LAYOUT_TEXT: self.setText(current, resize=False)
		elif kind == QtCore.QEvent.PaletteChange and self.HAS_LINK:
			self.setText(self.rawText, resize=False)

	def Measure(self, width):
		# Qt asks about the same widths repeatedly while fitting a window.
		if not self.LAYOUT_TEXT: return QtCore.QSize(0, self.fontMetrics().height())
		if width not in self.SIZES:
			self.LAYOUT_DOCUMENT.setTextWidth(width)
			self.SIZES[width] = self.LAYOUT_DOCUMENT.size().toSize()
		return self.SIZES[width]

	def sizeHint(self):
		return self.Measure(-1) + QtCore.QSize(1, 0)

	def PreferredWidth(self, limit):
		width = self.sizeHint().width()
		if not self.LAYOUT_TEXT or width <= limit: return width
		# Measure unbroken words without changing how the displayed text wraps.
		document = self.CopyDocument(self.LAYOUT_DOCUMENT)
		option = document.defaultTextOption()
		option.setWrapMode(QtGui.QTextOption.WordWrap)
		document.setDefaultTextOption(option)
		document.setTextWidth(max(1, limit))
		return ceil(document.size().width())

	def minimumSizeHint(self):
		return QtCore.QSize(0, self.fontMetrics().height())

	def heightForWidth(self, width):
		return self.Measure(max(1, width)).height()
