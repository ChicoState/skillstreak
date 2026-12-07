"""Application tests for social identity and friendships."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.messages import get_messages
from django.db import IntegrityError, connections, transaction
from django.test import Client
from django.urls import reverse

from skills.models import Completion, Skill
from skills.progression import progression_for_user, progression_for_users
from social.models import Friendship
from tracking.models import DailyCompletion, UserPreference, UserSkill
from tracking.models import Skill as TrackingSkill

pytestmark = pytest.mark.django_db


@pytest.fixture
def members():
    return [
        get_user_model().objects.create_user(email=f"{name}@csuchico.edu")
        for name in ("alice", "bob", "charlie")
    ]


def test_choose_and_rename_username_without_changing_settings(client, members):
    alice, bob, _ = members
    preference = UserPreference.objects.create(user=alice, timezone="America/Los_Angeles")
    client.force_login(alice)
    url = reverse("profile-social-username")
    social = reverse("social:index")

    response = client.post(url, {"social_username": " Alice_1 ", "next": social})
    assert response.url == social
    alice.refresh_from_db()
    preference.refresh_from_db()
    assert alice.social_username == "alice_1"
    assert alice.email == "alice@csuchico.edu"
    assert preference.timezone == "America/Los_Angeles"

    client.force_login(bob)
    response = client.post(url, {"social_username": "ALICE_1"})
    assert response.status_code == 200
    assert b"That username is already taken." in response.content
    bob.refresh_from_db()
    assert bob.social_username is None

    client.force_login(alice)
    response = client.post(
        url,
        {"social_username": "alice_new", "next": "https://example.org/"},
    )
    assert response.url == reverse("dashboard-preview")
    alice.refresh_from_db()
    assert alice.social_username == "alice_new"


@pytest.mark.parametrize("invalid_name", ["", "ab", "A B C", "alice@example.org", "Kat"])
def test_invalid_username_is_rejected(client, members, invalid_name):
    alice, _, _ = members
    client.force_login(alice)
    response = client.post(reverse("profile-social-username"), {"social_username": invalid_name})
    assert response.status_code == 200
    alice.refresh_from_db()
    assert alice.social_username is None


@pytest.fixture
def named_members(members):
    for member, name in zip(members, ("alice", "bob", "charlie"), strict=True):
        member.social_username = name
        member.save(update_fields=["social_username"])
    return members


def test_social_search_is_authenticated_and_shows_only_eligible_matches(client, named_members):
    alice, bob, charlie = named_members
    charlie.social_username = "bobby"
    charlie.is_active = False
    charlie.save(update_fields=["social_username", "is_active"])
    url = reverse("social:index")
    assert client.get(url).status_code == 302
    client.force_login(alice)
    response = client.get(url, {"q": " BOB "})
    assert [result["username"] for result in response.context["results"]] == ["bob"]
    assert bob.email.encode() not in response.content
    assert not client.get(url, {"q": "bo"}).context["search_form"].is_valid()
    assert not client.get(url, {"q": "alice"}).context["results"]


def test_only_recipient_can_accept_and_both_members_can_unfriend(client, named_members):
    alice, bob, charlie = named_members
    social = reverse("social:index")
    send = reverse("social:send", args=[bob.pk])
    client.force_login(alice)
    assert client.get(send).status_code == 405
    assert client.post(send).url == social
    client.post(send)
    assert not client.get(social).context["incoming"]

    client.force_login(bob)
    [incoming] = client.get(social).context["incoming"]
    accept = reverse("social:accept", args=[incoming.pk])
    remove = reverse("social:unfriend", args=[incoming.pk])
    client.post(reverse("social:send", args=[alice.pk]))
    assert [item.pk for item in client.get(social).context["incoming"]] == [incoming.pk]

    for member in (charlie, alice):
        client.force_login(member)
        client.post(accept)
        assert len(client.get(social).context["leaderboard"]) == 1

    client.force_login(bob)
    client.post(accept)
    client.post(accept)
    assert not client.get(social).context["incoming"]
    assert [row["username"] for row in client.get(social).context["leaderboard"]] == [
        "alice",
        "bob",
    ]
    client.force_login(alice)
    assert len(client.get(social).context["leaderboard"]) == 2
    client.post(remove)
    assert len(client.get(social).context["leaderboard"]) == 1
    client.force_login(bob)
    assert len(client.get(social).context["leaderboard"]) == 1


def test_recipient_can_decline_without_allowing_a_stale_accept(client, named_members):
    alice, bob, _ = named_members
    social = reverse("social:index")
    client.force_login(alice)
    send = reverse("social:send", args=[bob.pk])
    client.post(send)
    client.force_login(bob)
    [incoming] = client.get(social).context["incoming"]
    decline = reverse("social:decline", args=[incoming.pk])
    client.force_login(alice)
    client.post(decline)
    client.force_login(bob)
    assert len(client.get(social).context["incoming"]) == 1
    client.post(decline)
    client.post(decline)
    client.post(reverse("social:accept", args=[incoming.pk]))
    assert not client.get(social).context["incoming"]
    assert len(client.get(social).context["leaderboard"]) == 1


def test_search_limit_is_applied_in_username_order(client, named_members):
    alice, _, _ = named_members
    user_model = get_user_model()
    user_model.objects.bulk_create(
        [
            user_model(email=f"teammate_{i}@csuchico.edu", social_username=f"teammate_{i:02}")
            for i in reversed(range(22))
        ]
    )
    client.force_login(alice)
    response = client.get(reverse("social:index"), {"q": "team"})
    assert [row["username"] for row in response.context["results"]] == [
        f"teammate_{i:02}" for i in range(20)
    ]


def test_send_requires_named_active_members_and_csrf(client, members):
    alice, bob, charlie = members
    alice.social_username = "alice"
    alice.save(update_fields=["social_username"])
    charlie.social_username = "charlie"
    charlie.is_active = False
    charlie.save(update_fields=["social_username", "is_active"])
    send = reverse("social:send", args=[alice.pk])
    assert client.post(send).status_code == 302
    client.force_login(bob)
    client.post(send)
    client.force_login(alice)
    for target_id in (alice.pk, bob.pk, charlie.pk, 99999):
        client.post(reverse("social:send", args=[target_id]))
    csrf_client = Client(enforce_csrf_checks=True)
    csrf_client.force_login(alice)
    assert csrf_client.post(reverse("social:send", args=[bob.pk])).status_code == 403
    assert not Friendship.objects.exists()


def test_rank_uses_both_completion_sources_and_matches_account_progression(
    client, named_members, django_assert_num_queries
):
    alice, bob, charlie = named_members
    member_ids = {alice.pk, bob.pk, charlie.pk}
    day = date(2026, 10, 1)
    bobs_owned_skill = Skill.objects.create(owner=bob, name="Owned skill")
    owned_completion = Completion.objects.create(skill=bobs_owned_skill, completed_on=day)
    tracked_skill = TrackingSkill.objects.create(slug="tracked-skill", name="Tracked skill")
    for member in (alice, bob):
        selected_skill = UserSkill.objects.create(
            user=member, skill=tracked_skill, started_on=day, is_active=False
        )
        DailyCompletion.objects.create(user_skill=selected_skill, completed_on=day)
    with django_assert_num_queries(2):
        progressions = progression_for_users(member_ids)
    assert progressions == {member.pk: progression_for_user(member) for member in named_members}

    client.force_login(alice)
    for member in (bob, charlie):
        client.post(reverse("social:send", args=[member.pk]))
        client.force_login(member)
        [incoming] = client.get(reverse("social:index")).context["incoming"]
        client.post(reverse("social:accept", args=[incoming.pk]))
        client.force_login(alice)

    def ranks():
        return [
            (row["username"], row["level"], row["rank"])
            for row in client.get(reverse("social:index")).context["leaderboard"]
        ]

    assert ranks() == [("bob", 2, 1), ("alice", 1, 2), ("charlie", 0, 3)]
    owned_completion.delete()
    assert ranks() == [("alice", 1, 1), ("bob", 1, 1), ("charlie", 0, 3)]
    bob.social_username = "robert"
    bob.save(update_fields=["social_username"])
    assert ranks() == [("alice", 1, 1), ("robert", 1, 1), ("charlie", 0, 3)]
    charlie.is_active = False
    charlie.save(update_fields=["is_active"])
    assert ranks() == [("alice", 1, 1), ("robert", 1, 1)]


def test_database_rejects_noncanonical_usernames_and_invalid_request_pairs(named_members):
    alice, bob, charlie = named_members
    with pytest.raises(IntegrityError), transaction.atomic():
        get_user_model().objects.filter(pk=alice.pk).update(social_username="ALICE")
    for lower, upper, sender in ((alice, alice, alice), (bob, alice, bob), (alice, bob, charlie)):
        with pytest.raises(IntegrityError), transaction.atomic():
            Friendship.objects.create(lower_user=lower, upper_user=upper, sender=sender)


def test_account_model_normalizes_social_usernames_on_save(members):
    alice, _, _ = members
    alice.social_username = " Alice_1 "
    alice.save(update_fields=["social_username"])
    alice.refresh_from_db()
    assert alice.social_username == "alice_1"


def test_password_change_preserves_username_set_during_the_request(
    client, named_members, monkeypatch
):
    alice, _, _ = named_members
    old_password = "Previous secure password for Alice"
    new_password = "Another secure password for Alice"
    alice.set_password(old_password)
    alice.save(update_fields=["password"])
    client.force_login(alice)
    original_save = PasswordChangeForm.save

    def save_with_concurrent_rename(form, commit=True):
        get_user_model().objects.filter(pk=alice.pk).update(social_username="new_alice")
        return original_save(form, commit=commit)

    monkeypatch.setattr(PasswordChangeForm, "save", save_with_concurrent_rename)
    response = client.post(
        reverse("profile-change-password"),
        {
            "old_password": old_password,
            "new_password1": new_password,
            "new_password2": new_password,
        },
    )
    assert response.url == reverse("dashboard-preview")
    alice.refresh_from_db()
    assert alice.social_username == "new_alice"
    assert alice.check_password(new_password)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("crossed", [False, True])
def test_concurrent_sends_create_one_pending_request(named_members, crossed):
    alice, bob, _ = named_members
    send_to_bob = reverse("social:send", args=[bob.pk])
    second = (
        (bob, reverse("social:send", args=[alice.pk]), {}) if crossed else (alice, send_to_bob, {})
    )
    outcomes = _concurrent_posts((alice, send_to_bob, {}), second)
    assert [status for status, _ in outcomes] == [302, 302]

    request = Friendship.objects.get()
    assert request.status == Friendship.Status.PENDING
    assert request.sender_id in ({alice.pk, bob.pk} if crossed else {alice.pk})


@pytest.mark.django_db(transaction=True)
def test_concurrent_username_claims_report_a_conflict_to_one_member(members):
    alice, bob, _ = members
    url = reverse("profile-social-username")
    outcomes = _concurrent_posts(
        (alice, url, {"social_username": "shared"}),
        (bob, url, {"social_username": "SHARED"}),
    )
    assert sorted(status for status, _ in outcomes) == [200, 302]
    assert get_user_model().objects.filter(social_username="shared").count() == 1


@pytest.mark.django_db(transaction=True)
def test_competing_accept_and_decline_only_change_the_request_once(named_members):
    alice, bob, _ = named_members
    friendship = Friendship.objects.create(lower_user=alice, upper_user=bob, sender=alice)
    accept = reverse("social:accept", args=[friendship.pk])
    decline = reverse("social:decline", args=[friendship.pk])
    [(_, acceptance), (_, rejection)] = _concurrent_posts((bob, accept, {}), (bob, decline, {}))

    if "Friend request accepted." in acceptance:
        friendship.refresh_from_db()
        assert friendship.status == Friendship.Status.ACCEPTED
        assert "That friend request is unavailable." in rejection
    else:
        assert not Friendship.objects.filter(pk=friendship.pk).exists()
        assert "Friend request declined." in rejection
        assert "That friend request is unavailable." in acceptance


def _concurrent_posts(first, second):
    barrier = Barrier(2, timeout=15)

    def post(member, url, data):
        try:
            client = Client()
            client.force_login(member)
            barrier.wait()
            response = client.post(url, data)
            return response.status_code, [
                str(message) for message in get_messages(response.wsgi_request)
            ]
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as workers:
        first_post = workers.submit(post, *first)
        second_post = workers.submit(post, *second)
        return first_post.result(), second_post.result()
