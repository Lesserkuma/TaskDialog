from collections.abc import Callable
from dataclasses import KW_ONLY, dataclass
from typing import Literal

from PySide6 import QtCore, QtWidgets, QtGui

ControlId = int | str
ValueMode = Literal["text", "index", "data"]

@dataclass(eq=False)
class TaskDialogField:
	"""An input widget or a factory that creates a fresh widget for each dialog.

	The dialog takes ownership of the widget. Use a widget class or factory to
	create a fresh widget each time you reuse the configuration.

	Required fields
	---------------

	Except for ``QTableWidget``, a required widget must expose a readable Qt
	user property. Otherwise the dialog raises ``ValueError`` when adding the field.
	Validation skips disabled and explicitly hidden fields.

	.. list-table::
	   :header-rows: 1

	   * - Widget
	     - What counts as valid input
	   * - ``QLineEdit``
	     - Text contains a non-whitespace character and passes the input mask and validator, if present.
	   * - ``QTextEdit``, ``QPlainTextEdit``
	     - The plain text contains a non-whitespace character.
	   * - ``QComboBox``
	     - In ``text`` mode, the displayed text contains a non-whitespace character. In ``index`` and ``data`` modes, a valid selection is enough even if its data is ``None``. Edited text must match the selected item in these two modes. In every mode, an editable combo box must also pass its editor's input checks.
	   * - ``QSpinBox``, ``QDoubleSpinBox``
	     - The editor accepts the input. Zero is valid when in range.
	   * - ``QCheckBox``, ``QRadioButton``
	     - The button is checked.
	   * - ``QListWidget``
	     - At least one item is selected.
	   * - ``QTableWidget``
	     - At least one item in a visible row and column contains non-whitespace text.
	   * - Other widgets
	     - Strings must contain non-whitespace text, lists must be nonempty and booleans must be true. Other values must differ from ``None``. Spin box editors must also accept the input.

	Invalid fields block buttons and command links with no role or with
	``AcceptRole``, ``YesRole`` or ``ApplyRole``. Cancel actions remain available
	unless separately disabled or hidden. Call ``dialog.refreshValidation()``
	after adding, replacing or removing a validator, or after changing a
	custom user property that has no notification signal.
	"""

	#: A configured widget, a widget class or a function that creates a widget without arguments.
	widget: QtWidgets.QWidget | Callable[[], QtWidgets.QWidget]
	_: KW_ONLY
	#: Unique field ID. If omitted, the field object itself is the key.
	id: ControlId | None = None
	#: Optional label above or beside the widget. For a check box, pass the caption directly to QCheckBox.
	label: str = ""
	#: Block submission until the field has valid input. Disabled and explicitly hidden fields are skipped.
	required: bool = False
	#: In a two-column layout, place the label above the widget so the widget spans both columns.
	fullWidth: bool = False
	#: Format of the separate field label, independent of the dialog’s textFormat.
	labelFormat: QtCore.Qt.TextFormat = QtCore.Qt.PlainText
	#: For a combo box, return the displayed text ("text"), selected index ("index") or associated value ("data").
	#: Without a matching selection, index returns -1 and data returns None. Other widgets accept only "text".
	valueMode: ValueMode = "text"

FieldRef = ControlId | TaskDialogField

def CreateField(field):
	widget = field.widget if isinstance(field.widget, QtWidgets.QWidget) else field.widget()
	if field.valueMode != "text":
		if field.valueMode not in ("index", "data") or not isinstance(widget, QtWidgets.QComboBox):
			raise ValueError(f"Field {field.id}: use valueMode='text', or 'index' / 'data' for combo boxes.")
	if field.required and not isinstance(widget, QtWidgets.QTableWidget) and not widget.metaObject().userProperty().isReadable():
		raise ValueError(f"Field {field.id}: a required widget needs a readable Qt user property (user=True).")
	return widget

