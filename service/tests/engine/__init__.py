"""Engine tests. Makes iOpenPod importable before any test module loads."""

from redock.engine.bootstrap import prepare_engine

prepare_engine()
