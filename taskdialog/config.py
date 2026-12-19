from collections.abc import Callable
from types import EllipsisType
from dataclasses import KW_ONLY, dataclass, field, replace
from enum import Enum, IntFlag, auto
from math import isfinite
from typing import TYPE_CHECKING, Literal

from PySide6 import QtCore, QtWidgets

from .fields import ControlId, FieldRef, TaskDialogField
from .icons import Icon

if TYPE_CHECKING:
	from .dialog import TaskDialog

Role = QtWidgets.QDialogButtonBox.ButtonRole
QtButton = QtWidgets.QDialogButtonBox.StandardButton

class TaskDialogStandardButton(IntFlag):
	"""Standard dialog buttons. Combine flags with the bitwise OR operator."""

	NoButton = QtButton.NoButton.value  #: Suppress the automatic OK button.
	Ok = QtButton.Ok.value  #: Confirm the dialog.
	Cancel = QtButton.Cancel.value  #: Cancel the operation.
	Yes = QtButton.Yes.value  #: Answer yes.
	No = QtButton.No.value  #: Answer no.
	Retry = QtButton.Retry.value  #: Retry the operation.
	Close = QtButton.Close.value  #: Close the dialog.
	Abort = QtButton.Abort.value  #: Abort the operation.
	Ignore = QtButton.Ignore.value  #: Ignore the issue.
	Help = QtButton.Help.value  #: Request help without closing.
	Continue = 1 << 28  #: Continue to the next step.
	TryAgain = 1 << 29  #: Try the operation again.

@dataclass(eq=False)
class TaskDialogButton:
	"""A push button or command link with an optional ID."""

	#: Label or command link title. A standard button supplies its translated caption only.
	text: str | TaskDialogStandardButton
	_: KW_ONLY
	#: Optional ID unique across custom buttons, command links and standard buttons.
	id: ControlId | None = None
	#: Controls placement and result. RejectRole and NoRole reject. HelpRole keeps the dialog open.
	role: Role = Role.AcceptRole
	#: Icon beside the label. On a command link, it replaces the arrow.
	icon: Icon = None
	#: Whether the button is initially enabled. Required fields can also prevent submission.
	enabled: bool = True
	#: Set to False to emit buttonClicked and keep the dialog open, for example to preview changes.
	allowCloseDialog: bool = True
	#: Additional text below a command link’s title.
	descriptionText: str = ""
	#: Show an arrow beside a command link when no icon is set.
	arrow: bool = True
	#: Display the command link’s description in italics.
	descriptionItalic: bool = False

class TaskDialogProgressBarState(Enum):
	"""Display modes for the progress bar."""

	Hidden = auto()  #: Hide the progress bar.
	Normal = auto()  #: Display progress within the configured range.
	Paused = auto()  #: Show a paused operation.
	Error = auto()  #: Indicate a failure.
	Marquee = auto()  #: Animate an indicator for work of unknown duration.
	MarqueePaused = auto()  #: Freeze the marquee indicator.

@dataclass(eq=False)
class TaskDialogRadioButton:
	"""A mutually exclusive choice in the dialog’s radio group."""

	#: Label beside the radio button.
	text: str
	_: KW_ONLY
	#: Optional ID unique within the radio group.
	id: ControlId | None = None
	#: Set to False to show the choice without letting the user select it.
	enabled: bool = True

ButtonRef = ControlId | TaskDialogButton
RadioRef = ControlId | TaskDialogRadioButton
ContentItem = (
	Literal["heading", "text", "progress", "radioButtons", "fields", "details", "commandLinks", "icon", "separator"]
	| tuple[Literal["field"], FieldRef]
	| tuple[Literal["radioButton"], RadioRef]
	| tuple[Literal["commandLink"], ButtonRef]
	| tuple[Literal["space"], int]
	| tuple[Literal["text"], str]
)

def ControlKey(control):
	return control.id if control.id is not None else control

