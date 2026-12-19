TaskDialog API reference
========================

TaskDialog brings the look and behavior of the Windows Task Dialog to PySide6
applications on Windows, Linux and macOS.

See the `examples in the README <https://github.com/Lesserkuma/TaskDialog#examples>`_
for complete dialogs with screenshots. Import the classes below from ``taskdialog``.

{% for title, names in groups.items() if names %}
{{ title }}
{{ "-" * title|length }}

.. autosummary::
   :toctree: api
   :template: reference.rst
   :nosignatures:

{% for name in names %}   ~taskdialog.{{ name }}
{% endfor %}
{% endfor %}
