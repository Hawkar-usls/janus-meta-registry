"""Path boundary for unadmitted native reflection archives (not an admission grant)."""
from pathlib import PurePosixPath, Path

REFLECTION_CONTROL_DIRS = frozenset({
    "reflection-raw", "reflection-quality", "reflection-evidence",
    "god-dialogues", "native-reflection",
})

def is_reflection_control_path(path):
    return any(part.casefold().replace("_", "-") in REFLECTION_CONTROL_DIRS
               for part in PurePosixPath(str(path).replace("\\", "/")).parts)

def is_reflection_control_file(path):
    # Check lexical and resolved paths, including a caller rooted in the archive.
    return is_reflection_control_path(path) or is_reflection_control_path(Path(path).resolve())
