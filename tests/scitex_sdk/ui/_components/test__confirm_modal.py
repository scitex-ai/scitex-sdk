#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Tests for scitex_sdk.ui._components._confirm_modal."""

from scitex_sdk.ui._components._confirm_modal import ConfirmModal


class TestConfirmModal:
    def test_metadata_and_files(self, check_metadata):
        # Arrange
        # Act
        # Assert
        assert check_metadata(ConfirmModal) is ConfirmModal


# EOF
