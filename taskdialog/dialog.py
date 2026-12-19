from itertools import chain
from types import EllipsisType
from weakref import proxy

from PySide6 import QtCore, QtWidgets, QtGui

from .fields import ControlId, FieldRef, TaskDialogField, BindField, CheckField, FieldText, SatisfiesRequirement
from .icons import Icon, IconOverrides, TaskDialogStandardIcon, TaskDialogSvg
from .config import (
	ButtonRef, ControlKey, RadioRef, Role, TaskDialogButton, TaskDialogConfig, TaskDialogProgressBarState, TaskDialogRadioButton,
	TaskDialogStandardButton as Standard,
)
from .widgets.commandlink import CommandLinkButton
from .widgets.controls import Choice
from .widgets.progressbar import ProgressBar
from .widgets.layout import Column, LayoutWidgets
from .widgets.view import DialogView
from .widgets.style import STYLE_EVENTS
from .widgets.text import TextBlock
from .window import DialogWindow

_CAPTIONS = {Standard.Ok: "OK", Standard.Yes: "&Yes", Standard.No: "&No", Standard.TryAgain: "Retry"}

class TaskDialog(DialogWindow):
	"""A configurable dialog with command links, input fields and expandable details."""

	#: () The dialog is shown, before its timers, layout and focus are initialized.
	dialogConstructed = QtCore.Signal()
	#: () Display initialization finishes, after dialogConstructed.
	created = QtCore.Signal()
	#: (key) A button or command link is activated. Call preventClose() here to veto the click.
	buttonClicked = QtCore.Signal(object)
	#: (key, value) A field reports its current value.
	fieldChanged = QtCore.Signal(object, object)
	#: (key) A radio button is clicked, even if it was already selected.
	radioButtonClicked = QtCore.Signal(object)
	#: (key) The selection changes. Clearing it passes None.
	radioButtonChanged = QtCore.Signal(object)
	#: (checked) The verification check box is ticked or cleared.
	verificationChanged = QtCore.Signal(bool)
	#: (expanded) The details are expanded or collapsed.
	expandedChanged = QtCore.Signal(bool)
	#: (url) A link in the dialog text is activated. The application decides how to open it.
	hyperlinkClicked = QtCore.Signal(str)
	#: (milliseconds) The timer reports total milliseconds since showing the dialog or resetting the timer.
	timerElapsed = QtCore.Signal(int)
	#: () The user presses F1 or activates a help button.
	helpRequested = QtCore.Signal()

	@classmethod
	def message(cls, parent: QtWidgets.QWidget | None, caption: str, text: str, icon: Icon = TaskDialogStandardIcon.Information,
		standardButtons: Standard | None = None, defaultButton: Standard | None = None, *,
		heading: str = "", textFormat: QtCore.Qt.TextFormat = QtCore.Qt.AutoText,
		windowIcon: Icon = None, iconOverrides: IconOverrides | None = None,
		useFallbackIcons: bool = False) -> Standard | None:
		"""Show a modal message and return the selected standard button or None."""
		if standardButtons is None:
			question = icon in (TaskDialogStandardIcon.Question, TaskDialogSvg.Question)
			standardButtons = Standard.Yes | Standard.No if question else Standard.Ok
		config = TaskDialogConfig(caption=caption, heading=heading, windowIcon=windowIcon, text=text, icon=icon,
			textFormat=textFormat, standardButtons=standardButtons, defaultButton=defaultButton)
		dialog = cls(parent, config, iconOverrides=iconOverrides, useFallbackIcons=useFallbackIcons)
		dialog.exec()
		dialog.deleteLater()
		return dialog.clickedButtonId()

	def __init__(self, parent: QtWidgets.QWidget | None = None, config: TaskDialogConfig | None = None, *,
		iconOverrides: IconOverrides | None = None, useFallbackIcons: bool = False) -> None:
		super().__init__(parent)
		self.setObjectName("taskDialog")
		self.iconOverrides = iconOverrides or {}
		self.useFallbackIcons = useFallbackIcons
		self._WAIT_FOR_FRAME = False
		# Qt retains Python callbacks. Avoid keeping the whole dialog alive through its children.
		dialog = proxy(self)
		self._CLOCK = QtCore.QElapsedTimer()
		self._tmrElapsed = QtCore.QTimer(self, timerType=QtCore.Qt.PreciseTimer,
			timeout=lambda: dialog.timerElapsed.emit(dialog._CLOCK.elapsed()))
		self._tmrUpdate = QtCore.QTimer(self, timerType=QtCore.Qt.PreciseTimer, timeout=lambda: dialog._UpdateTimer(dialog._CLOCK.elapsed()))
		self._tmrClose = QtCore.QTimer(self, singleShot=True, timerType=QtCore.Qt.PreciseTimer, timeout=self._AutoClose)
		Column(parent=self).setSizeConstraint(QtWidgets.QLayout.SetNoConstraint)

		config = (config or TaskDialogConfig())._Prepare()
		details = config.expandedWidget() if callable(config.expandedWidget) else config.expandedWidget

		self._ConfigureWindow(config)
		self.allowCancel = config.allowCancel
		self._clicked: TaskDialogButton | Standard | None = None
		self._SECONDS = self._PROGRESS_STEP = 0
		self._COUNTDOWN_SUFFIX = ""
		self._RADIOS, self._RADIO_IDS = {}, {}
		self._FIELDS, self._FIELD_IDS = {}, {}
		self._FIELD_READERS, self._REQUIRED_FIELDS = {}, {}

		view = self._view = DialogView(self, config, details, self._DisplayText())
		self._buttonArea = view.buttonArea
		self._BUTTONS = self._buttonArea._BUTTONS
		self._expandedWidget: QtWidgets.QWidget | None = details or view.details

		for radio in config.radioButtons: self.addRadioButton(radio)
		for field in config.fields: self.addField(field)
		self._buttonArea.Populate()
		view.Refresh()
		self._ButtonsChanged()
		for key in config.elevationButtons: self.setButtonElevationRequired(key)

		view.group.buttonClicked.connect(lambda button: dialog.radioButtonClicked.emit(ControlKey(button.option)))
		view.group.buttonToggled.connect(self._RadioButton_Toggled)
		self._view.verification.toggled.connect(self.verificationChanged)
		# Let applications show or hide related controls before fitting the window.
		view.expander.toggled.connect(self.expandedChanged)
		view.expander.toggled.connect(view.UpdateSections)
		self._view.bar.installEventFilter(self)
		if details is not None: self._WatchInput(details)

		self.layout().addWidget(view)
		view.show()
		view.ready = True
		view.installEventFilter(self)
		if config.styleSheet: self.setStyleSheet(config.styleSheet)

	def setContent(self, *, heading: str | None = None, text: str | None = None,
		textFormat: QtCore.Qt.TextFormat | None = None,
		expandedInformation: str | None = None, footerText: str | None = None,
		verificationText: str | None = None, expandInFooter: bool | None = None,
		inlineFooter: bool | None = None, footerSeparator: bool | None = None,
		icon: Icon | EllipsisType = ..., footerIcon: Icon | EllipsisType = ...,
		windowIcon: Icon | EllipsisType = ..., expanderIcon: Icon | EllipsisType = ...,
		resize: bool = True) -> None:
		"""Update the supplied sections. Clear text with an empty string and icons with None."""
		config = self.config
		view = self._view
		if expandedInformation is not None and config.expandedWidget is not None:
			raise TypeError("This dialog uses a custom expanded widget.")
		refresh = any(value is not None for value in (verificationText, expandInFooter, inlineFooter, footerSeparator))
		refresh = refresh or icon is not ... or footerIcon is not ... or expanderIcon is not ...
		if refresh and not resize: raise TypeError("Changing sections or icons requires resize=True")
		if icon is not ...: config.icon = icon
		if footerIcon is not ...: config.footerIcon = footerIcon
		if expanderIcon is not ...: config.expanderIcon = expanderIcon
		if expandInFooter is not None: config.expandInFooter = expandInFooter
		if inlineFooter is not None: config.inlineFooter = inlineFooter
		if footerSeparator is not None: config.footerSeparator = footerSeparator
		if windowIcon is not ...:
			config.windowIcon = windowIcon
			self._ApplyWindowIcon()
		if verificationText is not None: self._view.verification.setText(verificationText)

		format_changed = textFormat is not None and textFormat != config.textFormat
		if format_changed:
			config.textFormat = textFormat
			if text is None and config.dynamicText: text = config.text
		update_layout = format_changed
		for key, value in (("heading", heading), ("text", text), ("footerText", footerText),
			("expandedInformation", expandedInformation)):
			if value is None: continue
			setattr(config, key, value)
			if key == "text": value = self._DisplayText()
			if view.UpdateText(key, value, resize): update_layout = True
		if format_changed:
			for label in view.labels:
				if label.TEXT_FORMAT == textFormat: continue
				label.TEXT_FORMAT = textFormat
				label.setText(label.rawText, resize=resize)
		if expandedInformation is not None: self._expandedWidget = view.details
		if refresh: view.Refresh()
		elif update_layout: view.UpdateSections()
		elif resize: view.FitContent()

	def verificationCheckBox(self) -> QtWidgets.QCheckBox:
		"""Get the verification check box widget."""
		return self._view.verification

	def isVerificationChecked(self) -> bool:
		"""Check whether the box is ticked."""
		return self._view.verification.isChecked()

	def setVerificationChecked(self, checked: bool) -> None:
		"""Tick or clear the check box."""
		self._view.verification.setChecked(checked)

	def expander(self) -> QtWidgets.QAbstractButton:
		"""Get the button that toggles the details."""
		return self._view.expander

	def buttonAreaWidget(self) -> QtWidgets.QWidget | None:
		"""Return the widget beside the dialog buttons, or None. Connect its own Qt signals to handle user input."""
		return self._view.buttonAreaWidget

	def expandedWidget(self) -> QtWidgets.QWidget | None:
		"""Get the custom details widget or the built-in details text widget."""
		return self._expandedWidget

	def isExpanded(self) -> bool:
		"""Check whether the details are expanded."""
		return self._view.expander.isChecked()

	def setExpanded(self, expanded: bool) -> None:
		"""Expand or collapse the details."""
		self._view.expander.setChecked(expanded)

	def progressBar(self) -> ProgressBar:
		"""Return the progress bar. Use ``setTextVisible(True)`` and ``setFormat("%p% completed")`` to display a percentage, or ``setState()`` to change its state."""
		return self._view.bar

	def progressState(self) -> TaskDialogProgressBarState:
		"""Read the current display state."""
		return self._view.bar.state

	def setProgressState(self, state: TaskDialogProgressBarState) -> None:
		"""Apply a TaskDialogProgressBarState, such as Normal, Marquee or Hidden."""
		self._view.bar.setState(state)

	def progressValue(self) -> float:
		"""Read the current progress value."""
		return self._view.bar.value()

	@QtCore.Slot(float)
	def setProgressValue(self, value: float) -> None:
		"""Set the progress within the configured range, including fractional values."""
		self._view.bar.setValue(value)

	def addRadioButton(self, option: TaskDialogRadioButton) -> QtWidgets.QRadioButton:
		"""Add a TaskDialogRadioButton to the group and return its widget."""
		if self._view.ready and self.radioButton(ControlKey(option)) is not None:
			raise ValueError(f"Duplicate radio ID {option.id}")
		radio = Choice(option.text, objectName=f"radio_{option.id}" if option.id is not None else "radio", enabled=option.enabled)
		radio.option = option
		radio.installEventFilter(self)
		self._view.AddRadio(radio, len(self._RADIOS))
		self._RADIOS[option] = radio
		if option.id is not None: self._RADIO_IDS[option.id] = option
		default = self.config.defaultRadioButton
		selected = len(self._RADIOS) == 1 if default is ... else default is not None and default in (option, option.id)
		radio.setChecked(selected)
		if self._view.ready: self._view.UpdateSections()
		return radio

	def radioButton(self, key: RadioRef) -> QtWidgets.QRadioButton | None:
		"""Find the radio button widget."""
		return self._RADIOS.get(self._RADIO_IDS.get(key, key))

	def addField(self, field: TaskDialogField) -> QtWidgets.QWidget:
		"""Add a TaskDialogField and return its input widget."""
		key = ControlKey(field)
		if self._view.ready and self.field(key) is not None: raise ValueError(f"Duplicate field ID {field.id}")
		widget = field.widget if isinstance(field.widget, QtWidgets.QWidget) else field.widget()
		CheckField(field.id, widget, field.valueMode, field.required)
		self._view.AddField(field, widget)
		self._FIELDS[field] = widget
		if field.id is not None: self._FIELD_IDS[field.id] = field
		dialog = proxy(self)

		def changed():
			if field.required: dialog.refreshValidation()
			dialog.fieldChanged.emit(key, read())

		read = self._FIELD_READERS[field] = BindField(widget, field.valueMode, changed)
		self._WatchInput(widget)
		if field.required:
			self._REQUIRED_FIELDS[widget] = lambda: SatisfiesRequirement(widget, field.valueMode, read)
			if isinstance(widget, (QtWidgets.QLineEdit, QtWidgets.QComboBox)):
				validator = widget.validator()
				if validator: validator.changed.connect(self.refreshValidation)
			if self._view.ready: self.refreshValidation()
		if self._view.ready: self._view.UpdateSections()
		return widget

	def field(self, key: FieldRef) -> QtWidgets.QWidget | None:
		"""Find the field widget."""
		return self._FIELDS.get(self._FIELD_IDS.get(key, key))

	def fieldValue(self, key: FieldRef) -> object:
		"""Read the value according to the widget and its valueMode. An unknown key returns None."""
		read = self._FIELD_READERS.get(self._FIELD_IDS.get(key, key))
		return read() if read else None

	def fieldValues(self) -> dict[FieldRef, object]:
		"""Get all current values, keyed by field ID or by the field object when it has no ID."""
		return {ControlKey(field): read() for field, read in self._FIELD_READERS.items()}

	@QtCore.Slot()
	def refreshValidation(self) -> None:
		"""Recheck all required fields and update which submit buttons are enabled."""
		if not self._REQUIRED_FIELDS: return
		valid = all(check() for check in self._REQUIRED_FIELDS.values())
		for action in self._BUTTONS.values():
			if not action.submit and not action.blocked: continue
			button = action.button
			action.blocked = action.submit and not valid
			# Preserve buttons explicitly disabled by the application.
			if button.testAttribute(QtCore.Qt.WA_ForceDisabled): continue
			button.setEnabled(not action.blocked)
			button.setAttribute(QtCore.Qt.WA_ForceDisabled, False)

	def _RadioButton_Toggled(self, button, checked):
		if checked or self.selectedRadioButton() is None:
			self.radioButtonChanged.emit(ControlKey(button.option) if checked else None)

	def setSelectedRadioButton(self, radioButton: RadioRef | None) -> None:
		"""Select a radio button or pass None to clear the selection."""
		radio = self.radioButton(radioButton)
		if radioButton is not None and radio is None: raise ValueError(f"Unknown radio button {radioButton}")
		group = self._view.group
		self.config.defaultRadioButton = radioButton
		if radio: return radio.setChecked(True)
		current = group.checkedButton()
		if current:
			group.setExclusive(False)
			current.setChecked(False)
			group.setExclusive(True)

	def selectedRadioButton(self) -> TaskDialogRadioButton | None:
		"""Get the selected option, including one without an ID."""
		radio = self._view.group.checkedButton()
		return radio.option if radio else None

	def selectedRadioButtonId(self) -> ControlId | None:
		"""Return the selected radio ID or None if no ID is available."""
		option = self.selectedRadioButton()
		return option.id if option else None

	@staticmethod
	def buttonText(text: str | Standard, *, mnemonic: bool = False) -> str:
		"""Translate a standard caption, optionally keeping mnemonics. Custom strings pass through unchanged."""
		if isinstance(text, str): return text
		source = _CAPTIONS.get(text, text.name)
		context = "QWizard" if text == Standard.Continue else "QPlatformTheme"
		label = QtWidgets.QApplication.translate(context, source) or source
		if mnemonic and text not in (Standard.Continue, Standard.TryAgain): return label
		return label.replace("&", "")

	def setStandardButtons(self, buttons: Standard) -> None:
		"""Replace the standard buttons. Use TaskDialogStandardButton.NoButton to remove them all."""
		self._buttonArea.SetStandardButtons(buttons)
		self._ButtonsChanged()

	def addButton(self, button: TaskDialogButton) -> QtWidgets.QPushButton:
		"""Add a TaskDialogButton to the button row and return its widget."""
		widget = self._buttonArea.AddButton(button)
		self._ButtonsChanged()
		return widget

	def addCommandLink(self, button: TaskDialogButton) -> CommandLinkButton:
		"""Add a command link and return its widget. See button() for styling options."""
		widget = self._buttonArea.AddButton(button, commandLink=True)
		self._ButtonsChanged()
		return widget

	def _ButtonsChanged(self):
		self.refreshValidation()
		self._buttonArea.AlignButtons()
		self.setDefaultButton(self.config.defaultButton)
		self._view.UpdateSections()

	def clickedButton(self) -> TaskDialogButton | None:
		"""Get the last custom button or command link clicked. Standard buttons return None."""
		return self._clicked if isinstance(self._clicked, TaskDialogButton) else None

	def clickedButtonId(self) -> ControlId | None:
		"""Return the button ID, standard button value or None if no ID was recorded."""
		return self._clicked.id if isinstance(self._clicked, TaskDialogButton) else self._clicked

	@QtCore.Slot()
	def preventClose(self) -> None:
		"""Call from buttonClicked to clear the current click and keep the dialog open."""
		self._clicked = None

	def _Button_Clicked(self, key, action):
		if action and self._BUTTONS.get(key) is not action: return
		self._clicked = key
		if action and action.help:
			self.helpRequested.emit()
			if self._BUTTONS.get(key) is not action: return
		self.buttonClicked.emit(ControlKey(key) if isinstance(key, TaskDialogButton) else key)
		if self._clicked != key or (action and self._BUTTONS.get(key) is not action): return
		result = action.result if action else QtWidgets.QDialog.Rejected
		if result is not None and self.isVisible(): self.done(result)

	def button(self, key: ButtonRef | None) -> QtWidgets.QPushButton | None:
		"""Find a standard button, custom button or command link. Command links also support ``setDescriptionText()``, ``setDescriptionItalic()`` and ``setArrowVisible()``."""
		action = self._BUTTONS.get(self._buttonArea.Resolve(key))
		return action.button if action else None

	def setButtonElevationRequired(self, button: ButtonRef, required: bool = True) -> None:
		"""Show or hide the elevation shield. This does not request privileges."""
		action = self._BUTTONS[self._buttonArea.Resolve(button)]
		if required and action.originalIcon is None:
			action.originalIcon = action.button.icon()
		elif not required and action.originalIcon is not None:
			if action.icon is None: action.button.setIcon(action.originalIcon)
			action.originalIcon = None
		action.UpdateIcon(self)

	def cancelButton(self) -> ButtonRef | None:
		"""Get the configured cancel button, or the standard Cancel button if present."""
		if self.config.cancelButton is not None: return self._buttonArea.Resolve(self.config.cancelButton)
		standard = self._BUTTONS.get(Standard.Cancel)
		return Standard.Cancel if standard and standard.standard else None

	def setCancelButton(self, button: ButtonRef | None) -> None:
		"""Set the button for Esc and window close. None restores the standard Cancel fallback."""
		cancel = self._buttonArea.Resolve(button)
		if button is not None and cancel not in self._BUTTONS: raise ValueError(f"Unknown button {button}")
		self.config.cancelButton = button
		for key, action in self._BUTTONS.items():
			action.cancel = key == cancel or (action.standard and key == Standard.Cancel)
		self.refreshValidation()

	def defaultButton(self) -> ButtonRef | None:
		"""Return the configured default or None for automatic selection."""
		return self._buttonArea.Resolve(self.config.defaultButton)

	def setDefaultButton(self, button: ButtonRef | None) -> None:
		"""Set the button for Enter and timeout. None restores automatic Enter behavior and rejection on timeout."""
		default = self._buttonArea.Resolve(button)
		if self._view.ready and button is not None and default not in self._BUTTONS:
			raise ValueError(f"Unknown button ID {button}")
		if self._COUNTDOWN_SUFFIX: self._SetCountdown(0)
		self.config.defaultButton = button
		if self.config.showCountdown and self._tmrClose.isActive():
			self._SetCountdown(self.config.autoCloseSeconds - self._SECONDS)
		for key, action in self._BUTTONS.items():
			widget = action.button
			widget.setAutoDefault(button is None and not isinstance(widget, CommandLinkButton))
			widget.setDefault(key == default)
		if button is None and self.isVisible() and self.isWindow():
			# Match Qt's initial default even when the platform places Cancel first.
			box = self._view.box
			accept = (widget for widget in box.buttons() if box.buttonRole(widget) == Role.AcceptRole)
			for widget in chain(accept, LayoutWidgets(box.layout())):
				if not widget.testAttribute(QtCore.Qt.WA_ForceDisabled):
					widget.setDefault(True)
					break

	def _InitializeDisplay(self):
		self.dialogConstructed.emit()
		self.resetTimer()
		self._view.layout().activate()
		self._FitWindow()
		if not self.isWindow(): return
		target = self.button(self.config.defaultButton)
		if self._buttonArea.implicitOk and target is None:
			target = self.button(Standard.Ok)
			for widget in (self._view.group.checkedButton(), *self._RADIOS.values(), *self._FIELDS.values()):
				if widget and widget.isVisible() and widget.isEnabled() and widget.focusPolicy() & QtCore.Qt.TabFocus:
					target = widget
					break
		if target and target.isEnabled(): target.setFocus()
		elif not self.focusWidget() or not self.focusWidget().isVisible():
			self.focusNextChild()
		if isinstance(self.focusWidget(), TextBlock):
			default = next((b for b in self._view.box.buttons() if b.isDefault() and b.isEnabled()), self)
			default.setFocus()

	def reject(self) -> None:
		"""Clear the recorded button and reject the dialog directly. Use close() to follow the same cancellation rules as Esc."""
		self._clicked = None
		super().reject()

	def closeEvent(self, event) -> None:
		"""Try the cancel button or apply allowCancel when no cancel button is available."""
		cancel = self.button(self.cancelButton())
		if cancel: cancel.click()
		elif self.allowCancel: self._Button_Clicked(Standard.Cancel, None)
		event.setAccepted(not self.isVisible())

	def _WatchInput(self, root):
		editors = (QtWidgets.QAbstractSpinBox, QtWidgets.QComboBox, QtWidgets.QLineEdit, QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit)
		for widget in (root, *root.findChildren(QtWidgets.QWidget)):
			if widget is root or isinstance(widget, editors): widget.installEventFilter(self)

	def copy(self) -> None:
		"""Copy selected text first, then fall back to copyText or the standard text report."""
		clipboard = QtWidgets.QApplication.clipboard()
		for widget in [self.focusWidget(), *self._view.findChildren(QtWidgets.QWidget)]:
			if not widget or not widget.isVisibleTo(self): continue
			if isinstance(widget, (QtWidgets.QLabel, QtWidgets.QLineEdit)) and widget.hasSelectedText():
				if isinstance(widget, QtWidgets.QLabel) or widget.echoMode() == QtWidgets.QLineEdit.Normal:
					clipboard.setText(widget.selectedText())
					return
			if isinstance(widget, (QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit)) and widget.textCursor().hasSelection():
				widget.copy()
				return
		clipboard.setText(self.config.copyText(self) if self.config.copyText else self.visibleText())

	def visibleText(self) -> str:
		"""Return the plain-text report with button captions and details without changing the clipboard."""
		def caption(button):
			return "&".join(part.replace("&", "") for part in button.text().split("&&"))

		view = self._view
		title = self.windowTitle() or QtCore.QFileInfo(QtCore.QCoreApplication.applicationFilePath()).fileName()
		parts = ["[Window Title]\n" + title]
		if view.heading.isVisibleTo(self): parts.append("[Main Instruction]\n" + view.heading.toPlainText())

		content = []
		if not self.config.contentOrder and view.text.isVisibleTo(self): content.append(view.text.toPlainText())
		for widget in LayoutWidgets(view.optionsLayout):
			if widget is view.heading or widget is view.details or isinstance(widget, Choice): continue
			if widget.isVisibleTo(self):
				text = FieldText(widget)
				if text: content.append(text)
		if content: parts.append("[Content]\n" + "\n".join(content))

		details = FieldText(self._expandedWidget)
		if details and not self.config.expandInFooter: parts.append("[Expanded Information]\n" + details)

		controls = []
		if self._view.expander.isVisibleTo(self):
			arrow = "[^]" if self._view.expander.isChecked() else "[V]"
			controls.append(arrow + " " + caption(self._view.expander))
		if self._view.verification.isVisibleTo(self):
			check = "[X]" if self._view.verification.isChecked() else "[ ]"
			controls.append(check + " " + caption(self._view.verification))

		buttons = list(view.commandLinks)
		for action in self._BUTTONS.values():
			if not action.standard and not isinstance(action.button, CommandLinkButton):
				buttons.append(action.button)
		for id in (Standard.Ok, Standard.Yes, Standard.No, Standard.Abort, Standard.Retry, Standard.Cancel,
			Standard.Ignore, Standard.TryAgain, Standard.Continue, Standard.Close, Standard.Help):
			action = self._BUTTONS.get(id)
			if action and action.standard: buttons.append(action.button)
		labels = [f"[{caption(button)}]" for button in buttons if button.isVisibleTo(self)]
		if labels: controls.append(" ".join(labels))
		if controls: parts.append("  ".join(controls))

		if view.footer and view.footer.isVisibleTo(self): parts.append("[Footer]\n" + view.footer.toPlainText())
		if details and self.config.expandInFooter: parts.append("[Expanded Information]\n" + details)
		return "\n\n".join(parts)

	def keyPressEvent(self, event) -> None:
		"""Handle shortcuts, F1, Esc and Enter when the focused widget leaves them unhandled."""
		key, focused = event.key(), self.focusWidget()
		enter = key in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter)
		if event.matches(QtGui.QKeySequence.Copy): self.copy()
		elif key == QtCore.Qt.Key_F1: self.helpRequested.emit()
		elif key == QtCore.Qt.Key_Escape: self.close()
		elif enter and (focused is self._view.expander or
			isinstance(focused, QtWidgets.QToolButton) and self._view.actionArea.isAncestorOf(focused)):
			focused.click()
		elif enter and self.config.defaultButton is not None:
			button = focused if isinstance(focused, QtWidgets.QPushButton) else self.button(self.config.defaultButton)
			if button.isVisibleTo(self): button.click()
		else:
			# Only handle keys that the focused widget did not consume.
			if event.modifiers() in (QtCore.Qt.NoModifier, QtCore.Qt.ShiftModifier) and event.text().isprintable():
				shortcut = QtGui.QKeySequence(QtCore.Qt.AltModifier.value | key)
				for button in self._view.findChildren(QtWidgets.QAbstractButton):
					if button.shortcut() == shortcut and button.isEnabled() and button.isVisibleTo(self):
						button.animateClick()
						return
			super().keyPressEvent(event)

	def timerInterval(self) -> int:
		"""Get the interval between timer notifications in milliseconds."""
		return self.config.timerInterval

	def setTimerInterval(self, milliseconds: int) -> None:
		"""Change the interval without resetting elapsed time. Zero disables notifications."""
		if not 0 <= milliseconds <= 2147483647:
			raise ValueError("Timer interval is outside the supported range.")
		self.config.timerInterval = milliseconds
		self._SetTimer(self._tmrElapsed, milliseconds)

	def _SetTimer(self, timer, interval):
		if interval and self.isVisible(): timer.start(interval)
		else: timer.stop()

	@QtCore.Slot()
	def resetTimer(self) -> None:
		"""Restart elapsed time, the automatic close countdown and any animated progress."""
		config = self.config
		self._CLOCK.start()
		countdown = config.showCountdown and config.autoCloseSeconds > 0
		refresh = 200 if config.dynamicText or countdown else 0
		if config.animateProgress: refresh = 100
		self._SetTimer(self._tmrUpdate, refresh)
		self._SetTimer(self._tmrElapsed, config.timerInterval)
		self._SetTimer(self._tmrClose, config.autoCloseSeconds * 1000)
		self._UpdateTimer(0)

	def _DisplayText(self):
		config = self.config
		if not config.dynamicText: return config.text
		html = config.textFormat == QtCore.Qt.RichText or (
			config.textFormat == QtCore.Qt.AutoText and QtGui.Qt.mightBeRichText(config.text))
		gap = "<br><br>" if html else "\n\n"
		return gap.join(filter(None, (config.text, f"{self._SECONDS} s elapsed")))

	def _UpdateTimer(self, elapsed):
		config = self.config
		second = elapsed // 1000
		changed = second != self._SECONDS
		self._SECONDS = second
		if config.showCountdown and self._tmrClose.isActive() and (changed or not elapsed):
			self._SetCountdown(config.autoCloseSeconds - second)
		if config.dynamicText and changed:
			self._view.text.setText(self._DisplayText(), resize=second == 0)
			if self._view.text.isHidden(): self._view.UpdateSections()

		if not config.animateProgress: return
		step = elapsed // 100
		delta = step - self._PROGRESS_STEP
		self._PROGRESS_STEP = step
		if not elapsed: self._view.bar.setValue(config.progressValue)
		elif delta and self._view.bar.state == TaskDialogProgressBarState.Normal:
			bar = self._view.bar
			span = bar.maximum() - bar.minimum()
			if not span: return
			steps = int(span) if span >= 1 else 100
			step_size = span / steps
			position = (bar.value() - bar.minimum()) / step_size
			position = (position + delta) % (steps + 1)
			bar.setValue(min(bar.maximum(), bar.minimum() + position * step_size))

	def _SetCountdown(self, seconds):
		button = self.button(self.config.defaultButton)
		if button:
			text = button.text().removesuffix(self._COUNTDOWN_SUFFIX)
			self._COUNTDOWN_SUFFIX = f" ({seconds} s)" if seconds > 0 else ""
			button.setText(text + self._COUNTDOWN_SUFFIX)
		else:
			self._COUNTDOWN_SUFFIX = ""

	def _AutoClose(self):
		if self.config.showCountdown:
			self._SetCountdown(0)
			if not self.config.dynamicText and not self.config.animateProgress: self._tmrUpdate.stop()
		button = self.button(self.config.defaultButton)
		if button and button.isVisibleTo(self) and button.isEnabled():
			button.click()
		else:
			self.reject()

	def event(self, event) -> bool:
		"""Handle display initialization, timer cleanup and changes to the window or style."""
		kind = event.type()
		if kind == QtCore.QEvent.UpdateRequest and self.isVisible():
			# Qt queues the scrollbar hide even when the new layout already fits.
			area = self._view.scrollOptions
			bar = area.verticalScrollBar()
			if bar.isVisible() and not bar.maximum():
				QtWidgets.QApplication.sendPostedEvents(area, QtCore.QEvent.MetaCall)
		handled = super().event(event)
		if kind == QtCore.QEvent.Hide and not event.spontaneous():
			for timer in (self._tmrElapsed, self._tmrUpdate, self._tmrClose): timer.stop()
			if self._COUNTDOWN_SUFFIX: self._SetCountdown(0)
		elif kind == QtCore.QEvent.Show and not event.spontaneous():
			self.setResult(QtWidgets.QDialog.Rejected)
			self._clicked = None
			self._InitializeDisplay()
			self.created.emit()
			if self.isWindow() and self.parentWidget(): self._CenterWindow()
			self._WAIT_FOR_FRAME = (self.isWindow() and QtWidgets.QApplication.platformName() == "xcb"
				and self.screen().name().startswith("XWAYLAND"))
		elif kind == QtCore.QEvent.Paint and self._WAIT_FOR_FRAME and self.windowHandle().isExposed():
			# XWayland adds the frame after show().
			self._WAIT_FOR_FRAME = False
			if self.parentWidget(): QtCore.QTimer.singleShot(0, self, self._CenterWindow)
		elif kind == QtCore.QEvent.ScreenChangeInternal:
			QtCore.QTimer.singleShot(0, self, self._ScreenChanged)
		elif (kind == QtCore.QEvent.WindowTitleChange and self.isVisible()
			and self._AUTO_SIZE is not None and self.config.sizeToContent):
			self._FitWindow()
		elif kind in STYLE_EVENTS and hasattr(self, "_view"):
			if kind in (QtCore.QEvent.PaletteChange, QtCore.QEvent.StyleChange):
				self._ApplyWindowIcon()
				for action in self._BUTTONS.values(): action.UpdateIcon(self)
				self._buttonArea.AlignButtons()
			self._view.Refresh()
		return handled

	def _ScreenChanged(self):
		for combo in self._view.findChildren(QtWidgets.QComboBox):
			QtWidgets.QApplication.sendEvent(combo, QtCore.QEvent(QtCore.QEvent.StyleChange))
		self._buttonArea.AlignButtons()
		self._view.Refresh()
		self._FitWindow(syncWindow=True)

	def eventFilter(self, watched, event) -> bool:
		"""Handle child widget events such as copying, table navigation and layout changes."""
		kind = event.type()
		if kind == QtCore.QEvent.KeyPress:
			if (isinstance(watched, QtWidgets.QTableWidget) and watched.tabKeyNavigation()
				and event.key() in (QtCore.Qt.Key_Tab, QtCore.Qt.Key_Backtab)):
				back = event.key() == QtCore.Qt.Key_Backtab or bool(event.modifiers() & QtCore.Qt.ShiftModifier)
				# Leave the table when Qt would wrap to the opposite end of the visible cells.
				step = watched.CursorAction.MovePrevious if back else watched.CursorAction.MoveNext
				target = watched.moveCursor(step, event.modifiers())

				def position(index):
					return watched.visualRow(index.row()), watched.visualColumn(index.column())

				current = position(watched.currentIndex())
				following = position(target)
				if not target.isValid() or (following >= current if back else following <= current):
					return self.focusNextPrevChild(not back)
			if event.matches(QtGui.QKeySequence.Copy) and self.isAncestorOf(watched):
				self.copy()
				return True
		elif kind in (QtCore.QEvent.ShowToParent, QtCore.QEvent.HideToParent):
			view = self._view
			if view.ready and watched is not view.details and (view.mainArea.isAncestorOf(watched) or watched.parentWidget() is view.box):
				if watched.parentWidget() is view.scrollOptions.widget():
					if kind == QtCore.QEvent.HideToParent: view.optionsLayout.activate()
					view.FitContent(kind == QtCore.QEvent.ShowToParent)
				QtCore.QMetaObject.invokeMethod(view, "UpdateSections", QtCore.Qt.QueuedConnection)
			if watched in self._REQUIRED_FIELDS: self.refreshValidation()
		elif kind == QtCore.QEvent.EnabledChange:
			blocked = watched.isEnabled() and any(a.blocked and a.button is watched for a in self._BUTTONS.values())
			if blocked or watched in self._REQUIRED_FIELDS: self.refreshValidation()
		elif (kind == QtCore.QEvent.Paint and isinstance(watched, QtWidgets.QPushButton)
			and not isinstance(watched, CommandLinkButton) and watched.text() and not watched.icon().isNull()):
			# Add a thin space only for painting, preserving the label and its mnemonic.
			option = QtWidgets.QStyleOptionButton()
			watched.initStyleOption(option)
			option.text = option.text + "\u2009" if watched.isRightToLeft() else "\u2009" + option.text
			with QtWidgets.QStylePainter(watched) as painter:
				painter.drawControl(QtWidgets.QStyle.CE_PushButton, option)
			return True
		elif kind == QtCore.QEvent.LayoutRequest and watched is self._view and self.isVisible():
			self._FitWindow()
		return super().eventFilter(watched, event)
