from types import EllipsisType
from weakref import proxy

from PySide6 import QtCore, QtWidgets, QtGui

from .fields import ControlId, FieldRef, TaskDialogField, BindField, CreateField, FieldText, RequiredFieldCheck, TableTabTarget
from .icons import Icon, IconOverrides, TaskDialogStandardIcon, TaskDialogSvg
from .sounds import Sound, TaskDialogStandardSound, playSound
from .config import (
	ButtonRef, CheckInterval, ControlKey, RadioRef, Role, TaskDialogButton, TaskDialogConfig, TaskDialogProgressBarState, TaskDialogRadioButton,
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

class AutoCloseTimer(QtCore.QTimer):
	_INPUT_EVENTS = {
		QtCore.QEvent.KeyPress, QtCore.QEvent.ShortcutOverride, QtCore.QEvent.InputMethod,
		QtCore.QEvent.MouseButtonPress, QtCore.QEvent.TouchBegin, QtCore.QEvent.Wheel,
	}

	def eventFilter(self, watched, event):
		if event.type() not in self._INPUT_EVENTS or not isinstance(watched, QtWidgets.QWidget): return False
		dialog = self.parent()
		if watched is dialog or dialog.isAncestorOf(watched): dialog._StopAutoClose()
		return False

class ShortcutTimer(QtCore.QTimer):
	"""Watch for Esc before the focused editor consumes it."""

	@staticmethod
	def Click(dialog, button):
		timer = getattr(button, "_tmrShortcut", None)
		if timer is None:
			timer = button._tmrShortcut = ShortcutTimer(button, singleShot=True)
			timer.timeout.connect(timer.stop)
			timer.timeout.connect(button.click)
			button.clicked.connect(timer.stop)
		timer.dialog = proxy(dialog)
		button.setDown(True)
		QtWidgets.QApplication.instance().installEventFilter(timer)
		timer.start(100)

	def stop(self):
		super().stop()
		QtWidgets.QApplication.instance().removeEventFilter(self)
		self.parent().setDown(False)

	def eventFilter(self, watched, event):
		kind = event.type()
		if kind in (QtCore.QEvent.Hide, QtCore.QEvent.EnabledChange) and watched is self.parent():
			self.stop()
		elif kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress) and event.key() == QtCore.Qt.Key_Escape:
			if isinstance(watched, QtWidgets.QWidget) and (self.dialog == watched or self.dialog.isAncestorOf(watched)):
				self.stop()
		return False