@dataclass
class TaskDialogConfig:
	"""Settings for a single dialog. Runtime changes are local to the dialog."""

	#: Text in the window title bar.
	caption: str = ""
	#: Prominent instruction above the message.
	heading: str = ""
	#: Main message below the optional heading.
	text: str = ""
	#: Main icon or colored banner. Pass None to hide it.
	icon: Icon = None
	_: KW_ONLY
	#: Icon in the title bar where supported.
	windowIcon: Icon = None
	#: Qt style sheet applied to this dialog.
	styleSheet: str = ""
	#: Text format for all dialog sections. Field labels have their own labelFormat.
	textFormat: QtCore.Qt.TextFormat = QtCore.Qt.AutoText

	#: None adds OK when there are no custom buttons or links. NoButton suppresses it.
	standardButtons: TaskDialogStandardButton | None = None
	#: Custom buttons in the button row. IDs are optional and must be unique when supplied.
	buttons: list[TaskDialogButton] = field(default_factory=list)
	#: Place a widget beside the dialog buttons, for example a toolbar or status label. Pass a factory to create a fresh widget for each dialog. A supplied widget stays yours when the dialog is destroyed.
	buttonAreaWidget: Callable[[], QtWidgets.QWidget] | QtWidgets.QWidget | None = None
	#: Actions in the main area, each with an optional description.
	commandLinks: list[TaskDialogButton] = field(default_factory=list)
	#: Button or command link activated by Enter or a timeout. Automatic selection applies only to Enter.
	defaultButton: ButtonRef | None = None
	#: Button triggered by Esc or closing the window. Defaults to the standard Cancel button if present.
	cancelButton: ButtonRef | None = None
	#: Mark these buttons with a shield without requesting privileges.
	elevationButtons: list[ButtonRef] = field(default_factory=list)
	#: Allow Esc and the window close button to cancel the dialog even when there is no Cancel button.
	allowCancel: bool = True
	#: Keep custom buttons in the order supplied instead of grouping them by role.
	keepButtonOrder: bool = False
	#: Make all visible buttons in the button row as wide as the widest one.
	equalButtonWidths: bool = False

	#: Mutually exclusive choices with optional IDs.
	radioButtons: list[TaskDialogRadioButton] = field(default_factory=list)
	#: Omit to select the first option, pass an option or ID to select it, or None for no selection.
	defaultRadioButton: RadioRef | None | EllipsisType = ...
	#: Input widgets and their initial settings. Read their values with fieldValues().
	fields: list[TaskDialogField] = field(default_factory=list)
	#: Place labels beside their fields. Full-width fields keep the label above the widget.
	twoColumn: bool = False
	#: Arrange sections and individual controls. Omitted groups follow in their usual order.
	contentOrder: list[ContentItem] = field(default_factory=list)

	#: Label of the optional check box next to the buttons. Leave empty to hide it.
	verificationText: str = ""
	#: Initial state of the verification check box.
	verificationChecked: bool = False
	#: Text shown when the user expands the details.
	expandedInformation: str = ""
	#: Custom details widget or a function that creates one. Use this in place of expandedInformation.
	expandedWidget: Callable[[], QtWidgets.QWidget] | QtWidgets.QWidget | None = None
	#: Limit the height of the details in pixels. Zero leaves the height unrestricted.
	expandedMaximumHeight: int = 0
	#: Show the details when the dialog opens.
	expanded: bool = False
	#: Custom icon for the details toggle.
	expanderIcon: Icon = None
	#: Label when details are hidden. An empty string uses “Show details”.
	expandText: str = ""
	#: Label when details are visible. An empty string uses “Hide details”.
	collapseText: str = ""
	#: Place the details toggle in the main area instead of the button row.
	inlineExpander: bool = False
	#: Show expanded details below the footer instead of in the main area.
	expandInFooter: bool = False

	#: Additional text or a link at the bottom of the dialog.
	footerText: str = ""
	#: Small icon beside the footer text.
	footerIcon: Icon = None
	#: Draw separator lines around footer sections.
	footerSeparator: bool = True
	#: Place the footer beside the buttons when there is enough room.
	inlineFooter: bool = False
	#: Function that receives the dialog and returns the text to copy on Ctrl+C. Selected text takes priority.
	copyText: Callable[["TaskDialog"], str] | None = None

	#: Lower bound of the progress bar.
	progressMinimum: float = 0
	#: Upper bound of the progress bar.
	progressMaximum: float = 100
	#: Initial value within the progress range.
	progressValue: float = 0
	#: Initial progress state. Use Normal for determinate progress.
	progressState: TaskDialogProgressBarState = TaskDialogProgressBarState.Hidden
	#: Milliseconds between animation steps in marquee mode. Zero uses 30 ms.
	marqueeInterval: int = 30
	#: Advance normal progress by one step every 100 ms and wrap at the end of the range.
	animateProgress: bool = False
	#: Append the elapsed time in seconds to the message.
	dynamicText: bool = False
	#: Notification interval in milliseconds. Zero disables timerElapsed.
	timerInterval: int = 0
	#: Click the default button after this many seconds or reject if unavailable. Zero disables the timeout.
	autoCloseSeconds: int = 0
	#: Show the remaining seconds on the explicit default button or link during automatic closing.
	showCountdown: bool = False

	#: Minimum window width in pixels.
	minimumWidth: int = 0
	#: Maximum window width in pixels.
	maximumWidth: int = 16777215
	#: Preferred width in dialog units. A nonzero value overrides widthFactor and sizeToContent.
	dialogUnits: int = 0
	#: Adjust the width to fit the content and window title.
	sizeToContent: bool = False
	#: Positive multiplier for the automatically calculated base width.
	widthFactor: float = 1.0
	#: Allow the user to resize the window.
	resizable: bool = False
	#: Request a minimize button in the title bar.
	minimize: bool = False
	#: Show the dialog without activating it.
	noForeground: bool = False
	#: Center the dialog over its parent window when available. Set to False to center it on the screen.
	relative: bool = True

	@property
	def _effectiveStandardButtons(self) -> TaskDialogStandardButton:
		"""Omitting standardButtons allows an automatic OK. NoButton explicitly suppresses it."""
		if self.standardButtons is not None: return self.standardButtons
		if self.buttons or self.commandLinks: return TaskDialogStandardButton.NoButton
		return TaskDialogStandardButton.Ok

	def _orderedContent(self) -> list[ContentItem]:
		groups = ["heading", "text", "progress", "radioButtons", "fields", "commandLinks"]
		groups.insert(5 if self.inlineExpander else 2, "details")
		available = set(groups) | {"icon"}
		refs = {}
		for kind, controls in (("commandLink", self.commandLinks), ("radioButton", self.radioButtons), ("field", self.fields)):
			for control in controls:
				key = (kind, ControlKey(control))
				available.add(key)
				refs[kind, control] = key
		seen = set()
		order = []
		for item in self.contentOrder:
			item = refs.get(item, item)
			order.append(item)
			if item == "separator": continue
			if isinstance(item, tuple) and len(item) == 2:
				kind, value = item
				if kind == "text" and isinstance(value, str): continue
				if kind == "space" and isinstance(value, int) and 0 <= value <= 16777215: continue
			if item not in available: raise ValueError(f"Unknown content item: {item!r}")
			if item in seen: raise ValueError(f"Duplicate content item: {item!r}")
			seen.add(item)
		return [*order, *(name for name in groups if name not in seen)]

	def _Prepare(self):
		"""Validate once and keep runtime changes local to this dialog."""
		if self.maximumWidth <= 0 or not 0 <= self.minimumWidth <= self.maximumWidth <= 16777215:
			raise ValueError("Check the minimum and maximum widths.")
		if not isfinite(self.widthFactor) or self.widthFactor <= 0:
			raise ValueError("Width factor must be finite and positive.")
		if not 0 <= self.expandedMaximumHeight <= 16777215:
			raise ValueError("Check the maximum detail height.")
		if not isfinite(self.progressMinimum) or not isfinite(self.progressMaximum) or not self.progressMinimum <= self.progressValue <= self.progressMaximum:
			raise ValueError("The progress value is outside the specified range.")
		for interval in (self.timerInterval, self.marqueeInterval, self.autoCloseSeconds * 1000):
			if not 0 <= interval <= 2147483647:
				raise ValueError("Timer interval is outside the supported range.")

		def references(controls):
			return list(controls) + [item.id for item in controls if item.id is not None]

		buttons = references(self.buttons + self.commandLinks)
		common = self._effectiveStandardButtons
		buttons.extend(button for button in TaskDialogStandardButton if button & common)
		for key in self.elevationButtons:
			if key not in buttons: raise ValueError(f"Unknown elevation button {key}")
		if self.cancelButton is not None and self.cancelButton not in buttons:
			raise ValueError(f"Unknown cancel button {self.cancelButton}")
		for kind, ids, default in (
			("button", buttons, self.defaultButton),
			("radio button", references(self.radioButtons), None if self.defaultRadioButton is ... else self.defaultRadioButton),
			("field", references(self.fields), None),
		):
			if len(set(ids)) != len(ids): raise ValueError(f"Duplicate {kind} ID")
			if default is not None and default not in ids: raise ValueError(f"Unknown default {kind}")

		return replace(self, contentOrder=self._orderedContent() if self.contentOrder else [])
