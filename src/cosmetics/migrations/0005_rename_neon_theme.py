from django.db import migrations


def rename_neon_theme(apps, schema_editor):
    shop_item = apps.get_model("cosmetics", "ShopItem")
    shop_item.objects.filter(presentation_key="neon").update(
        display_name="Midnight Theme",
        presentation_key="midnight",
    )


def revert_midnight_theme(apps, schema_editor):
    shop_item = apps.get_model("cosmetics", "ShopItem")
    shop_item.objects.filter(presentation_key="midnight").update(
        display_name="Neon Theme",
        presentation_key="neon",
    )


class Migration(migrations.Migration):
    dependencies = [("cosmetics", "0004_themes")]

    operations = [migrations.RunPython(rename_neon_theme, revert_midnight_theme)]
