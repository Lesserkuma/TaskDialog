from math import ceil

from PySide6 import QtCore, QtWidgets, QtGui

from .style import DialogStyle, SetWrappingPolicy

def LayoutWidgets(layout):
	for i in range(layout.count()):
		item = layout.itemAt(i)
		widget = item.widget()
		if widget: yield widget
		elif item.layout(): yield from LayoutWidgets(item.layout())

def FormLayout():
	return QtWidgets.QFormLayout(rowWrapPolicy=QtWidgets.QFormLayout.DontWrapRows,
		fieldGrowthPolicy=QtWidgets.QFormLayout.AllNonFixedFieldsGrow, labelAlignment=QtCore.Qt.AlignLeading | QtCore.Qt.AlignVCenter)

def Column(*items, parent=None):
	layout = QtWidgets.QVBoxLayout(parent, spacing=0)
	layout.setContentsMargins(0, 0, 0, 0)
	for item in items:
		if isinstance(item, QtWidgets.QLayout): layout.addLayout(item)
		else: layout.addWidget(item)
	return layout

def IconRow(icon, content, parent):
	row = QtWidgets.QHBoxLayout(parent, spacing=0)
	row.addWidget(icon, 0, QtCore.Qt.AlignTop)
	if isinstance(content, QtWidgets.QLayout): row.addLayout(content, 1)
	elif content is not None: row.addWidget(content, 1)
	return row

class FieldLabel(QtWidgets.QLabel):
	def sizeHint(self):
		size = super().sizeHint()
		theme = DialogStyle(self)
		if theme and self.wordWrap():
			# Give short captions a shared column without forcing a minimum width on narrow screens.
			size.setWidth(max(size.width(), theme.labelWidth))
			size.setHeight(self.heightForWidth(size.width()))
		return size

	def eventFilter(self, field, event):
		if event.type() in (QtCore.QEvent.ShowToParent, QtCore.QEvent.HideToParent):
			self.setVisible(not field.isHidden())
		return False

class ScrollArea(QtWidgets.QScrollArea):
	"""Fit the content until it needs to scroll."""

	def __init__(self, content):
		super().__init__(frameShape=QtWidgets.QFrame.NoFrame, widgetResizable=True, focusPolicy=QtCore.Qt.NoFocus)
		self.setWidget(content)
		self.horizontalScrollBar().rangeChanged.connect(self.updateGeometry)
		self.verticalScrollBar().rangeChanged.connect(self.CheckScroll, QtCore.Qt.QueuedConnection)
		content.setAutoFillBackground(False)
		self.viewport().setAutoFillBackground(False)
		SetWrappingPolicy(self)

	def sizeHint(self):
		return self.widget().sizeHint()

	def minimumSizeHint(self):
		size = self.widget().minimumSizeHint()
		size.setHeight(min(size.height(), self.fontMetrics().height() * 4))
		return size

	def heightForWidth(self, width):
		content = self.widget()
		height = content.heightForWidth(width) if content.hasHeightForWidth() else content.sizeHint().height()
		bar = self.horizontalScrollBar()
		if bar.maximum() and width <= content.minimumWidth(): height += bar.sizeHint().height()
		return height

	def CheckScroll(self):
		# A visible scrollbar can itself force a wrapped line after the window grows.
		bar = self.verticalScrollBar()
		if (bar.maximum() and self.widget() and self.width() >= self.widget().minimumWidth()
			and self.heightForWidth(self.width()) <= self.height()):
			bar.setRange(0, 0)

	def eventFilter(self, watched, event):
		if watched is self.widget() and event.type() == QtCore.QEvent.LayoutRequest: self.updateGeometry()
		return super().eventFilter(watched, event)

class Divider(QtWidgets.QFrame):
	def SetColors(self, *colors):
		self.COLORS = colors
		self.setFixedHeight(ceil(len(colors) / self.devicePixelRatioF()))
		self.update()

	def paintEvent(self, event):
		if self.testAttribute(QtCore.Qt.WA_StyledBackground): return
		pixel = 1 / self.devicePixelRatioF()
		with QtGui.QPainter(self) as painter:
			for row, color in enumerate(self.COLORS):
				painter.fillRect(QtCore.QRectF(0, row * pixel, self.width(), pixel), color)
