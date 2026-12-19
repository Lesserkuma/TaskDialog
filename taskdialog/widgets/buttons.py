from dataclasses import dataclass
from weakref import proxy

from PySide6 import QtCore, QtWidgets, QtGui

from ..icons import Icon, TaskDialogStandardIcon, resolveIcon
from ..config import QtButton, Role, TaskDialogStandardButton as Standard
from .commandlink import CommandLinkButton
from .style import Metric, SetWrappingPolicy

@dataclass
class Action:
	button: QtWidgets.QPushButton
	role: Role
	allowCloseDialog: bool
	standard: bool
	icon: Icon = None
	originalIcon: QtGui.QIcon | None = None
	cancel: bool = False
	blocked: bool = False

	@property
	def help(self):
		return not self.cancel and self.role == Role.HelpRole

	@property
	def submit(self):
		return not self.cancel and self.role in (Role.AcceptRole, Role.YesRole, Role.ApplyRole)

	@property
	def result(self):
		if not self.allowCloseDialog or self.help: return None
		if self.cancel or self.role in (Role.RejectRole, Role.NoRole): return QtWidgets.QDialog.Rejected
		return QtWidgets.QDialog.Accepted

	def UpdateIcon(self, dialog):
		source = TaskDialogStandardIcon.Shield if self.originalIcon is not None else self.icon
		if source is not None: self.button.setIcon(resolveIcon(dialog, source))

class ActionButton(QtWidgets.QPushButton):
	native = False

	def sizeHint(self):
		size = super().sizeHint()
		if not self.native:
			metrics = self.fontMetrics()
			unit = metrics.height()
			width = metrics.horizontalAdvance(self.text().replace("&", ""))
			if not self.icon().isNull(): width += self.iconSize().width() + unit // 4
			width += Metric(unit, 36, 43, 54, 72)
			size.setWidth(max(Metric(unit, 68, 87, 105, 136), width))
		return size

