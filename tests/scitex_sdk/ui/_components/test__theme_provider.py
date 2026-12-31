#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Tests for scitex_sdk.ui._components._theme_provider."""

from scitex_sdk.ui._components._theme_provider import ThemeProvider


class TestThemeProvider:
    def test_metadata_and_files(self, check_metadata):
        # Arrange
        # Act
        # Assert
        assert check_metadata(ThemeProvider) is ThemeProvider


# EOF
