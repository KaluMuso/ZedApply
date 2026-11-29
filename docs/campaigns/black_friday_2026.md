# Black Friday weekend special 2026: 30 days free

Status: DRAFT. Nothing has been sent and no account has been changed. Owner approval needed.

## What users get (owner decisions)
1. FREE users: the Professional plan free for 30 days, until 29 December 2026 (end of that day, Lusaka time).
   Professional (from `tier_config` / `tier_gating.py`): 125 matches a month (Free: 3), AI cover letters, tailored CV per match.
2. PAID users: keep their plan, +30 days added to the current paid period.
3. Match quotas reset (fresh monthly allowance). Nothing is deleted: CVs, saved jobs, applications and matches stay.
4. One personal WhatsApp per user, about 25 to 30 seconds apart, plus one email only to users whose email notifications are on when it is sent.

## WhatsApp: FREE users (max 500 characters)
```
Hi {name}, it's King from ZedApply. As a thank-you this Black Friday weekend, your account now has *Professional* free for 30 days, until 29 December 2026. That means 125 job matches a month (Free has 3), AI cover letters, and a tailored CV for each match. I've also reset your monthly match count so you start fresh. Nothing to pay or set up: just log in at https://zedapply.com. On 30 December your account goes back to Free. Reply STOP if you'd rather not get messages like this.
```
(482 characters with a typical first name.) `{name}` is the first name, or `there` when the saved name is blank or a placeholder such as N/A or PROGRESS.

## WhatsApp: PAID users
```
Hi {name}, it's King from ZedApply. Thank you for being a paying member. For Black Friday weekend I've added 30 days to your {plan} plan at no cost, so it now runs until {new end date}. I've also reset your monthly match count so you start fresh. Nothing to do on your side. Reply STOP if you'd rather not get messages like this.
```

## Email: FREE users
Subject: Professional is free on ZedApply until 29 December

Hi {name},

As a thank-you this Black Friday weekend, your ZedApply account now has the Professional plan free for 30 days, until 29 December 2026.

- 125 job matches a month (the Free plan has 3)
- AI cover letters
- A tailored CV for each match

We have also reset your monthly match count, so you start with a fresh allowance. There is nothing to pay and nothing to set up. Just log in and use it.

Open ZedApply: https://zedapply.com

On 30 December your account returns to the Free plan unless you choose to upgrade. Your CV, saved jobs, applications and matches are not touched.

Thank you for being part of ZedApply.
King

(footer) You are getting this because email notifications are on for your ZedApply account. To stop emails like this, turn them off in Settings > Notifications (https://zedapply.com/settings).

## Email: PAID users
Subject: We added 30 days to your ZedApply {plan} plan

Thank you for being a paying ZedApply member. For Black Friday weekend we have added 30 days to your {plan} plan at no cost. It now runs until {new end date}. We have also reset your monthly match count so you start with a fresh allowance. There is nothing you need to do. Same footer as above.

## Opt-out
- WhatsApp: users reply STOP. This is NOT automated in the app: the owner must handle STOP replies by setting the user's alerts off (Settings > Notifications, or `users.alert_frequency='muted'` / `whatsapp_alerts=false`).
- Email: unsubscribe line points to Settings > Notifications (`email_notifications_enabled`).
- Already muted users (`alert_frequency='muted'`), users with WhatsApp alerts off, unverified or malformed numbers are never messaged.

## Runbook (run in this order, only after approval and after migration 197 is applied)
```bash
cd apps/backend
# 1. Apply infra/supabase/migrations/197_black_friday_trial.sql (new tables/columns, fixed downgrade RPC)
# 2. Dry runs (read-only, aggregate output, no personal data)
python scripts/black_friday_trial.py
python scripts/black_friday_announce.py
# 3. Grant: free -> Professional until 29 Dec, paid +30 days, quota reset, audit rows in plan_grants
python scripts/black_friday_trial.py --apply
# 4. Announce: WhatsApp queued ~25-30 s apart via notification_queue, email to opted-in users
python scripts/black_friday_announce.py --apply          # refuses outside 08:00-19:00 Lusaka
```
Both scripts are idempotent: a second run changes and sends nothing (`plan_grants`, `campaign_sends`).
The queue dispatcher (n8n WhatsApp queue processor) must be running for WhatsApps to leave the queue.

## Ending
Read-time: `tier_gating.resolve_effective_tier` treats `subscription_expires_at` in the past as Free, so the trial ends on time even if the cron does not run. The 03:00 UTC downgrade then tidies the rows. The renewal-reminder email skips campaign trials.

## n8n: the expiry workflow
Production has two workflows named "Subscription Expiry Downgrade": `lv8kUUl8EACscmXo` (ACTIVE, the one the app lists) and `OATxD2UWhGfwoq0r` (inactive duplicate). Leave the duplicate off. A pg_cron fallback `zedcv-downgrade-expired-subscriptions` (03:00 UTC) was verified live on 2026-07-03 (migration 168).
