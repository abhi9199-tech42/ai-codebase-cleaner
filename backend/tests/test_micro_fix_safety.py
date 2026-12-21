"""Safety tests for Mode A micro-fix discovery.

``find_micro_fix_candidates`` decides what may be deleted from a project
without human review. Every snippet below is a shape where a *removal is not
safe* even though the code looks locally redundant, so each test asserts that
no removal candidate is produced.

These are written as characterisation-of-intent tests: they currently fail
because the detector is too aggressive on these shapes. Fixing the detector
(application code) is out of scope here.
"""

from __future__ import annotations

from app.services.transformation_engine import (
    MicroFixCandidate,
    find_micro_fix_candidates,
)


def _removal_candidates(source: str) -> list[MicroFixCandidate]:
    """Return every candidate that actually deletes source text."""
    return [c for c in find_micro_fix_candidates(source) if c.replacements]


def test_yield_after_return_in_generator_is_not_removed() -> None:
    """Removing the yield turns the generator into a plain function.

    ``gen()`` would stop returning a generator object, which is an observable
    API change even though the statement is never reached at runtime.
    """
    source = (
        "def gen():\n"
        "    yield 1\n"
        "    return\n"
        "    yield 2\n"
    )

    assert _removal_candidates(source) == [], (
        "a yield after return must not be deleted: it keeps the function a generator"
    )


def test_unused_submodule_import_is_not_removed() -> None:
    """Importing a submodule can have side effects (registration, patching).

    ``import app.models.user`` binds the top-level name ``app``, but its real
    purpose is usually to execute the submodule (e.g. SQLAlchemy model
    registration), so "unused" here does not mean "safe to delete".
    """
    source = (
        "import app.models.user\n"
        "\n"
        "\n"
        "def handler():\n"
        "    return 1\n"
    )

    assert _removal_candidates(source) == [], (
        "submodule imports have import-time side effects and must not be auto-removed"
    )


def test_reexport_in_init_module_is_not_removed() -> None:
    """``from .core import Client`` in ``__init__.py`` is a public re-export."""
    source = "from .core import Client\n"

    assert _removal_candidates(source) == [], (
        "__init__.py imports re-export the package API and must not be removed"
    )


def test_import_used_only_in_string_annotation_is_not_removed() -> None:
    """A string annotation still needs the import at runtime.

    ``typing.get_type_hints`` (and many frameworks) resolve ``"User"`` by
    looking it up in module globals, so deleting the import breaks the code.
    """
    source = (
        "from app.models import User\n"
        "\n"
        "\n"
        "def get_user() -> \"User\":\n"
        "    return None\n"
    )

    assert _removal_candidates(source) == [], (
        "imports referenced by string annotations are still required at runtime"
    )


def test_self_assignment_through_property_is_not_removed() -> None:
    """``self.v = self.v`` invokes the property setter, which may have effects."""
    source = (
        "class Watched:\n"
        "    @property\n"
        "    def v(self):\n"
        "        return self._v\n"
        "\n"
        "    @v.setter\n"
        "    def v(self, value):\n"
        "        self._v = value\n"
        "\n"
        "    def touch(self):\n"
        "        self.v = self.v\n"
    )

    assert _removal_candidates(source) == [], (
        "self-assignment through a property triggers the setter and must not be removed"
    )


def test_bare_sleep_between_calls_is_not_removed() -> None:
    """A bare ``time.sleep(5)`` can be intentional pacing, not a dead wait.

    Nothing in the snippet proves the wait is dead: it may give an external
    process time to start before ``notify()`` is called.
    """
    source = (
        "import time\n"
        "\n"
        "\n"
        "def run(job, notify):\n"
        "    job.start()\n"
        "    time.sleep(5)\n"
        "    notify()\n"
    )

    assert _removal_candidates(source) == [], (
        "a bare sleep between two calls is not provably dead and must not be removed"
    )
