"""Thin iPhone and Android shells around an app's own web address."""

from ._config import MobileConfig, MobileConfigError, load_config, manifest_errors
from ._create import create_projects

__all__ = [
    "MobileConfig",
    "MobileConfigError",
    "create_projects",
    "load_config",
    "manifest_errors",
]
