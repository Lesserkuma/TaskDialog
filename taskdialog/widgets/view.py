import sys
from math import ceil, sqrt
from weakref import proxy

from PySide6 import QtCore, QtWidgets, QtGui

from .buttons import ButtonArea
from ..config import ControlKey
from ..icons import TaskDialogStandardIcon, bannerSymbol, resolveIcon
from .layout import Divider, FieldLabel, ScrollArea, Column, FormLayout, IconRow, LayoutWidgets
from .controls import Banner, Verification
from .expander import Expander
from .progressbar import ProgressBar
from .style import AccentColor, HeadingFont, Metric
from .text import TextBlock

def Color(widget, role, brush):
	palette = widget.palette()
	palette.setBrush(role, brush)
	widget.setPalette(palette)

class DialogView(QtWidgets.QWidget):
	ready = False  # Initial controls come from an already validated configuration.

	def __init__(self, parent, config, details, text):
		super().__init__(parent, objectName="taskDialogView")
		self.setAttribute(QtCore.Qt.WA_StyledBackground)
		self.setAutoFillBackground(True)
		self.config = config
		self.labels = []
		self.heading = self.CreateLabel("heading", config.heading)
		self.text = self.CreateLabel("content", text)
		self.footer = self.CreateLabel("footer", config.footerText) if config.footerText else None
		self.banner = Banner(self.heading)
		self.lblShield = QtWidgets.QLabel(objectName="shield")
		self.lblIcon = QtWidgets.QLabel(objectName="icon")
		self.lblFooterIcon = QtWidgets.QLabel(objectName="footerIcon")
		QtWidgets.QHBoxLayout(self.banner).addWidget(self.lblShield, 0, QtCore.Qt.AlignTop)

		self.instructionsLayout = Column(self.heading)
		self.detailsLayout = Column()
		if details is None and config.expandedInformation:
			details = self.CreateLabel("details", config.expandedInformation)
		self.details = None
		if details is not None: self.AddDetails(details)
		self.BuildContent(config)
		self.BuildActions(config)
		self.bar.stateChanged.connect(self.UpdateSections)

		self.lineActions = Divider(objectName="lineActions")
		self.lineFooter = Divider(objectName="lineFooter")
		self.lineDetails = Divider(objectName="lineDetails")
		self.footerArea = QtWidgets.QWidget(objectName="taskDialogFooter")
		self.footerRow = IconRow(self.lblFooterIcon, self.footer, self.footerArea)
		self.bottomLayout = Column(self.actionArea, self.lineFooter, self.footerArea)
		self.footerLayout = Column(self.bottomLayout, self.lineDetails)
		outer = Column(self.banner, self.mainArea, self.lineActions, self.footerLayout, parent=self)
		outer.setSizeConstraint(QtWidgets.QLayout.SetNoConstraint)
		outer.setStretchFactor(self.mainArea, 1)

	def AddDetails(self, widget):
		limit = self.config.expandedMaximumHeight
		height = widget.maximumHeight()
		self.details = ScrollArea(widget) if limit and not isinstance(widget, QtWidgets.QAbstractScrollArea) else widget
		if limit: self.details.setMaximumHeight(min(self.details.maximumHeight(), limit))
		self.detailsLayout.addWidget(self.details)
		if not isinstance(self.config.expandedWidget, QtWidgets.QWidget): return

		# A supplied widget belongs to the caller, even after the dialog closes.
		container = self.details
		def release():
			if container is not widget:
				container.takeWidget()
			else:
				widget.setParent(None)
				if limit: widget.setMaximumHeight(height)

		self.parentWidget().destroyed.connect(release)

	def CreateLabel(self, name, text):
		block = TextBlock(name, text, self.config.textFormat, self)
		self.labels.append(block)
		dialog = proxy(self.parentWidget())
		block.anchorClicked.connect(lambda url: dialog.hyperlinkClicked.emit(url.toString()))
		block.installEventFilter(self.parentWidget())
		return block

	def BuildContent(self, config):
		self.mainArea = QtWidgets.QWidget(objectName="taskDialogContent", autoFillBackground=True)
		self.bar = ProgressBar(self.mainArea)
		self.bar._marqueeTimer.setInterval(config.marqueeInterval or 30)
		self.bar.setRange(config.progressMinimum, config.progressMaximum)
		self.bar.setValue(config.progressValue)
		self.bar.setState(config.progressState)
		self.progressLayout = Column(self.bar)
		self.group = QtWidgets.QButtonGroup(self)
		self.choices = FormLayout()
		self.inlineLayout, self.links = Column(), Column()
		self.commandLinks = []
		self.SEPARATORS = []
		self.HAS_SPACE = False
		self.LAYOUTS = {"fields": self.choices, "commandLinks": self.links, "details": self.inlineLayout}
		content = QtWidgets.QWidget(objectName="options")
		self.optionsLayout = Column(parent=content)
		if config.contentOrder:
			self.LAYOUTS.update(heading=self.instructionsLayout, progress=self.progressLayout, radioButtons=FormLayout())
		else: self.instructionsLayout.addWidget(self.text)
		for index, item in enumerate(config.contentOrder or ("fields", "details", "commandLinks")):
			if item == "separator":
				line = Divider(objectName=f"separator_{index}")
				self.SEPARATORS.append(line)
				self.optionsLayout.addWidget(line)
			elif item == "text": self.optionsLayout.addWidget(self.text)
			elif item == "icon": self.optionsLayout.addWidget(self.lblIcon)
			elif isinstance(item, tuple):
				kind, value = item
				if kind == "space":
					self.optionsLayout.addSpacing(value)
					if value: self.HAS_SPACE = True
				elif kind == "text":
					self.optionsLayout.addWidget(self.CreateLabel(f"paragraph_{index}", value))
				else:
					self.LAYOUTS[item] = Column() if kind == "commandLink" else FormLayout()
					self.optionsLayout.addLayout(self.LAYOUTS[item])
			else: self.optionsLayout.addLayout(self.LAYOUTS[item])
		above_scroll = () if config.contentOrder else (self.instructionsLayout, self.progressLayout)
		self.optionsLayout.setSizeConstraint(QtWidgets.QLayout.SetMinimumSize)
		self.scrollOptions = ScrollArea(content)
		self.contentLayout = Column(*above_scroll, self.scrollOptions)
		self.contentLayout.addStretch()
		if "icon" in config.contentOrder:
			QtWidgets.QHBoxLayout(self.mainArea).addLayout(self.contentLayout)
		else: IconRow(self.lblIcon, self.contentLayout, self.mainArea)

	def BuildActions(self, config):
		self.actionArea = QtWidgets.QWidget(objectName="taskDialogActions")
		self.expander = Expander(config.expandText, config.collapseText, config.expanded)
		self.verification = Verification(config.verificationText, objectName="verification", checked=config.verificationChecked)
		self.checkLayout = QtWidgets.QHBoxLayout()
		self.checkLayout.addWidget(self.verification, 0, QtCore.Qt.AlignLeading | QtCore.Qt.AlignVCenter)
		self.leftLayout = Column(self.checkLayout)
		layout = self.inlineLayout if config.inlineExpander else self.leftLayout
		layout.insertWidget(0, self.expander, 0, QtCore.Qt.AlignLeading)
		widget = config.buttonAreaWidget
		self.buttonAreaWidget = widget() if callable(widget) else widget
		if self.buttonAreaWidget is not None:
			self.leftLayout.insertWidget(0, self.buttonAreaWidget)
			if isinstance(widget, QtWidgets.QWidget):
				self.parentWidget().destroyed.connect(lambda: widget.setParent(None))
		self.buttonArea = ButtonArea(self)
		self.box = self.buttonArea.box
		row = QtWidgets.QHBoxLayout(self.actionArea, spacing=0)
		row.addLayout(self.leftLayout)
		row.setAlignment(self.leftLayout, QtCore.Qt.AlignTop)
		row.addStretch(1)
		row.addWidget(self.buttonArea, 0, QtCore.Qt.AlignTop)

	def UpdateText(self, key, value, resize):
		labels = {"heading": self.heading, "text": self.text, "footerText": self.footer, "expandedInformation": self.details}
		label = labels[key]
		if label is None:
			if not value: return False
			if key == "footerText":
				self.footer = self.CreateLabel("footer", value)
				self.footerRow.addWidget(self.footer, 1)
			else:
				self.AddDetails(self.CreateLabel("details", value))
			return True
		focus = label.focusPolicy()
		visible = bool(label.rawText)
		needs_space = bool(value) and not visible and label.isHidden()
		label.TEXT_FORMAT = self.config.textFormat
		label.setText(value, resize=resize or needs_space)
		return needs_space or (resize and visible != bool(value)) or focus != label.focusPolicy()

	def FitContent(self, expanding=True):
		if self.isVisible():
			# Fit the window before the new content squeezes the text into the old height.
			self.scrollOptions.updateGeometry()
			if expanding:
				bar = self.scrollOptions.verticalScrollBar()
				if not bar.isVisible(): bar.setRange(0, 0)
			else: self.mainArea.layout().activate()
			self.mainArea.updateGeometry()
			QtWidgets.QApplication.sendPostedEvents(self, QtCore.QEvent.LayoutRequest)

	def AddRadio(self, radio, index):
		if self.config.contentOrder:
			self.LAYOUTS.get(("radioButton", ControlKey(radio.option)), self.LAYOUTS["radioButtons"]).addRow(radio)
		else: self.choices.insertRow(index, radio)
		self.group.addButton(radio)

	def AddLink(self, action, link):
		key = ControlKey(action)
		self.LAYOUTS.get(("commandLink", key), self.links).addWidget(link)
		self.commandLinks.append(link)

	def AddField(self, field, widget):
		suffix = f"_{field.id}" if field.id is not None else ""
		if not widget.objectName() and type(widget).__module__ == QtWidgets.__name__:
			widget.setObjectName("field" + suffix)
		form = self.LAYOUTS.get(("field", ControlKey(field)), self.choices)
		if not field.label:
			form.addRow(widget)
			return
		caption = FieldLabel(field.label, objectName="label" + suffix, textFormat=field.labelFormat, wordWrap=True, buddy=widget,
			textInteractionFlags=QtCore.Qt.TextSelectableByMouse | QtCore.Qt.TextSelectableByKeyboard)
		widget.installEventFilter(caption)
		if widget.isHidden() and widget.testAttribute(QtCore.Qt.WA_WState_ExplicitShowHide): caption.hide()
		if field.fullWidth or not self.config.twoColumn:
			form.addRow(caption)
			form.addRow(widget)
			return
		if isinstance(widget, QtWidgets.QAbstractSpinBox):
			unit = widget.fontMetrics().height()
			width = max(widget.sizeHint().width(), 7 * unit)
			widget.setMaximumWidth(min(widget.maximumWidth(), width))
			available = min(self.config.maximumWidth, max(self.config.minimumWidth, self.PreferredWidth()))
			caption.setWordWrap(False)
			required = caption.sizeHint().width() + widget.minimumSizeHint().width() + 4 * unit
			caption.setWordWrap(required > available)
		form.addRow(caption, widget)

	def Refresh(self):
		dialog = self.parentWidget()
		config = self.config
		main = self.inlineLayout if config.inlineExpander or config.contentOrder else self.contentLayout
		target = self.footerLayout if config.expandInFooter else main
		current = self.detailsLayout.parent()
		if current != target:
			if current: current.removeItem(self.detailsLayout)
			target.insertLayout(1 if target is self.contentLayout else -1, self.detailsLayout)

		self.heading.setFont(HeadingFont(self.font()))
		self.expander.setIcon(resolveIcon(dialog, config.expanderIcon))
		symbol = bannerSymbol(config.icon)
		banner = symbol is not None
		if banner:
			self.banner.symbol = symbol
			self.banner.update()
			self.lblIcon.hide()
			if self.heading.parentWidget() != self.banner:
				self.banner.layout().addWidget(self.heading, 1, QtCore.Qt.AlignVCenter)
		elif self.heading.parentWidget() == self.banner:
			self.instructionsLayout.insertWidget(0, self.heading)
		self.banner.setVisible(banner)
		style = dialog.style()
		style_name = style.objectName()
		vista = style_name == "windowsvista"
		windows_style = vista or style_name == "windows11"
		palette = dialog.palette()
		light = palette.window().color().lightness() > 128
		for label, icon, icon_size in (
			(self.lblShield if banner else self.lblIcon, config.icon, QtWidgets.QStyle.PM_MessageBoxIconSize),
			(self.lblFooterIcon, config.footerIcon, QtWidgets.QStyle.PM_SmallIconSize),
		):
			image = resolveIcon(dialog, icon)
			if image.isNull():
				label.hide()
				continue
			if sys.platform == "darwin" and label is self.lblShield:
				size = 2 * self.fontMetrics().height()
			elif windows_style:
				size = round(self.logicalDpiY() / (6 if label is self.lblFooterIcon else 3))
			else: size = style.pixelMetric(icon_size, None, dialog)
			label.setPixmap(image.pixmap(QtCore.QSize(size, size), self.devicePixelRatioF()))
			label.show()
		if banner:
			dark_text = (symbol in (TaskDialogStandardIcon.LightBlueBar, TaskDialogStandardIcon.ShieldWarningYellowBar)
				or (not vista and symbol == TaskDialogStandardIcon.ShieldGrayBar))
			Color(self.heading, QtGui.QPalette.Text, QtCore.Qt.black if dark_text else QtCore.Qt.white)
		else:
			Color(self.heading, QtGui.QPalette.Text, AccentColor(palette) if windows_style else palette.text())
		if vista and palette.window().color().name() in ("#f3f3f3", "#efefef"):
			palette.setColor(QtGui.QPalette.Window, QtGui.QColor("#f0f0f0"))
		Color(self.mainArea, QtGui.QPalette.Window, palette.base())
		base = palette.base().color().lightness()
		hue, saturation, background, alpha = palette.window().color().getHsl()
		if abs(background - base) < 15:
			background = base - 15 if light else base + 15
			palette.setColor(QtGui.QPalette.Window, QtGui.QColor.fromHsl(hue, saturation, background, alpha))
		if not light and style_name == "fusion":
			# Fusion fills unselected indicators and input fields with Base.
			palette.setColor(QtGui.QPalette.Base, palette.window().color().lighter(150))
		self.setPalette(palette)
		stroke = palette.mid().color()
		if vista and light and not palette.isBrushSet(QtGui.QPalette.Active, QtGui.QPalette.Mid):
			stroke = QtGui.QColor("#dfdfdf")
		stroke_level = stroke.lightness()
		if abs(stroke_level - background) < 17 or abs(stroke_level - base) < 17:
			level = max(0, min(base, background) - 17) if light else min(255, max(base, background) + 17)
			stroke = QtGui.QColor.fromHsl(hue, saturation, level, alpha)
		highlight = palette.base().color() if light else palette.window().color().lighter(130)
		for line in (self.lineActions, *self.SEPARATORS): line.SetColors(stroke)
		for line in (self.lineFooter, self.lineDetails): line.SetColors(stroke, highlight)
		unit = self.fontMetrics().height()
		pad = self.PADDING = Metric(unit, 10, 13, 15, 20) if vista else unit
		half = self.HALF_GAP = round(unit * 5 / 16)
		for widget in (self.mainArea, self.banner): widget.layout().setSpacing(pad)
		vertical = unit // 2 if banner and self.lblShield.isHidden() else half
		self.banner.layout().setContentsMargins(pad, vertical, pad, vertical)
		self.heading.setViewportMargins(0, int(banner and vista and unit == 20), 0, 0)
		self.instructionsLayout.setSpacing(Metric(unit, 15, 18, 23, 30) if vista else 2 * half)
		if config.contentOrder: self.optionsLayout.setSpacing(2 * half)
		for form in self.LAYOUTS.values():
			if isinstance(form, QtWidgets.QFormLayout):
				form.setVerticalSpacing(unit // 2 if style_name == "macos" else half)
				form.setHorizontalSpacing(unit)
		self.links.setSpacing(0 if vista else half)
		self.footerRow.setSpacing(round(unit * .44))
		side = style.pixelMetric(QtWidgets.QStyle.PM_LayoutRightMargin, None, self.window())
		bottom = style.pixelMetric(QtWidgets.QStyle.PM_LayoutBottomMargin, None, self.window())
		self.actionArea.layout().setContentsMargins(side, Metric(unit, 8, 10, 13, 17), side, bottom)
		if self.ready: self.UpdateSections()

	@QtCore.Slot()
	def UpdateSections(self):
		config = self.config
		unit = self.fontMetrics().height()
		vista = self.style().objectName() == "windowsvista"
		pad, half = self.PADDING, self.HALF_GAP
		rtl = self.isRightToLeft()

		def margins(layout, left, top, right, bottom, visible=True):
			if rtl: left, right = right, left
			if visible: layout.setContentsMargins(left, top, right, bottom)
			else: layout.setContentsMargins(0, 0, 0, 0)

		banner = not self.banner.isHidden()
		heading = not banner and bool(self.heading.rawText)
		text = bool(self.text.rawText)
		instructions = heading or text
		self.heading.setVisible(heading or banner)
		self.text.setVisible(text)
		text_gap = half if text and not config.contentOrder else 0
		top = text_gap if banner else int(vista and unit == 20 and heading)
		lift = unit // 8 if banner and text_gap else 0
		self.instructionsLayout.setContentsMargins(0, top - lift, 0, text_gap + lift)

		expand = bool(config.expandedWidget or config.expandedInformation)
		inline = expand and config.inlineExpander
		details = expand and self.expander.isChecked()
		footer_details = details and config.expandInFooter
		self.expander.setVisible(expand)
		collapsing = self.details is not None and not self.details.isHidden() and not details
		if self.details: self.details.setVisible(details)
		gap = round(unit * 9 / 16)
		if config.expandInFooter: margins(self.detailsLayout, pad, gap, pad, gap, details)
		elif inline or config.contentOrder: margins(self.detailsLayout, 0, half if inline else 0, 0, 0, details)
		else: margins(self.detailsLayout, 0, pad - text_gap if instructions else 0, 0, text_gap, details)

		check = bool(self.verification.text())
		buttons = self.buttonArea.UpdateVisibility()
		actions = check or buttons or (expand and not inline) or self.buttonAreaWidget is not None
		self.verification.setVisible(check)
		self.actionArea.setVisible(actions)
		height = self.box.sizeHint().height() if buttons else 0
		self.expander.setMinimumHeight(0 if inline else height)
		self.CHECK_HEIGHT = height - height % 2
		self.verification.setMinimumHeight(self.CHECK_HEIGHT)
		self.leftLayout.setSpacing(0 if buttons else round(unit * .375))
		margins(self.checkLayout, Metric(unit, 9, 11, 13, 17), 0, 0, 0, check)

		footer = bool(config.footerText) or not self.lblFooterIcon.isHidden()
		if self.footer: self.footer.setVisible(bool(config.footerText))
		self.footerArea.setVisible(footer)
		margins(self.footerRow, pad + unit // 8, gap, pad, gap, footer)

		progress = not self.bar.isHidden()
		hasOptions = self.HAS_SPACE or not self.optionsLayout.isEmpty()
		links = not self.links.isEmpty()
		body = instructions or (details and not footer_details)
		main = body or progress or hasOptions or not self.lblIcon.isHidden()
		bottom = actions or footer or footer_details
		self.scrollOptions.setVisible(hasOptions)
		self.mainArea.setVisible(main or not (banner or bottom))
		start = 2 * pad + self.lblShield.sizeHint().width() if banner and not self.lblShield.isHidden() else pad
		extra = half if (progress and not hasOptions) or (links and not bottom) else 0
		margins(self.mainArea.layout(), start, pad, pad, pad + extra)

		link_gap = 0
		if not config.contentOrder:
			choices = not self.choices.isEmpty()
			gap = 2 * pad if vista and choices and links and not details else pad
			margins(self.progressLayout, 0, gap, 0, 0, progress and instructions)
			lift = 2 if unit == 16 else 1
			side = Metric(unit, 8, 11, 12, 15) if vista else 0
			margins(self.choices, side, pad - lift, side, half + lift, choices)
			margins(self.inlineLayout, 0, half, 0, half, inline)
			if inline: link_gap = half
			elif choices or progress: link_gap = pad
			elif body: link_gap = 2 * half - text_gap
		margins(self.links, 0, link_gap, extra, 0, links)

		self.lineActions.setVisible(actions and (main or banner))
		self.SHOW_FOOTER_LINE = config.footerSeparator and (footer or footer_details) and (main or banner or actions)
		self.lineDetails.setVisible(config.footerSeparator and footer_details and footer)
		self.LayoutFooter()
		previous = None
		for layout in (self.banner.layout(), self.contentLayout, self.optionsLayout, self.leftLayout,
			self.box.layout(), self.footerRow, self.footerLayout):
			widgets = self.buttonArea.OrderedButtons() if layout is self.box.layout() else LayoutWidgets(layout)
			for widget in widgets:
				if not widget.focusPolicy() & QtCore.Qt.TabFocus: continue
				if previous: QtWidgets.QWidget.setTabOrder(previous, widget)
				previous = widget
		self.optionsLayout.activate()
		if self.isVisible():
			self.LayoutActions()
			self.footerArea.layout().activate()
			self.FitContent(not collapsing)

	def event(self, event):
		handled = super().event(event)
		if event.type() in (QtCore.QEvent.Show, QtCore.QEvent.Resize, QtCore.QEvent.LayoutRequest) and self.isVisible():
			self.LayoutActions()
			if self.config.inlineFooter: self.LayoutFooter()
		return handled

	def InlineFooterWidth(self):
		if (not self.config.inlineFooter or self.footerArea.isHidden()
			or self.buttonArea.isHidden() or not self.leftLayout.isEmpty()):
			return 0
		text = self.footer.sizeHint() if self.footer and not self.footer.isHidden() else QtCore.QSize(0, 0)
		if text.height() > self.box.sizeHint().height(): return 0
		return self.actionArea.sizeHint().width() + self.footerRow.sizeHint().width() + text.width()

	def LayoutFooter(self):
		inline = 0 < self.InlineFooterWidth() <= self.width()
		direction = QtWidgets.QBoxLayout.RightToLeft if inline else QtWidgets.QBoxLayout.TopToBottom
		if self.bottomLayout.direction() != direction:
			self.bottomLayout.setDirection(direction)
			self.bottomLayout.setStretchFactor(self.footerArea, int(inline))
			self.bottomLayout.setAlignment(self.footerArea, QtCore.Qt.AlignVCenter if inline else QtCore.Qt.Alignment())
		self.lineFooter.setVisible(self.SHOW_FOOTER_LINE and not inline)

	def LayoutActions(self):
		row = self.actionArea.layout()
		room = self.rect().marginsRemoved(row.contentsMargins())
		if not self.verification.isHidden():
			width = room.marginsRemoved(self.checkLayout.contentsMargins()).width()
			self.verification.Wrap(width, self.CHECK_HEIGHT)
		row.activate()
		stacked = self.leftLayout.minimumSize().width() + self.buttonArea.minimumSizeHint().width() > room.width()
		direction = QtWidgets.QBoxLayout.TopToBottom if stacked else QtWidgets.QBoxLayout.LeftToRight
		if direction != row.direction():
			row.setDirection(direction)
			row.setSpacing(self.fontMetrics().height() // 3 if stacked else 0)
			row.setAlignment(self.buttonArea, QtCore.Qt.AlignTop | QtCore.Qt.AlignTrailing if stacked else QtCore.Qt.AlignTop)
		height = row.totalHeightForWidth(self.width()) if stacked or self.config.resizable else 0
		self.actionArea.setMinimumHeight(max(0, height))

	def ContentWidth(self, softLimit):
		inline = self.InlineFooterWidth()
		width = max(self.layout().sizeHint().width(), inline if inline <= softLimit else 0)
		# Text blocks ignore horizontal size hints, so the layout supplies only their surroundings.
		main = self.mainArea.sizeHint().width() - self.contentLayout.sizeHint().width()
		for label in self.labels:
			if not label.isVisibleTo(self): continue
			inset = main
			if label.parentWidget() is self.banner:
				inset = self.banner.sizeHint().width()
			elif label is self.footer:
				inset = self.footerRow.sizeHint().width()
			elif label is self.details and self.config.expandInFooter:
				inset = self.detailsLayout.sizeHint().width()
			width = max(width, inset + label.PreferredWidth(softLimit - inset))
		return width

	def PreferredWidth(self):
		unit = self.fontMetrics().height()
		if self.config.dialogUnits: return self.config.dialogUnits * unit // 8
		factor = self.config.widthFactor
		if self.style().objectName() != "windowsvista":
			base = unit * (29 if self.commandLinks else 24)
			return max(self.actionArea.sizeHint().width() + unit, round(base * factor))
		buttons = 0 if self.buttonArea.isHidden() else self.box.sizeHint().width()
		left = self.leftLayout.sizeHint().width()
		natural = buttons + (left + round(unit * 2.75) if left else Metric(unit, 42, 54, 63, 84))
		banner = not self.banner.isHidden()
		tall = self.commandLinks and (self.choices.count() or self.group.buttons() or self.config.fields)
		if self.commandLinks:
			longest = max(link.titleWidth() for link in self.commandLinks)
			link_width = longest + Metric(unit, 166, 208, 235, 306)
			# Allow buttons beside a checkbox to wrap in tall dialogs.
			natural = link_width if left and tall else max(natural, link_width)
		if not tall:
			base = Metric(unit, 361, 450, 538, 706) if banner and self.commandLinks else Metric(unit, 350, 440, 527, 706)
			return max(natural, round(base * factor))

		base = round(Metric(unit, 490, 618, 740, 973) * factor)
		if not banner and not self.heading.isHidden():
			available = base - round(unit * (1.25 if self.lblIcon.isHidden() else 3.875))
			extra = max(0, self.heading.heightForWidth(available) - self.heading.fontMetrics().height())
			base = ceil(sqrt(base ** 2 + extra * unit * (37.2 if unit == 24 else 36.2)))
		return max(natural, base)
