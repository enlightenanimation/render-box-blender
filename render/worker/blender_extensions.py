"""``params.extensions`` of ``blender.preview`` and ``blender.render``: the image's Blender extensions a call names.

Blender runs this after loading the call's ``.blend`` and before the call's own script, so the script finds each
extension's operators under ``bpy.ops`` at once. The image keeps the set unpacked, one folder an extension
(``blender_extension_set.ROOT``); this file points Blender's own local repository (``user_default``) at that folder
and enables each named extension as ``bl_ext.user_default.<id>``, the way Blender loads an installed extension.
Nothing is downloaded and nothing is written into the set.

A name the image does not hold, or an extension that does not register, ends Blender with the scene rule's exit code
and ``BLENDER_EXTENSION_UNAVAILABLE``: the call fails; it never renders without what it asked for. With ``--prove``
(the image recipe's check) every operator the set names for the extension must exist too.

Run as ``blender -b [file.blend] --python blender_extensions.py [--python script.py] ... -- --extensions '<json
list>' [--extension-root <folder>] [--prove]``: Blender's own Python and ``blender_extension_set.py`` beside this
file. ``extension_args`` is pure so the contract tests run it without Blender.
"""
from __future__ import annotations

import json
import os
import sys

UNAVAILABLE = "BLENDER_EXTENSION_UNAVAILABLE"
REPOSITORY = "user_default"


def extension_args(argv: list[str]) -> tuple[list[str], str | None, bool]:
    """The list after ``--extensions``, the folder after ``--extension-root`` (None: the image's) and whether
    ``--prove`` is set, in the tail Blender leaves after ``--``."""
    tail = argv[argv.index("--") + 1:] if "--" in argv else []
    names: list[str] = []
    root = None
    for k, token in enumerate(tail):
        if token == "--extensions" and k + 1 < len(tail):
            names = json.loads(tail[k + 1])
            if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
                raise SystemExit("blender_extensions.py needs -- --extensions <json list of ids>")
        elif token == "--extension-root" and k + 1 < len(tail):
            root = tail[k + 1]
    return names, root, "--prove" in tail


def missing_operators(ops, operators) -> list[str]:
    """The names in ``operators`` (``family.name``) that ``ops`` (``bpy.ops``) does not hold."""
    missing = []
    for operator in operators:
        family, _, name = operator.partition(".")
        try:
            getattr(getattr(ops, family), name).get_rna_type()
        except (AttributeError, KeyError, RuntimeError):
            missing.append(operator)
    return missing


def main() -> None:
    import addon_utils  # noqa: PLC0415 - Blender's own modules, present only inside Blender
    import bpy  # noqa: PLC0415

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import blender_extension_set as kit  # noqa: PLC0415 - beside this file
    from scene_rule import EXIT_CODE  # noqa: PLC0415

    def stop(message: str) -> None:
        print(f"{UNAVAILABLE}: {message}", file=sys.stderr, flush=True)
        os._exit(EXIT_CODE)

    names, root, prove = extension_args(sys.argv)
    if not names:
        return
    root = root or kit.ROOT
    for name in names:
        if name not in kit.EXTENSIONS:
            stop(f"{name} is not in the image's extension set")
        if not os.path.isfile(os.path.join(root, name, "blender_manifest.toml")):
            stop(f"this image does not carry {name} yet: it is unpacked into {root} when the image is made")
    repo = next((r for r in bpy.context.preferences.extensions.repos if r.module == REPOSITORY), None)
    if repo is None:
        stop("this Blender has no local extension repository to load the set through")
    repo.use_custom_directory = True
    repo.custom_directory = root
    repo.enabled = True
    for name in names:
        errors: list[str] = []
        # default_set puts the extension in this session's preferences: a register() may read its own entry
        # there (as Rigify's does; factory startup saves nothing).
        addon_utils.enable(f"bl_ext.{REPOSITORY}.{name}", default_set=True,
                           handle_error=lambda error, errors=errors: errors.append(str(error)))
        if errors or f"bl_ext.{REPOSITORY}.{name}" not in sys.modules:
            stop(f"{name} {kit.EXTENSIONS[name].version} did not register in this Blender"
                 + (f": {errors[0]}" if errors else ""))
        if prove:
            missing = missing_operators(bpy.ops, kit.EXTENSIONS[name].operators)
            if missing:
                stop(f"{name} registered without {', '.join(missing)}")
        print(f"BLENDER_EXTENSION {name} {kit.EXTENSIONS[name].version}", flush=True)


if __name__ == "__main__":
    main()
