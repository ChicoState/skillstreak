from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("cosmetics", "0002_seed_shop_catalog"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="shopitem",
            name="shop_item_freeze_repeatable",
        ),
        migrations.AddConstraint(
            model_name="shopitem",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("is_unique", False), ("kind", "SKILL_FREEZE")),
                    models.Q(("is_unique", True), ("kind__in", ["TITLE", "DOG_TAG"])),
                    _connector="OR",
                ),
                name="shop_item_freeze_repeatable",
            ),
        ),
    ]