class TaskDialog(DialogWindow):
	"""A configurable dialog with command links, input fields and expandable details.

	Pass a control object or its integer or string ID wherever a method accepts
	``key``. For standard buttons, use a ``TaskDialogStandardButton`` value.
	Signals pass the ID if present, otherwise the original object. Clearing a
	radio selection emits ``radioButtonChanged(None)``.

	``exec()`` returns the Qt dialog result. Use ``clickedButton()`` for the
	custom button object and ``clickedButtonId()`` for an ID or standard button.

	``dialog.config`` is a shallow copy of the supplied settings. It shares
	the control lists with the original configuration. Use the dialog's methods
	to update live controls and read their current state. For example,
	``setContent(verificationText="Remember")`` updates the check box directly.
	Read its label with ``verificationCheckBox().text()``.

	``iconOverrides`` and ``useFallbackIcons`` hold the replacement map and the
	choice of bundled icons. See `Icon types`_ for accepted values.
	"""

	#: () The dialog is shown, before its timers, layout and focus are initialized.
	dialogConstructed = QtCore.Signal()
	#: () Display initialization finishes, after dialogConstructed.
	created = QtCore.Signal()
	#: (key) A button or command link is activated, or the dialog handles a close request without a cancel button (key is TaskDialogStandardButton.Cancel). Call preventClose() here to veto closing.
	buttonClicked = QtCore.Signal(object)
	#: (key, value) A field reports its current value.
	fieldChanged = QtCore.Signal(object, object)
	#: (key) A radio button is clicked, even if it was already selected.
	radioButtonClicked = QtCore.Signal(object)
	#: (key) The selection changes. Clearing it passes None.
	radioButtonChanged = QtCore.Signal(object)
	#: (checked) The verification check box is ticked or cleared.
	verificationChanged = QtCore.Signal(bool)
	#: (expanded) The expander's checked state changes, even when there is no detail content.
	expandedChanged = QtCore.Signal(bool)
	#: (url) A link in the dialog text is activated. The application decides how to open it.
	hyperlinkClicked = QtCore.Signal(str)
	#: (milliseconds) The timer reports total milliseconds since showing the dialog or resetting the timer.
	timerElapsed = QtCore.Signal(int)
	#: () The dialog handles F1 or the user activates a help button that is not assigned as the cancel button.
	helpRequested = QtCore.Signal()

	@classmethod
	def message(cls, parent: QtWidgets.QWidget | None, caption: str, text: str, icon: Icon = TaskDialogStandardIcon.Information,
		standardButtons: Standard | None = None, defaultButton: Standard | None = None, *,
		heading: str = "", textFormat: QtCore.Qt.TextFormat = QtCore.Qt.AutoText, fullWidthContent: bool = False,
		sound: Sound = TaskDialogStandardSound.Auto, windowIcon: Icon = None, iconOverrides: IconOverrides | None = None,
		useFallbackIcons: bool = False) -> Standard | None:
		"""Show a modal message and return the selected standard button.
		Esc or window close returns TaskDialogStandardButton.Cancel even when Cancel is absent.
		If the dialog ends without a recorded button, for example via reject(), message() returns None.

		:param standardButtons: None gives Yes and No for TaskDialogStandardIcon.Question or
		    TaskDialogSvg.Question and OK otherwise.
		:param defaultButton: Choose the default button for Enter.
		:param textFormat: Format of the heading and message.
		:param fullWidthContent: Place the icon beside a nonempty heading to free the width below it.
		    Colored banners always use the header.
		"""
		if standardButtons is None:
			question = icon in (TaskDialogStandardIcon.Question, TaskDialogSvg.Question)
			standardButtons = Standard.Yes | Standard.No if question else Standard.Ok
		config = TaskDialogConfig(caption=caption, heading=heading, windowIcon=windowIcon, text=text, icon=icon, sound=sound,
			textFormat=textFormat, fullWidthContent=fullWidthContent, standardButtons=standardButtons, defaultButton=defaultButton)
		dialog = cls(parent, config, iconOverrides=iconOverrides, useFallbackIcons=useFallbackIcons)
		dialog.exec()
		dialog.deleteLater()
		return dialog.clickedButtonId()

	def __init__(self, parent: QtWidgets.QWidget | None = None, config: TaskDialogConfig | None = None, *,
		iconOverrides: IconOverrides | None = None, useFallbackIcons: bool = False) -> None:
		"""Create a dialog from the supplied settings.

		:param parent: Parent widget or None for a standalone dialog.
		:param config: Settings for this dialog.
		:param iconOverrides: Map standard icons to replacement images.
		:param useFallbackIcons: Use bundled SVG icons for standard symbols without a replacement.
		"""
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
		self._tmrClose = AutoCloseTimer(self, singleShot=True, timerType=QtCore.Qt.PreciseTimer, timeout=self._AutoClose)
		self._tmrScreen = QtCore.QTimer(self, singleShot=True, timeout=self._ScreenChanged)
		Column(parent=self).setSizeConstraint(QtWidgets.QLayout.SetNoConstraint)

		config = (config or TaskDialogConfig())._Prepare()
		details = config.expandedWidget() if callable(config.expandedWidget) else config.expandedWidget

		self._ConfigureWindow(config)
		self._clicked: TaskDialogButton | Standard | None = None
		self._keyboardFocus = None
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
		view.verification.toggled.connect(self.verificationChanged)
		# Let applications show or hide related controls before fitting the window.
		view.expander.toggled.connect(self.expandedChanged)
		view.expander.toggled.connect(view.UpdateSections)
		view.bar.installEventFilter(self)
		if details is not None: self._WatchInput(details)

		self.layout().addWidget(view)
		view.show()
		view.ready = True
		view.installEventFilter(self)
		if config.styleSheet: self.setStyleSheet(config.styleSheet)

	def setContent(self, *, heading: str | None = None, text: str | None = None,
		textFormat: QtCore.Qt.TextFormat | None = None, fullWidthContent: bool | None = None,
		expandedInformation: str | None = None, footerText: str | None = None,
		verificationText: str | None = None, expandInFooter: bool | None = None,
		inlineFooter: bool | None = None, footerSeparator: bool | None = None,
		icon: Icon | EllipsisType = ..., footerIcon: Icon | EllipsisType = ...,
		windowIcon: Icon | EllipsisType = ..., expanderIcon: Icon | EllipsisType = ...,
		resize: bool = True) -> None:
		"""Update only the supplied settings. Clear text with an empty string and reset icons with None.
		For text and layout options, None preserves the current value.

		Omit a parameter to keep its value. For the four icon parameters, the
		default ``...`` means unchanged and ``None`` removes the custom image.
		For text, formatting and layout options, ``None`` means unchanged.
		Use ``""`` to clear text.

		Use ``resize=False`` to replace existing text in the space already reserved
		for it. You can also change ``textFormat`` and ``windowIcon`` in this mode.
		The following arguments raise ``TypeError`` with ``resize=False`` even if
		the new value matches the old one.

		* ``icon``, ``footerIcon`` or ``expanderIcon`` with any value except ``...``,
		  including ``None``.
		* ``verificationText``, ``fullWidthContent``, ``expandInFooter``, ``inlineFooter``
		  or ``footerSeparator`` with any value except ``None``.

		:param expandedInformation: Replace built-in details. With a custom expanded widget,
		    any value except None raises TypeError.
		:param verificationText: Update the check box label. An empty string hides it. None leaves it unchanged.
		:param inlineFooter: Allow or disable placement beside the buttons. None keeps the current setting.
		    The footer still needs room and an empty left side of the button row.
		:param footerSeparator: Enable or disable footer separators. None keeps the current setting.
		:param windowIcon: Replace the title bar icon. None restores the original icon. This also works with resize=False.
		:param resize: Keep True when adding or removing sections. False reuses the space reserved for existing text.
		"""
		config = self.config
		view = self._view
		if expandedInformation is not None and config.expandedWidget is not None:
			raise TypeError("This dialog uses a custom expanded widget.")
		refresh = any(value is not None for value in (verificationText, expandInFooter, inlineFooter, footerSeparator, fullWidthContent))
		refresh = refresh or icon is not ... or footerIcon is not ... or expanderIcon is not ...
		if refresh and not resize: raise TypeError("Changing sections or icons requires resize=True")
		if icon is not ...: config.icon = icon
		if footerIcon is not ...: config.footerIcon = footerIcon
		if expanderIcon is not ...: config.expanderIcon = expanderIcon
		if fullWidthContent is not None: config.fullWidthContent = fullWidthContent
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
		# Adding or removing a heading can move it between the body and the banner.
		if refresh or (config.fullWidthContent and update_layout and heading is not None): view.Refresh()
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
		"""Return the expander's checked state. This can be True even when there is no detail content."""
		return self._view.expander.isChecked()

	def setExpanded(self, expanded: bool) -> None:
		"""Set the expander's checked state. Details are visible only when content is available and the expander is checked."""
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
		"""Set progress, including fractional values. Values outside the inclusive range are ignored."""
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
		if default is ...: selected = option.enabled and self._view.group.checkedButton() is None
		else: selected = default is not None and default in (option, option.id)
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
		widget = CreateField(field)
		self._view.AddField(field, widget)
		self._FIELDS[field] = widget
		if field.id is not None: self._FIELD_IDS[field.id] = field
		dialog = proxy(self)

		def changed():
			if field.required: dialog.refreshValidation()
			dialog.fieldChanged.emit(key, read())

		read = BindField(widget, field.valueMode, changed)
		self._FIELD_READERS[field] = read
		self._WatchInput(widget)
		if field.required:
			self._REQUIRED_FIELDS[widget] = RequiredFieldCheck(widget, field.valueMode, read, dialog)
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
		"""Recheck all required fields and update which submit buttons are enabled. **Note** — Call ``refreshValidation()`` after adding, replacing or removing a validator with ``setValidator()`` on a required field. Qt emits no signal for this change."""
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
		"""Translate a standard caption. TryAgain uses the Retry caption. With mnemonic=True, keep mnemonic markers except for Continue and TryAgain. Custom strings pass through unchanged."""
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
		self._UpdateCloseButton()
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

	def _IncompleteInput(self, editor):
		if isinstance(editor, QtWidgets.QComboBox): editor = editor.lineEdit()
		if not editor or editor.property("acceptableInput") is not False: return False
		return any(field is editor or field.isAncestorOf(editor) for field in self._REQUIRED_FIELDS)

	def _CommitFieldEdit(self):
		# A programmatic click skips the focus change that commits pending edits.
		focused = self.focusWidget()
		if self._IncompleteInput(focused): return False
		if focused and any(field is focused or field.isAncestorOf(focused) for field in self._FIELDS.values()):
			self.setFocus()
		return True

	def _Button_Clicked(self, key, action):
		if action and (self._BUTTONS.get(key) is not action or not action.button.isVisibleTo(self)): return
		if action and action.submit:
			if not self._CommitFieldEdit(): return
			if not self.isVisible() or self._BUTTONS.get(key) is not action: return
			self.refreshValidation()
			if action.blocked or not action.button.isEnabled() or not action.button.isVisibleTo(self): return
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

	@property
	def allowCancel(self) -> bool:
		"""Allow Esc and the window close button to dismiss the dialog when there is no cancel button."""
		return self.config.allowCancel

	@allowCancel.setter
	def allowCancel(self, enabled: bool) -> None:
		self.config.allowCancel = enabled
		self._UpdateCloseButton()

	def _CanClose(self):
		cancel = self.button(self.cancelButton())
		if cancel is None: return self.allowCancel
		return cancel.isEnabled() and not cancel.isHidden()

	def _UpdateCloseButton(self):
		if not self.isWindow(): return
		enabled = self._CanClose()
		flag = QtCore.Qt.WindowCloseButtonHint
		flags = self.windowFlags()
		if bool(flags & flag) == enabled: return
		# setWindowFlag() can reapply the style sheet and toggle the Cancel button again.
		self.overrideWindowFlags(flags | flag if enabled else flags & ~flag)
		window = self.windowHandle()
		if window: window.setFlag(flag, enabled)

	def cancelButton(self) -> ButtonRef | None:
		"""Return the cancel button, resolving a custom ID to its TaskDialogButton object. Without an explicit choice, return TaskDialogStandardButton.Cancel if present, otherwise None."""
		if self.config.cancelButton is not None: return self._buttonArea.Resolve(self.config.cancelButton)
		return Standard.Cancel if Standard.Cancel in self._BUTTONS else None

	def setCancelButton(self, button: ButtonRef | None) -> None:
		"""Set the button for Esc and window close. None restores the standard Cancel fallback."""
		cancel = self._buttonArea.Resolve(button)
		if button is not None and cancel not in self._BUTTONS: raise ValueError(f"Unknown button {button}")
		self.config.cancelButton = button
		self._UpdateCloseButton()
		for key, action in self._BUTTONS.items():
			action.cancel = key == cancel or action.standard == Standard.Cancel
		self.refreshValidation()
		if self.config.defaultButton is None: self.setDefaultButton(None)

	def defaultButton(self) -> ButtonRef | None:
		"""Return the configured default, resolving a custom ID to its TaskDialogButton object. Automatic selection returns None."""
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
			widget.setAutoDefault(button is None and action.role != Role.DestructiveRole and not isinstance(widget, CommandLinkButton))
			widget.setDefault(key == default)
		if self.isVisible() and self.isWindow(): self._UpdateDefaultButton()

	def _UpdateDefaultButton(self):
		def priority(action):
			if action.cancel: return 3
			if action.role is None: return 1
			if action.submit: return 0
			return 2

		button = self.button(self.config.defaultButton)
		if button is None:
			candidates = (a for a in self._BUTTONS.values() if a.button.autoDefault()
				and not a.button.isHidden() and not a.button.testAttribute(QtCore.Qt.WA_ForceDisabled))
			default = min(candidates, key=priority, default=None)
			if default is None: return
			button = default.button
			button.setDefault(True)
		focused = self.focusWidget()
		if button.isEnabled() and button.isVisibleTo(self) and any(a.button is focused for a in self._BUTTONS.values()):
			button.setFocus()

	def _InitializeDisplay(self):
		self.resetTimer()
		if self._view.theme: self._view.UpdateOuterMargins()
		self._view.layout().activate()
		self._FitWindow()
		if not self.isWindow(): return
		playSound(self.config.sound, self.config.icon)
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
		if target is None: self._UpdateDefaultButton()
		if isinstance(self.focusWidget(), TextBlock):
			default = next((b for b in self._view.box.buttons() if b.isDefault() and b.isEnabled()), self)
			default.setFocus()

	def reject(self) -> None:
		"""Clear the recorded button and reject the dialog directly. Use close() to follow the same cancellation rules as Esc."""
		self._clicked = None
		super().reject()

	def closeEvent(self, event: QtGui.QCloseEvent) -> None:
		"""Click the cancel button if visible and enabled. A hidden or disabled cancel button blocks closing. With no cancel button, allowCancel controls whether to emit buttonClicked with TaskDialogStandardButton.Cancel and reject unless vetoed."""
		if not self._CanClose():
			event.ignore()
			return
		cancel = self.button(self.cancelButton())
		if cancel: cancel.click()
		else: self._Button_Clicked(Standard.Cancel, None)
		event.setAccepted(not self.isVisible())

	def _WatchInput(self, root):
		editors = (QtWidgets.QAbstractSpinBox, QtWidgets.QComboBox, QtWidgets.QLineEdit,
			QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit, QtWidgets.QAbstractItemView)
		for widget in (root, *root.findChildren(QtWidgets.QWidget)):
			if widget is root or isinstance(widget, editors): widget.installEventFilter(self)
			if isinstance(widget, QtWidgets.QAbstractItemView): widget.viewport().installEventFilter(self)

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
			if widget is view.heading or widget is view.details or not widget.isVisibleTo(self): continue
			if isinstance(widget, Choice):
				content.append(("(x) " if widget.isChecked() else "( ) ") + caption(widget))
			elif isinstance(widget, CommandLinkButton):
				content.append(f"[{caption(widget)}]")
				if widget.accessibleDescription(): content.append(widget.accessibleDescription())
			else:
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

		buttons = [action.button for action in self._BUTTONS.values()
			if not action.standard and not isinstance(action.button, CommandLinkButton)]
		for id in (Standard.Ok, Standard.Yes, Standard.No, Standard.Abort, Standard.Retry, Standard.Cancel,
			Standard.Ignore, Standard.TryAgain, Standard.Continue, Standard.Close, Standard.Help):
			if id in self._BUTTONS: buttons.append(self._BUTTONS[id].button)
		labels = [f"[{caption(button)}]" for button in buttons if button.isVisibleTo(self)]
		if labels: controls.append(" ".join(labels))
		if controls: parts.append("  ".join(controls))

		if view.footer and view.footer.isVisibleTo(self): parts.append("[Footer]\n" + view.footer.toPlainText())
		if details and self.config.expandInFooter: parts.append("[Expanded Information]\n" + details)
		return "\n\n".join(parts)

	def focusNextPrevChild(self, forward: bool) -> bool:
		"""Track keyboard navigation when moving focus between controls."""
		# Qt also moves focus when the current control is disabled or hidden.
		previous = self.focusWidget()
		navigating = previous and previous.isVisible() and previous.isEnabled()
		moved = super().focusNextPrevChild(forward)
		self._keyboardFocus = self.focusWidget() if moved and navigating else None
		return moved

	def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
		"""Handle shortcuts, F1, Esc and Enter when the focused widget leaves them unhandled."""
		key, focused = event.key(), self.focusWidget()
		enter = key in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter)
		if event.matches(QtGui.QKeySequence.Copy): self.copy()
		elif key == QtCore.Qt.Key_F1: self.helpRequested.emit()
		elif key == QtCore.Qt.Key_Escape: self.close()
		elif enter and (focused is self._view.expander or
			isinstance(focused, QtWidgets.QToolButton) and self._view.actionArea.isAncestorOf(focused)):
			focused.click()
		elif enter and isinstance(focused, QtWidgets.QPushButton):
			if focused is not self._keyboardFocus and not focused.isDefault():
				if any(a.button is focused and a.role == Role.DestructiveRole for a in self._BUTTONS.values()): return
			focused.click()
		elif enter and self.config.defaultButton is not None:
			button = self.button(self.config.defaultButton)
			if button.isVisibleTo(self): button.click()
		elif event.modifiers() in (QtCore.Qt.NoModifier, QtCore.Qt.ShiftModifier) and event.text().isprintable():
			if focused and focused is not self and not isinstance(focused, QtWidgets.QAbstractButton):
				return super().keyPressEvent(event)
			shortcut = QtGui.QKeySequence(QtCore.Qt.AltModifier.value | key)
			matches = self._WatchShortcutButtons(shortcut)
			if not matches: return super().keyPressEvent(event)
			if len(matches) == 1: return ShortcutTimer.Click(self, matches[0])
			index = matches.index(focused) + 1 if focused in matches else 0
			matches[index % len(matches)].setFocus(QtCore.Qt.ShortcutFocusReason)
		else: super().keyPressEvent(event)

	def _WatchShortcutButtons(self, shortcut):
		matches = [b for b in self._view.findChildren(QtWidgets.QAbstractButton)
			if b.shortcut() == shortcut and b.isEnabled() and b.isVisibleTo(self)]
		for button in matches: button.installEventFilter(self)
		return matches

	def timerInterval(self) -> int:
		"""Get the interval between timer notifications in milliseconds."""
		return self.config.timerInterval

	def setTimerInterval(self, milliseconds: int) -> None:
		"""Change the interval without resetting elapsed time. Zero disables notifications."""
		CheckInterval(milliseconds)
		self.config.timerInterval = milliseconds
		self._SetTimer(self._tmrElapsed, milliseconds)

	def _SetTimer(self, timer, interval):
		if interval and self.isVisible(): timer.start(interval)
		else: timer.stop()

	@QtCore.Slot()
	def resetTimer(self) -> None:
		"""Restart elapsed time, animated progress and automatic closing, even after user interaction stopped the countdown."""
		config = self.config
		self._CLOCK.start()
		countdown = config.showCountdown and config.autoCloseSeconds > 0
		refresh = 200 if config.dynamicText or countdown else 0
		if config.animateProgress: refresh = 100
		self._SetTimer(self._tmrUpdate, refresh)
		self._SetTimer(self._tmrElapsed, config.timerInterval)
		self._SetTimer(self._tmrClose, config.autoCloseSeconds * 1000)
		# Editors created on demand (e.g. table cells) also receive input.
		if self._tmrClose.isActive() and config.cancelAutoCloseOnInteraction:
			QtWidgets.QApplication.instance().installEventFilter(self._tmrClose)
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
			minimum, maximum = bar.minimum(), bar.maximum()
			span = maximum - minimum
			if not span: return
			steps = int(span) if span >= 1 else 100
			step_size = span / steps
			value = bar.value()
			position = steps if value == maximum else (value - minimum) / step_size
			# Recover exact animation steps without rounding manually set fractional values.
			nearest = round(position)
			if value == minimum + nearest * step_size: position = nearest
			position = (position + delta) % (steps + 1)
			bar.setValue(maximum if position >= steps else minimum + position * step_size)

	def _SetCountdown(self, seconds):
		button = self.button(self.config.defaultButton)
		if button:
			text = button.text().removesuffix(self._COUNTDOWN_SUFFIX)
			self._COUNTDOWN_SUFFIX = f" ({seconds} s)" if seconds > 0 else ""
			button.setText(text + self._COUNTDOWN_SUFFIX)
		else:
			self._COUNTDOWN_SUFFIX = ""

	def _StopAutoClose(self):
		self._tmrClose.stop()
		QtWidgets.QApplication.instance().removeEventFilter(self._tmrClose)
		if self._COUNTDOWN_SUFFIX: self._SetCountdown(0)
		if not self.config.dynamicText and not self.config.animateProgress: self._tmrUpdate.stop()

	def _AutoClose(self):
		self._StopAutoClose()
		action = self._BUTTONS.get(self.defaultButton())
		if action and action.submit:
			if not self._CommitFieldEdit(): return self.reject()
			if not self.isVisible() or self._tmrClose.isActive(): return
			if self._BUTTONS.get(self.defaultButton()) is not action: return
		if action and action.button.isVisibleTo(self) and action.button.isEnabled():
			action.button.click()
		else:
			self.reject()

	def event(self, event: QtCore.QEvent) -> bool:
		"""Handle display initialization, timer cleanup and changes to the window or style."""
		kind = event.type()
		if kind == QtCore.QEvent.ShortcutOverride and event.modifiers() == QtCore.Qt.AltModifier:
			self._WatchShortcutButtons(QtGui.QKeySequence(event.keyCombination()))
		elif kind == QtCore.QEvent.UpdateRequest and self.isVisible():
			# Qt queues the scrollbar hide even when the new layout already fits.
			area = self._view.scrollOptions
			bar = area.verticalScrollBar()
			if bar.isVisible() and not bar.maximum():
				QtWidgets.QApplication.sendPostedEvents(area, QtCore.QEvent.MetaCall)
		handled = super().event(event)
		if kind == QtCore.QEvent.Hide and not event.spontaneous():
			self._tmrElapsed.stop()
			self._tmrUpdate.stop()
			self._StopAutoClose()
		elif kind == QtCore.QEvent.Show and not event.spontaneous():
			self.setResult(QtWidgets.QDialog.Rejected)
			self._clicked = None
			self.dialogConstructed.emit()
			if not self.isVisible(): return handled
			self._InitializeDisplay()
			self.created.emit()
			if self.isWindow() and self.parentWidget(): self._CenterWindow()
			self._WAIT_FOR_FRAME = (self.isWindow() and QtWidgets.QApplication.platformName() == "xcb"
				and self.screen().name().startswith("XWAYLAND"))
			self._DeferWindowFrame(True)
		elif kind == QtCore.QEvent.ShowToParent:
			self._DeferWindowFrame(False)
		elif kind == QtCore.QEvent.Paint and self._WAIT_FOR_FRAME and self.windowHandle().isExposed():
			# XWayland adds the frame after show().
			self._WAIT_FOR_FRAME = False
			if self.parentWidget(): QtCore.QTimer.singleShot(0, self, self._CenterWindow)
		elif kind in (QtCore.QEvent.ScreenChangeInternal, QtCore.QEvent.DevicePixelRatioChange):
			# Fit once after Qt has applied both the new screen and its scale.
			self._tmrScreen.start(0)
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
		for block in self._view.findChildren(TextBlock): block.CheckScroll()

	def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
		"""Handle child widget events such as copying, table navigation and layout changes."""
		kind = event.type()
		if kind == QtCore.QEvent.FocusIn and event.reason() == QtCore.Qt.ShortcutFocusReason:
			self._keyboardFocus = watched
		elif kind == QtCore.QEvent.FocusOut and watched is self._keyboardFocus:
			self._keyboardFocus = None
		visibility_changed = kind in (QtCore.QEvent.ShowToParent, QtCore.QEvent.HideToParent)
		update_default = kind == QtCore.QEvent.FocusIn
		if visibility_changed or kind == QtCore.QEvent.EnabledChange:
			if isinstance(watched, QtWidgets.QPushButton):
				if watched is self.button(self.cancelButton()): self._UpdateCloseButton()
				blocked = kind == QtCore.QEvent.EnabledChange and any(
					action.button is watched and action.blocked for action in self._BUTTONS.values())
				update_default = not blocked and watched.parentWidget() is self._view.box
				if blocked and watched.isEnabled(): self.refreshValidation()
			if watched in self._REQUIRED_FIELDS: self.refreshValidation()

		if update_default and self.config.defaultButton is None and self.isVisible() and self.isWindow():
			if not isinstance(self.focusWidget(), QtWidgets.QPushButton): self._UpdateDefaultButton()

		if kind == QtCore.QEvent.ChildPolished and isinstance(watched.parentWidget(), QtWidgets.QAbstractItemView):
			# Watch new cell editors before the delegate handles Tab.
			event.child().installEventFilter(self)
		elif kind == QtCore.QEvent.Shortcut and isinstance(watched, QtWidgets.QAbstractButton) and not event.isAmbiguous():
			ShortcutTimer.Click(self, watched)
			return True
		elif kind == QtCore.QEvent.KeyPress:
			if (event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter)
				and isinstance(watched, QtWidgets.QAbstractSpinBox) and self._IncompleteInput(watched)): return True
			if event.key() in (QtCore.Qt.Key_Tab, QtCore.Qt.Key_Backtab):
				back = event.key() == QtCore.Qt.Key_Backtab or bool(event.modifiers() & QtCore.Qt.ShiftModifier)
				target = TableTabTarget(watched, back)
				if target:
					target.setFocus(QtCore.Qt.BacktabFocusReason if back else QtCore.Qt.TabFocusReason)
					self._keyboardFocus = self.focusWidget()
					return True
			if event.matches(QtGui.QKeySequence.Copy) and self.isAncestorOf(watched):
				self.copy()
				return True
		elif visibility_changed:
			view = self._view
			if view.ready and watched is not view.details and (view.mainArea.isAncestorOf(watched) or watched.parentWidget() is view.box):
				if watched.parentWidget() is view.scrollOptions.widget():
					if kind == QtCore.QEvent.HideToParent: view.optionsLayout.activate()
					view.FitContent(kind == QtCore.QEvent.ShowToParent)
				QtCore.QMetaObject.invokeMethod(view, "UpdateSections", QtCore.Qt.QueuedConnection)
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
