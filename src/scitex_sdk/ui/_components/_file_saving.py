#!/usr/bin/env python3
"""File Saving component metadata."""

from .._registry import register_component


class FileSaving:
    name = "file-saving"
    version = "0.1.0"
    description = "Saves the file in an editor without overwriting others' changes"
    ts_entry = "scitex_sdk/ui/ts/app/file-saving/index"
    css_file = "scitex_sdk/ui/css/app/file-saving.css"


register_component(FileSaving.name, FileSaving)
