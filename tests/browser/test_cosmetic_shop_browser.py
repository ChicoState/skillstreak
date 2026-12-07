"""Browser coverage for buying and equipping predefined cosmetics."""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from playwright.sync_api import expect, sync_playwright

from coins.models import CoinReason
from coins.services import award_coins
from cosmetics.models import ShopItem, UserShopItem


@pytest.mark.django_db(transaction=True)
def test_member_can_buy_and_equip_cosmetics_in_the_browser(live_server) -> None:
    user = get_user_model().objects.create_user(
        email="cosmetics-browser@csuchico.edu",
        password="A safe browser test password 2026",
    )
    title = ShopItem.objects.create(
        identifier="browser-title",
        kind=ShopItem.Kind.TITLE,
        display_name="Browser Title",
        price=20,
    )
    theme = ShopItem.objects.create(
        identifier="browser-theme",
        kind=ShopItem.Kind.THEME,
        display_name="Browser Slate Theme",
        price=15,
        presentation_key="obsidian",
    )
    UserShopItem.objects.filter(user=user).delete()
    award_coins(user, 50, reason=CoinReason.DEMO_GRANT, event_key="browser:cosmetics")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(f"{live_server.url}/sign-in")
        page.get_by_label("Email").fill(user.email)
        page.get_by_label("Password").fill("A safe browser test password 2026")
        page.get_by_role("button", name="Sign in").click()

        page.get_by_role("link", name="Coin shop").click()
        expect(page.get_by_role("heading", name="Coin shop")).to_be_visible()
        expect(page.get_by_role("heading", name="Titles")).to_be_visible()
        expect(page.get_by_role("heading", name="Themes")).to_be_visible()
        expect(page.get_by_role("heading", name="Abilities")).to_be_visible()
        title_card = page.locator(".shop-card", has_text=title.display_name)
        title_card.locator("button").click()
        expect(title_card.locator("button")).to_have_text("Equip")
        title_card.locator("button").click()

        theme_card = page.locator(".shop-card", has_text=theme.display_name)
        theme_card.locator("button").click()
        theme_card.locator("button").click()

        page.goto(f"{live_server.url}{reverse('dashboard-preview')}")
        expect(page.locator(".equipped-title")).to_be_visible()
        expect(page.locator("summary.profile")).not_to_contain_text(title.display_name)
        expect(page.locator("body")).to_have_attribute("data-theme", "obsidian")
        page.get_by_role("link", name="Social").click()
        expect(page.locator("body")).to_have_attribute("data-theme", "obsidian")
        page.get_by_role("link", name="Coin shop").click()
        expect(page.get_by_role("heading", name="Coin shop")).to_be_visible()
        page.get_by_role("link", name="Social").click()
        expect(page.get_by_role("heading", name="Social", exact=True)).to_be_visible()
        browser.close()
