#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Tests for scitex_sdk.ui._components._alert_banner."""

from pathlib import Path

import scitex_sdk.ui
from scitex_sdk.ui._components._alert_banner import AlertBanner


class TestAlertBanner:
    def test_metadata_and_files(self, check_metadata):
        # Arrange
        # Act
        # Assert
        assert check_metadata(AlertBanner) is AlertBanner

    def test_is_css_only(self):
        # Arrange
        # Act
        # Assert
        assert AlertBanner.ts_entry is None

    def test_it_starts_below_a_hosts_header(self):
        # Arrange
        css = Path(scitex_sdk.ui.__file__).parent / (
            "static/scitex_sdk/ui/css/app/alert-banner.css"
        )
        # Act
        banner = css.read_text(encoding="utf-8").split("}", 1)[0]
        # Assert
        assert "top: var(--site-header-height, 0px);" in banner


# EOF
