import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("coins", "0002_coinspend_alter_coinledgerentry_reason"),
        ("cosmetics", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="coinspend",
            name="shop_item",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="coin_spends",
                to="cosmetics.shopitem",
            ),
        ),
        migrations.AddField(
            model_name="coinspend",
            name="user",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="coin_spends",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddConstraint(
            model_name="coinspend",
            constraint=models.CheckConstraint(
                condition=models.Q(("amount__gt", 0)), name="coin_spend_positive"
            ),
        ),
    ]
