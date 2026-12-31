#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Tests for scitex_sdk.ui._components._file_tabs."""

from scitex_sdk.ui._components._file_tabs import FileTabs


class TestFileTabs:
    def test_metadata_and_files(self, check_metadata):
        # Arrange
        # Act
        # Assert
        assert check_metadata(FileTabs) is FileTabs


# EOF