def TableTabTarget(widget, back):
	"""Find the next control when Tab would wrap to the opposite end of the table."""
	table = widget if isinstance(widget, QtWidgets.QTableWidget) else widget.parentWidget().parentWidget()
	if not isinstance(table, QtWidgets.QTableWidget) or not table.tabKeyNavigation(): return None
	# editItem() can open a cell without making it current.
	if widget is not table and table.indexWidget(table.currentIndex()) is not widget:
		table.setCurrentIndex(table.indexAt(widget.geometry().center()))

	def position(index):
		return table.visualRow(index.row()), table.visualColumn(index.column())

	current = position(table.currentIndex())
	step = table.CursorAction.MovePrevious if back else table.CursorAction.MoveNext
	target = table.moveCursor(step, QtCore.Qt.NoModifier)
	if target.isValid():
		if back and position(target) < current: return None
		if not back and position(target) > current: return None

	# Commit the active editor first. Validation may enable or disable the next button.
	if widget is not table: table.setFocus()
	# Focusing a persistent editor even briefly can commit its displayed value.
	target = table
	while True:
		target = target.previousInFocusChain() if back else target.nextInFocusChain()
		if target is table: return table
		if (target.focusPolicy() & QtCore.Qt.TabFocus and target.isEnabled() and target.isVisible()
			and not table.isAncestorOf(target)): return target

def TableRows(table, *, visible=False, header=False):
	columns = range(table.columnCount())
	if visible:
		columns = [j for j in columns if not table.isColumnHidden(j)]
		if not columns: return
	if header and not table.horizontalHeader().isHidden():
		yield [str(table.model().headerData(j, QtCore.Qt.Horizontal)) for j in columns]
	for i in range(table.rowCount()):
		if visible and table.isRowHidden(i): continue
		cells = (table.item(i, j) for j in columns)
		yield [cell.text() if cell else "" for cell in cells]

def ComboIndex(widget):
	index = widget.currentIndex()
	# Editing the text can leave Qt's previous selection in place.
	if widget.isEditable() and widget.currentText() != widget.itemText(index): return -1
	return index

def WatchSelection(read, changed, *signals):
	"""Qt can emit several signals for one change of selection."""
	previous = read()

	def update():
		nonlocal previous
		current = read()
		if current != previous:
			previous = current
			changed()

	for signal in signals: signal.connect(update)

def BindField(widget, mode, changed):
	"""Pair each value getter with the Qt signals that change it."""
	if isinstance(widget, QtWidgets.QComboBox) and mode != "text":
		def selection():
			return widget.model(), widget.rootModelIndex(), ComboIndex(widget)

		if mode == "data": WatchComboData(widget, changed)
		WatchSelection(selection, changed, widget.currentIndexChanged, widget.editTextChanged)
		if mode == "index": return lambda: ComboIndex(widget)
		return lambda: widget.itemData(ComboIndex(widget))
	if isinstance(widget, QtWidgets.QTableWidget):
		model = widget.model()
		for signal in (model.dataChanged, model.rowsInserted, model.rowsRemoved, model.columnsInserted,
			model.columnsRemoved, model.modelReset, model.layoutChanged):
			signal.connect(changed)
		# Qt resets the model once more when it destroys the table.
		widget.destroyed.connect(lambda: model.modelReset.disconnect(changed))
		return lambda: list(TableRows(widget))
	if isinstance(widget, QtWidgets.QListWidget):
		def selection():
			return [item.text() for item in widget.selectedItems()]

		WatchSelection(selection, changed, widget.itemSelectionChanged, widget.itemChanged)
		return selection
	prop = widget.metaObject().userProperty()
	if prop.hasNotifySignal():
		getattr(widget, prop.notifySignal().name().data().decode()).connect(changed)
	return lambda: prop.read(widget)