class ButtonArea(QtWidgets.QWidget):
	"""Use Qt's button order and wrap the row only when it does not fit."""

	def __init__(self, view):
		super().__init__()
		self.view = proxy(view)
		self._BUTTONS = {}
		self.byId = {}
		self.box = QtWidgets.QDialogButtonBox(self, objectName="buttons")
		self.box.layout().setSizeConstraint(QtWidgets.QLayout.SetNoConstraint)
		SetWrappingPolicy(self)

	def sizeHint(self):
		return self.box.sizeHint()

	def minimumSizeHint(self):
		width = max((b.minimumSizeHint().width() for b in self.box.buttons()), default=0)
		return QtCore.QSize(width, self.sizeHint().height())

	def heightForWidth(self, width):
		return self.Arrange(width, False)

	def Arrange(self, width, place):
		layout = self.box.layout()
		hint = self.box.sizeHint()
		if place:
			self.box.setGeometry(self.rect())
			layout.activate()
		height = hint.height()
		if width >= hint.width(): return height
		gap = max(0, layout.spacing())
		rows = [[]]
		used = 0
		for i in range(layout.count()):
			item = layout.itemAt(i)
			if not item.widget() or item.isEmpty(): continue
			length = max(item.sizeHint().width(), item.minimumSize().width())
			if used and used + length > width:
				rows.append([])
				used = 0
			rows[-1].append((item, length))
			used += length + gap
		if place:
			for index, row in enumerate(rows):
				x = width
				for item, length in reversed(row):
					rect = QtCore.QRect(x - length, index * height, length, height)
					item.setGeometry(QtWidgets.QStyle.visualRect(self.layoutDirection(), self.rect(), rect))
					x -= length + gap
		return len(rows) * height

	def event(self, event):
		handled = super().event(event)
		if event.type() in (QtCore.QEvent.Resize, QtCore.QEvent.LayoutRequest, QtCore.QEvent.LayoutDirectionChange):
			self.Arrange(self.width(), True)
			if event.type() == QtCore.QEvent.LayoutRequest: self.updateGeometry()
		return handled

	def Populate(self):
		config = self.view.config
		self.SetStandardButtons(config._effectiveStandardButtons)
		self.implicitOk = config.standardButtons is None and Standard.Ok in self._BUTTONS
		for button in config.buttons: self.AddButton(button)
		for link in config.commandLinks: self.AddButton(link, commandLink=True)

	def RemoveStandard(self, id):
		button = self._BUTTONS.pop(id).button
		self.box.removeButton(button)
		button.deleteLater()
		if id == self.view.config.defaultButton: self.view.config.defaultButton = None
		if id == self.view.config.cancelButton: self.view.config.cancelButton = None

	def SetStandardButtons(self, buttons):
		box = self.box
		current = {id for id, action in self._BUTTONS.items() if action.standard}
		requested = [id for id in Standard if buttons & id]
		if not self.byId.keys().isdisjoint(requested): raise ValueError("Standard button ID already in use")
		self.implicitOk = False
		for id in current.difference(requested): self.RemoveStandard(id)
		for id in requested:
			if id in current: continue
			if id in (Standard.Continue, Standard.TryAgain):
				role = Role.AcceptRole
				text = self.view.parentWidget().buttonText(id)
				button = box.addButton(text, Role.ActionRole if self.view.config.keepButtonOrder else role)
			else:
				button = box.addButton(QtButton(id.value))
				role = box.buttonRole(button)
			self.Register(id, button, role, True, standard=True)

	def Resolve(self, ref):
		return self.byId.get(ref, ref)

	def AddButton(self, action, *, commandLink=False):
		if self.implicitOk:
			self.RemoveStandard(Standard.Ok)
			self.implicitOk = False
		if self.view.ready and (action in self._BUTTONS or self.Resolve(action.id) in self._BUTTONS):
			raise ValueError(f"Duplicate button ID {action.id}")
		if action.id is not None: self.byId[action.id] = action
		label = self.view.parentWidget().buttonText(action.text, mnemonic=True)
		if commandLink:
			button = CommandLinkButton(label, action.descriptionText, arrow=action.arrow,
				descriptionItalic=action.descriptionItalic)
			self.view.AddLink(action, button)
		else:
			button = ActionButton(label)
			self.box.addButton(button, Role.ActionRole if self.view.config.keepButtonOrder else action.role)
		button.setEnabled(action.enabled)
		self.Register(action, button, action.role, action.allowCloseDialog, icon=action.icon)
		return button

	def Register(self, key, button, role, allowCloseDialog, *, standard=False, icon=None):
		name = key.name if standard else key.id
		button.setObjectName(f"button_{name}" if name is not None else "button")
		if button.testAttribute(QtCore.Qt.WA_StyleSheet) and button.testAttribute(QtCore.Qt.WA_WState_Polished):
			button.style().polish(button)
		cancel = key == self.Resolve(self.view.config.cancelButton) or (standard and key == Standard.Cancel)
		action = self._BUTTONS[key] = Action(button, role, allowCloseDialog, standard, icon, cancel=cancel)
		dialog = self.view.parentWidget()
		action.UpdateIcon(dialog)
		button.installEventFilter(dialog)
		owner = proxy(dialog)
		button.clicked.connect(lambda: owner._Button_Clicked(key, action))
		if self.view.ready: button.show()

	def AlignButtons(self):
		# Use Qt's button widths for rows containing standard buttons.
		native = self.style().objectName() != "windowsvista" or any(a.standard for a in self._BUTTONS.values())
		for action in self._BUTTONS.values():
			button = action.button
			if isinstance(button, ActionButton) and button.native != native:
				button.native = native
				button.updateGeometry()
				button.update()

	def UpdateVisibility(self):
		visible = [button for button in self.box.buttons() if not button.isHidden()]
		self.setVisible(bool(visible))
		if visible and self.view.config.equalButtonWidths:
			width = max(button.sizeHint().width() for button in visible)
			for button in visible: button.setMinimumWidth(width)
		return bool(visible)
