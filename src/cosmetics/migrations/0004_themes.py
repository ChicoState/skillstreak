import django.db.models.deletion
from django.db import migrations, models
from django.db.models.functions import Concat


def convert_dog_tags_to_themes(apps, schema_editor):
    shop_item = apps.get_model("cosmetics", "ShopItem")
    shop_item.objects.filter(kind="DOG_TAG").update(
        kind="THEME",
        display_name=Concat(
            "display_name", models.Value(" Theme"), output_field=models.CharField(max_length=100)
        ),
    )


def revert_themes_to_dog_tags(apps, schema_editor):
    shop_item = apps.get_model("cosmetics", "ShopItem")
    for item in shop_item.objects.filter(kind="THEME"):
        display_name = item.display_name.removesuffix(" Theme")
        shop_item.objects.filter(pk=item.pk).update(kind="DOG_TAG", display_name=display_name)


class Migration(migrations.Migration):
    dependencies = [("cosmetics", "0003_remove_shopitem_shop_item_freeze_repeatable_and_more")]

    operations = [
        migrations.RemoveConstraint(
            model_name="shopitem",
            name="shop_item_freeze_repeatable",
        ),
        migrations.RunPython(convert_dog_tags_to_themes, revert_themes_to_dog_tags),
        migrations.RenameField(
            model_name="usercosmeticselection",
            old_name="selected_dog_tag",
            new_name="selected_theme",
        ),
        migrations.AlterField(
            model_name="usercosmeticselection",
            name="selected_theme",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="selected_as_theme",
                to="cosmetics.shopitem",
            ),
        ),
        migrations.AlterField(
            model_name="shopitem",
            name="kind",
            field=models.CharField(
                choices=[
                    ("TITLE", "Title"),
                    ("THEME", "Theme"),
                    ("SKILL_FREEZE", "Skill freeze"),
                ],
                max_length=16,
            ),
        ),
        migrations.AddConstraint(
            model_name="shopitem",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("is_unique", False), ("kind", "SKILL_FREEZE")),
                    models.Q(("is_unique", True), ("kind__in", ["TITLE", "THEME"])),
                    _connector="OR",
                ),
                name="shop_item_freeze_repeatable",
            ),
        ),
    ]
