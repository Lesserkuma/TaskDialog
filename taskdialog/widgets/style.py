from PySide6 import QtCore, QtGui, QtWidgets

STYLE_EVENTS = (QtCore.QEvent.StyleChange, QtCore.QEvent.PaletteChange, QtCore.QEvent.LayoutDirectionChange,
	QtCore.QEvent.DevicePixelRatioChange, QtCore.QEvent.FontChange)

def DialogStyle(widget):
	# A QStyle can supply the dialog-specific parts that have no Qt control element.
	# Look it up on demand: QApplication can replace and delete the style at runtime.
	style = widget.style()
	if style.inherits("QStyleSheetStyle"):
		# A local style sheet delegates to the application style. An application
		# style sheet owns the underlying style as a child.
		style = QtWidgets.QApplication.style()
		if style.inherits("QStyleSheetStyle"): style = style.findChild(QtWidgets.QStyle)
	return getattr(style, "taskDialogStyle", None)

def Metric(unit, x1, x125, x150, x2):
	"""Windows rounds each control separately at the four common font heights."""
	return {16: x1, 20: x125, 24: x150, 32: x2}.get(unit, round(unit * x2 / 32))

def SetWrappingPolicy(widget, policy=None):
	policy = policy or widget.sizePolicy()
	policy.setHeightForWidth(True)
	widget.setSizePolicy(policy)

def HeadingFont(font):
	if font.pointSizeF() > 0: font.setPointSizeF(font.pointSizeF() * 4 / 3)
	else: font.setPixelSize(round(font.pixelSize() * 4 / 3))
	return font

def AccentColor(palette):
	if palette.base().color().lightness() >= 128: return QtGui.QColor("#003399")
	color = palette.link().color()
	return color if QtGui.qGray(color.rgb()) >= 160 else QtGui.QColor("#78c8ff")
