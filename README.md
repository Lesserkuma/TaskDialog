# TaskDialog

## Introduction

TaskDialog brings Windows-style TaskDialog messages to PySide6 applications on Windows, Linux and macOS.

Use `TaskDialog.message()` for messages and questions, or `TaskDialogConfig` to add command links, input fields and custom widgets.

## Installation

Requires Python 3.10 or later.

```sh
python -m pip install TaskDialog
```

## Documentation

* [API reference](https://lesserkuma.github.io/TaskDialog/)
* [Dialog configuration](https://lesserkuma.github.io/TaskDialog/api/config.html)
* [Methods](https://lesserkuma.github.io/TaskDialog/api/dialog.html)
* [Signals](https://lesserkuma.github.io/TaskDialog/api/dialog.html#signals)

## Examples

Each example runs on its own. In an existing application, use `app = QApplication.instance()` instead of `app = QApplication([])`.

To use your main window as the parent, pass `self` as the first argument to `TaskDialog.message()` or `TaskDialog()`.

### Replacing a QMessageBox

<img src="https://raw.githubusercontent.com/Lesserkuma/TaskDialog/main/.github/Message.png" width="386" alt="Save changes before closing a document">

Save changes before closing a document

<details>
<summary>Show Python code</summary>

```python
from PySide6.QtWidgets import QApplication, QStyle
from taskdialog import TaskDialog, TaskDialogStandardButton

app = QApplication([])
save_icon = app.style().standardIcon(QStyle.StandardPixmap.SP_DialogSaveButton)
answer = TaskDialog.message(
    None, "Close Document", "If you close without saving, your changes will be lost.",
    heading="Save changes to Notes.txt?",
    icon=save_icon, windowIcon=save_icon,
    standardButtons=(TaskDialogStandardButton.Yes | TaskDialogStandardButton.No |
             TaskDialogStandardButton.Cancel),
    defaultButton=TaskDialogStandardButton.Cancel,
)

if answer == TaskDialogStandardButton.Yes:
    print("Save and close")
elif answer == TaskDialogStandardButton.No:
    print("Close without saving")
```

</details>

### Command links

<img src="https://raw.githubusercontent.com/Lesserkuma/TaskDialog/main/.github/Dialog.png" width="482" alt="Driver installation prompt with two command links">

Driver installation prompt with two command links

<details>
<summary>Show Python code</summary>

```python
from PySide6.QtWidgets import QApplication
from taskdialog import TaskDialog, TaskDialogButton, TaskDialogConfig, TaskDialogStandardIcon

app = QApplication([])

# Define button separately (id is optional)
skip = TaskDialogButton(
    "Skip setup",
    descriptionText="Open saved measurements without connecting to the station.",
)

config = TaskDialogConfig(
    caption="Weather Log",
    heading="Set up the USB weather station?",
    icon=TaskDialogStandardIcon.ShieldBlueBar,
    windowIcon=TaskDialogStandardIcon.Information,
    text="Windows detected the weather station, but its USB driver is missing. "
         "Weather Log can install the CP210x driver included with the application. "
         "This requires administrator privileges.",
    commandLinks=[
        # Assign an ID to reference this button later
        TaskDialogButton(
            "Install the CP210x driver",
            id="install",
            descriptionText="Read temperature and humidity from the station.",
        ),
        skip,
    ],
    elevationButtons=["install"], # refer to inline defined button
    defaultButton="install",
    cancelButton=skip, # refer to separately defined button (string ID also works)
    footerIcon=TaskDialogStandardIcon.Information,
    footerText='<a href="info">Why are administrator privileges required?</a>',
    minimumWidth=480,
)
dialog = TaskDialog(config=config)

def show_info(link):
    if link == "info":
        dialog.setContent(footerText="The driver will be installed for all users.")

dialog.hyperlinkClicked.connect(show_info)
dialog.exec()
if dialog.clickedButtonId() == "install":
    print("Installation requested")
elif dialog.clickedButton() is skip:
    print("Setup skipped")
```

</details>

### Input form

<img src="https://raw.githubusercontent.com/Lesserkuma/TaskDialog/main/.github/Form.png" width="462" alt="New Connection dialog showing a timeout with advanced settings collapsed">

New Connection dialog showing a timeout with advanced settings collapsed

<details>
<summary>Show Python code</summary>

```python
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFormLayout, QLabel, QLineEdit, QSpinBox, QWidget,
)
from taskdialog import (
    TaskDialog, TaskDialogButton, TaskDialogConfig, TaskDialogField,
    TaskDialogStandardIcon, TaskDialogProgressBarState as State, TaskDialogStandardButton,
)

app = QApplication([])
ports = {"SFTP": 22, "WebDAV (HTTPS)": 443}

protocol = QComboBox()
protocol.addItems(list(ports))
password = QLineEdit(echoMode=QLineEdit.EchoMode.Password)

error = QLabel("Connection timed out.")
error.setStyleSheet("color: red;")
error.hide()

advanced = QWidget()
form = QFormLayout(advanced)
form.setContentsMargins(0, 0, 0, 0)
timeout = QSpinBox(minimum=1, maximum=300, value=3, suffix=" seconds")
encoding = QComboBox()
encoding.addItems(["UTF-8", "ISO-8859-1", "Windows-1252"])
reconnect = QCheckBox("Reconnect automatically", checked=True)
hidden = QCheckBox("Show hidden files")
proxy = QCheckBox("Use a proxy server")
form.addRow("Connection timeout:", timeout)
form.addRow("Encoding:", encoding)
form.addRow(reconnect)
form.addRow(hidden)
form.addRow(proxy)

config = TaskDialogConfig(
    caption="New Connection",
    heading="Which server do you want to connect to?",
    text="Please enter the remote server configuration.",
    icon=TaskDialogStandardIcon.Question,
    windowIcon=TaskDialogStandardIcon.Question,
    twoColumn=True,
    fields=[
        TaskDialogField(protocol, id="protocol", label="Protocol:"),
        TaskDialogField(QLineEdit(placeholderText="files.example.org"), id="host", label="Host:", required=True),
        TaskDialogField(QSpinBox(minimum=1, maximum=65535, value=ports["SFTP"]), id="port", label="Port:"),
        TaskDialogField(QLineEdit(), id="user", label="Username:", required=True),
        TaskDialogField(password, id="password", label="Password:", required=True),
        TaskDialogField(QCheckBox("Open in read-only mode", checked=True), id="readonly"),
        TaskDialogField(error, id="error"),
    ],
    contentOrder=["heading", "text", "fields", "progress", ("field", "error")],
    progressState=State.Normal,
    buttons=[TaskDialogButton("&Connect", id="connect", allowCloseDialog=False)],
    standardButtons=TaskDialogStandardButton.Cancel,
    defaultButton="connect",
    expandedWidget=advanced, expandInFooter=True,
    expandText="Show advanced settings", collapseText="Hide advanced settings",
    minimumWidth=460,
)
dialog = TaskDialog(config=config)

def update_port(key, value):
    if key == "protocol":
        dialog.field("port").setValue(ports[value])

def connect(key):
    if key != "connect":
        return
    dialog.button("connect").setEnabled(False)
    timeout.setEnabled(False)
    error.hide()
    dialog.setProgressState(State.Normal)
    dialog.setProgressValue(0)
    dialog.resetTimer()
    dialog.setTimerInterval(30)

    values = dialog.fieldValues()
    print(f"{values['protocol']} → {values['host']}:{values['port']}")
    print("Timeout:", timeout.value(), "seconds")
    print("Encoding:", encoding.currentText())
    print("Reconnect:", reconnect.isChecked())
    print("Show hidden files:", hidden.isChecked())
    print("Use proxy:", proxy.isChecked())

def update_progress(elapsed):
    progress = min(99, elapsed * 99 / (timeout.value() * 1000))
    dialog.setProgressValue(progress)
    if progress == 99:
        dialog.setTimerInterval(0)
        dialog.setProgressState(State.Error)
        error.show()
        timeout.setEnabled(True)
        dialog.button("connect").setEnabled(True)
        dialog.refreshValidation()

dialog.fieldChanged.connect(update_port)
dialog.buttonClicked.connect(connect)
dialog.timerElapsed.connect(update_progress)
dialog.exec()
```

</details>

### Custom styles

<img src="https://raw.githubusercontent.com/Lesserkuma/TaskDialog/main/.github/CustomStyle.png" width="466" alt="Photo export dialog with a gradient banner, two command links and expanded export details">

Photo export dialog with a gradient banner, two command links and expanded export details

<details>
<summary>Show Python code</summary>

```python
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QApplication, QLineEdit
from taskdialog import (
    TaskDialog, TaskDialogButton, TaskDialogConfig, TaskDialogField,
    TaskDialogStandardIcon, TaskDialogStandardButton,
)

app = QApplication([])
photo = QPixmap()
photo.loadFromData(b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" width="32" height="32">
  <rect x="1" y="3" width="30" height="26" rx="5" fill="#f0fbff"/>
  <rect x="4" y="6" width="24" height="20" rx="2" fill="#19354e"/>
  <circle cx="21.5" cy="12" r="3.5" fill="#ffda83"/>
  <path d="M4 23l8-10 10 13H6a2 2 0 0 1-2-2z" fill="#60dfc2"/>
  <path d="M14 26l9-9 5 5v2a2 2 0 0 1-2 2z" fill="#bba7ff"/>
</svg>""")

style = """#taskDialogView, #taskDialogActions, #taskDialogFooter {
    background: #142431;
}
#taskDialogContent { background: #1b3040; }
#banner {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #135859, stop:0.65 #21445d, stop:1 #493e70);
    border-bottom: 2px solid #60dfc2;
}
#heading { color: #f0fbff; font-size: 21px; font-weight: 600; }
#content, #footer { color: #a7c3d5; }
#label_album, #verification { color: #dcecf4; }
#field_album {
    background: #e6f0f5;
    color: #10202d;
    border: 2px solid #b5cbd6;
    border-radius: 4px;
    padding: 6px;
    selection-color: white;
    selection-background-color: #226e69;
}
#field_album:focus { border-color: #60dfc2; }
#button_web, #button_thumbnails {
    background: #142431;
    border: 1px solid #486579;
    border-radius: 6px;
}
#button_web { border-left: 3px solid #60dfc2; }
#button_thumbnails { border-left: 3px solid #c8b7ff; }
#button_web:hover, #button_web:focus { background: #183e43; border-color: #60dfc2; }
#button_thumbnails:hover, #button_thumbnails:focus { background: #302f4b; border-color: #c8b7ff; }
#button_web:pressed, #button_thumbnails:pressed { background: #10202d; }
#title { font-size: 15px; font-weight: 600; }
#button_web #title { color: #60dfc2; }
#button_thumbnails #title { color: #c8b7ff; }
#description { color: #b5cbd6; }
#title:disabled, #description:disabled { color: #8095a3; }
#expander { color: #60dfc2; background: #142431; }
#expander:hover, #expander:focus { color: #f0fbff; }
#expanderIndicator {
    background: #60dfc2;
    border: 1px solid #86efd7;
    border-radius: 0;
}
#expanderIndicator:checked { background: #c8b7ff; border-color: #e2d9ff; }
#expanderIndicator:hover { background: #f0fbff; border-color: white; }
#expanderIndicator:pressed { background: #55bfa9; }
#details { color: #b7e9e1; background: #142431; }
#verification { spacing: 7px; }
#verification::indicator {
    width: 13px;
    height: 13px;
    border: 1px solid #7998ab;
    border-radius: 3px;
    background: #10202d;
}
#verification::indicator:checked {
    background: #60dfc2;
    border: 3px solid #31796f;
    width: 9px;
    height: 9px;
}
#buttons QPushButton {
    min-width: 62px;
    padding: 7px 12px;
    border: 1px solid #486579;
    border-radius: 5px;
    background: #1b3040;
    color: #f0fbff;
}
#buttons QPushButton:hover { background: #2b485d; }
#buttons #button_originals {
    background: #60dfc2;
    color: #10202d;
    border-color: #60dfc2;
    font-weight: bold;
}
#buttons #button_originals:hover { background: #86efd7; }
#buttons QPushButton:focus { border-color: white; }
#buttons #button_originals:disabled { background: #486579; color: #b5cbd6; border-color: #486579; }
#lineActions, #lineFooter, #lineDetails { background: #324b5d; }"""

config = TaskDialogConfig(
    caption="Studio - Export",
    heading="Export a photo collection",
    icon=TaskDialogStandardIcon.LightBlueBar,
    windowIcon=QIcon(photo),
    text="24 JPEG photos at 3840 × 2160 px",
    fields=[
        TaskDialogField(QLineEdit("Northern lights"), id="album", label="Collection name", required=True),
    ],
    verificationText="Open folder after export",
    verificationChecked=True,
    commandLinks=[
        TaskDialogButton("Export for web", id="web",
                         descriptionText="1920 × 1080 px, JPEG, about 18 MB"),
        TaskDialogButton("Export thumbnails", id="thumbnails",
                         descriptionText="480 × 270 px, WebP, about 2 MB"),
    ],
    buttons=[TaskDialogButton("Export originals", id="originals")],
    standardButtons=TaskDialogStandardButton.Cancel,
    defaultButton="originals",
    expandText="Export details", collapseText="Hide details",
    expandInFooter=True, expanded=True,
    expandedInformation="The <b>originals</b> are copied without changes.<br>"
                        "<b>Resized copies</b> use sRGB and omit GPS coordinates.",
    footerText="The original files total 86 MB.",
    minimumWidth=430,
    styleSheet=style,
)
dialog = TaskDialog(config=config)
if dialog.exec():
    print(dialog.button(dialog.clickedButtonId()).text(), dialog.fieldValue("album"))
    print("Open folder after export:", dialog.isVerificationChecked())
```

</details>

## License

[GNU Lesser General Public License, version 3](https://www.gnu.org/licenses/lgpl-3.0.html)
