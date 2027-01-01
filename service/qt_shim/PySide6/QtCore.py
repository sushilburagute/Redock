"""The QtCore names the engine imports. Signals work; nothing else does."""

from PySide6 import Unavailable


class _BoundSignal:
    def __init__(self):
        self._receivers = []

    def connect(self, receiver, *_args):
        self._receivers.append(receiver)

    def disconnect(self, receiver=None):
        if receiver is None:
            self._receivers.clear()
        else:
            self._receivers.remove(receiver)

    def emit(self, *values):
        """Call every receiver now, on this thread."""
        for receiver in tuple(self._receivers):
            receiver(*values)


class Signal:
    def __init__(self, *_types, **_options):
        self._name = ""

    def __set_name__(self, _owner, name):
        self._name = name

    def __get__(self, instance, _owner):
        if instance is None:
            return self
        return instance.__dict__.setdefault(f"_signal_{self._name}", _BoundSignal())


def Slot(*_types, **_options):
    return lambda function: function


class QObject:
    def __init__(self, parent=None):
        self._parent = parent

    def parent(self):
        return self._parent


class QIODevice(QObject):
    pass


class QByteArray(bytes):
    """Used only as the empty default of window settings."""


class QLocale(Unavailable):
    pass


class QLoggingCategory(Unavailable):
    pass


class QMessageLogContext(Unavailable):
    pass


class QUrl(Unavailable):
    pass


class QtMsgType(Unavailable):
    pass


def qInstallMessageHandler(_handler):
    raise NotImplementedError("Qt logging needs real Qt, which Redock doesn't use.")
