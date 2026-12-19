{{ objname | underline }}

.. autoclass:: {{ fullname }}

{% if objname == "TaskDialog" %}
Pass a control object or its integer or string ID wherever a method accepts
``key``. For standard buttons, use a ``TaskDialogStandardButton`` value.
Signals pass the ID if present, otherwise the original object. Clearing a
radio selection emits ``radioButtonChanged(None)``.

``exec()`` returns the Qt dialog result. Use ``clickedButton()`` for the
custom button object and ``clickedButtonId()`` for an ID or standard button.
{% elif objname == "TaskDialogConfig" %}
Options after ``icon`` are keyword-only. Each configuration has its own lists.
``Icon`` accepts a standard icon, a bundled SVG, a TaskDialogIcon, a file
path, a QIcon, a QPixmap or None. Use ``contentOrder`` to arrange sections
by name or place an individual control with a tuple such as ``("field", "host")``.
{% elif objname == "TaskDialogIcon" %}
Each image source can be a TaskDialogSvg, a file path, a QIcon or a QPixmap.
{% elif objname == "TaskDialogField" %}
The dialog takes ownership of the widget. Use a widget class or factory to
create a fresh widget each time you reuse the configuration.
{% endif %}

.. role:: link(raw)
   :format: html

{% for title, headers, rows in tables[objname] %}
{{ title }}
{{ "-" * title|length }}

.. list-table::
   :header-rows: 1

   * - {{ headers | join("\n     - ") }}
{% for anchor, label, cells in rows %}   * - :link:`<a id="{{ anchor }}" href="#{{ anchor }}"><code>{{ label }}</code></a>`
     - {{ cells | join("\n     - ") }}
{% endfor %}
{% endfor %}
