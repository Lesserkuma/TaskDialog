from dataclasses import is_dataclass
from enum import Enum
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import taskdialog
from reference import reference

project = "TaskDialog"
author = "Lesserkuma"
extensions = ["sphinx.ext.autodoc", "sphinx.ext.autosummary"]
templates_path = ["_templates"]
autodoc_typehints = "none"
autodoc_inherit_docstrings = False
autosummary_generate = ["index.rst"]
autosummary_filename_map = {
	"taskdialog.TaskDialog": "dialog",
	"taskdialog.TaskDialogConfig": "config",
	"taskdialog.TaskDialogButton": "button",
	"taskdialog.TaskDialogRadioButton": "radio",
	"taskdialog.TaskDialogField": "field",
}
groups = {"Dialog and configuration": [], "Enumerations": []}
tables = {}
include_patterns = ["index.rst"]
for name in taskdialog.__all__:
	cls = getattr(taskdialog, name)
	if not isinstance(cls, type): continue
	if issubclass(cls, Enum): group = "Enumerations"
	else: group = "Dialog and configuration"
	groups[group].append(name)
	tables[name] = list(reference(name))
	fullname = f"taskdialog.{name}"
	filename = autosummary_filename_map.get(fullname, fullname)
	include_patterns.append(f"api/{filename}.rst")

autosummary_context = {"tables": tables}
html_theme = "furo"
html_baseurl = "https://lesserkuma.github.io/TaskDialog/"
html_title = "TaskDialog"
html_static_path = ["_static"]
html_css_files = ["reference.css"]
html_copy_source = False
html_show_copyright = False
html_show_sourcelink = False


def class_signature(app, what, name, obj, options, signature, return_annotation):
	if what == "class" and (is_dataclass(obj) or issubclass(obj, Enum)):
		return "", None


def build_index(app):
	index = app.builder.templates.render("overview.rst", {"groups": groups})
	path = Path(app.srcdir) / "index.rst"
	if not path.exists() or path.read_text("utf8") != index:
		path.write_text(index, encoding="utf8")


def setup(app):
	# The index must exist before autosummary scans the source files.
	app.connect("builder-inited", build_index, priority=100)
	app.connect("autodoc-process-signature", class_signature)
