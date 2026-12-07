from django.db import migrations


def rename_crimson_theme(apps, schema_editor):
    shop_item = apps.get_model("cosmetics", "ShopItem")
    shop_item.objects.filter(presentation_key="crimson").update(
        display_name="Obsidian Theme",
        presentation_key="obsidian",
    )


def revert_obsidian_theme(apps, schema_editor):
    shop_item = apps.get_model("cosmetics", "ShopItem")
    shop_item.objects.filter(presentation_key="obsidian").update(
        display_name="Crimson Theme",
        presentation_key="crimson",
    )


class Migration(migrations.Migration):
    dependencies = [("cosmetics", "0006_rename_midnight_theme")]

    operations = [migrations.RunPython(rename_crimson_theme, revert_obsidian_theme)]
