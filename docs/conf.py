from dataclasses import is_dataclass
from enum import Enum
from inspect import getdoc, isroutine, signature
import sys
from pathlib import Path

from sphinx.util.inspect import stringify_signature
from sphinx.util.osutil import FileAvoidWrite

docs_dir = Path(__file__).resolve().parent
sys.path[:0] = [str(docs_dir), str(docs_dir.parent)]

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
groups = {"Dialog and configuration": [], "Enumerations": [], "Functions": [], "Data": []}
classes = {}
include_patterns = ["index.rst"]
for name in taskdialog.__all__:
	obj = getattr(taskdialog, name)
	if isinstance(obj, type):
		args = ""
		if issubclass(obj, Enum):
			group = "Enumerations"
			summary, details = getdoc(obj), ""
		else:
			group = "Dialog and configuration"
			summary, _, details = getdoc(obj).partition("\n\n")
			if not is_dataclass(obj): args = stringify_signature(signature(obj), show_annotation=False)
		canonical = f"{obj.__module__}.{obj.__qualname__}"
		classes[name] = (canonical, args, summary, details, list(reference(obj)))
	else:
		group = "Functions" if isroutine(obj) else "Data"
	groups[group].append(name)
	fullname = f"taskdialog.{name}"
	filename = autosummary_filename_map.get(fullname, fullname)
	include_patterns.append(f"api/{filename}.rst")

autosummary_context = {"classes": classes}
html_theme = "furo"
html_baseurl = "https://lesserkuma.github.io/TaskDialog/"
html_title = project
html_static_path = ["_static"]
html_css_files = ["reference.css"]
html_copy_source = False
html_show_copyright = False
html_show_sourcelink = False


def build_index(app):
	index = app.builder.templates.render("overview.rst", {"groups": groups})
	with FileAvoidWrite(app.srcdir / "index.rst") as output:
		output.write(index)


def setup(app):
	# The index must exist before autosummary scans the source files.
	app.connect("builder-inited", build_index, priority=100)
