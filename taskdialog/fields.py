from collections.abc import Callable
from dataclasses import KW_ONLY, dataclass
from typing import Literal

from PySide6 import QtCore, QtWidgets, QtGui

ControlId = int | str
ValueMode = Literal["text", "index", "data"]

def CheckField(id, widget, mode, required):
	if mode != "text" and (mode not in ("index", "data") or not isinstance(widget, QtWidgets.QComboBox)):
		raise ValueError(f"Field {id}: use valueMode='text', or 'index' / 'data' for combo boxes.")
	if required and not isinstance(widget, QtWidgets.QTableWidget) and not widget.metaObject().userProperty().isReadable():
		raise ValueError(f"Field {id}: a required widget needs a readable Qt user property (user=True).")

@dataclass(eq=False)
class TaskDialogField:
	"""An input widget or a factory that creates a fresh widget for each dialog."""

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
	valueMode: ValueMode = "text"

FieldRef = ControlId | TaskDialogField

def TableRows(table):
	rows = []
	for i in range(table.rowCount()):
		row = []
		for j in range(table.columnCount()):
			cell = table.item(i, j)
			row.append(cell.text() if cell else "")
		rows.append(row)
	return rows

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
		return lambda: TableRows(widget)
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

def SatisfiesRequirement(widget, mode, read):
	# Newly inserted fields can be hidden until the next layout pass.
	if not widget.isEnabled() or (widget.isHidden() and widget.testAttribute(QtCore.Qt.WA_WState_ExplicitShowHide)):
		return True
	if isinstance(widget, (QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit)): return bool(widget.toPlainText().strip())
	if isinstance(widget, QtWidgets.QTableWidget): return any(cell.strip() for row in read() for cell in row)
	editor = widget.lineEdit() if isinstance(widget, QtWidgets.QComboBox) else widget
	if isinstance(editor, QtWidgets.QLineEdit) and not editor.hasAcceptableInput(): return False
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
		rows = TableRows(widget)
		if not widget.horizontalHeader().isHidden():
			rows.insert(0, [str(widget.model().headerData(j, QtCore.Qt.Horizontal)) for j in range(widget.columnCount())])
		return "\n".join("\t".join(row) for row in rows)
	return ""