def WatchComboData(widget, changed):
	def dataChanged(first, last, roles):
		if (first.parent() == widget.rootModelIndex() and first.column() <= widget.modelColumn() <= last.column()
			and first.row() <= ComboIndex(widget) <= last.row() and (not roles or QtCore.Qt.UserRole in roles)):
			changed()

	# A caller-supplied model can outlive the dropdown.
	model = widget.model()
	listener = model.dataChanged.connect(dataChanged)

	def updateModel():
		nonlocal model, listener
		if model is not widget.model():
			QtCore.QObject.disconnect(listener)
			model = widget.model()
			listener = model.dataChanged.connect(dataChanged)

	widget.currentIndexChanged.connect(updateModel)
	widget.destroyed.connect(lambda: QtCore.QObject.disconnect(listener))

def RequiredFieldCheck(widget, mode, read, dialog):
	if isinstance(widget, QtWidgets.QAbstractSpinBox):
		widget.lineEdit().textChanged.connect(dialog.refreshValidation)
		widget.editingFinished.connect(dialog.refreshValidation)
	elif isinstance(widget, QtWidgets.QTableWidget):
		# Qt emits sectionResized before marking a row or column as hidden.
		for header in (widget.horizontalHeader(), widget.verticalHeader()):
			header.sectionResized.connect(dialog.refreshValidation, QtCore.Qt.QueuedConnection)
	validator = connection = None

	def check():
		nonlocal validator, connection
		if isinstance(widget, (QtWidgets.QLineEdit, QtWidgets.QComboBox)):
			current = widget.validator()
			if current is not validator:
				if connection: QtCore.QObject.disconnect(connection)
				validator = current
				connection = validator.changed.connect(dialog.refreshValidation) if validator else None
		return SatisfiesRequirement(widget, mode, read)

	return check

def SatisfiesRequirement(widget, mode, read):
	# Newly inserted fields can be hidden until the next layout pass.
	if not widget.isEnabled() or (widget.isHidden() and widget.testAttribute(QtCore.Qt.WA_WState_ExplicitShowHide)):
		return True
	if isinstance(widget, (QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit)): return bool(widget.toPlainText().strip())
	if isinstance(widget, QtWidgets.QTableWidget):
		return any(cell.strip() for row in TableRows(widget, visible=True) for cell in row)
	editor = widget.lineEdit() if isinstance(widget, QtWidgets.QComboBox) else widget
	if isinstance(editor, (QtWidgets.QLineEdit, QtWidgets.QAbstractSpinBox)) and not editor.hasAcceptableInput(): return False
	if isinstance(widget, QtWidgets.QComboBox) and mode != "text": return ComboIndex(widget) >= 0
	value = read()
	if isinstance(value, str): return bool(value.strip())
	if isinstance(value, (list, bool)): return bool(value)
	return value is not None

def FieldText(widget):
	"""Copy the displayed value, even when the field returns an index or item data."""
	if isinstance(widget, (QtWidgets.QRadioButton, QtWidgets.QCheckBox)):
		return f"[{'x' if widget.isChecked() else ' '}] {widget.text()}"
	if isinstance(widget, QtWidgets.QComboBox):
		editor = widget.lineEdit()
		return FieldText(editor) if editor else widget.currentText()
	if isinstance(widget, QtWidgets.QLabel) and widget.textFormat() == QtCore.Qt.RichText:
		return QtGui.QTextDocumentFragment.fromHtml(widget.text()).toPlainText()
	if isinstance(widget, (QtWidgets.QLabel, QtWidgets.QAbstractSpinBox)): return widget.text()
	if isinstance(widget, (QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit)): return widget.toPlainText()
	if isinstance(widget, QtWidgets.QLineEdit):
		return widget.text() if widget.echoMode() == QtWidgets.QLineEdit.Normal else ""
	if isinstance(widget, QtWidgets.QListWidget): return "\n".join(item.text() for item in widget.selectedItems())
	if isinstance(widget, QtWidgets.QTableWidget):
		rows = TableRows(widget, visible=True, header=True)
		return "\n".join("\t".join(row) for row in rows)
	return ""
