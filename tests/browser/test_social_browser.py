"""Two signed-in members can set up Social and become friends in Chromium."""

from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from playwright.sync_api import expect, sync_playwright

from skills.models import Completion, Skill


@pytest.mark.django_db(transaction=True)
def test_members_can_search_request_accept_and_see_ranks(live_server):
    password = "A safe social browser password 2026"
    alice = get_user_model().objects.create_user(
        email="alice-browser@csuchico.edu", password=password, timezone="UTC"
    )
    bob = get_user_model().objects.create_user(
        email="bob-browser@csuchico.edu", password=password, timezone="UTC"
    )
    skill = Skill.objects.create(owner=bob, name="Private practice")
    Completion.objects.create(skill=skill, completed_on=date(2026, 10, 1))

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        alice_context = browser.new_context(viewport={"width": 360, "height": 800})
        bob_context = browser.new_context()
        alice_page = alice_context.new_page()
        bob_page = bob_context.new_page()

        for page, member, username in (
            (alice_page, alice, "alice_browser"),
            (bob_page, bob, "bob_browser"),
        ):
            page.goto(live_server.url + reverse("account-sign-in"))
            page.get_by_label("Email").fill(member.email)
            page.get_by_label("Password").fill(password)
            page.get_by_role("button", name="Sign in").click()
            page.get_by_role("link", name="Social").click()
            expect(page.get_by_role("link", name="Social")).to_have_attribute(
                "aria-current", "page"
            )
            page.get_by_role("link", name="Set username").click()
            page.get_by_label("Social username").fill(username)
            page.get_by_role("button", name="Save username").click()
            expect(page.get_by_role("status")).to_have_text("Social username saved.")
            expect(page.get_by_role("row", name=f"1 {username} (You)")).to_be_visible()

        search_box = alice_page.get_by_role("searchbox", name="Search by username")
        search_box.fill("BOB")
        search_box.press("Enter")
        alice_page.get_by_role("button", name="Add friend bob_browser").click()
        expect(alice_page.get_by_text("Request sent", exact=True)).to_be_visible()

        bob_page.reload()
        request = bob_page.get_by_role("region", name="Incoming friend requests")
        request.get_by_role("button", name="Accept request from alice_browser").click()
        expect(request).to_contain_text("No incoming friend requests.")

        for page, other, own_name, friend_name, own_level, friend_level in (
            (alice_page, bob, "alice_browser", "bob_browser", 0, 1),
            (bob_page, alice, "bob_browser", "alice_browser", 1, 0),
        ):
            page.reload()
            leaderboard = page.get_by_role("table", name="Friends leaderboard")
            own_row = leaderboard.get_by_role("row").filter(has_text=f"{own_name} (You)")
            friend_row = leaderboard.get_by_role("row").filter(has_text=friend_name)
            expect(own_row.get_by_role("cell").nth(1)).to_have_text(str(own_level))
            expect(friend_row.get_by_role("cell").nth(1)).to_have_text(str(friend_level))
            expect(leaderboard.get_by_role("row").nth(1)).to_contain_text("bob_browser")
            assert other.email not in page.content()
            assert "Private practice" not in page.content()
        assert alice_page.evaluate("document.documentElement.scrollWidth === innerWidth")
        profile_menu = alice_page.get_by_label(f"Profile menu for {alice.email}")
        profile_menu.press("Enter")
        expect(alice_page.get_by_role("link", name="Profile & settings")).to_be_visible()
        profile_menu.press("Enter")

        alice_page.get_by_role("button", name="Unfriend bob_browser").click()
        expect(alice_page.get_by_role("table")).not_to_contain_text("bob_browser")
        bob_page.reload()
        expect(bob_page.get_by_role("table")).not_to_contain_text("alice_browser")
        browser.close()
