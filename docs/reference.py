import re
from dataclasses import MISSING, fields, is_dataclass
from enum import Enum
from html import escape
from inspect import Parameter, getdoc, isroutine, signature
from types import EllipsisType
from typing import get_args

from PySide6.QtCore import Signal
from sphinx.pycode import ModuleAnalyzer
from sphinx.util.inspect import stringify_signature
from sphinx.util.typing import stringify_annotation

from taskdialog import TaskDialog, TaskDialogConfig, TaskDialogSvg
from taskdialog.config import ContentItem
from taskdialog.icons import Icon, IconOverrides, ImageSource
from taskdialog.window import DialogWindow


def code(value):
	return f"``{value}``"


def type_name(annotation, *, expand_aliases=False):
	if annotation is Parameter.empty: raise ValueError("Missing API type annotation")
	if not expand_aliases:
		if annotation in (Icon, Icon | EllipsisType): return "Icon"
		if annotation == list[ContentItem]: return "list[ContentItem]"
		if annotation == ImageSource | None: return "ImageSource or None"
		if annotation == IconOverrides | None: return "IconOverrides or None"
	text = stringify_annotation(annotation, mode="smart")
	text = re.sub(r"~(?:\w+\.)+", "", text).replace("TextFormat", "Qt.TextFormat")
	text = text.replace("ButtonRole", "QDialogButtonBox.ButtonRole")
	return text.replace(" | ", " or ").replace(" or EllipsisType", "")


def descriptions(cls):
	analyzer = ModuleAnalyzer.for_module(cls.__module__)
	return {key: " ".join(lines).strip() for (owner, key), lines in analyzer.find_attr_docs().items()
		if owner == cls.__name__}


def method_docs(method):
	text, *fields = getdoc(method).split("\n:param ")
	summary, _, intro = text.strip().partition("\n\n")
	params = {}
	for field in fields:
		name, value = field.split(":", 1)
		params[name] = " ".join(value.split())
	return " ".join(summary.splitlines()), intro, params


def parameter_table(obj, prefix, docs, intro=""):
	title = obj.__name__ + "() parameters"
	defaults = {}
	if is_dataclass(obj):
		title = "Parameters"
		defaults = {f.name: f.default_factory() for f in fields(obj) if f.default_factory is not MISSING}
	rows = []
	keyword_only = False
	for name, param in signature(obj).parameters.items():
		if name == "self": continue
		text = docs[name]
		if param.kind == Parameter.KEYWORD_ONLY and not keyword_only:
			text = "This and all following parameters are keyword-only. " + text
			keyword_only = True
		value = defaults.get(name, param.default)
		if value is Parameter.empty: default = "Required"
		elif isinstance(value, Enum): default = code(f"{type(value).__qualname__}.{value.name}")
		else: default = code("..." if value is ... else repr(value))
		rows.append((prefix + "-" + name, name, [code(type_name(param.annotation)), default, text]))
	return title, intro, ["Parameter", "Type", "Default", "Description"], rows


def dialog_tables():
	groups = {title: [] for title in ("Creating and showing a dialog", "Buttons and command links",
		"Radio buttons and fields", "Verification and details", "Progress and timing", "Qt overrides")}
	signals = []
	properties = []
	docs = descriptions(TaskDialog)
	_, intro, constructor = method_docs(TaskDialog.__init__)
	shared = descriptions(TaskDialogConfig) | constructor
	parameters = [parameter_table(TaskDialog, "constructor", constructor, intro)]
	for name, member in (vars(DialogWindow) | vars(TaskDialog)).items():
		if name.startswith("_"): continue
		if isinstance(member, property):
			access = "Read and write" if member.fset else "Read only"
			properties.append(("property-" + name, name,
				[code(type_name(signature(member.fget).return_annotation)), access, member.__doc__]))
			continue
		if isinstance(member, Signal):
			args, text = docs[name].split(") ", 1)
			types = str(member).partition("(")[2].rstrip(")").replace("PyObject", "object").replace("QString", "str")
			signals.append(("signal-" + name, name + args + ")", [code(types.replace(",", ", ")) if types else "None", text]))
			continue
		method = getattr(TaskDialog, name)
		if not isroutine(method): continue
		if not method.__doc__: raise ValueError(f"Missing TaskDialog.{name} docstring")
		summary, intro, overrides = method_docs(method)
		sig = signature(method)
		params = [p for p in sig.parameters.values() if p.name != "self"]
		if name == "message":
			parameters.append(parameter_table(method, "message", shared | overrides, intro))
			required = [p.name for p in params if p.default is Parameter.empty]
			label = "TaskDialog.message(" + ", ".join(required) + ", ...)"
		elif name == "setContent":
			parameters.append(parameter_table(method, "method", shared | overrides, intro))
			label = "setContent(**changes)"
		else:
			typed = [p.replace(annotation=type_name(p.annotation)) for p in params]
			label = name + stringify_signature(sig.replace(parameters=typed), show_return_annotation=False)
		key = name.lower()
		if name in ("event", "eventFilter", "sizeHint", "hasHeightForWidth", "closeEvent", "keyPressEvent", "focusNextPrevChild"):
			group = "Qt overrides"
		elif "radio" in key or "field" in key or name == "refreshValidation": group = "Radio buttons and fields"
		elif "expand" in key or "verification" in key: group = "Verification and details"
		elif "button" in key or name in ("addCommandLink", "preventClose"): group = "Buttons and command links"
		elif "progress" in key or "timer" in key: group = "Progress and timing"
		else: group = "Creating and showing a dialog"
		groups[group].append(("method-" + name, escape(label), [code(type_name(sig.return_annotation)), summary]))

	for title, rows in groups.items():
		yield title, "", ["Method", "Returns", "Description"], rows
	yield "Properties", "", ["Property", "Type", "Access", "Description"], properties
	yield "Signals", "", ["Signal", "Arguments", "Emitted when"], signals

	yield from parameters
	yield "Icon types", "", ["Name", "Accepted values"], [
		("type-" + alias, alias, [code(type_name(value, expand_aliases=True))])
		for alias, value in (("Icon", Icon), ("IconOverrides", IconOverrides), ("ImageSource", ImageSource))
	]


def reference(cls):
	if cls is TaskDialog:
		yield from dialog_tables()
	elif is_dataclass(cls):
		prefix = cls.__name__.removeprefix("TaskDialog").lower().replace("radiobutton", "radio")
		yield parameter_table(cls, prefix, descriptions(cls))
		if cls is TaskDialogConfig:
			yield "ContentItem", "", ["Form", "Accepted values"], [
				(f"content-{i}", "Section" if i == 0 else "Tuple", [code(type_name(item))])
				for i, item in enumerate(get_args(ContentItem))
			]
	elif cls is TaskDialogSvg:
		yield "Images", "", ["Name", "File"], [(k, k, [code(k + ".svg")]) for k in cls.__members__]
	elif issubclass(cls, Enum):
		docs = descriptions(cls)
		yield "Values", "", ["Name", "Description"], [(k, k, [docs[k]]) for k in cls.__members__]
