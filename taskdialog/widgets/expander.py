from PySide6 import QtCore, QtWidgets, QtGui

from ..icons import TaskDialogSvg, svgIcon
from .style import DialogStyle

class Expander(QtWidgets.QAbstractButton):
	def __init__(self, expand, collapse, expanded):
		super().__init__(objectName="expander", checkable=True, checked=expanded)
		self.setAttribute(QtCore.Qt.WA_Hover)
		self.setAttribute(QtCore.Qt.WA_StyledBackground)
		self.setAttribute(QtCore.Qt.WA_MacShowFocusRect)
		# Use the button's painter and interaction state for both the label and the indicator.
		self.indicator = QtWidgets.QWidget(self, objectName="expanderIndicator")
		self.indicator.hide()
		labels = (expand or "Show details", collapse or "Hide details")
		self.setText(labels[expanded])
		self.toggled.connect(lambda checked: self.setText(labels[checked]))

	def sizeHint(self):
		metrics = self.fontMetrics()
		theme = DialogStyle(self)
		if theme: return theme.expanderSize(metrics, self.text())
		return QtCore.QSize(metrics.size(QtCore.Qt.TextShowMnemonic, self.text()).width() + round(metrics.height() * 1.7),
			round(metrics.height() * 1.3125))

	def paintEvent(self, event):
		theme = DialogStyle(self)
		if theme:
			with QtWidgets.QStylePainter(self) as painter: theme.drawExpander(painter, self)
			return
		unit = self.fontMetrics().height()
		size = round(unit * 1.25)
		gap = round(unit * 1.7) - int(unit == 20)
		mac = self.style().objectName() == "macos"
		text = QtWidgets.QStyle.visualRect(self.layoutDirection(), self.rect(), self.rect().adjusted(gap, 0, 0, 0))
		text.setTop((self.height() - unit) // 2)
		text.setHeight(unit)
		option = QtWidgets.QStyleOptionButton()
		option.initFrom(self)
		option.state &= ~QtWidgets.QStyle.State_HasFocus
		option.state |= QtWidgets.QStyle.State_Sunken if self.isDown() else QtWidgets.QStyle.State_Raised
		# Expanding the dialog can move this button away from a stationary pointer.
		if not self.isEnabled() or (self.underMouse() and not self.rect().contains(self.mapFromGlobal(QtGui.QCursor.pos()))):
			option.state &= ~QtWidgets.QStyle.State_MouseOver
		palette = option.palette
		with QtWidgets.QStylePainter(self) as painter:
			painter.setPen(palette.windowText().color())
			flags = int(QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeading) | QtCore.Qt.TextShowMnemonic
			if not self.style().styleHint(QtWidgets.QStyle.SH_UnderlineShortcut, option, self):
				flags |= QtCore.Qt.TextHideMnemonic
			painter.drawText(text, flags, self.text())
			if self.hasFocus() and option.state & QtWidgets.QStyle.State_KeyboardFocusChange:
				focus = QtWidgets.QStyleOptionFocusRect()
				focus.initFrom(self)
				focus.rect = text
				painter.drawPrimitive(QtWidgets.QStyle.PE_FrameFocusRect, focus)

			painter.translate(self.width() - size if self.isRightToLeft() else 0, (self.height() - size) // 2)
			painter.setRenderHint(QtGui.QPainter.Antialiasing)
			face = QtCore.QRectF(0, 0, size, size)
			if self.indicator.testAttribute(QtCore.Qt.WA_StyleSheetTarget) and self.indicator.testAttribute(QtCore.Qt.WA_StyledBackground):
				painter.save()
				painter.scale(size / 20, size / 20)
				option.rect = QtCore.QRect(0, 0, 20, 20)
				option.state |= QtWidgets.QStyle.State_On if self.isChecked() else QtWidgets.QStyle.State_Off
				self.indicator.style().drawPrimitive(QtWidgets.QStyle.PE_Widget, option, painter, self.indicator)
				painter.restore()
				palette = self.indicator.palette()
			else:
				active = option.state & (QtWidgets.QStyle.State_MouseOver | QtWidgets.QStyle.State_Sunken)
				edge = palette.color(QtGui.QPalette.Active, QtGui.QPalette.Highlight) if active else palette.mid().color()
				if mac:
					# The native bevel has a fixed height and leaves horizontal edges inside the circle.
					painter.setBrush(palette.mid() if self.isDown() else palette.button())
				else:
					circle = QtGui.QPainterPath()
					circle.addEllipse(face)
					painter.setClipPath(circle)
					option.rect = face.toRect().adjusted(-2, -2, 2, 2)
					painter.drawControl(QtWidgets.QStyle.CE_PushButtonBevel, option)
					painter.setClipping(False)
				painter.setPen(QtGui.QPen(edge, 0))
				painter.drawEllipse(face.adjusted(.5, .5, -.5, -.5))
			if self.isChecked():
				painter.translate(0, size)
				painter.scale(1, -1)
			icon = self.icon()
			if icon.isNull():
				dark = palette.button().color().lightness() < 128
				icon = svgIcon(TaskDialogSvg.ExpanderWhite if dark else TaskDialogSvg.Expander)
			icon.paint(painter, face.toRect())
