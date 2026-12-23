"""A chat session belongs to a user of the host.

Existing rows keep an empty owner: a single-user process goes on showing them,
a host shows them to nobody.
"""

try:
    from django.db import migrations, models
except ImportError as exc:
    raise ImportError(
        "scitex_sdk.app._chat.migrations needs django: pip install scitex-sdk[all]"
    ) from exc


class Migration(migrations.Migration):
    dependencies = [("scitex_app", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="chatsession",
            name="owner",
            field=models.CharField(
                blank=True, db_index=True, default="", editable=False, max_length=255
            ),
        ),
    ]
