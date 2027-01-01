import sys
from contextlib import suppress
from enum import Enum
from pathlib import Path

from PySide6 import QtCore, QtWidgets

from .icons import Icon, TaskDialogStandardIcon

class TaskDialogStandardSound(Enum):
	"""System sounds played when a dialog opens.

	Windows uses the current sound scheme. Linux uses the desktop sound theme via canberra-gtk-play.
	On macOS, all standard sounds use the same system alert. Unavailable sounds are skipped.
	"""

	# The standard sounds use the Windows MessageBeep flags.
	#: Only TaskDialogStandardIcon values select a sound. Information, Warning, Error and Question use their matching sounds.
	#: ShieldWarningYellowBar and ShieldErrorRedBar use Warning and Error. Success and ShieldSuccessGreenBar use Information.
	#: All other inputs, including TaskDialogSvg and TaskDialogIcon with a banner, stay silent.
	Auto = None
	Default = 0x00  #: Play the default system sound.
	Error = 0x10  #: Play the system error sound.
	Question = 0x20  #: Play the system question sound.
	Warning = 0x30  #: Play the system warning sound.
	Information = 0x40  #: Play the system information sound.

Sound = TaskDialogStandardSound | str | Path | None

_AUTO_SOUNDS = {
	TaskDialogStandardIcon.Information: TaskDialogStandardSound.Information,
	TaskDialogStandardIcon.Warning: TaskDialogStandardSound.Warning,
	TaskDialogStandardIcon.Error: TaskDialogStandardSound.Error,
	TaskDialogStandardIcon.Question: TaskDialogStandardSound.Question,
	TaskDialogStandardIcon.Success: TaskDialogStandardSound.Information,
	TaskDialogStandardIcon.ShieldWarningYellowBar: TaskDialogStandardSound.Warning,
	TaskDialogStandardIcon.ShieldErrorRedBar: TaskDialogStandardSound.Error,
	TaskDialogStandardIcon.ShieldSuccessGreenBar: TaskDialogStandardSound.Information,
}

def automaticSound(icon: Icon) -> TaskDialogStandardSound | None:
	if not isinstance(icon, TaskDialogStandardIcon): return None
	return _AUTO_SOUNDS.get(icon)

def _startPlayer(player: str, *args: str) -> None:
	if not player: return
	process = QtCore.QProcess()
	process.setProgram(player)
	process.setArguments(args)
	process.setStandardErrorFile(QtCore.QProcess.nullDevice())
	process.startDetached()

def playSound(sound: Sound, icon: Icon) -> None:
	if sound is TaskDialogStandardSound.Auto: sound = automaticSound(icon)
	if sound is None: return

	find = QtCore.QStandardPaths.findExecutable
	with suppress(ImportError, OSError, RuntimeError, ValueError):
		if sys.platform == "win32":
			import winsound
			if isinstance(sound, TaskDialogStandardSound): winsound.MessageBeep(sound.value)
			else: winsound.PlaySound(str(sound), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
		elif isinstance(sound, (str, Path)):
			path = str(Path(sound).absolute())
			if sys.platform == "darwin": _startPlayer("/usr/bin/afplay", path)
			elif player := find("pw-play") or find("paplay"): _startPlayer(player, path)
			else: _startPlayer(find("canberra-gtk-play"), "--file", path)
		elif sys.platform == "linux":
			event = "bell" if sound is TaskDialogStandardSound.Default else "dialog-" + sound.name.lower()
			_startPlayer(find("canberra-gtk-play"), "--id", event)
		else:
			QtWidgets.QApplication.beep()
