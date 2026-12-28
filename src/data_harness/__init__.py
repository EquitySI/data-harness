"""The old name of the package `dth`. `import data_harness` and `import data_harness.<module>` give the same objects as `dth`.

`data_harness.store` IS `dth.store`, not a copy: state, caches and patches are shared. Nothing is printed: programs read the output of these calls.
New code imports `dth`.
"""

import importlib
import importlib.abc
import importlib.util
import sys

import dth

_OLD, _NEW = __name__, dth.__name__


class _SameModule(importlib.abc.InspectLoader):
    """Loads `data_harness.x` by handing out the module `dth.x`."""

    def __init__(self, target: str):
        self.target = target

    def create_module(self, spec):
        module = importlib.import_module(self.target)
        self.own = (module.__spec__, module.__loader__, module.__package__)
        return module

    def exec_module(self, module):          # already executed as dth.x; the import system just wrote the old name into it
        module.__spec__, module.__loader__, module.__package__ = self.own

    def _found(self):
        return importlib.util.find_spec(self.target)

    def is_package(self, fullname):
        return self._found().submodule_search_locations is not None

    def get_source(self, fullname):
        return self._found().loader.get_source(self.target)

    def get_code(self, fullname):           # `python -m data_harness.cli`
        return self._found().loader.get_code(self.target)


class _OldNames(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if not fullname.startswith(_OLD + "."):
            return None
        new = _NEW + fullname[len(_OLD):]
        found = importlib.util.find_spec(new)
        if found is None:
            return None
        spec = importlib.util.spec_from_loader(fullname, _SameModule(new), origin=found.origin)
        return spec


sys.meta_path.insert(0, _OldNames())
sys.modules[__name__] = dth
