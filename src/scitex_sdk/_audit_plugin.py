"""SDK-owned project auditor, federated through scitex-dev's public SPI."""


def check_header_contract(repo_root, violation_class, violations):
    """Report header ownership failures at mandatory error severity."""
    from .ui._linter._header_contract import scan_headers

    for finding in scan_headers(repo_root):
        violations.append(
            violation_class(
                "PS-SDK-HEADER", f"{finding.path}:{finding.line}", finding.detail
            )
        )


def check_app_header_mount(repo_root, violation_class, violations):
    """Report app pages that do not mount the shared AppHeader + project picker."""
    from .app.appmaker._validate._app_header import find_app_dirs, scan_app_header

    for app_dir in find_app_dirs(repo_root):
        for finding in scan_app_header(app_dir):
            violations.append(
                violation_class(
                    "PS-SDK-APP-HEADER", str(app_dir / finding.path), finding.detail
                )
            )


def check_filter_contract(repo_root, violation_class, violations):
    """Report filter chrome ownership at mandatory error severity."""
    from .ui._linter._filter_contract import scan_filters

    for finding in scan_filters(repo_root):
        violations.append(
            violation_class(
                "PS-SDK-FILTER", f"{finding.path}:{finding.line}", finding.detail
            )
        )


def check_shell_contract(repo_root, violation_class, violations):
    """Report shared viewport ownership at mandatory error severity."""
    from .ui._linter._shell_contract import scan_shell

    for finding in scan_shell(repo_root):
        violations.append(
            violation_class(
                "PS-SDK-SHELL", f"{finding.path}:{finding.line}", finding.detail
            )
        )


def check_web_contract(repo_root, violation_class, violations):
    """Report source API declaration and handler binding failures."""
    from .app._api_contract import scan_web_contract

    for finding in scan_web_contract(repo_root):
        violations.append(
            violation_class(
                "PS-SDK-WEB", f"{finding.path}:{finding.line}", finding.detail
            )
        )


def check_api_contract(repo_root, violation_class, violations):
    """Report API contract v1 rule violations (API-* ids) of declarations."""
    from .app._api_contract import scan_api_contract

    for finding in scan_api_contract(repo_root):
        violations.append(
            violation_class(
                "PS-SDK-API", f"{finding.path}:{finding.line}", finding.detail
            )
        )


def get_plugin():
    """Load the scanner eagerly: an incomplete installation must not pass."""
    from .app._api_contract import scan_web_contract
    from .app.appmaker._validate._app_header import scan_app_header
    from .ui._linter._filter_contract import scan_filters
    from .ui._linter._header_contract import scan_headers
    from .ui._linter._shell_contract import scan_shell

    if not all(
        callable(scanner)
        for scanner in (
            scan_headers,
            scan_app_header,
            scan_filters,
            scan_shell,
            scan_web_contract,
        )
    ):
        raise TypeError("SDK chrome scanner is unavailable")
    return {
        "rules": [
            (
                "PS-SDK-WEB",
                "API",
                "SDK Web API source contract",
                "E",
                "sdk-web-api-contract",
            ),
            (
                "PS-SDK-API",
                "API",
                "SciTeX API contract v1 (API-* rule ids)",
                "E",
                "sdk-api-contract-v1",
            ),
            (
                "PS-SDK-HEADER",
                "UI",
                "SDK app-header and dropdown ownership",
                "E",
                "sdk-header-contract",
            ),
            (
                "PS-SDK-APP-HEADER",
                "UI",
                "Every app page mounts the shared AppHeader with the project picker on top",
                "E",
                "sdk-app-header-mount",
            ),
            (
                "PS-SDK-FILTER",
                "UI",
                "SDK filter chrome ownership",
                "E",
                "sdk-filter-contract",
            ),
            (
                "PS-SDK-SHELL",
                "UI",
                "Shared viewport frame ownership",
                "E",
                "sdk-shell-contract",
            ),
        ],
        "checks": [
            check_header_contract,
            check_app_header_mount,
            check_filter_contract,
            check_shell_contract,
            check_web_contract,
            check_api_contract,
        ],
    }
