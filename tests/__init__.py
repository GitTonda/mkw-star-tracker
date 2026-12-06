"""Every test runs against a throwaway home: settings, history, launchers and the
updater's versions folder must never touch the real ones."""
import os
import tempfile

_home = tempfile.mkdtemp(prefix="star-tracker-tests-")
for _var, _sub in (("HOME", "home"), ("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "share"),
                   ("APPDATA", "appdata"), ("LOCALAPPDATA", "localappdata")):
    os.environ[_var] = os.path.join(_home, _sub)
