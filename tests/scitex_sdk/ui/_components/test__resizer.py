#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Tests for scitex_sdk.ui._components._resizer."""

from scitex_sdk.ui._components._resizer import Resizer


class TestResizer:
    def test_metadata_and_files(self, check_metadata):
        # Arrange
        # Act
        # Assert
        assert check_metadata(Resizer) is Resizer


# EOF
