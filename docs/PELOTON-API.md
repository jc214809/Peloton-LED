# Peloton's unofficial API

Peloton publishes no API. Everything here comes from community reverse engineering, and Peloton can change or remove any of it without notice.

Each endpoint below has a **Source** line saying how much to trust it:

- **Board**: this project calls it every day, so it is known to work (as of November 2026). The sample response shows the fields the board reads, plus a few common ones that the note under it names when they matter.
- **Tested**: called once by hand (the date is given), and the sample follows the real response with the values replaced.
- **Spec**: from the community OpenAPI spec and Postman collections, untested here. The sample response follows the spec's schema.
- **Undocumented**: the sources name the endpoint but don't describe its response.

Every ID, name and number in the examples is made up, so the examples are safe to share. Sample responses are trimmed to the useful fields, and real ones have many more.

## Contents

- [Hosts](#hosts)
- [Authentication](#authentication) and [headers](#headers)
- [Setup for the examples](#setup-for-the-examples)
- [Auth (legacy)](#auth-legacy)
- [You and other members](#you-and-other-members)
- [Workouts](#workouts)
- [Classes (rides)](#classes-rides)
- [Instructors](#instructors)
- [Challenges](#challenges)
- [Club Peloton](#club-peloton)
- [GraphQL (tags)](#graphql-tags)
- [Gotchas](#gotchas)
- [Sources](#sources)

## Hosts

| Host | What it is |
|---|---|
| `https://api.onepeloton.com` | The main REST API. Every path below is on this host unless it says otherwise. |
| `https://auth.onepeloton.com` | Auth0 login and token renewal. |
| `https://gql-graphql-gateway.prod.k8s.onepeloton.com/graphql` | The GraphQL gateway (tags). |
| `https://members.onepeloton.com/login` | The web login page that issues the tokens. |
| `https://members-score.onepeloton.com` | Club Peloton's level and points (see [Club Peloton](#club-peloton)). The web app calls it; it isn't in any community spec. |

## Authentication

There are two schemes. Use the first; the second is how the older docs and clients worked.

### Bearer token (current)

Peloton's web app logs in through Auth0 (client ID `WVoJxVDdPoFx4RNewvvg6ch2mZ7bwnsM`, scope includes `offline_access`). After a browser login, the page's localStorage holds an `@@auth0spajs@@::…` entry whose `body` has an `access_token` and a `refresh_token`. `scripts/refresh_cookies.py` does this login with Playwright.

- **Calling the API:** send `Authorization: Bearer <access_token>`. An access token lasts about 48 hours.
- **Refresh tokens work once.** Reusing an old one gets `403 invalid_grant`. Save the new one before doing anything else, and never share a refresh token between two machines.

**Renew an access token** (Source: Board)

```bash
curl -sS -X POST https://auth.onepeloton.com/oauth/token \
  -H "Content-Type: application/json" \
  -d '{"grant_type": "refresh_token",
       "client_id": "WVoJxVDdPoFx4RNewvvg6ch2mZ7bwnsM",
       "refresh_token": "v1.MExampleRefreshToken"}'
```

```json
{
  "access_token": "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.example.signature",
  "refresh_token": "v1.MNewExampleRefreshToken",
  "scope": "openid profile email offline_access",
  "expires_in": 172800,
  "token_type": "Bearer"
}
```

A refresh token that has already been used gets `403` with `{"error": "invalid_grant", "error_description": "Unknown or invalid refresh token."}`.

### Session cookie (legacy)

`POST /auth/login` with `username_or_email` and `password` returned a `session_id`. Later calls sent it as the cookie `peloton_session_id`. Peloton no longer issues these sessions to scripts (the comment in `scripts/refresh_cookies.py` and at least one client project say so). Treat the `/auth/*` endpoints below as historical.

### Headers

| Header | When |
|---|---|
| `Authorization: Bearer <token>` | Every endpoint marked **Token**. |
| `peloton-platform: web` | Every endpoint marked **Platform**. Without it, newer endpoints return less data or none. `overview` leaves out personal records, for example. It is harmless to send on every request, which is what the board does. |
| `Content-Type: application/json` | Every POST or PUT with a body. |
| `User-Agent` | Anything works. The board sends `peloton-led/1.0`. |

What the **Auth** line on each endpoint means:

- **None**: the older docs list this as anonymous. Peloton locked down member data after a 2021 security report, so expect some of these to need a token now.
- **Token**: needs the bearer token (or the legacy cookie).
- **Token + Platform**: also needs `peloton-platform: web`.

## Setup for the examples

The curl examples use a small shell helper so each one stays short. The helper sends the token, the platform header and the JSON content type on every call, which is what the board does too.

```bash
export PELOTON_TOKEN='eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.example.signature'
export PELOTON_USER='0123456789abcdef0123456789abcdef'   # your "id" from /api/me
API=https://api.onepeloton.com

pt() {
  curl -sS -H "Authorization: Bearer $PELOTON_TOKEN" \
       -H "peloton-platform: web" \
       -H "Content-Type: application/json" "$@"
}

pt "$API/api/me" | jq .          # jq is optional; it pretty-prints
```

The same thing in Python:

```python
import requests

session = requests.Session()
session.headers.update({
    "Authorization": f"Bearer {token}",
    "peloton-platform": "web",
    "User-Agent": "my-peloton-script/1.0",
})
me = session.get("https://api.onepeloton.com/api/me", timeout=15).json()
workouts = session.get(
    f"https://api.onepeloton.com/api/user/{me['id']}/workouts",
    params={"joins": "ride,ride.instructor", "limit": 20, "page": 0},
    timeout=20,
).json()
```

Example IDs used below:

| Name | Example value |
|---|---|
| User ID | `0123456789abcdef0123456789abcdef` |
| Workout ID | `aaaa1111bbbb2222cccc3333dddd4444` |
| Ride (class) ID | `bbbb2222cccc3333dddd4444eeee5555` |
| Instructor ID | `cccc3333dddd4444eeee5555ffff6666` |
| Challenge ID | `dddd4444eeee5555ffff6666aaaa7777` |
| Scheduled class (peloton) ID | `eeee5555ffff6666aaaa7777bbbb8888` |

Times are Unix seconds unless they say otherwise.

---

## Auth (legacy)

### `POST /auth/login`

Logs in with a username or email and a password, and returns a session. Peloton no longer issues these sessions to scripts; use the bearer token instead.

**Auth:** None · **Source:** Spec

```bash
curl -sS -X POST "$API/auth/login" -H "Content-Type: application/json" \
  -d '{"username_or_email": "rider@example.com", "password": "example-password", "with_pubsub": false}'
```

```json
{
  "session_id": "exampleSessionId123",
  "user_id": "0123456789abcdef0123456789abcdef",
  "user_data": {
    "id": "0123456789abcdef0123456789abcdef",
    "username": "RiderOne",
    "total_workouts": 412,
    "is_profile_private": false
  }
}
```

### `POST /auth/logout`

Ends a session.

**Auth:** Token · **Source:** Undocumented

```bash
pt -X POST "$API/auth/logout" -d '{"session_id": "exampleSessionId123"}'
```

### `GET /auth/check_session`

Says whether the session is still valid and returns the profile.

**Auth:** Token · **Source:** Spec (the response is an object with the session and the profile)

```bash
pt "$API/auth/check_session"
```

---

## You and other members

### `GET /api/me`

Your own account. Start here to get your user ID (`id`).

**Auth:** Token + Platform · **Source:** Board · **Params:** `is_onboarded` (optional)

```bash
pt "$API/api/me"
```

```json
{
  "id": "0123456789abcdef0123456789abcdef",
  "username": "RiderOne",
  "image_url": "https://example.com/profile.png",
  "location": "Columbus, OH",
  "total_workouts": 412,
  "total_followers": 38,
  "total_following": 41,
  "created_at": 1577836800,
  "last_workout_at": 1763042400,
  "is_profile_private": false,
  "workout_counts": [
    {"name": "Cycling", "slug": "cycling", "count": 251},
    {"name": "Strength", "slug": "strength", "count": 97},
    {"name": "Tread Bootcamp", "slug": "bootcamp", "count": 12}
  ],
  "cycling_ftp": 210,
  "default_max_heart_rate": 178,
  "badge_level": 8,
  "badge_url": "https://example.com/badge_8_2_1.png",
  "no_mask_badge_url": "https://example.com/no_mask_badge_8_1_1.png"
}
```

- **`badge_level`** is the Club Peloton level as a number (tested 2026-11-14): 0 (Bronze I) to 10 (Legend), in the order Bronze I-III, Silver I-III, Gold I-III, Champion, Legend. It has no points; those come from [members-score](#get-v2useruser_idscore-on-members-score).

### `GET /api/user/{user_id or username}`

Any member's public profile. Your own token returns more fields.

**Auth:** None (more with Token) · **Source:** Spec · **Params:** `is_onboarded` (optional)

```bash
pt "$API/api/user/RiderTwo"
```

```json
{
  "id": "1123456789abcdef0123456789abcdef",
  "username": "RiderTwo",
  "image_url": "https://example.com/profile2.png",
  "location": "Columbus, OH",
  "is_profile_private": false,
  "total_workouts": 389,
  "total_followers": 52,
  "total_following": 47,
  "authed_user_follows": true,
  "relationship": {"me_to_user": "following", "user_to_me": "following"}
}
```

### `PUT /api/user/{user_id}`

Updates your profile.

**Auth:** Token · **Source:** Undocumented (Postman collection only) · **Body:** the profile fields to change

```bash
pt -X PUT "$API/api/user/$PELOTON_USER" -d '{"location": "Columbus, OH"}'
```

### `GET /api/user/{user_id}/overview`

Your personal records per discipline, workout counts, streaks and achievement totals. Without the platform header, `personal_records` is missing.

**Auth:** Token + Platform · **Source:** Board · **Params:** `version=1`

```bash
pt "$API/api/user/$PELOTON_USER/overview?version=1"
```

```json
{
  "id": "0123456789abcdef0123456789abcdef",
  "workout_counts": {
    "total_workouts": 412,
    "workouts": [
      {"name": "Cycling", "slug": "cycling", "count": 251},
      {"name": "Strength", "slug": "strength", "count": 97}
    ]
  },
  "first_party_or_partner_3p_workout_counts": {
    "total_workouts": 405,
    "workouts": [
      {"name": "Cycling", "slug": "cycling", "count": 251},
      {"name": "Strength", "slug": "strength", "count": 97}
    ]
  },
  "user_has_imported_non_partner_3p_workout": true,
  "personal_records": [
    {
      "name": "Cycling",
      "slug": "cycling",
      "records": [
        {"name": "20 min", "slug": "20_min", "value": 245, "raw_value": 245.1,
         "unit": "kj", "unit_slug": "kj",
         "workout_id": "aaaa1111bbbb2222cccc3333dddd4444", "workout_date": "2026-10-04T12:00:00"},
        {"name": "30 min", "slug": "30_min", "value": 352, "raw_value": 351.8,
         "unit": "kj", "unit_slug": "kj",
         "workout_id": "aaaa1111bbbb2222cccc3333dddd5555", "workout_date": "2026-09-12T12:00:00"}
      ]
    }
  ],
  "streaks": {
    "current_weekly": 14,
    "best_weekly": 52,
    "current_daily": 3,
    "start_date_of_current_daily": 1762819200
  },
  "achievements": [
    {"id": "f0f0f0f0f0f0f0f0f0f0f0f0f0f0f0f0", "name": "Best Output", "slug": "best_output",
     "image_url": "https://example.com/badge.png", "description": "Personal best output in a workout."}
  ]
}
```

- **Best Times** (tested 2026-11-22): `personal_records` also has a group `{"name": "Best Times", "slug": "running_metric_splits"}`, the Tread's distance records. Each record's `value` is a display string and `raw_value` is seconds: `{"name": "DISTANCE_1K", "slug": "1K", "value": "10:33", "raw_value": 633.0, "unit": "time", "unit_slug": "time", "workout_id": "...", "workout_date": "2026-11-22T20:28:41Z"}`, then `DISTANCE_1_MILE` (slug `1 Mile`). Only distances you've run appear. The rowing times are not in `overview`; see [`personal_records`](#get-apiuseruser_idpersonal_records), which the board reads instead.
- **Two sets of counts** (tested 2026-12-10): `workout_counts` is the app's Overall section (every workout, same as `/api/me`'s); `first_party_or_partner_3p_workout_counts`, same shape, is its Peloton section: Peloton plus partner apps, leaving out imports from non-partner apps (watch-synced walks). Peloton's milestone badges use the second. `user_has_imported_non_partner_3p_workout` says whether the two can differ. Each list is in its own order (by count). The board's `workout_counts` setting picks one.
- **Only the current record.** Nothing here (or anywhere else tried) says what a new record replaced, so keep the old one yourself if you want the gain.

### `GET /api/user/{user_id}/personal_records`

Just the `personal_records` list from `overview`, plus the rowing Best Times that `overview` leaves out. About 6 KB, against `overview`'s 136 KB.

**Auth:** Token + Platform · **Source:** Board (since 2026-11-22: the board's records and Best Times come from here, with `overview`'s list as the fallback) · **Params:** none that change it (`discipline=running` returned the same list)

```bash
pt "$API/api/user/$PELOTON_USER/personal_records"
```

```json
{
  "personal_records": [
    {"name": "Running", "slug": "running", "first_workout_date": "2026-11-22T15:28:40", "reset_date": null,
     "records": [{"name": "20 min", "slug": "1200", "value": 180, "raw_value": 180334.6, "unit": "kj",
                  "unit_slug": "kj", "workout_id": "aaaa1111bbbb2222cccc3333dddd4444", "workout_date": "2026-11-22T15:28:40"}]},
    {"name": "Best Times", "slug": "running_metric_splits", "reset_date": null,
     "records": [{"name": "DISTANCE_1K", "slug": "1K", "value": "10:33", "raw_value": 633.0, "unit": "time",
                  "unit_slug": "time", "workout_id": "aaaa1111bbbb2222cccc3333dddd4444", "workout_date": "2026-11-22T20:28:41Z"}]},
    {"name": "Best Rowing Times", "slug": "rowing_metric_splits", "reset_date": null,
     "records": [{"name": "DISTANCE_500M", "slug": "500M", "value": "1:41", "raw_value": 101.0, "unit": "time",
                  "unit_slug": "time", "workout_id": "aaaa1111bbbb2222cccc3333dddd5555", "workout_date": "2026-01-05T23:25:47Z"}]}
  ]
}
```

- Rowing Best Times seen: `DISTANCE_500M`, `DISTANCE_1K`, `DISTANCE_2K`, `DISTANCE_5K` (slugs `500M`, `1K`, `2K`, `5K`). Running ones past 1 mile weren't seen yet; by the same pattern expect `DISTANCE_5K` with slug `5K`.
- A length or distance with no record has `value` and `raw_value` `-1` and no `workout_id`.

### `GET /api/user/{user_id}/calendar`

The days you worked out, grouped by month.

**Auth:** Token · **Source:** Undocumented (the spec calls it "active days by month" but gives no shape)

```bash
pt "$API/api/user/$PELOTON_USER/calendar"
```

### `GET /api/user/{user_id}/settings`

Your account settings: units, privacy, captions and connected services.

**Auth:** Token + Platform · **Source:** Spec

```bash
pt "$API/api/user/$PELOTON_USER/settings"
```

```json
{
  "distance_unit": "imperial",
  "weight_unit": "lb",
  "height_unit": "in",
  "block_explicit": false,
  "auto_post_workout_to_strava": false,
  "auto_post_workout_to_fitbit": false,
  "privacy": {
    "is_profile_private": false,
    "age": false,
    "weight": false,
    "workout_maps_private": true
  },
  "closed_captions": {"enabled": false}
}
```

### `PUT /api/user/{user_id}/settings`

Changes your settings.

**Auth:** Token · **Source:** Undocumented (Postman collection only) · **Body:** the settings to change

```bash
pt -X PUT "$API/api/user/$PELOTON_USER/settings" -d '{"block_explicit": true}'
```

### `GET /api/user/{user_id}/achievements`

Every badge, with how many times you've earned each.

**Auth:** Token + Platform · **Source:** Spec (the badges follow its `AchievementTemplate` schema; the grouping around them is not described)

```bash
pt "$API/api/user/$PELOTON_USER/achievements"
```

Each badge looks like this:

```json
{
  "id": "f0f0f0f0f0f0f0f0f0f0f0f0f0f0f0f0",
  "name": "Best Output",
  "slug": "best_output",
  "image_url": "https://example.com/badge.png",
  "description": "Personal best output in a workout."
}
```

### `GET /api/user/{user_id}/followers`

People who follow you.

**Auth:** Token · **Source:** Spec · **Params:** `page`, `limit`

```bash
pt "$API/api/user/$PELOTON_USER/followers?limit=20&page=0"
```

```json
{
  "data": [
    {"id": "1123456789abcdef0123456789abcdef", "username": "RiderTwo",
     "location": "Columbus, OH", "total_workouts": 389, "authed_user_follows": true,
     "relationship": {"me_to_user": "following", "user_to_me": "following"}}
  ],
  "limit": 20, "page": 0, "total": 38, "count": 20, "page_count": 2,
  "show_previous": false, "show_next": true
}
```

### `GET /api/user/{user_id}/following`

People you follow. The response looks like `followers`.

**Auth:** Token · **Source:** Spec · **Params:** `joins`, `page`, `limit`

```bash
pt "$API/api/user/$PELOTON_USER/following?limit=20&page=0"
```

### `GET /api/user/{user_id}/facebook_friends`

Facebook friends who are also members.

**Auth:** Token + Platform · **Source:** Spec (a list of profiles, like `followers`)

```bash
pt "$API/api/user/$PELOTON_USER/facebook_friends"
```

### `GET /api/user/search`

Finds members by name. The response is a list of profiles, like `followers`.

**Auth:** Token + Platform · **Source:** Spec · **Params:** `user_query`, `limit` (default 40)

```bash
pt "$API/api/user/search?user_query=RiderTwo&limit=40"
```

### `POST /api/user/change_relationship`

Follows or unfollows a member.

**Auth:** Token + Platform · **Source:** Spec · **Body:** `action` (`follow` or `unfollow`), `user_id`

```bash
pt -X POST "$API/api/user/change_relationship" \
  -d '{"action": "follow", "user_id": "1123456789abcdef0123456789abcdef"}'
```

```json
{"me_to_user": "following", "user_to_me": "none"}
```

`me_to_user` is `follow_pending` when the other profile is private.

### `GET /api/user/{user_id}/image_upload_url`

Gets a URL for a new profile photo. PUT the image to `upload_url`; it then shows at `new_image_url`.

**Auth:** Token · **Source:** Spec

```bash
pt "$API/api/user/$PELOTON_USER/image_upload_url"
```

```json
{
  "upload_url": "https://example-bucket.s3.amazonaws.com/upload?signature=example",
  "new_image_url": "https://example.com/new-profile.png"
}
```

### `GET /api/user/{user_id}/referral_history`

Your referrals and your referral coupon code.

**Auth:** Token + Platform · **Source:** Undocumented

```bash
pt "$API/api/user/$PELOTON_USER/referral_history"
```

### `GET /api/v2/user/subscriptions`

Your memberships: type, status and renewal date.

**Auth:** Token + Platform · **Source:** Undocumented

```bash
pt "$API/api/v2/user/subscriptions"
```

### `GET /api/user/{user_id}/subscription/{subscription_id}/subscription_transactions`

Billing history for one membership. Get the subscription ID from `/api/v2/user/subscriptions`.

**Auth:** Token · **Source:** Undocumented · **Params:** `joins=transaction`, `limit=12`

```bash
pt "$API/api/user/$PELOTON_USER/subscription/SUBSCRIPTION_ID/subscription_transactions?joins=transaction&limit=12"
```

---

## Workouts

A *workout* is one time you did a class (or a Just Ride or Just Run). A *ride* is the class itself, which is shared by everyone who took it.

### `GET /api/user/{user_id}/workouts`

Your workout history, newest first, one page at a time.

**Auth:** Token · **Source:** Board

**Params:**

- `limit` and `page` (from 0)
- `sort_by=-created`
- `joins=ride,ride.instructor`, which adds the class and instructor to each row
- `ride_id`, which returns only that class
- `from` and `to`, an ISO 8601 UTC date range

```bash
pt "$API/api/user/$PELOTON_USER/workouts?joins=ride,ride.instructor&limit=20&page=0&sort_by=-created"

# Everything in October 2026
pt "$API/api/user/$PELOTON_USER/workouts?from=2026-10-01T00:00:00Z&to=2026-11-01T00:00:00Z&joins=ride"
```

```json
{
  "data": [
    {
      "id": "aaaa1111bbbb2222cccc3333dddd4444",
      "created_at": 1763042400,
      "start_time": 1763042402,
      "end_time": 1763044202,
      "status": "COMPLETE",
      "fitness_discipline": "cycling",
      "metrics_type": "cycling",
      "workout_type": "class",
      "device_type": "home_bike_v1",
      "total_work": 352214.5,
      "is_total_work_personal_record": true,
      "has_leaderboard_metrics": true,
      "timezone": "America/New_York",
      "ride": {
        "id": "bbbb2222cccc3333dddd4444eeee5555",
        "title": "30 min Pop Ride",
        "duration": 1800,
        "fitness_discipline": "cycling",
        "instructor": {"id": "cccc3333dddd4444eeee5555ffff6666", "name": "Coach Example"}
      }
    }
  ],
  "limit": 20, "page": 0, "total": 412, "count": 20, "page_count": 21,
  "show_previous": false, "show_next": true, "sort_by": "-created_at,-pk"
}
```

`total_work` is in joules, so this ride was 352 kJ. Keep paging until `show_next` is `false`.

### `GET /api/user/{user_id}/workout_history_csv`

Your whole history as a CSV, the same file as the website's download button.

**Auth:** Token · **Source:** Undocumented (Postman collection only) · **Params:** `timezone`

```bash
pt "$API/api/user/$PELOTON_USER/workout_history_csv?timezone=America/New_York" -o workouts.csv
```

### `GET /api/workout/{workout_id}`

One workout in full. It has the fields of a list row plus leaderboard rank and the number of riders on the leaderboard. A strength class with the movement tracker also has `movement_tracker_data`.

**Auth:** Token · **Source:** Board · **Params:** `joins=ride,ride.instructor`

```bash
pt "$API/api/workout/aaaa1111bbbb2222cccc3333dddd4444?joins=ride,ride.instructor"
```

```json
{
  "id": "aaaa1111bbbb2222cccc3333dddd4444",
  "status": "COMPLETE",
  "fitness_discipline": "strength",
  "start_time": 1763042402,
  "end_time": 1763044202,
  "leaderboard_rank": 1204,
  "total_leaderboard_users": 9876,
  "ride": {"id": "bbbb2222cccc3333dddd4444eeee5555", "title": "30 min Full Body Strength"},
  "movement_tracker_tier": "gold",
  "movement_tracker_data": {
    "completed_movements_summary_data": {
      "total_repetitions": 214,
      "total_volume": 4280,
      "weight_unit": "lb",
      "num_movements": 9,
      "num_targets_reached": 7,
      "completion_percentage": 88,
      "longest_streak": 5,
      "repetition_summary_data": [
        {"movement_id": "m1", "movement_name": "Bent Over Row", "tracking_type": "rep_based",
         "offset": 300, "length": 45, "completed_number": 12, "target_number": 12,
         "is_target_reached": true, "is_hold": false, "total_volume": 360,
         "weight": [{"weight_category": "medium", "weight_data": {"weight_value": 30}}]}
      ],
      "movement_aggregate_data": [
        {"movement_name": "Bent Over Row", "tags": ["most_volume"],
         "stats": [{"slug": "total_reps", "completed_number": 36},
                   {"slug": "total_volume", "completed_number": 1080}]}
      ],
      "weight_info_summary_data": {
        "medium_weights": [{"weight_value": 30, "weight_unit": "lb"}]
      }
    }
  }
}
```

### `GET /api/workout/{workout_id}/achievements`

The badges one workout earned, with each badge's template. The workout detail's `achievement_templates` has the same templates without the wrapper.

**Auth:** Token · **Source:** Tested (2026-11-22)

```bash
pt "$API/api/workout/aaaa1111bbbb2222cccc3333dddd4444/achievements"
```

```json
{
  "data": [
    {"id": "f1f1f1f1f1f1f1f1f1f1f1f1f1f1f1f1", "workout_id": "aaaa1111bbbb2222cccc3333dddd4444",
     "template": {"name": "1K", "slug": "best_running_distance_1k",
                  "description": "Awarded for breaking your 1K personal record on the Tread."}}
  ],
  "count": 1, "total": 1, "page": 0, "page_count": 1, "show_next": false
}
```

Record badges seen: `best_output`, `best_running_distance_1k`, `best_running_distance_1_mile`. They say a record was broken, not by how much. Your own badge list (`/api/user/{id}/achievements`) has milestones, streaks, challenges and form tiers, but not these.

### `GET /api/workout/{workout_id}/performance_graph`

The second-by-second metrics of a workout: output, cadence, resistance, speed and heart rate, sampled every `every_n` seconds. It also has the totals, averages, maximums, heart-rate zones, Strive Score, the class's segments and the instructor's target ranges.

**Auth:** Token · **Source:** Board · **Params:** `every_n` (1 = every second; the board uses 5)

```bash
pt "$API/api/workout/aaaa1111bbbb2222cccc3333dddd4444/performance_graph?every_n=5"
```

```json
{
  "duration": 1800,
  "seconds_since_pedaling_start": [0, 5, 10, 15],
  "summaries": [
    {"display_name": "Total Output", "slug": "total_output", "value": 352, "display_unit": "kj"},
    {"display_name": "Distance", "slug": "distance", "value": 10.4, "display_unit": "mi"},
    {"display_name": "Calories", "slug": "calories", "value": 410, "display_unit": "kcal"}
  ],
  "metrics": [
    {"display_name": "Output", "slug": "output", "display_unit": "watts",
     "values": [120, 165, 190, 210], "average_value": 196, "max_value": 402},
    {"display_name": "Cadence", "slug": "cadence", "display_unit": "rpm",
     "values": [78, 84, 88, 90], "average_value": 86, "max_value": 112},
    {"display_name": "Resistance", "slug": "resistance", "display_unit": "%",
     "values": [35, 40, 42, 45], "average_value": 42, "max_value": 60},
    {"display_name": "Heart Rate", "slug": "heart_rate", "display_unit": "bpm",
     "values": [102, 118, 131, 140], "average_value": 142, "max_value": 171,
     "zones": [
       {"display_name": "Zone 1", "slug": "zone1", "duration": 120},
       {"display_name": "Zone 2", "slug": "zone2", "duration": 540},
       {"display_name": "Zone 3", "slug": "zone3", "duration": 780},
       {"display_name": "Zone 4", "slug": "zone4", "duration": 300},
       {"display_name": "Zone 5", "slug": "zone5", "duration": 60}
     ]}
  ],
  "effort_zones": {
    "total_effort_points": 48.2,
    "heart_rate_zone_durations": {
      "heart_rate_z1_duration": 120, "heart_rate_z2_duration": 540,
      "heart_rate_z3_duration": 780, "heart_rate_z4_duration": 300,
      "heart_rate_z5_duration": 60
    }
  },
  "segment_list": [
    {"name": "Warm Up", "icon_slug": "warmup", "start_time_offset": 0, "length": 300},
    {"name": "Cycling", "icon_slug": "cycling", "start_time_offset": 300, "length": 1320},
    {"name": "Cool Down", "icon_slug": "cooldown", "start_time_offset": 1620, "length": 180}
  ],
  "target_performance_metrics": {
    "target_graph_metrics": [
      {"type": "cadence", "graph_data": {"lower": [80, 80, 90, 90], "upper": [90, 90, 100, 100]}},
      {"type": "resistance", "graph_data": {"lower": [30, 30, 40, 40], "upper": [40, 40, 50, 50]}}
    ]
  }
}
```

Equipment decides which metrics are present. A strength class has heart rate only, and a treadmill has speed and incline in place of cadence and resistance (see `docs/DATA-POINTS.md`).

### `DELETE /api/workout/{workout_id}`

Deletes a workout from your history. **This cannot be undone.**

**Auth:** Token · **Source:** Undocumented (Postman collection only)

```bash
pt -X DELETE "$API/api/workout/aaaa1111bbbb2222cccc3333dddd4444"
```

---

## Classes (rides)

### `GET /api/ride/{ride_id}`

One class: title, instructor, length, difficulty and air date.

**Auth:** Token · **Source:** Spec (the same `ride` object that `details` returns below)

```bash
pt "$API/api/ride/bbbb2222cccc3333dddd4444eeee5555"
```

### `GET /api/ride/{ride_id}/details`

The class plus its segments (warm-up, intervals and cool-down), target metrics and playlist.

**Auth:** Token + Platform · **Source:** Board · **Params:** `stream_source=multichannel` (optional; adds stream info)

```bash
pt "$API/api/ride/bbbb2222cccc3333dddd4444eeee5555/details"
```

```json
{
  "ride": {
    "id": "bbbb2222cccc3333dddd4444eeee5555",
    "title": "30 min Pop Ride",
    "description": "An upbeat ride to your favorite pop hits.",
    "fitness_discipline": "cycling",
    "fitness_discipline_display_name": "Cycling",
    "duration": 1800,
    "length": 1890,
    "instructor_id": "cccc3333dddd4444eeee5555ffff6666",
    "original_air_time": 1761998400,
    "difficulty_rating_avg": 7.8,
    "overall_rating_avg": 0.99,
    "total_workouts": 15234,
    "has_pedaling_metrics": true,
    "is_explicit": false,
    "image_url": "https://example.com/class.jpg"
  },
  "segments": {
    "segment_list": [
      {"name": "Warm Up", "icon_slug": "warmup", "start_time_offset": 0, "length": 300},
      {"name": "Cycling", "icon_slug": "cycling", "start_time_offset": 300, "length": 1320},
      {"name": "Cool Down", "icon_slug": "cooldown", "start_time_offset": 1620, "length": 180}
    ]
  },
  "target_metrics_data": {
    "target_metrics": [
      {"offsets": {"start": 300, "end": 360},
       "metrics": [{"name": "cadence", "lower": 80, "upper": 90},
                   {"name": "resistance", "lower": 30, "upper": 40}]}
    ]
  },
  "playlist": {
    "songs": [{"title": "Example Song", "artists": [{"artist_name": "Example Artist"}]}]
  }
}
```

The board uses the `ride` object and the segments. The `target_metrics_data` and `playlist` shapes come from community clients and haven't been checked here.

### Class captions (shoutouts): `POST /api/ride/{ride_id}/stream`

No field anywhere says who an instructor called out, but a class's closed captions do. They write a leaderboard name as an `@handle`, for example `@someone, holy hip-hop, 50 bootcamps, y'all. Congrats on that first official milestone.` (Jen's live Bootcamp with Jess Sims, 2026-12-22, at 18:32). The captions sit with the class's video, behind the same steps the web player uses. These came from the members.onepeloton.com bundle and were tried once, on 2026-12-22, all answering 200.

**Auth:** Token · **Source:** Tested (2026-12-22); on the board since ROADMAP 38 (`peloton/dashboard_shoutouts.py`, `docs/dev/DATA.md`)

1. `GET /api/ride/{ride_id}/details`: the `ride` has `has_closed_captions`, `captions` (`["de-DE", "en-US", "es-ES"]`) and `vod_stream_url` (`https://amd-vod.akamaized.net/classes/<discipline>/<MM-YYYY>/<ride_id>/1/master.m3u8?...`). A live class has `vod_stream_url: null` until its replay posts, a few hours later. Fetching `vod_stream_url` as it stands answers `403 Access Denied` from Akamai.
2. `POST /api/ride/{ride_id}/stream?content_type=video` with body `{}` answers `{stream_history_id, stream_subscription_id, stream_subscription_id_type, url}`. `url` is the master manifest, signed for a few hours. This opens a stream, which counts toward the account's stream limit (`errorCode` 3032 `StreamLimitReached`; 3030 `MembershipMismatch`, 3031 `NoActiveSubscription` and 3038 `ClubPelotonRestricted` are the other errors the player handles). The player calls `POST /api/stream_history/{id}/heartbeat` every 30 s while playing.
3. `GET` the `url`: the manifest lists the captions as `#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",LANGUAGE="eng",NAME="English",...,URI="hdntl=exp=...~hmac=.../master_en.m3u8"`, plus `es` and `de`. The `URI` is relative to the manifest and carries its own token.
4. `GET` that playlist, then each segment it lists: one WebVTT file for the whole class (about 57 KB for 45 minutes), cues like `00:18:32.152 --> 00:18:37.452`.
5. `DELETE /api/stream_history/{stream_history_id}` closes the stream.

- **It doesn't start a workout.** The web player separately calls `POST /api/v2/workout` (`pelotonId`, `rideId`, `deviceType`, ...) to start one; never call that.
- **Only a class taken live holds your shoutout.** An on-demand replay holds the names of the people who were live.
- **Not every name is a handle.** Only one shoutout in five had the name as an `@handle`; the rest spell out what the instructor said, sometimes garbled, so the board's match is loose (`docs/dev/DATA.md`, Shoutouts). Some are a first name and city alone ("Becca Boo in Palm Harbor, Florida"), which nothing matches.
- **The caption files need no token.** The manifest, playlist and WebVTT URLs carry their own signature (`hdntl=exp=...~hmac=...`); fetched with no `Authorization` header and no cookies they answer 200 (checked 2026-12-22), so the board never sends the Peloton token to the video host.
- **`POST /api/subscription/stream`** is also in the bundle (the client marks it auth-only), but the player plays classes through the ride call above.

### `GET /api/ride/{ride_id}/recent_following_workouts`

Recent workouts of this class by people you follow.

**Auth:** Token + Platform · **Source:** Undocumented · **Params:** `joins=user`, `limit`, `page`, `sort_by`

```bash
pt "$API/api/ride/bbbb2222cccc3333dddd4444eeee5555/recent_following_workouts?joins=user&limit=50"
```

### `GET /api/ride/metadata_mappings`

Lookup tables for class types, disciplines, equipment and difficulty levels. Use them to turn IDs like `ride_type_id` into names.

**Auth:** Token + Platform (listed as None in older docs) · **Source:** Undocumented

```bash
pt "$API/api/ride/metadata_mappings"
```

### `GET /api/ride/filters`

The filter options the class library shows: durations, class types, instructors, music and bookmarks.

**Auth:** Token + Platform · **Source:** Spec · **Params:** `library_type`, `browse_category`, `include_icon_images`

```bash
pt "$API/api/ride/filters?library_type=on_demand&browse_category=cycling&include_icon_images=true"
```

One filter looks like this:

```json
{
  "name": "is_favorite_ride",
  "display_name": "Bookmarked",
  "type": "toggle",
  "user_specific": true,
  "values": [{"value": "true", "display_name": "Bookmarked"}]
}
```

### `GET /api/v2/ride/archived`

The on-demand class library, searchable and paged.

**Auth:** Token + Platform · **Source:** Spec

**Params:**

- `browse_category`: `cycling`, `running`, `strength`, `yoga`, `meditation`, `stretching`, `bootcamp`, `walking`, `cardio` or `outdoor`
- `content_format`, `instructor_id`, `is_favorite_ride`
- `sort_by` (`original_air_time`, for example) and `desc`
- `limit` and `page`

```bash
# Your 20 newest bookmarked cycling classes
pt "$API/api/v2/ride/archived?browse_category=cycling&is_favorite_ride=true&sort_by=original_air_time&desc=true&limit=20&page=0"
```

```json
{
  "data": [
    {"id": "bbbb2222cccc3333dddd4444eeee5555", "title": "30 min Pop Ride",
     "duration": 1800, "instructor_id": "cccc3333dddd4444eeee5555ffff6666",
     "fitness_discipline": "cycling", "original_air_time": 1761998400,
     "difficulty_rating_avg": 7.8}
  ],
  "instructors": [{"id": "cccc3333dddd4444eeee5555ffff6666", "name": "Coach Example"}],
  "class_types": [{"id": "f1f1f1f1f1f1f1f1f1f1f1f1f1f1f1f1", "name": "Music"}],
  "page": 0, "page_count": 120, "limit": 20, "total": 2400, "show_next": true
}
```

### `GET /api/v3/ride/live`

The live and encore schedule.

**Auth:** Token + Platform · **Source:** Undocumented

**Params:**

- `start` and `end` (Unix seconds)
- `browse_category`, `content_provider=studio`, `limit`
- `exclude_complete`, `exclude_live_in_studio_only`, `ignore_class_language_preferences`

```bash
start=$(date +%s); end=$((start + 7*24*3600))
pt "$API/api/v3/ride/live?start=$start&end=$end&content_provider=studio&exclude_complete=true&exclude_live_in_studio_only=true"
```

### `GET /api/browse_categories`

The library's top-level categories.

**Auth:** None · **Source:** Undocumented (the spec has an example, but it is not reproduced here)

```bash
pt "$API/api/browse_categories?library_type=on_demand"
```

### `POST /api/favorites/create`

Bookmarks a class. An empty response means it worked.

**Auth:** Token + Platform · **Source:** Spec · **Body:** `ride_id`

```bash
pt -X POST "$API/api/favorites/create" -d '{"ride_id": "bbbb2222cccc3333dddd4444eeee5555"}'
```

### `POST /api/favorites/delete`

Removes a bookmark.

**Auth:** Token · **Source:** Undocumented (Postman collection only) · **Body:** `ride_id`

```bash
pt -X POST "$API/api/favorites/delete" -d '{"ride_id": "bbbb2222cccc3333dddd4444eeee5555"}'
```

### `POST /api/reservation`

Signs you up for a live or encore class. `peloton_id` is the scheduled class's ID from `/api/v3/ride/live`, not the ride ID.

**Auth:** Token + Platform · **Source:** Spec · **Body:** `user_id`, `peloton_id`, `location`

```bash
pt -X POST "$API/api/reservation" \
  -d '{"user_id": "0123456789abcdef0123456789abcdef", "peloton_id": "eeee5555ffff6666aaaa7777bbbb8888", "location": "home"}'
```

```json
{
  "id": "eeee5555ffff6666aaaa7777bbbb8888",
  "peloton_id": "eeee5555ffff6666aaaa7777bbbb8888",
  "user_id": "0123456789abcdef0123456789abcdef",
  "join_token": "exampleJoinToken"
}
```

The `location` value is a guess: the sources name the field but not its values.

### `DELETE /api/reservation/{reservation_id}`

Cancels a reservation.

**Auth:** Token + Platform · **Source:** Spec

```bash
pt -X DELETE "$API/api/reservation/eeee5555ffff6666aaaa7777bbbb8888"
```

```json
{"deleted": true}
```

### `GET /api/user/{user_id}/reservations`

The live and encore classes you booked. Each row is only the booking's IDs: `id` and `peloton_id` are the same scheduled-class ID, so ask `/api/peloton/{peloton_id}` for the class. The board's next-class page asks for this on every refresh.

**Auth:** Token + Platform · **Source:** Tested (2026-11-14, with two live classes booked) · **Size:** 140 bytes with no bookings, 420 with two

```bash
pt "$API/api/user/$PELOTON_USER/reservations"
```

```json
{
  "data": [
    {"id": "eeee5555ffff6666aaaa7777bbbb8888", "user_id": "0123456789abcdef0123456789abcdef",
     "peloton_id": "eeee5555ffff6666aaaa7777bbbb8888"}
  ],
  "total": 1,
  "show_next": false
}
```

- Sorted by `id`, not by start time: sort by the classes' `scheduled_start_time` yourself.
- Still to see: whether a class leaves this list once it starts or ends. The board stops showing a class 10 minutes after its start either way.

### `GET /api/peloton/{peloton_id}`

One scheduled class (live or encore): when it starts, whether it is upcoming, live or over, and, with `joins`, the class and its instructor.

**Auth:** Token + Platform · **Source:** Tested (2026-11-14) · **Params:** `joins=ride,ride.instructor` · **Size:** about 7.7 KB with `joins`, 741 bytes without (then only `ride_id`)

```bash
pt "$API/api/peloton/eeee5555ffff6666aaaa7777bbbb8888?joins=ride,ride.instructor"
```

```json
{
  "id": "eeee5555ffff6666aaaa7777bbbb8888",
  "scheduled_start_time": 1794841200,
  "status": "PRE_START",
  "is_live": true,
  "is_encore": false,
  "start_time": null,
  "countdown": null,
  "total_home_reservations": 812,
  "ride_id": "bbbb2222cccc3333dddd4444eeee5555",
  "ride": {
    "id": "bbbb2222cccc3333dddd4444eeee5555",
    "title": "20 min Pop Ride",
    "fitness_discipline": "cycling",
    "duration": 1200,
    "instructor": {"id": "cccc3333dddd4444eeee5555ffff6666", "name": "Coach Example"}
  }
}
```

- `start_time` and `countdown` are `null` before the start.
- `fitness_discipline` is Peloton's class key: Tread Bootcamp is `circuit`, rowing `caesar`.
- Titles run to 32 characters (`Countdown to TB Full Body: W3 D4`).
- Not seen yet: an encore booking's flags (the board takes `is_encore: true` as ENCORE before `is_live`).
- For finding bookings, prefer `reservations` over `/api/v3/ride/live`: each scheduled class there has `authed_user_reservation_id`, but one day's schedule is about 340 KB (80% joined `instructors`, `rides`, `ride_types`, `class_types`), it stops at 100 classes and ignores filters such as `is_reserved`.

---

## Instructors

### `GET /api/instructor`

Every instructor, with bio, photo and disciplines.

**Auth:** None · **Source:** Undocumented. The spec's instructor schema is a copy of its member-profile schema, so the fields below are typical but not verified. · **Params:** `page` (from 0), `limit`

```bash
pt "$API/api/instructor?limit=100&page=0"
```

```json
{
  "data": [
    {"id": "cccc3333dddd4444eeee5555ffff6666", "name": "Coach Example",
     "first_name": "Coach", "last_name": "Example",
     "bio": "Example bio.", "image_url": "https://example.com/coach.jpg",
     "fitness_disciplines": ["cycling", "strength"]}
  ],
  "page": 0, "page_count": 1, "limit": 100, "total": 52
}
```

### `GET /api/instructor/{instructor_id}`

One instructor. The response is one entry from the list above.

**Auth:** None · **Source:** Undocumented

```bash
pt "$API/api/instructor/cccc3333dddd4444eeee5555ffff6666"
```

---

## Challenges

### `GET /api/user/{user_id}/challenges/current`

Challenges running now, each with your progress, your current tier, the next tier and how far you have to go. Each value comes formatted for display (`"5,503"`, `"min"`) as well as raw.

**Auth:** Token + Platform · **Source:** Tested (2026-11-14) · **Params:** `has_joined=true` (only the challenges you joined) or `false` (every running challenge, joined or not)

```bash
pt "$API/api/user/$PELOTON_USER/challenges/current?has_joined=true"
```

```json
{
  "challenges": [
    {
      "challenge_summary": {
        "id": "dddd4444eeee5555ffff6666aaaa7777",
        "title": "The Annual 2026",
        "description": "Put in the time and make every minute count",
        "type": "metric",
        "challenge_type": "individual",
        "challenge_audience_type": "global",
        "status": "current",
        "start_time": 1767225600,
        "end_time": 1798761599,
        "fitness_disciplines": null,
        "symbol_image_url": "https://example.com/symbol.png",
        "background_image_url": "https://example.com/background.png"
      },
      "participants": {"total_count": 650000},
      "progress": {
        "has_joined": true,
        "metric_value": 5503,
        "metric_display_value": "5,503",
        "metric_display_unit": "min",
        "metric_display_value_to_next_tier": "497",
        "metric_display_unit_to_next_tier": "min",
        "current_tier": {"id": "t5", "title": "5K", "metric_value": 5000.0,
                         "metric_display_value": "5,000", "metric_display_unit": "min",
                         "has_reward": true, "simple_badge_image_url": "https://example.com/5k.png"},
        "next_tier": {"id": "t6", "title": "6K", "metric_value": 6000.0,
                      "metric_display_value": "6,000", "metric_display_unit": "min",
                      "has_reward": true, "simple_badge_image_url": "https://example.com/6k.png"}
      }
    }
  ],
  "next": {},
  "previous": {},
  "user": {"id": "0123456789abcdef0123456789abcdef", "username": "RiderOne"}
}
```

- **Units vary by challenge:** `min`, `workouts`, `days`, `miles`, `meters` or `reps`.
- **Before the first tier,** `current_tier.title` is `"Unearned"`.
- **Some challenges count only certain classes.** A "Countdown to Turkey Burn" challenge counted only that series' 18 classes, so it showed 0 even after a month of other workouts. `challenge_detail.criteria_description` on the detail call below says what counts.
- **`fitness_disciplines` was `null`** on every challenge seen, including the cycling and rowing ones, so use the unit and title to tell them apart.

### `GET /api/user/{user_id}/challenges/upcoming`

Challenges that haven't started.

**Auth:** Token + Platform · **Source:** Undocumented · **Params:** `has_joined`

```bash
pt "$API/api/user/$PELOTON_USER/challenges/upcoming?has_joined=false"
```

### `GET /api/user/{user_id}/challenges/past`

Finished challenges.

**Auth:** Token + Platform · **Source:** Undocumented (Postman collection only) · **Params:** `has_joined=true`

```bash
pt "$API/api/user/$PELOTON_USER/challenges/past?has_joined=true"
```

### `GET /api/user/{user_id}/challenge/{challenge_id}`

One challenge with every tier and what counts toward it. Note the **singular** `challenge`: the plural `/challenges/{id}` returns `400`.

**Auth:** Token + Platform · **Source:** Tested (2026-11-14)

```bash
pt "$API/api/user/$PELOTON_USER/challenge/dddd4444eeee5555ffff6666aaaa7777"
```

The response has the same `challenge_summary`, `participants`, `progress` and `user` as one entry of `challenges/current`, plus `challenge_detail`:

```json
{
  "challenge_detail": {
    "criteria_description": "Minutes of any class or Just Work Out, on any device.",
    "full_criteria_description": "Every minute of exercise counts toward this challenge.",
    "detailed_description": "Example description.",
    "tiers": [
      {"id": "t0", "title": "Unearned", "metric_value": 0.0},
      {"id": "t1", "title": "1K", "metric_value": 1000.0},
      {"id": "t5", "title": "5K", "metric_value": 5000.0},
      {"id": "t6", "title": "6K", "metric_value": 6000.0},
      {"id": "t20", "title": "20K", "metric_value": 20000.0}
    ]
  }
}
```

The tiers are uneven, so read them and don't assume a step. The real Annual 2026 went 1K to 10K in steps of 1,000, then 15K, 18K and 20K. A title can carry a trailing space (`"1K "`), so trim it.

### `GET /api/user/{user_id}/challenges/{challenge_id}/friends`

How people you follow are doing in a challenge.

**Auth:** Token + Platform · **Source:** Undocumented

This is the plural form, as the spec gives it. The detail call above needs the singular, so try `/challenge/{id}/friends` if this one returns `400`.

```bash
pt "$API/api/user/$PELOTON_USER/challenges/dddd4444eeee5555ffff6666aaaa7777/friends"
```

### `POST /api/user/{user_id}/challenges/{challenge_id}/join`

Joins a challenge. The response is an empty 200.

**Auth:** Token + Platform · **Source:** Spec

```bash
pt -X POST "$API/api/user/$PELOTON_USER/challenges/dddd4444eeee5555ffff6666aaaa7777/join"
```

### `POST /api/user/{user_id}/challenges/{challenge_id}/leave`

Leaves a challenge. The response is an empty 200.

**Auth:** Token + Platform · **Source:** Spec

```bash
pt -X POST "$API/api/user/$PELOTON_USER/challenges/dddd4444eeee5555ffff6666aaaa7777/leave"
```

## Club Peloton

### `GET /v2/user/{user_id}/score` (on members-score)

Your Club Peloton level, points and where they sit in the tier, from `https://members-score.onepeloton.com`, the call Peloton's web app makes for its Club Peloton page. About 8 KB, mostly media URLs and help text.

**Auth:** Token (the same bearer token) · **Source:** Tested (2026-11-14, two accounts) · the board calls it for the `club` page

```bash
pt "https://members-score.onepeloton.com/v2/user/$PELOTON_USER/score"
```

```json
{
  "badge_level_name": "Gold III",
  "level_slug": 8,
  "level_tag": null,
  "total_earned_points": 12480,
  "previous_total_earned_points": 11892,
  "points_since_last_visit": 588,
  "last_visit_timestamp": "2026-11-10T18:00:00Z",
  "boost": {
    "boost_id": "member-celebration-2x-20261015",
    "status": "active",
    "expires_at": "2026-12-01T04:59:00Z",
    "title": "Celebrate! You're getting double Club Peloton points",
    "expiration_label": "Until Nov 30"
  },
  "progress_bar": {
    "badge_level_name": "Gold III",
    "score": 12480,
    "tier_base_points": 2000,
    "tier_max_points": 15000,
    "ignore_segments_on_profile": false,
    "end_label": null,
    "segment_tiers_max_points": [
      {"label": "Gold I", "min_points": 2000, "max_points": 4000, "next_level_name": "Gold II"},
      {"label": "Gold II", "min_points": 4000, "max_points": 6000, "next_level_name": "Gold III"},
      {"label": "Gold III", "min_points": 6000, "max_points": 15000, "next_level_name": "Champion"}
    ]
  },
  "awards_carousel": [
    {"badge_id": "Gold III", "badge_name": "Gold", "achieved_date": "2022-03-05T15:20:00Z", "in_progress": true}
  ],
  "earn_points": [{"header_label": "Workout days", "sub_header_label": "Earn points for each workout day."}],
  "static_badge_url": "https://example.com/badge_8_2_1.png"
}
```

- **Levels:** Bronze I-III (0-99), Silver I-III (100-1,999), Gold I-III (2,000-14,999), Champion (15,000-29,999), Legend (30,000+). The tier is the metal: `tier_base_points` to `tier_max_points` (Gold: 2,000 to 15,000).
- **Champion is different.** Its `segment_tiers_max_points` is the whole ladder, one row per metal with odd `min_points` (`Bronze` 50-100, `Silver` 900-2,000), and `ignore_segments_on_profile` is `true`; `level_tag` was `"15K"`. Find your segment by its `label` matching `badge_level_name`, not by the points. A Legend's row has `max_points: null` and `next_level_name: ""` (from the Champion response; no Legend account was tried).
- **`boost`** is a double-points promotion, `null` when there's none. Check `status` and `expires_at`.
- **Reading it doesn't count as a visit:** two reads left `last_visit_timestamp` and `points_since_last_visit` alone, so the app's "new points" animation still plays.
- **No score:** a free-trial or cancelled account is expected to get a 404 (not tried).
- **Points:** 2 per workout day; streak and milestone badges; 2 per program week; 10 per challenge; at most 1 a week each for a high five, a live class and a team; membership years.
- **Not for regular use:** `/v1/users/{id}/score` (27.7 KB, the app's point history) and its `/breakdown`, and the `/admin/...` routes listed in the same JavaScript. The `/api/...` club, loyalty and points paths people guess all 404, and the GraphQL gateway has no club field.

---

## GraphQL (tags)

Every request is a `POST` to `https://gql-graphql-gateway.prod.k8s.onepeloton.com/graphql`. The body is JSON `{"operationName", "query", "variables"}`. It needs the bearer token, and the community collection also sends `peloton-platform: web`. The `pt` helper sends both.

**Auth:** Token + Platform · **Source:** Undocumented (the Postman collection has the operation names; the queries below are a sketch, not a tested schema)

| Operation | What it does |
|---|---|
| `MyTags` (query) | The tags you've joined. |
| `PrimaryTag` (query) | A member's main tag (variable `userId`). |
| `SearchTag` (query) | Finds tags by name. |
| `TagDetail` (query) | One tag: member count and description. |
| `TagBrowseCategory` (query) | Tag lists. `categorySlug` is `FEATURED`, `FRIENDS`, `POPULAR` or `TRENDING`. |
| `TagBrowseCategoryDisplayNames` (query) | The names of those lists. |
| `AddTagToUser` (mutation) | Joins a tag. |
| `RemoveTagFromUser` (mutation) | Leaves a tag. |
| `SetTagAsPrimary` (mutation) | Makes a tag your main one. |

```bash
pt -X POST https://gql-graphql-gateway.prod.k8s.onepeloton.com/graphql \
  -d '{"operationName": "PrimaryTag",
       "variables": {"userId": "0123456789abcdef0123456789abcdef"},
       "query": "query PrimaryTag($userId: ID!) { user(id: $userId) { primaryTag { name } } }"}'
```

The exact query text lives in `graphql.postman_collection.json` in the Postman repo. Copy it from there, not from the sketch above.

### Lanebreak ("Odyssey"): `odysseyWorkout`

Lanebreak's results are served by the same gateway under Peloton's internal name for it, Odyssey. A Lanebreak's score and difficulty come from here; the REST API has neither (tested 2026-11-24).

**Auth:** Token + Platform · **Source:** Board (since 2026-11-24: `odysseyWorkout`, the slim `levels` list, `odysseyLeaderboard` with `extraWorkoutId` and `odysseyConfiguration`, as GraphQL variables, in `peloton/api.py`); the rest Tested (2026-11-24, Joel's Lanebreaks: one on the Tread, 29 on the bike since 2022)

```bash
pt -X POST https://gql-graphql-gateway.prod.k8s.onepeloton.com/graphql \
  -d '{"query": "{ odysseyWorkout(id: \"aaaa1111bbbb2222cccc3333dddd4444\") { __typename ... on OdysseyWorkoutSuccessResponse { workout { id score difficulty startTime } } } }"}'
```

```json
{"data": {"odysseyWorkout": {"__typename": "OdysseyWorkoutSuccessResponse",
  "workout": {"id": "aaaa1111bbbb2222cccc3333dddd4444", "score": 57240, "difficulty": "WALKING",
              "startTime": "2026-11-24T00:41:42Z"}}}}
```

- **`id` is the ordinary workout ID** from `/api/user/{id}/workouts`.
- **`OdysseyWorkout`**: `id`, `score`, `difficulty`, `startTime`, `completionPercent` (0-1, the share of the track's beats you hit; 0.986 on the run above), and one share (0-1) per kind of moment: `beatCompletionPercent`, `streamCompletionPercent`, `breakerCompletionPercent` (bike), `hillCompletionPercent` and `blastCompletionPercent` (Tread). A kind the track's machine doesn't have is `null` (Tread Pop Punk: beat 0.981, hill 1.0, blast 1.0; the bike's streams and breakers null). Found 2026-11-25 by guessing names in batches against Apollo's "Did you mean" hints; about 300 other guesses (rank, track, level, streak, calories, lanes) don't exist.
- **Not a Lanebreak:** `__typename` is `OdysseyItemNotFoundError` (a Tread Bootcamp). One 2024 bike Lanebreak answered `INTERNAL_SERVER_ERROR` from `odysseyWorkout`, though the same run is listed in its track's `bestRuns`.
- **Without the bearer token every Odyssey query answers `Forbidden`**, which looks like a permission wall but only means not signed in.
- **Introspection is off** (`400`, "GraphQL introspection is not allowed by Apollo Server"); every name here comes from Apollo's "Did you mean" hints.

#### Tracks: `levels` and `level(id: ID!)`

`levels` (no arguments) lists every track with your own best runs on each. **The `peloton-platform` header picks the catalog:** `web` (and any other value tried) gives the bike's 411 tracks, difficulties `BEGINNER` `INTERMEDIATE` `ADVANCED` `EXPERT` `EXTREME`; `home_tread` gives the Tread's 261, `WALKING` `BEGINNER` `INTERMEDIATE` `ADVANCED` `EXPERT`. A Tread run appears only in the Tread catalog. One request returns the whole catalog (about 140 KB). `level(id:)` returns `LevelQueryResponse` (a union with `LevelSuccessResponse { level }`), about 700 bytes for one track. **Nothing maps a workout to its track:** `levels` takes no arguments, `level` and `odysseyWorkout` take only `id`, `OdysseyWorkout` has no track field, and the REST workout has none either; the other top-level query, `odysseyLevelBrowseFilters`, is the menu's track filters.

```bash
pt -X POST -H "peloton-platform: home_tread" https://gql-graphql-gateway.prod.k8s.onepeloton.com/graphql \
  -d '{"query": "{ levels { ... on LevelListSuccessResponse { levels { id title duration playlistId volume difficultyDetails { slug } bestRuns { total updatedAt bestRunsByScore { id score difficulty completionPercent startTime } } } } } }"}'
```

```json
{"id": "3d15474e-8dda-442d-9f15-74a0155358d9", "title": "</b>Pop Punk</b>", "duration": 903,
 "playlistId": "c24d016b50e44a598102e86758ea5a44", "volume": null,
 "difficultyDetails": [{"slug": "WALKING"}, {"slug": "BEGINNER"}, {"slug": "INTERMEDIATE"}, {"slug": "ADVANCED"}, {"slug": "EXPERT"}],
 "bestRuns": {"total": 1, "updatedAt": "2026-11-24T00:56:50Z",
   "bestRunsByScore": [{"id": "aaaa1111bbbb2222cccc3333dddd4444", "score": 57240, "difficulty": "WALKING",
                        "completionPercent": 0.9860279, "startTime": "2026-11-24T00:41:42Z"}]}}
```

- **`bestRuns` is yours:** `total` runs on the track, `bestRunsByScore` your best run at each difficulty you've played (one per difficulty, not every run), and `bestRunsByCompletionPercentage` the same by completion.
- **`title` carries HTML** (`<b>Pop Punk</b>`, even a broken `</b>Pop Punk</b>`): strip the tags. `volume` numbers a series (`Red Hot Chili Peppers` volume 2). The bike and Tread versions of a song share `playlistId` but are separate tracks with separate scores.
- **A workout has no track ID.** Match a workout to its track through `bestRunsByScore[].id` (only a best run is listed), or by title and length.

#### Leaderboards: `odysseyLeaderboard`, `odysseyUserLeaderboard`, `odysseyFriendsLeaderboard`

All three take `leaderboardRequest: LeaderboardRequestInput!` (`odysseyUserLeaderboard` takes `userLeaderboardRequest` instead or as well, which also has `userId`): `levelId: ID!`, `from: Int!` (0-based offset), `size: Int!`, and optional `difficulty` (an enum, unquoted: `WALKING`), `extraWorkoutId`, `sortBy`, `startTime` (the last two not tried). Send the platform header that matches the track's catalog. The answer is `OdysseyLeaderboardListSuccessResponse { leaderboard: OdysseyLeaderboard { count startRank canFetchNextPage leaderboard: [LeaderboardEntry] } }`, where `LeaderboardEntry` is `rank` (0-based) `score` `difficulty` `completionPercent` `startTime` `workoutId` and `workoutDetails { userId username location avatar startDate startTime workoutId }`.

- **`odysseyLeaderboard`**: every rider's runs, best score first. Without `difficulty` it showed the default (`INTERMEDIATE`) runs; Tread Pop Punk had 6,488 runs, 1,630 of them on `WALKING`. **Only the top 1,000 can be read**: `from` 1,000 or more returns an empty list (`count` still says the total), and one request with `size: 1000` returns all 1,000 (49 KB with `workoutId` only).
- **Your place in one request: `extraWorkoutId`.** Pass your workout ID and ask for `extraWorkoutEntry` on `OdysseyLeaderboard` (same fields as a `LeaderboardEntry`); `size: 0` skips the list. About 300 bytes, and it works past the top 1,000:

```bash
pt -X POST -H "peloton-platform: home_tread" https://gql-graphql-gateway.prod.k8s.onepeloton.com/graphql \
  -d '{"query": "{ odysseyLeaderboard(leaderboardRequest: { levelId: \"3d15474e-8dda-442d-9f15-74a0155358d9\", difficulty: WALKING, from: 0, size: 0, extraWorkoutId: \"aaaa1111bbbb2222cccc3333dddd4444\" }) { ... on OdysseyLeaderboardListSuccessResponse { leaderboard { count extraWorkoutEntry { rank score difficulty completionPercent startTime workoutId } } } } }"}'
```

```json
{"leaderboard": {"count": 1630, "extraWorkoutEntry": {"rank": 728, "score": 57240, "difficulty": "WALKING",
  "completionPercent": 0.9860279, "startTime": "2026-11-24T00:41:42Z", "workoutId": "aaaa1111bbbb2222cccc3333dddd4444"}}}
```

  `rank` is 0-based (728 is 729th of 1,630); Joel's bike Pop Punk run was 1,943 of 13,879 at `ADVANCED`. Without `difficulty`, the run is ranked among every difficulty on the track (Tread Pop Punk: 3,809 of 6,489), and the entry still carries the run's own `score`, `difficulty` and `completionPercent`, so this one request can stand in for `odysseyWorkout`. **The `levelId` must be the run's own track, and nothing checks it:** the gateway ranks the run's score on whatever track it's given. Another real track answers a plausible place (Tread Pop Punk's run sent with the Tread "Pop" track: 2,583rd of 10,541); a made-up ID (or a workout or playlist ID) answers `count: 1`, `rank: 0`; an empty one answers `INTERNAL_SERVER_ERROR`. `odysseyUserLeaderboard` on the same `levelId` settles it: it lists the run's `workoutId` only on the run's own track (`count: 0` on another). The track's ID comes only from `levels` (checked 2026-11-25: no track field on `OdysseyWorkout` among about 340 names tried; `levels` takes no arguments; `LeaderboardRequestInput` is `levelId` (required), `difficulty`, `from`, `size`, `extraWorkoutId`, `sortBy`, `startTime`, and `UserLeaderboardRequestInput` adds `userId`; `bestRuns` on each track lists only your one best run by score and by completion, so 9 of Joel's 31 runs appear nowhere; `workoutPostClassDetails(workoutId, isWorkoutFromStack)` has only `workoutMetricsType` and generic metrics and answered `INTERNAL_SERVER_ERROR` for every workout tried).
- **`odysseyUserLeaderboard`**: only your own runs on the track, best first, with `count` your number of runs (5 on the bike Pop Punk); with `difficulty`, only that difficulty's.
- **`odysseyFriendsLeaderboard`**: the same shape for people you follow (not tried with data).

#### Lanes: `odysseyConfiguration`

No arguments; the `peloton-platform` header picks the machine (`home_tread` or `home_bike`; `web` answers `OdysseyItemNotFoundError`). Each difficulty has six lanes (`index` 0-5), each a band of the machine's setting:

```bash
pt -X POST -H "peloton-platform: home_tread" https://gql-graphql-gateway.prod.k8s.onepeloton.com/graphql \
  -d '{"query": "{ odysseyConfiguration { ... on OdysseyTreadConfiguration { difficultyConfigs { slug laneConfigs { index minIncline maxIncline } } } ... on OdysseyBikeConfiguration { difficultyConfigs { slug laneConfigs { index minResistance maxResistance } } } } }"}'
```

```json
{"odysseyConfiguration": {"__typename": "OdysseyTreadConfiguration", "difficultyConfigs": [
  {"slug": "WALKING", "laneConfigs": [{"index": 0, "minIncline": 0, "maxIncline": 0},
                                      {"index": 1, "minIncline": 0.5, "maxIncline": 1}]}]}}
```

- **Tread** (`OdysseyTreadConfiguration`): `minIncline` / `maxIncline` in %; `WALKING` runs 0, 0.5-1, 1.5-2 ... 4.5-5.
- **Bike** (`OdysseyBikeConfiguration`): `minResistance` / `maxResistance` in %; `BEGINNER` runs 15-21, 21-28 ... 49-56.
- With the performance graph's incline or resistance series, this says which lane you rode in each moment.
- **`difficultyConfigs { displayName }`**: the app's name for each difficulty: `WALKING` Walking, `BEGINNER` Light, `INTERMEDIATE` Moderate, `ADVANCED` Hard, `EXPERT` Challenging, `EXTREME` Extreme. The top-level `odysseyDifficultyMetadata { slug displayName }` lists all six for both machines.
- **`scoringConfig { starThresholds { starsEarned completionPercent } }`**: a run's stars from its `completionPercent`, the same on both machines: 0.85 earns 3, 0.65 2.5, 0.5 2, 0.35 1.5, 0.2 1, below that 0.

#### Every field found (sweep, 2026-11-25)

Found by guessing names in batches of about 70 against Apollo's "Did you mean" hints and its "must have a selection of subfields" errors, which also name each field's type (about 370 requests over every Odyssey type). A field with a name unlike any guess can still be hidden.

- **Top-level queries** (besides the ones above): `odysseyDifficultyMetadata`, `streamablePlaylist(playlistId: String!)`, `gameConfiguration(key: String!)`, `gameSettings(input: GameSettingsQueryInput!)`; and, not Lanebreak, `user`, `session`, `tag`, `searchTag`, `occasions`, `filterPrograms`, `gymBookmarks`, `inviteDetails`, `getEventDetails`, `userProgramAchievements`, `workoutProgramAchievements`.
- **`Level`** (a track): `id`, `title`, `duration`, `durationCategory` (900 for a 903-second track: the menu's length bucket), `volume`, `playlistId`, `explicit`, `featuredArtists` (`"Simple Plan • All Time Low • Paramore"`), `availability` (`"Available"`), `bookmarked`, `assets { detailImageUrl thumbnailImageUrl }` (S3 PNGs), `theme { colorThemeId }` (`metal`, `rock`), `bestRuns`, `difficultyDetails`.
- **`BestRuns`**: `total`, `updatedAt`, `starsEarned` (your best on the track, 0-3 in halves), `bestRunsByScore`, `bestRunsByCompletionPercentage` (each an `OdysseyWorkout`).
- **`OdysseyLevelDifficultyDetail`**: `slug`, `odysseyLevelTargetMetricsData { targetMetrics { segmentType offsets { start end } metrics { name lower upper } } paceIntensities { value displayName paceLevels { slug slowPace fastPace } } }`. The track's targets at that difficulty, like a class's target metrics: Tread Pop Punk has 40 `RUNNING` segments of `SPEED` (mph) and `INCLINE` (%), the bike's 36 `CYCLING` segments of `CADENCE` and `RESISTANCE`; offsets are seconds into the track. `paceIntensities` was empty on both. About 32 KB for one Tread track with all five difficulties.
- **More found 2026-11-26** with Peloton's own REST field names (468, camelCased) as the guesses, about 180 requests: `OdysseyLevelTargetMetricsData.totalExpectedOutput { expectedLowerOutput expectedUpperOutput }`, the output range the level expects at that difficulty, apparently in kJ (Tread Pop Punk `WALKING` 83-163, Joel's run 110; bike Pop Punk `ADVANCED` 60-132, his run 117); `OdysseyTreadDifficultyConfiguration.intensities { key minSpeed maxSpeed }`, each difficulty's speed band (mph) per pace intensity `key` 10-70 (`WALKING` 10: 1-3.5 ... 70: 3.5-6; the bike's difficulties have none); `Level.musicProvider`, a `PlaylistMusicProvider { isFeatured playlist }` (the playlist is the `StreamablePlaylist` below). Nothing new on `OdysseyWorkout`, `BestRuns`, the leaderboard types or the lanes.
- **Found 2026-11-26 from the Tread's own screens** (photos of the browse, filter and level pages showed a genre, a workout type and a song list that no field gave): `Level.filterOptionIds`, the IDs of the level's browse-filter options, named by `odysseyLevelBrowseFilters` (Tread Pop Punk: `bsDWzirGJx` Genre **Rock**, `CFzH1SPwbt` Workout Type **Music**); and `StreamablePlaylist.playbackSongs { index cueOffset streamOffset song { id title explicitRating liked startTimeOffset cueTimeOffset artists { id name } genres { name } album { id name image { location } } } }`, the level's songs in order, each starting `startTimeOffset` seconds in (a song's length is the gap to the next; Pop Punk: "Addicted (Radio Remix)" Simple Plan 0, "Are You There?" All Time Low 226, "T.M.I" Meet Me @ The Altar 410, "Whoa" We The Kings 546, "Still into You" Paramore 701). The filters: `browseFilters { info { ... on OdysseyAccordionLevelFilterInfo { id title } } options { ... on OdysseyBasicLevelFilterOption { title value } ... } }`; Genre options (Alternative, Broadway, Classic Rock, Country, Electronic, Hip Hop, Holiday, Indie, Latin, Pop, R&B, Rock, World) and Workout Type options (Cool Down, Endurance, Featured Artist, Hills, Intervals, Music, Theme, Warm Up) carry those IDs as `value`; Length, Played and Stars carry plain values (`900`, `played`, `three_stars`). A title's `<b>` marks the bold part the Tread shows ("**WARM UP** 2000S"). `assets` also has `unityBundleUrl`, a link to a Unity bundle on the same S3 bucket, set on only 2 of the bike's 411 levels and none of the Tread's 261 (not downloaded); no field gives a level's beat map. `odysseyFriendsLeaderboard` lists you and the people you follow (Joel's bike Pop Punk: his own 5 runs). Lanebreak earns no REST achievements or challenges (none mention it in Joel's).
- **`LeaderboardEntry`** (list rows and `extraWorkoutEntry`): `rank`, `score`, `difficulty`, `completionPercent`, `startTime`, `workoutId`, `workoutDetails { userId username avatar location startDate startTime workoutId }`.
- **`LeaderboardRequestInput`**: `levelId`, `difficulty`, `from`, `size`, `extraWorkoutId`, `sortBy`, `startTime`. **`startTime`** (an RFC 3339 `DateTime` string, e.g. `"2026-11-20T00:00:00Z"`) keeps only the runs that started since then: Tread Pop Punk at `WALKING` with Joel's run is 729th of 1,630 all time, 6th of 21 since Nov 1, 1st of 7 since Nov 20. The `extraWorkoutId` run is always ranked in, even when it started before `startTime` (a window after the run answers `count: 1`, `rank: 0`), so `count` includes it. **`sortBy`** is the enum `OdysseyLeaderboardSortBy`, written in mixed case: `Score` (the default order) and `Date` (newest first; `extraWorkoutEntry.rank` then counts runs newer than it); no other value found (checked 2026-11-26).
- **Not Lanebreak data:** `gameConfiguration(key: String!)` and `gameSettings(input: { key: String! })` are Odyssey's (a wrong key answers `OdysseyBadRequestError { message: "Invalid game configuration key" }`), but no key tried works (`odyssey`, `lanebreak`, machine names, `scoring`, `stars`, `lanes` and others). Both return `data: String!` (a JSON blob), and `gameSettings`' wrong key answers `"Invalid key"`. On 2026-12-20, 5,378 keys went to both on `home_tread`, `home_bike` and `web` (40 aliased lookups per request, about 800 requests), and all were rejected. They were built from prefixes (none, `odyssey`, `lanebreak`, `game`, `tread`, `home_tread`, `peloton`) times subjects (`reindeer_games`, `holiday`, `holiday_2026`, `christmas`, `presents`, `minigame`, `event`, `seasonal`, `settings`, `config`, `preferences`, `tutorial`, `hud`, `feature_flags`, `free_run`, `collectibles`, `progress`, `stats`, `unlocks`, `theme` and others), each in snake, kebab, dot, colon, slash, camel, Pascal and SCREAMING case, plus every Tread track ID, workout IDs and the user ID. The Tread writes them with the mutation `setGameSettings(input: { key: String!, data: String! })`, which returns `SetGameSettingsResponse`. Lanebreak's other mutations are `createOdysseyWorkout(input: { levelId, difficulty })` (both required), `completeOdysseyWorkout(input: { id, score, completionPercent })` (all three required; no other field among about 30 guessed, such as `presents`, `collected`, `gameData` or `metadata`) and `abandonOdysseyWorkout` (named in the web app's bundle). So a finished run stores only a score and a completion share. The mutations' names and inputs were read from validation errors: every probe asked for a field that doesn't exist, so nothing ran. The top-level `user` (your own profile) has `id`, `username`, `location`, `isProfilePrivate`, `followStatus`, `assets`, `userTags`, `followingList`, `scheduledClasses`, and nothing about Lanebreak. `freestyleMetadata` (only `musicProviders`, the music for Just Ride and the like) answers `500`. `odysseyLevelBrowseFilters` is the level menu's filters (`browseFilters { info options }`, `filters` of accordion, toggle and grid kinds). No field takes an argument beyond the ones listed here (`levels`, `bestRuns`, `bestRunsByScore` and `difficultyDetails` take none; checked with about 700 names).
- **`streamablePlaylist(playlistId)`**: `id`, `name` (empty), `streamId`, `topArtists { id name }` (five artists), `artImage` and `previewArtImage` (`null`), `stream { location }` (a signed link to the track's audio).
- **How to tell a Lanebreak in the REST data:** `name` `Lanebreak Ride` / `Lanebreak Walk` / `Lanebreak Run`, `workout_type` `freestyle`, ride ID all zeros, placeholder instructor `LANEBREAK` with no ID. The ride is the same six-field stub (`id`, `title`, `duration`, `scheduled_start_time`, `is_archived`, `instructor`) every non-class workout gets (Just Ride, Just Walk, free Cardio, Just Row), where a class has 63 fields and a `peloton_id`; a Lanebreak's `peloton_id` is `null`, its `service_id` is `0` on every run (Just Ride and Just Row `1`, watch and outdoor workouts `8`: a source, not a track) and `total_music_audio_play_seconds` is set (as on a scenic ride). No field anywhere names the level (checked 2026-11-25 over 400 workouts of every kind, and on 2026-11-26 over Joel's last 1,000, keeping the 275 done on Peloton hardware, `platform` `home_bike` or `home_tread`: all 27 Lanebreaks there have the six-field ride, and the fields that differ from run to run are only the workout's own figures and times; `joins` such as `ride.playlist` or `level` answer `400`). Its list row, detail, performance graph and achievements have no score; `/api/workout/{id}/summary`, `/api/v2/workout/{id}` and the zero ride's `details` return `404`, and the web app's own workout page shows no score.
- **LaneDeer (holiday Lanebreak, Bike and Tread, December 2026):** Peloton's holiday version of Lanebreak, in the Experiences tab beside Lanebreak. A new route unlocks each day from 2026-12-18 to 12-24, one of them "Gingerbread Row". You pick a reindeer (Rudolph, Dasher, Cupid, Blitzen) and collect presents while chasing Krampus ([Pelo Buddy, 2026-12-18](https://www.pelobuddy.com/peloton-lanedeer-holiday-lanebreak/), from Peloton's announcement). On 2026-12-20, 21,018 more keys went to `gameSettings` and `gameConfiguration` on `home_tread` and `web` (about 1,690 requests), and all were rejected. They were built from `lanedeer` (in eight spellings such as `lane_deer`, `laneDeer`, `LANEDEER`) with the earlier prefixes and about 40 suffixes (`settings`, `progress`, `presents`, `character`, `selected_reindeer`, `high_score`, `unlocks`, ...), the four reindeer names alone and combined, and `gingerbread_row`, `krampus`, `experiences`, `routes`, `countdown`, `advent` and `day_1`. A further 1,404 keys from two more route names, "Tinsel Town" and "Chimney Tops", and the spelling "Lane-deer" (`tinsel_town`, `Tinsel Town`, `lanedeer_tinsel_town`, `Lane-Deer`, ...) were also rejected, on `home_bike` too. No route is a track: neither catalog (Tread 261, bike 411) has a title like Tinsel Town, Chimney Tops, Gingerbread, LaneDeer, Krampus, sleigh or Santa. Its `holiday` colour theme holds only music tracks (Broadway, Holiday Mix, Winterlicious, Festival of Lights). No top-level query named `lanedeer*`, `reindeer`, `character(s)`, `avatar(s)`, `experience(s)`, `route(s)`, `krampus`, `advent` or `dailyRoute(s)` exists. The existing types gained no LaneDeer fields either. About 150 names were tried on each of `OdysseyWorkout`, `Level`, `BestRuns`, `LeaderboardEntry`, `OdysseyTreadConfiguration`, `GameSettings` and `GameConfiguration`, and on the inputs of `completeOdysseyWorkout`, `createOdysseyWorkout`, `setGameSettings` and `gameSettings`. They covered `reindeer`, `character(Id)`, `avatar`, `skin`, `cosmetics`, `presents(Collected)`, `collectibles(Collected)`, `itemsCollected`, `pickups`, `krampus`, `gameMode`, `gameType`, `experience`, `event`, `season(al)`, `holiday`, `route`, `day`, `unlockDate`, `metadata`, `gameData` and others. Every type and input still has only the fields listed above, and Apollo's hints name nothing new. Joel's three Tread runs on 2026-12-20 arrived as `name` `Lanebreak Run` (new; earlier runs were `Lanebreak Walk`), titled `N min Lanebreak Run` with N being the minutes run (no track name), with the usual six-field ride, `workout_type` `freestyle` and placeholder instructor `LANEBREAK`. The game is about collecting presents (Joel: 63 of 65 on one run), but **no API found holds that count or anything else from the game.** `odysseyWorkout` answers `OdysseyItemNotFoundError` for each run on every platform header, so the runs were never created through `createOdysseyWorkout`. None of them appears in any track's `bestRuns`, on the Tread or the bike, and the title matches no track. The list row, detail (`metadata` is `{}`), performance graph (`target_metrics_performance_data` empty, no running form) and `/api/workout/{id}/achievements` carry only the usual figures. Achievements show up only when a run moved a monthly challenge, such as December 2026's Elevation Bronze and Activity Gold. Peloton sets `is_total_work_personal_record` on each run, since its length (5, 6, 7 min) has no earlier workout to beat. `/personal_records` lists none of them (its running lengths stay 10 and 20 min). These were also tried with no result: `workoutPostClassDetails` (the post-class screen, with `workoutDetails: WorkoutMetricDetails` and `goalProgressDetails` under it) answers `INTERNAL_SERVER_ERROR` on every platform, either way of `isWorkoutFromStack`. `userActivityFeed` (the web app's `UserActivityFeed` operation, whose feed workouts include an `OdysseyFeedWorkout { odysseyImageUrl odysseyWorkoutTitle odysseySubtitle }`) lists only people you follow, so your own runs never appear there. About 60 more top-level names (`reindeerGames`, `holidayEvent`, `miniGame`, `arcade`, `collectibles`, `presents`, `events`, `gameStats`, `odysseyEvent`, `odysseyGame` and others) don't exist, and the gateway's hints named only `gameConfiguration`, `gameSettings`, `session`, `gymPlan(s)` and `filterPrograms`. None of these REST paths exists (`404`): `/api/workout/{id}/` plus `odyssey`, `game`, `metadata`, `events`, `post_class`, `share` or `keepsake`; `/api/user/{id}/` plus `odyssey`, `lanebreak`, `games` or `events`; `/api/odyssey/...`. If the count exists anywhere, it is most likely on the Tread, or in `gameSettings` under a key not yet found.

---

## Gotchas

- **Rate limits are unpublished.** Page through workouts with a sensible `limit` (the board's recent fetch uses 20, `recent_fetch_size`) and cache what never changes. A finished workout's details and performance graph don't change.
- **The list and the single workout differ.** `/api/workout/{id}` has 27 top-level keys. The rows in `/workouts` have 24, missing `total_leaderboard_users` and `leaderboard_rank`.
- **Connected equipment.** Workouts from a Bluetooth treadmill or other connected equipment come back with `is_3p_digital_workout` and their own `metrics_type`. Their stats can be thinner than those from Peloton hardware (see `docs/DATA-POINTS.md`).
- **Fields come and go.** Validate everything you read, because a field can be missing, `null` or a different type.
- **Writes are real.** The POST, PUT and DELETE examples change your account. Try the GET calls first.

## Sources

- [DovOps unofficial OpenAPI spec 0.3.0 (SwaggerHub)](https://app.swaggerhub.com/apis/DovOps/peloton-unofficial-api/0.3.0)
- [ostranme/peloton-postman](https://github.com/ostranme/peloton-postman) (Postman collections, including the GraphQL tags)
- [geudrik/peloton-client-library, API_DOCS.md](https://github.com/geudrik/peloton-client-library/blob/master/API_DOCS.md)
- [philosowaffle/peloton-to-garmin, ApiClient.cs](https://github.com/philosowaffle/peloton-to-garmin/blob/master/src/Peloton/ApiClient.cs)
- [peloton-to-garmin discussion #822 (November 2025)](https://github.com/philosowaffle/peloton-to-garmin/discussions/822)
- This repo: `peloton/api.py` (the board's calls), `peloton/feeds/club.py` (the Club Peloton score), `peloton/stats/summaries.py`, `peloton/stats/records.py`, `peloton/stats/totals.py` and `peloton/workouts/workout_features.py` (the fields it reads), and `scripts/refresh_cookies.py` (Auth0 login and renewal)
