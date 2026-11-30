"""Use system trust roots, optionally augmented by a user-provided CA."""
import ssl
from pathlib import Path


def create_ssl_context(ca_file: str = '') -> ssl.SSLContext:
    context = ssl.create_default_context()
    if ca_file.strip():
        path = Path(ca_file.strip()).expanduser()
        context.load_verify_locations(cafile=str(path))
    return context
