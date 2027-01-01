from PySide6 import QtCore, QtWidgets, QtGui

from ..config import TaskDialogRadioButton
from ..icons import BANNERS, TaskDialogStandardIcon

from .style import Metric

class Banner(QtWidgets.QFrame):
	symbol: TaskDialogStandardIcon | None

	def __init__(self, heading):
		super().__init__(objectName="banner")
		self.heading = heading

	def paintEvent(self, event):
		if self.symbol is None or self.testAttribute(QtCore.Qt.WA_StyledBackground): return
		_, start, end = BANNERS[self.symbol]
		width = self.width()
		gradient = QtGui.QLinearGradient(width, 0, 0, 0) if self.isRightToLeft() else QtGui.QLinearGradient(0, 0, width, 0)
		if self.symbol == TaskDialogStandardIcon.LightBlueBar:
			# Keep the dark end of the gradient clear of long headings.
			text_end = self.layout().contentsMargins().left() + self.heading.document().idealWidth()
			gradient.setColorAt(min(.99, max(.5, text_end / width)), QtGui.QColor(155, 192, 227))
		gradient.setColorAt(0, QtGui.QColor(*start))
		gradient.setColorAt(1, QtGui.QColor(*end))
		with QtGui.QPainter(self) as painter:
			view = self.parentWidget()
			if view.theme: view.theme.drawBanner(painter, self.rect(), gradient, view.mainArea.isHidden())
			else: painter.fillRect(self.rect(), gradient)

class Choice(QtWidgets.QRadioButton):
	option: TaskDialogRadioButton

	def sizeHint(self):
		size = super().sizeHint()
		if self.style().objectName() == "windowsvista" and "\n" not in self.text():
			indicator = self.style().pixelMetric(QtWidgets.QStyle.PM_ExclusiveIndicatorHeight, None, self)
			size.setHeight(max(indicator, Metric(self.fontMetrics().height(), 17, 22, 27, 34)))
		return size

class Verification(QtWidgets.QCheckBox):
	WRAPPED_TEXT = None
	AUTO_BREAK = ("", "")

	def Wrap(self, width, minimum, reserved):
		text, wrapped = self.AUTO_BREAK
		if self.text() != wrapped: text = self.text()
		label = text
		if reserved and "\n" not in text:
			def measure(label): return self.fontMetrics().size(QtCore.Qt.TextShowMnemonic, label).width()
			padding = self.sizeHint().width() - measure(self.text())
			limit = width - reserved - padding
			if 0 < limit < measure(text):
				breaks = QtCore.QTextBoundaryFinder(QtCore.QTextBoundaryFinder.Line, text)
				while 0 < (pos := breaks.toNextBoundary()) < len(text):
					candidate = text[:pos].rstrip() + "\n" + text[pos:]
					length = measure(candidate)
					if length <= limit: label, limit = candidate, length
		self.AUTO_BREAK = text, label
		if label != self.text(): self.setText(label)

		self.WRAPPED_TEXT = None
		if 0 < width < self.sizeHint().width():
			doc = QtGui.QTextDocument(defaultFont=self.font(), documentMargin=0)
			doc.documentLayout().setPaintDevice(self)
			doc.setPlainText(self.text())
			doc.setTextWidth(max(1, width - 2 * self.fontMetrics().height()))
			cursor = QtGui.QTextCursor(doc)
			lines = []
			while True:
				line = QtGui.QTextCursor(cursor)
				line.select(QtGui.QTextCursor.LineUnderCursor)
				lines.append(line.selectedText())
				if not cursor.movePosition(QtGui.QTextCursor.Down): break
			self.WRAPPED_TEXT = self.text(), "\n".join(lines)
			minimum = max(minimum, len(lines) * self.fontMetrics().lineSpacing() + 4)
		self.setMinimumHeight(minimum)

	def initStyleOption(self, option):
		super().initStyleOption(option)
		if self.WRAPPED_TEXT and option.text == self.WRAPPED_TEXT[0]: option.text = self.WRAPPED_TEXT[1]

	def sizeHint(self):
		if self.style().objectName() != "windowsvista" or "\n" in self.text(): return super().sizeHint()
		metrics = self.fontMetrics()
		unit = metrics.height()
		indicator = self.style().pixelMetric(QtWidgets.QStyle.PM_IndicatorHeight, None, self)
		height = Metric(unit, 20, 25, 29, 38)
		return QtCore.QSize(metrics.horizontalAdvance(self.text()) + round(unit * 1.7), max(height, indicator))
