import re
from dataclasses import MISSING, fields, is_dataclass
from enum import Enum
from inspect import Parameter, isfunction, signature
from html import escape
from types import EllipsisType

from PySide6.QtCore import Signal
from sphinx.pycode import ModuleAnalyzer
from sphinx.util.typing import stringify_annotation

import taskdialog
from taskdialog import TaskDialog, TaskDialogConfig
from taskdialog.icons import Icon, IconOverrides, ImageSource
from taskdialog.config import ContentItem
from taskdialog.window import DialogWindow

PARAMETERS = ["Parameter", "Type", "Default", "Description"]


def code(value):
	return f"``{value}``"


def type_name(annotation):
	if annotation in (Icon, Icon | EllipsisType): return "Icon"
	if annotation == list[ContentItem]: return "list[ContentItem]"
	if annotation == ImageSource | None: return "ImageSource or None"
	if annotation == IconOverrides | None: return "IconOverrides or None"
	text = stringify_annotation(annotation, mode="smart")
	text = re.sub(r"~(?:\w+\.)+", "", text).replace("TextFormat", "Qt.TextFormat")
	return text.replace(" | ", " or ").replace(" or EllipsisType", "")


def default(value):
	if value is MISSING or value is Parameter.empty: return "Required"
	if isinstance(value, Enum): return code(f"{type(value).__qualname__}.{value.name}")
	return code("..." if value is ... else repr(value))


def descriptions(cls):
	analyzer = ModuleAnalyzer.for_module(cls.__module__)
	return {key: " ".join(lines).strip() for (owner, key), lines in analyzer.find_attr_docs().items()
		if owner == cls.__name__}


def dialog_tables():
	groups = {title: [] for title in ("Creating and showing a dialog", "Buttons and command links",
		"Radio buttons and fields", "Verification and details", "Progress and timing", "Qt overrides")}
	signals = []
	docs = descriptions(TaskDialog)
	for name, member in {**vars(DialogWindow), **vars(TaskDialog)}.items():
		if name.startswith("_"): continue
		if isinstance(member, Signal):
			args, text = docs[name].split(") ", 1)
			types = str(member).partition("(")[2].rstrip(")").replace("PyObject", "object").replace("QString", "str")
			signals.append(("signal-" + name, name + args + ")", [code(types.replace(",", ", ")) if types else "None", text]))
			continue
		if not (isfunction(member) or isinstance(member, (classmethod, staticmethod))): continue
		method = getattr(TaskDialog, name)
		if not method.__doc__: raise ValueError(f"Missing TaskDialog.{name} docstring")
		sig = signature(method)
		params = [p.replace(annotation=Parameter.empty) for p in sig.parameters.values() if p.name != "self"]
		label = name + str(sig.replace(parameters=params, return_annotation=Parameter.empty))
		if name == "message":
			required = [p.name for p in params if p.default is Parameter.empty]
			label = "TaskDialog.message(" + ", ".join(required) + ", ...)"
		if name == "setContent": label = "setContent(**changes)"
		key = name.lower()
		if name in ("event", "eventFilter", "sizeHint", "hasHeightForWidth", "closeEvent", "keyPressEvent", "focusNextPrevChild"):
			group = "Qt overrides"
		elif "radio" in key or "field" in key or name == "refreshValidation": group = "Radio buttons and fields"
		elif "expand" in key or "verification" in key: group = "Verification and details"
		elif "button" in key or name in ("addCommandLink", "preventClose"): group = "Buttons and command links"
		elif "progress" in key or "timer" in key: group = "Progress and timing"
		else: group = "Creating and showing a dialog"
		groups[group].append(("method-" + name, escape(label), [code(type_name(sig.return_annotation)), method.__doc__]))

	for title, rows in groups.items():
		yield title, ["Method", "Returns", "Description"], rows
	yield "Signals", ["Signal", "Arguments", "Emitted when"], signals

	docs = descriptions(TaskDialogConfig)
	docs.update(parent="Parent widget or None for a standalone dialog.", config="Settings for this dialog.",
		iconOverrides="Map standard icons to replacement images.", useFallbackIcons="Use bundled SVG icons.",
		resize="Keep True when changing sections or icons. False reserves the original text size.")
	for method, prefix in [(TaskDialog, "constructor"), (TaskDialog.message, "message"), (TaskDialog.setContent, "method")]:
		rows = []
		for name, param in signature(method).parameters.items():
			if name == "self": continue
			text = docs[name]
			if method == TaskDialog.message:
				if name == "standardButtons": text = "None gives Yes and No for a question icon and OK otherwise."
				if name == "defaultButton": text = "Choose the default button for Enter."
			if method == TaskDialog.setContent and name == "expandedInformation":
				text = "Replace the details text. Unavailable with a custom expanded widget."
			rows.append((prefix + "-" + name, name, [code(type_name(param.annotation)), default(param.default), text]))
		yield method.__name__ + "() parameters", PARAMETERS, rows


def reference(name):
	cls = getattr(taskdialog, name)
	if cls is TaskDialog:
		yield from dialog_tables()
	elif is_dataclass(cls):
		docs = descriptions(cls)
		prefix = name.removeprefix("TaskDialog").lower().replace("radiobutton", "radio")
		rows = []
		for field in fields(cls):
			value = field.default_factory() if field.default_factory is not MISSING else field.default
			rows.append((prefix + "-" + field.name, field.name,
				[code(type_name(field.type)), default(value), docs[field.name]]))
		yield "Parameters", PARAMETERS, rows
	elif issubclass(cls, Enum):
		docs = descriptions(cls)
		if cls is taskdialog.TaskDialogSvg:
			yield "Images", ["Name", "File"], [(k, k, [code(k + ".svg")]) for k in cls.__members__]
		else:
			yield "Values", ["Name", "Description"], [(k, k, [docs[k]]) for k in cls.__members__]
