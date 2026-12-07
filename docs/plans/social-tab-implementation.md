# Social tab implementation plan

## Scope and behavior

Add a Social tab to the signed-in dashboard navigation. It contains username search, incoming friend requests, and a leaderboard for the viewer and their accepted friends. Use Django forms, templates, ORM, and transactions with the existing PostgreSQL and Playwright setup.

- **Social identity.** Users can choose a unique social username in Profile & settings. Existing and newly registered accounts start without one. Saving a username enables discovery and friend requests. The format is 3–24 ASCII letters, digits, or underscores. Trim surrounding whitespace and store lowercase. A viewer without a username sees a setup prompt. After saving, a viewer with no friends sees their own row. Members can rename their username.
- **Search and send.** Search matches username prefixes case-insensitively, starting at three characters. Show up to 20 active accounts with usernames, alphabetically, excluding the viewer. Show Add friend, Request sent, Friends, or a link to Incoming requests according to the relationship. Search has distinct states for an empty query, invalid input, and zero results.
- **Incoming requests.** Each pending request shows the sender’s username and Accept and Decline buttons for its recipient. Acceptance removes the pending request and lets both participants see one another on their leaderboards. Two crossed sends leave one request pending for the recipient of the first successful send. Decline removes the pending request. Either friend can unfriend to remove the other from both leaderboards. A new request is possible after declining or unfriending.
- **Leaderboard.** Show rank, username, and current account level for the viewer and each accepted, active friend. Label the viewer’s row “You.” With a username and zero friends, the viewer still has a row. The tie rule gives equal levels the same rank and sorts those usernames alphabetically, with gaps after ties such as 1, 1, 3.
- **Visibility.** Search and incoming requests expose peers’ usernames and applicable relationship state. The leaderboard also exposes account level. The Social content keeps peers’ emails, XP, coins, skills, completion history, and settings private. A shared profile menu may still show the viewer their own email.

## Implementation sequence

### 1. Record the approved Social behavior and add usernames

- Amend the approved account and profile specs for the new profile field and distinguish it from the email-only login identifier. Record in the progression spec that Social shares the current account level with accepted friends. See [internal team accounts](../specs/internal-team-accounts.md), [profile settings](../specs/profile-settings-foundation.md), and [account XP and levels](../specs/user-xp-and-levels.md).
- Add a nullable `social_username` to `accounts.User` with a schema migration. Keep `USERNAME_FIELD = "email"` and add no email-derived backfill. Normalize populated names before writes and enforce the canonical format and uniqueness of populated names in PostgreSQL, including writes that bypass forms. Keep unset names as NULL.
- Add a dedicated username form and CSRF-protected POST in Profile & settings. The existing `ProfileSettingsForm` edits `UserPreference` and saving it can update reminder state. Bind the new form to the session user, save the username field only, and reuse the existing same-site return URL validation. Convert the username constraint conflict into a field error after rolling back the failed write. Let unrelated database errors surface.
- Verify that pre-migration accounts gain an unset username and retain email sign-in, that registration still works with email, and that case variants, malformed names, and simultaneous claims are handled. Cover forged ownership, external return URLs, and a username update leaving settings intact.

### 2. Wire the Social page and search

- Register a `social` Django app in shared settings and include named Social URLs under `/social/` in `src/skillstreak/urls.py`. Provide an authenticated GET page. Replace the “Social Soon” placeholder in `dashboard/preview.html` with a link visible from Dashboard and Skill library.
- Reuse the sidebar, profile-menu markup, palette preference, and dashboard styling where needed. Set `aria-current="page"` on the current navigation item. Keep Social on a dedicated view so loading it avoids the dashboard’s wager settlement and missed-reminder reconciliation.
- Use a GET search form with a server-validated, trimmed query. Accept the same username character set and bound the query to 3–24 characters. Query canonical names, order by username, and cap results at 20 after applying account and viewer filters. Load relationship states for the returned accounts in one lookup once requests are wired.
- Verify login redirects and navigation in both directions, safe return from username setup, and the empty, invalid, and result states. Test matching case variants, ordering, result limits, omitted accounts, and absence of peer email or personal data from the response.

