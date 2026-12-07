from django.db import migrations


def rename_midnight_theme(apps, schema_editor):
    shop_item = apps.get_model("cosmetics", "ShopItem")
    shop_item.objects.filter(presentation_key="midnight").update(
        display_name="Crimson Theme",
        presentation_key="crimson",
    )


def revert_crimson_theme(apps, schema_editor):
    shop_item = apps.get_model("cosmetics", "ShopItem")
    shop_item.objects.filter(presentation_key="crimson").update(
        display_name="Midnight Theme",
        presentation_key="midnight",
    )


class Migration(migrations.Migration):
    dependencies = [("cosmetics", "0005_rename_neon_theme")]

    operations = [migrations.RunPython(rename_midnight_theme, revert_crimson_theme)]
