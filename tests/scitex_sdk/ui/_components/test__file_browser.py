#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Tests for scitex_sdk.ui._components._file_browser."""

from scitex_sdk.ui._components._file_browser import FileBrowser


class TestFileBrowser:
    def test_metadata_and_files(self, check_metadata):
        # Arrange
        # Act
        # Assert
        assert check_metadata(FileBrowser) is FileBrowser


# EOF
