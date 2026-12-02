from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("coins", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="CoinSpend",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("amount", models.PositiveIntegerField()),
                (
                    "reason",
                    models.CharField(
                        choices=[
                            ("LEVEL_UP", "Level up"),
                            ("SKILL_STREAK", "Skill streak"),
                            ("OVERALL_STREAK", "Overall streak"),
                            ("DEMO_GRANT", "Demo grant"),
                            ("SHOP_PURCHASE", "Shop purchase"),
                        ],
                        max_length=24,
                    ),
                ),
                (
                    "idempotency_key",
                    models.CharField(blank=True, max_length=64, null=True, unique=True),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={
                "ordering": ["created_at", "pk"],
            },
        ),
        migrations.AlterField(
            model_name="coinledgerentry",
            name="reason",
            field=models.CharField(
                choices=[
                    ("LEVEL_UP", "Level up"),
                    ("SKILL_STREAK", "Skill streak"),
                    ("OVERALL_STREAK", "Overall streak"),
                    ("DEMO_GRANT", "Demo grant"),
                    ("SHOP_PURCHASE", "Shop purchase"),
                ],
                max_length=24,
            ),
        ),
    ]
