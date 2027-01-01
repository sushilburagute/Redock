"""The only code in Redock that imports iOpenPod.

Importing this package puts the engine on the import path, so its modules can
import iOpenPod normally.
"""

from redock.engine.bootstrap import prepare_engine

prepare_engine()
