"""Side-effect-free directory traversal shared by the two local research stores."""
from contextlib import contextmanager
import os
from pathlib import PurePath


@contextmanager
def pinned_directory(absolute):
    """Walk a trusted root by descriptor. Never follow links or parent escapes."""
    path = PurePath(absolute)
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("unsafe directory path")
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)
