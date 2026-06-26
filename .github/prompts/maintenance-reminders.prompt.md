# Feature: Maintenance Reminders

Auto-calculated reminders based on the car profile. Especially valuable for new drivers who don't track these things. Pushes notifications when something is due.

## Scope

- Daily backend job recalculates reminders for every car
- Push notifications fire 14 days before due date and on due date
- Reminders tab shows all current reminders sorted by urgency
- Tap to mark done → creates a history entry and resets the cycle

## Schema

Table `reminders`:

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| car_id | uuid FK | cascade |
| reminder_type | text enum | oil_service, full_service, tyres, nct_mot, brake_fluid |
| due_date | date | |
| status | text enum | upcoming, due_soon, overdue, completed, dismissed |
| last_notified_at | timestamptz | nullable |
| created_at | timestamptz | |
| updated_at | timestamptz | |

Unique constraint `(car_id, reminder_type, status)` where `status != 'completed'` — only one active reminder of each type per car.

## Calculation rules

Service `app/services/reminders.py`:

- **oil_service**: 12 months after `last_service_date`, or 6 months from today if no service date and mileage > 0
- **full_service**: 24 months after `last_service_date`, or annually for older cars (year < current - 10)
- **tyres**: 5 years after `tyre_date`, or unknown if `tyre_date` is null (don't create reminder)
- **nct_mot**: exact value from `cars.nct_mot_due`, or null
- **brake_fluid**: 24 months after `last_service_date` (most cars), null if unknown

Rules live in `app/services/reminders.py` as pure functions, one per type, all returning `date | None`. Easy to test, easy to tweak.

Status derivation:
- `overdue` — due_date < today
- `due_soon` — due_date within 14 days
- `upcoming` — anything further out

## Daily job

`app/jobs/reminders.py` runs once per day at 06:00 UTC:

1. For every car, compute reminders for each type
2. Upsert into `reminders` — update existing active row or insert new
3. Update `status` based on `due_date` vs today
4. For reminders where status is `due_soon` or `overdue` and `last_notified_at` is null or > 7 days ago, send push notification
5. Update `last_notified_at`

Use APScheduler in-process for MVP. Railway's cron is an option but in-process keeps the dev environment simple. Document the choice in `app/jobs/README.md`.

## Push notifications

Service `app/services/notifications.py`:

- `send_push(user_id, title, body, data) -> bool`
- Reads `users.expo_push_token`
- Posts to Expo's push API (`https://exp.host/--/api/v2/push/send`)
- Handles `DeviceNotRegistered` by clearing the token from the user row
- All notification sends log to `notifications_log` table for debugging

Token refresh on mobile: every app open, fetch the current token via `expo-notifications`, PATCH it to `/users/me`. Backend stores it, no other action.

## Backend endpoints

Router `app/routers/reminders.py`:

- `GET /reminders` — list current user's reminders across all cars, sorted by due_date
- `POST /reminders/{id}/complete` — marks done, creates a `history_entries` row, the daily job will create the next cycle
- `POST /reminders/{id}/dismiss` — user doesn't want this reminder

## Mobile

Maintenance tab `apps/mobile/app/(tabs)/maintenance.tsx`:

- Three sections: Overdue (red), Due soon (amber), Upcoming (neutral)
- Each row: icon for type, label, due date as relative ("in 12 days", "3 days ago"), tap to expand
- Expanded card shows: explanation of what this reminder is, "Mark as done" button, "Dismiss" button
- Pull to refresh

When user taps "Mark as done", show a brief sheet: "Done today? Or another date?" with cost input (optional). Submits to `/reminders/{id}/complete`.

Empty state: "Once you've added a car, we'll track everything for you." with link to onboarding if no car exists.

## Permission timing

The notification permission prompt fires the **first time** a user creates a reminder or sets up their first car with `nct_mot_due` populated — not on launch. Wrap the prompt in a rationale screen: "We'll let you know when your NCT, service, or tyres need attention. Nothing else." Two buttons: "Turn on" (calls OS prompt) and "Not now".

If the user denied at OS level, show an inline banner in the maintenance tab linking to Settings.

## Tests

`tests/test_reminders.py`:
- Calculation functions covered for: missing dates, very old cars, edge cases (Feb 29)
- Daily job is idempotent — running twice doesn't duplicate
- Completing a reminder creates a history entry and the next cycle on next job run
- Notification token cleared on `DeviceNotRegistered`
- Notification not sent twice within 7 days for the same reminder

## Done when

- I add a car with NCT due in 10 days, run the job, and a push fires on my phone
- Marking the reminder done creates a history entry
- The next day's job creates the next cycle
- Disabling notifications at OS level shows the banner