### 3. Persist and authorize friend requests

- Store a single row for each unordered pair. Use two foreign keys to `settings.AUTH_USER_MODEL`, with the smaller account ID first, and a sender identifying one of those accounts. Add pending/accepted state and creation and acceptance timestamps. Constrain pair ordering, pair uniqueness, sender membership, valid status, and matching acceptance timestamp. Use account IDs for all relationships so approved renames preserve them and render the current username wherever the account appears.
- Implement named, authenticated, CSRF-protected POST actions for send, accept, decline, and unfriend. Derive the actor from the session and verify eligibility server-side for both participants. Send checks an active, named target other than the viewer. Accept scopes the request to its actual recipient. Missing, unauthorized, or ineligible targets receive generic feedback. Use Django messages and redirect back to Social after mutations.
- Lock both eligible accounts in ID order before finding or creating the canonical pair. Assign the sender and pending state on insert. A repeat send leaves the existing row intact, including when the direction is reversed. Acceptance locks the matching row and checks the recipient and current state before stamping the acceptance time once. An authorized repeat accept is harmless. Load incoming requests from pending rows addressed to the viewer and show only active senders with a social username. Decline and unfriend also lock the matching row so that competing transitions respect the current state.
- Verify the database constraints and endpoint permissions, including self requests, anonymous requests, CSRF, GET mutations, forged recipients, inactive or unnamed participants, unknown IDs, and repeated POSTs. Exercise simultaneous same-direction and crossed sends on separate PostgreSQL connections and verify one pending row. Exercise repeated or competing acceptance and verify it becomes visible to both accounts exactly once.

### 4. Derive and render the leaderboard

- Scope the rows to the viewer and accepted friends who are active and have a social username. Deduplicate accounts and pass their IDs to bulk progression logic in `skills.progression`. Group `Completion` by `skill__owner_id` and `DailyCompletion` by `user_skill__user_id` in two queries, then add counts for each account. Share the count-to-progression conversion with the existing `progression_for_user` so thresholds, the level cap, and historical completions from archived selections match the dashboard.
- Sort the rows by level descending and give equal levels the same rank. Show the eligible viewer’s row even when they have no friends.
- Verify level zero, mixed completion sources, the existing level cap, archived selections, ties, and parity with the dashboard after a completion or undo. Verify that they update usernames in search, pending requests, and accepted friends lists. Test exclusion of pending, inactive, and unrelated accounts, and verify that the progression query count stays constant as the number of friends grows.

### 5. Verify the full flow in Chromium

- Use two separate Playwright browser contexts and the existing Django live server tests. Sign in as both accounts, open Social through the dashboard navigation, save usernames through Profile & settings, search, send, accept from the recipient’s incoming list, and verify both leaderboards and status changes after reload.
- Check keyboard access, focus and status feedback, a narrow viewport, and setup and empty states. Verify the progress shown for each friend without exposing that friend’s private data, including their email.
- Run the Django and Chromium suites, migration checks, Ruff, and whitespace checks. The existing PR workflow discovers the new tests through pytest.

After step 2, profile setup and search should work from the dashboard. After step 4, both accounts should see the accepted relationship and correct levels in Social.

## Verification commands

Compose’s development image includes Chromium. Start the local stack and apply migrations before manual verification. Run the concurrency tests against its PostgreSQL instance.

```sh
docker compose up -d --build
docker compose exec web python manage.py migrate
docker compose exec web python manage.py check
docker compose exec web python manage.py makemigrations --check --dry-run
docker compose exec web pytest --cov --cov-branch --cov-fail-under=80 --cov-report=term-missing
docker compose exec web ruff format --check .
docker compose exec web ruff check .
git diff --check
```
