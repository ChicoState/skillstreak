import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("tracking", "0012_skill_archived_at"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ShopItem",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("identifier", models.SlugField(max_length=64, unique=True)),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("TITLE", "Title"),
                            ("DOG_TAG", "Dog-tag style"),
                            ("SKILL_FREEZE", "Skill freeze"),
                        ],
                        max_length=16,
                    ),
                ),
                ("display_name", models.CharField(max_length=100)),
                ("price", models.PositiveIntegerField()),
                ("is_available", models.BooleanField(default=True)),
                ("is_unique", models.BooleanField(default=True)),
                ("presentation_key", models.CharField(blank=True, max_length=32)),
            ],
            options={
                "ordering": ["kind", "price", "display_name", "pk"],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("is_unique", False), ("kind", "SKILL_FREEZE")),
                            models.Q(("is_unique", True), ("kind", "SKILL_FREEZE"), _negated=True),
                            _connector="OR",
                        ),
                        name="shop_item_freeze_repeatable",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("display_name", ""), _negated=True),
                        name="shop_item_display_name_nonempty",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="UserCosmeticSelection",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "selected_dog_tag",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="selected_as_dog_tag",
                        to="cosmetics.shopitem",
                    ),
                ),
                (
                    "selected_title",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="selected_as_title",
                        to="cosmetics.shopitem",
                    ),
                ),
                (
                    "user",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="SkillFreezeUse",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("protected_on", models.DateField()),
                ("used_at", models.DateTimeField(auto_now_add=True)),
                (
                    "user_skill",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, to="tracking.userskill"
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("user_skill", "protected_on"), name="skill_freeze_use_unique_date"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="UserShopItem",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("quantity", models.PositiveIntegerField(default=1)),
                ("acquired_at", models.DateTimeField(auto_now_add=True)),
                (
                    "item",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="ownerships",
                        to="cosmetics.shopitem",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(fields=("user", "item"), name="user_shop_item_unique"),
                    models.CheckConstraint(
                        condition=models.Q(("quantity__gt", 0)), name="user_shop_item_positive"
                    ),
                ],
            },
        ),
    ]
