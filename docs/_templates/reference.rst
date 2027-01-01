{{ objname | underline }}

{% if objname in classes %}
{% set canonical, args, summary, details, tables = classes[objname] %}
.. py:class:: {{ objname }}{{ args }}
   :module: {{ module }}
   :canonical: {{ canonical }}

   {{ summary | indent(3) }}

{{ details }}

.. role:: link(raw)
   :format: html

{% for title, intro, headers, rows in tables %}
{{ title | underline("-") }}

{{ intro }}

.. list-table::
   :header-rows: 1

   * - {{ headers | join("\n     - ") }}
{% for anchor, label, cells in rows %}   * - :link:`<a id="{{ anchor }}" href="#{{ anchor }}"><code>{{ label }}</code></a>`
     - {{ cells | join("\n     - ") }}
{% endfor %}
{% endfor %}
{% else %}
.. auto{{ objtype }}:: {{ fullname }}
{% endif %}
