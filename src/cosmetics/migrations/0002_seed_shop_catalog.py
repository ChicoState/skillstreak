from django.db import migrations

CATALOG = [
    {
        "identifier": "title-night-owl",
        "kind": "TITLE",
        "display_name": "Night Owl",
        "price": 20,
        "presentation_key": "night-owl",
    },
    {
        "identifier": "title-streaksmith",
        "kind": "TITLE",
        "display_name": "Streaksmith",
        "price": 30,
        "presentation_key": "streaksmith",
    },
    {
        "identifier": "title-level-up",
        "kind": "TITLE",
        "display_name": "Level Up",
        "price": 40,
        "presentation_key": "level-up",
    },
    {
        "identifier": "dog-tag-slate",
        "kind": "DOG_TAG",
        "display_name": "Slate",
        "price": 15,
        "presentation_key": "slate",
    },
    {
        "identifier": "dog-tag-sunrise",
        "kind": "DOG_TAG",
        "display_name": "Sunrise",
        "price": 25,
        "presentation_key": "sunrise",
    },
    {
        "identifier": "dog-tag-neon",
        "kind": "DOG_TAG",
        "display_name": "Neon",
        "price": 35,
        "presentation_key": "neon",
    },
    {
        "identifier": "skill-freeze",
        "kind": "SKILL_FREEZE",
        "display_name": "Skill Freeze",
        "price": 15,
        "is_unique": False,
        "presentation_key": "freeze",
    },
]


def seed_catalog(apps, schema_editor):
    shop_item = apps.get_model("cosmetics", "ShopItem")
    for item in CATALOG:
        identifier = item["identifier"]
        values = {key: value for key, value in item.items() if key != "identifier"}
        shop_item.objects.update_or_create(identifier=identifier, defaults=values)


def unseed_catalog(apps, schema_editor):
    shop_item = apps.get_model("cosmetics", "ShopItem")
    shop_item.objects.filter(identifier__in=[item["identifier"] for item in CATALOG]).delete()


class Migration(migrations.Migration):
    dependencies = [("cosmetics", "0001_initial")]

    operations = [migrations.RunPython(seed_catalog, unseed_catalog)]
