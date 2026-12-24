#!/usr/bin/env python3
"""Tests for scitex_sdk.ui._components._file_saving."""

from scitex_sdk.ui._components._file_saving import FileSaving


class TestFileSaving:
    def test_metadata_and_files(self, check_metadata):
        # Arrange
        # Act
        # Assert
        assert check_metadata(FileSaving) is FileSaving
