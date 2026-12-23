"""``scitex-sdk mobile create`` — iPhone and Android projects for a web app."""

from __future__ import annotations

import json

import click

from ._config import PERMISSIONS, MobileConfigError, load_config
from ._create import create_projects


def _permissions(_ctx, _param, values: tuple[str, ...]) -> dict[str, str]:
    parts = [value.partition("=") for value in values]
    return {name: reason for name, _, reason in parts}


@click.group("mobile")
def mobile() -> None:
    """Thin iPhone and Android apps around an app's web address.

    \b
    Example:
      $ scitex-sdk mobile create --help
    """


@mobile.command("create")
@click.argument("output_dir", type=click.Path())
@click.option(
    "--app-dir",
    type=click.Path(exists=True, file_okay=False),
    help="App folder with _django/manifest.json, and _mobile if it has one.",
)
@click.option("--name", help="Name under the icon. Default: the manifest's label.")
@click.option("--url", help="The app's https address.")
@click.option("--app-id", help="Store id such as org.example.app. It can never change.")
@click.option(
    "--icon",
    type=click.Path(exists=True, dir_okay=False),
    help="PNG, 1024x1024, not transparent. Default: _mobile/icon.png, else a plain square.",
)
@click.option("--accent-color", help="Colour such as #1a2a40.")
@click.option(
    "--permission",
    "permissions",
    multiple=True,
    metavar="NAME=REASON",
    callback=_permissions,
    help=f"Let pages ask for {', '.join(PERMISSIONS)}; the user sees the reason.",
)
@click.option("--dry-run", is_flag=True, help="Check everything and write nothing.")
@click.option(
    "-y",
    "--yes",
    is_flag=True,
    expose_value=False,
    help="Accepted for scripts. This command never asks, and never writes into a folder with files.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit JSON.")
@click.pass_context
def mobile_create(
    ctx: click.Context, output_dir, app_dir, dry_run, as_json, **flags
) -> None:
    """Write ready-to-build iOS and Android projects into OUTPUT_DIR.

    \b
    Example:
      $ scitex-sdk mobile create ./phone --name "My App" \\
          --url https://apps.example.org/my-app/ --app-id org.example.myapp
      $ scitex-sdk mobile create ./phone --app-dir src/my_app --dry-run
    """
    try:
        result = create_projects(
            load_config(app_dir, **flags), output_dir, dry_run=dry_run
        )
    except MobileConfigError as exc:
        raise click.ClickException(str(exc)) from exc
    if as_json or (ctx.obj or {}).get("json"):
        click.echo(json.dumps(result, indent=2))
        return
    verb = "Would write" if dry_run else "Wrote"
    click.echo(
        f"{verb} {len(result['files'])} files to {result['output']} for {result['url']}"
    )
    for name in result["overrides"]:
        click.echo(f"  from the app: {name}")
    if result["icon"] == "placeholder":
        click.echo("  icon: a plain square; pass --icon or add _mobile/icon.png")
    click.echo("  ios/App.xcodeproj opens in Xcode, android/ in Android Studio")
