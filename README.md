<div align="center">

<img src="gym_pulse/public/images/gympulse-logo.svg" width="72" alt="GymPulse logo">

# GymPulse

**Fitness club management for Frappe**

Memberships with Freeze, Upgrade and Renewal · QR Code Check-in · Class Timetable with Waitlists · Personal Training · Body Assessments · Member Portal · Churn Analytics

![Frappe](https://img.shields.io/badge/Frappe-v14%20%7C%20v15%20%7C%20v16-0089FF?logo=frappe&logoColor=white)
![ERPNext](https://img.shields.io/badge/ERPNext-optional-2F9E44)
![Socket.io](https://img.shields.io/badge/Realtime-Socket.io-010101?logo=socketdotio&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-yellow)

</div>

---

GymPulse runs a gym, a fitness studio or a chain of clubs:
- **The front desk** sells memberships (time-based plans and visit packs, promo codes, joining fees), takes payments, and freezes, upgrades, renews or terminates memberships with all the date and money maths done for it.
- **Members check in with a QR code**: the **Check-In Kiosk** reads membership cards with a USB scanner or the tablet camera, and the **Door QR Code** lets members check themselves in by scanning a rotating code with their phone. Every way in follows the same rules (plan, branch, premium zones, access hours, payments, waiver, occupancy) and refusals are logged.
- **Classes** come from weekly schedules. Booking a class respects its capacity: when it is full, members join a waitlist and move up automatically when someone cancels in time. Late cancellations and no-shows count as strikes.
- **Trainers** run classes, personal training packages and sessions (with a calendar and double-booking checks), body assessments with progress tracking, and workout plans.
- **Members** join online at `/join`, then use `/my-gym` for their QR card, bookings, freezes, renewals, progress and workout plan.
- **Managers** watch retention: every member gets a nightly **churn risk score**, and the reports cover monthly churn and retention, attendance heat maps, class utilisation, revenue and trainer performance.

It runs on **plain Frappe**. When **ERPNext** is installed as well, each payment can be posted as a draft **Journal Entry** (payment mode account, membership and personal training income, tax).

## Table of contents

- [Features](#features)
- [How a membership flows](#how-a-membership-flows)
- [Modules and DocTypes](#modules-and-doctypes)
- [Installation](#installation)
- [Getting started](#getting-started)
- [Check-in: kiosk and door code](#check-in-kiosk-and-door-code)
- [Membership maths](#membership-maths)
- [Classes, waitlists and no-shows](#classes-waitlists-and-no-shows)
- [Churn and attendance analytics](#churn-and-attendance-analytics)
- [Member portal](#member-portal)
- [Roles and permissions](#roles-and-permissions)
- [Reports, screens and dashboard](#reports-screens-and-dashboard)
- [Automation](#automation)
- [ERPNext integration (optional)](#erpnext-integration-optional)
- [API](#api)
- [Running tests](#running-tests)
- [Project structure](#project-structure)
- [Technical highlights](#technical-highlights)
- [Roadmap](#roadmap)
- [Screenshots](#screenshots)
- [License](#license)

## Features

### Memberships
- **Plans**: time-based (days, weeks, months or years) or visit packs (for example 10 visits within 90 days), plus a free trial that can be taken once per person.
- **What a plan includes**: branches, premium zones (pool, spa), off-peak access hours, a daily visit limit, all, selected or no classes, a monthly class allowance, and its freeze rules.
- **Pricing**:
  - promo codes (percent or amount, valid dates, uses, once per member, new members only, plan restrictions, joining fee waived)
  - an extra discount, capped for the front desk and unlimited for managers
  - tax, included in the price or added on top
- **Freeze**:
  - a member can be frozen for medical reasons, travel and so on, within the plan's rules (shortest freeze, total days, number of freezes, optional fee)
  - the frozen days are added to the end of the membership
  - class bookings during the freeze are cancelled
  - "Back Early" gives the unused days back
- **Upgrade or change plan**: the unused part of the current plan becomes a credit on the new one. A preview shows the dates, the credit and what is left to pay. Changes to a cheaper plan are a setting.
- **Renewal**:
  - manual from the desk, online by the member, or automatic for memberships set to renew
  - the renewal follows on from the end date, with no joining fee and an optional loyalty discount
  - reminder emails go out 7, 3 and 1 days before expiry (configurable)
- **Extra days**: gym closures and referral rewards extend memberships, and managers can add compensation days. Each one is recorded on the membership and undone when its source is cancelled.
- **Termination**: a manager can end a membership early with a reason. Its upcoming bookings are cancelled.
- **Payments**: Gym Payments are shared over a member's open memberships and training packages, oldest first, and print as receipts. A membership cannot be cancelled while payments are allocated to it.

### Check-in
- **Check-In Kiosk** (desk page):
  - reads membership card QR codes from a USB or Bluetooth scanner, or from the tablet camera
  - also finds members by typed name, member ID or phone number
  - shows a big green or red result with the member's photo and a beep, plus anything the desk should mention: birthday, membership ending, visits left, amount due, health clearance
- **Door QR Code** (desk page on a screen at the entrance): the code changes every 30 seconds, so a photo of it soon stops working. Members scan it with their phone camera and are checked in after logging in.
- **The rules**: blocked member, branch closure, opening hours, membership status (not started, frozen, ended, waiting for payment), waiver, overdue payment, branch, premium zone, plan access hours, visits left, visits per day, branch capacity.
- **Live occupancy**: who is inside right now (with automatic check-out after a few hours) and live updates on every open screen.
- **Class attendance**: a member who checks in just before a booked class is marked as attended automatically.

### Classes
- **Class Schedules** (class, trainer, studio, time and weekdays) create the dated **Class Sessions** two weeks ahead. They skip closed days, and **Update Upcoming Sessions** applies changes to sessions already created.
- **Studio and trainer clashes** are refused, including clashes with a trainer's personal training sessions.
- **Booking rules**:
  - the membership must cover the class date and not be frozen then
  - the plan must include the class, at that branch
  - the plan's monthly class allowance
  - no double booking, and no two classes at the same time
  - a booking window, and a limit on upcoming bookings
- **Capacity and waitlist**: the session row is locked while a place is taken. When the class is full, members join a numbered waitlist and move up when someone cancels in time (but not in the last hour).
- **Late cancellations and no-shows**: count as strikes. Three in 30 days pause online booking for a week (all configurable). The desk can still book, and can let a late cancellation off.
- **Class Timetable** (desk page): the week at a glance with how full each class is. Click a class for its roster, attendance, bookings and cancellation. A calendar view supports drag and drop.

### Coaching
- **Personal training packages** (for example 10 sessions within 90 days) sold as submittable subscriptions with payments.
- **PT sessions**:
  - shown in a calendar
  - checked against the trainer's working hours (an explicit tick allows exceptions)
  - no double booking of the trainer or the member
  - a package's sessions can't be over-booked
- **Body assessments**:
  - BMI and category, fat and lean mass, resting energy (Mifflin-St Jeor), waist-to-hip ratio, blood pressure category
  - fitness tests, and changes since the previous assessment
  - a progress chart on the member form and a printable progress report
- **Workout plans** built from an exercise library, grouped by training day, shown on the member portal and printable.
- **Trainers**: specialities, certifications (managers are reminded before they expire), working hours and pay rates for classes and personal training.

### Retention
- A **churn risk score** for every member, every night:
  - from absence, a falling visit rate, a membership ending without a renewal, overdue payments, freezes and no-shows
  - shown with reasons on the member, the Front Desk and the Churn Risk report
- **"We miss you"** emails after a long absence and **birthday** greetings, for members who agree to marketing emails.
- **Referral rewards**: free days for the member who brought a friend.

## How a membership flows

```
Online sign-up (/join) ─┐
Front desk sale ────────┴─► Gym Membership (draft) ──submit──► Scheduled ──start date──► Active
                                     │                                                      │
                     paid by Gym Payments (allocated, oldest first)          ┌──────────────┼──────────────┬───────────────┐
                                                                             ▼              ▼              ▼               ▼
                                                                    Freeze (Frozen,   Upgrade / change   Renewal       Terminate
                                                                    days added to     plan (credit,      (follows on,  (ends early)
                                                                    the end)          new membership)    or automatic)
                                                                             │              │              │
                                                                             ▼              ▼              ▼
                                                                          Active      Plan Changed   Expired ─► next membership
```

The nightly job moves statuses with the calendar (Scheduled → Active → Expired, Frozen and back), and keeps each member's summary up to date: status, current plan, valid until (following renewals), amount due, visits, churn risk.

## Modules and DocTypes

| Module | DocTypes |
|---|---|
| **Gym Setup** | GymPulse Settings, Gym Branch, Gym Zone, Gym Studio, Gym Closure, Gym Payment Mode (+ Gym Branch Hours) |
| **Gym Memberships** | Gym Member, Gym Membership Plan, Gym Membership, Gym Membership Freeze, Gym Promo Code, Gym Payment (+ Gym Plan Branch, Gym Plan Zone, Gym Plan Class Type, Gym Membership Extension, Gym Promo Code Plan, Gym Payment Allocation) |
| **Gym Access** | Gym Check In |
| **Gym Classes** | Gym Class Type, Gym Class Schedule, Gym Class Session, Gym Class Booking |
| **Gym Coaching** | Gym Trainer, Gym PT Package, Gym PT Subscription, Gym PT Session, Gym Body Assessment, Gym Exercise, Gym Workout Plan (+ Gym Trainer Speciality, Gym Trainer Availability, Gym Trainer Certification, Gym Workout Plan Exercise) |

That is 35 DocTypes, plus 4 desk pages, 2 calendar views, 9 script reports, 8 number cards, 4 dashboard charts, 6 print formats, 5 web pages, 7 email templates and a workspace.

## Installation

Use the branch that matches your bench:

| Branch | Frappe | ERPNext (optional) | Python |
|---|---|---|---|
| [`version-16`](https://github.com/usama425/GymPulse-/tree/version-16) | v16 | v16 | 3.14 |
| [`version-15`](https://github.com/usama425/GymPulse-/tree/version-15) | v15 | v15 | 3.10 or newer |
| [`version-14`](https://github.com/usama425/GymPulse-/tree/version-14) | v14 | v14 | 3.10 or newer |

```bash
cd ~/frappe-bench

# get the app (the branch must match your Frappe version)
bench get-app https://github.com/usama425/GymPulse- --branch version-16

# install on any site (ERPNext is optional)
bench --site your-site.local install-app gym_pulse
bench build --app gym_pulse
bench --site your-site.local migrate
```

Requirements:
- Frappe v14, v15 or v16, with the socket.io server and the scheduler running (both are part of every standard bench)
- ERPNext v14, v15 or v16, optional
- No extra Python packages: QR codes are drawn with PyQRCode, which ships with Frappe

On install, GymPulse creates:
- **Roles**: Gym Manager, Gym Front Desk, Gym Trainer, and Gym Member (website only)
- **Branch**: "Main Branch" (code MB) with opening hours and a 120-member capacity, and "Studio 1"
- **Zones**: Gym Floor and Group Studio (every plan), Swimming Pool and Spa and Sauna (premium plans only)
- **Plans**: Free Trial, Monthly Standard, Premium Monthly (pool and spa, unlimited classes), Off-Peak (10:00 to 16:00), Annual Standard and a 10-Visit Pack
- **8 class types** (Spin, HIIT, Yoga, Pilates, Body Pump, Zumba, Boxing, Aqua Fit), **2 personal training packages**, **22 exercises** and 4 payment modes
- **GymPulse Settings** with sensible defaults and a starter waiver

## Getting started

1. Open **GymPulse** from the apps screen (the sidebar on v14), or go to `/desk/gympulse`.
2. To try everything at once, open **GymPulse Settings** and click **Load Sample Data**. It builds the sample gym in the background (about a minute):
   - two branches with studios and a pool, four trainers with working hours and certificates, and eight weekly classes
   - 30 members on every kind of plan, with renewal chains, a freeze running now and one booked ahead, an upgrade done today, a renewal booked in advance, a referral reward and two online sign-ups waiting for payment
   - payments, including part-paid and overdue ones
   - six weeks of check-ins (some members fading away, so the churn scores have something to say) and two weeks of past classes with attendance and no-shows
   - next week's bookings, one class full with a waitlist
   - personal training with sessions done and booked, body assessments showing progress, and workout plans
3. For your own gym: set the **Gym Name**, logo and tax in the settings, then edit the **Branch** (opening hours, capacity), add **Studios** and **Trainers** (with their working hours), and adjust the **Plans**.
4. Create **Class Schedules**; the sessions for the next two weeks appear straight away.
5. Put the **Check-In Kiosk** on the front desk computer or a tablet (a USB QR scanner works like a keyboard), and the **Door QR Code** on a screen at the entrance.
6. Print **membership cards** from the member form (or let members use the QR code in `/my-gym`), and work from the **Front Desk** page.

## Check-in: kiosk and door code

Every member has a random card code (`GYMPULSE:` + 32 hexadecimal characters) printed as a QR code on the membership card and shown in `/my-gym`. A lost card is replaced with one click, and the old code stops working at once.

**Kiosk**: the scanner "types" the code and presses Enter. `api.kiosk_scan` finds the member (card code, member ID, phone number or name search) and runs the check-in rules. Allowed and refused attempts are both stored as **Gym Check In** records, with the reason for a refusal.

**Door code**: the screen at the door shows a QR code for a URL like `/gym-check-in?b=MB&t=…`, where the token is:

```
token = HMAC-SHA256(secret, "<branch code>|<zone>|<window>")[:20]      window = floor(unix time / 30 s)
```

The secret is generated at install and kept encrypted in the settings, and **Reset Door Code Secret** replaces it. The member's phone opens the URL. After logging in (if needed), the page POSTs the token. The server accepts the codes shown in the last three minutes, which is time enough to log in, and then applies exactly the same rules as the kiosk. A second scan within five minutes just says welcome again.

**Rules, in order**: blocked → branch closed today → outside opening hours → no membership, waiting for payment, not started, frozen (with the date it ends), ended or out of visits → waiver not signed → payment overdue (past the due date, a setting) → plan not valid at this branch → premium zone not in the plan → outside the plan's access hours → visits per day used → branch full.

## Membership maths

### Dates
```
plan end      = start + plan length − 1 day                       (1 month from 15 Jan → 14 Feb)
visit pack    = start + days valid − 1 day
end date      = plan end + extra days (freezes, closures, referrals, compensation)
                cut short by a plan change (yesterday) or a termination (the last day)
renewal start = the day after the current end date (or today, when that is long past)
```
When the end date moves (a freeze is added, ended early or cancelled), a renewal that follows on moves with it, so two memberships never overlap.

### Price
```
discount      = promo code (percent or amount, never more than the price) + extra % on what is left
credit        = from the previous plan, at most the discounted price
subtotal      = price − discount − credit + joining fee (none on renewals and plan changes)
tax           = included: subtotal − subtotal / (1 + rate)     added: subtotal × rate
amount due    = total + fees added later (freeze fees);  outstanding = amount due − payments
```

### Upgrade credit
```
credit = (price − discount) × days left (including today) / days in the membership period
visit packs: (price − discount) × visits left / visits included
```
The old membership ends yesterday with the status **Plan Changed**, and the new one starts today. Upcoming class bookings move to the new membership when the new plan includes them, and are cancelled otherwise. Cancelling the new membership restores the old one.

### Freeze rules
A freeze must start while the membership runs (not in the past, unless a manager enters it; online freezes need a day's notice). It must be at least the plan's shortest freeze, stay within the plan's total frozen days and number of freezes, and not overlap another freeze.

## Classes, waitlists and no-shows

```
book:    lock the session row ─► rules (membership, freeze, plan, branch, monthly allowance, duplicates,
         clashes, booking window, upcoming bookings, no-show pause) ─► Booked if a place is free,
         else Waitlisted (numbered) while the waitlist has room, else "full"
cancel:  more than 2 h before → Cancelled, the first person on the waitlist moves up (until 1 h before)
         later → Late Cancel (a strike, unless the desk lets it off)
end:     every 15 minutes, finished classes are completed: Booked → No Show, Waitlisted → Cancelled
pause:   3 strikes within 30 days → online booking paused for 7 days after the last one
```
A check-in up to 30 minutes before (or 15 after) the start marks the booking as attended. Trainers can also take attendance from the roster.

## Churn and attendance analytics

**Churn risk score** (0 to 100), recalculated nightly for members with a running membership:

| Signal | Points |
|---|---|
| No visit for 21+ days (10+ days, 5+ days) | 40 (25, 10) |
| Never visited, 7+ days after joining | 35 |
| Visits in the last 4 weeks at most half of the 4 weeks before (or at most three quarters) | 20 (10) |
| Membership ends within 14 days, not renewed, not on auto-renew | 20 |
| Payment overdue | 10 |
| Frozen | 5 |
| 2+ class no-shows in 30 days | 5 |

50 and over is **High**, 25 and over **Medium**. The thresholds are settings, and the reasons are stored with the score.

**Monthly churn report**: each member's membership periods are merged when the gap between them is at most the grace period (14 days, a setting). A member is **lost** in the month their merged period ends, once the grace period has passed without a new membership.

```
churn rate = lost ÷ (members at the start of the month + new members)     retention = 100 − churn rate
```

**Attendance Analysis** shows the average check-ins per weekday and hour as a heat map, or day by day with unique members, refusals and the average stay.

## Member portal

| Page | Who | What |
|---|---|---|
| `/gym-plans` | everyone | the plans sold online, with prices, highlights and a Join button |
| `/join` | visitors | plan, start date, promo code (checked live), details, emergency contact, health questionnaire (PAR-Q), waiver accepted by typing your name. A free plan starts at once; a paid one waits for payment at the desk. A website login is created and emailed |
| `/my-gym` | members | QR card, status, valid until, visits left, amount due, visits this month and weekly streak, upcoming bookings (cancel), renew online, freeze online, progress (assessments and a weight chart), workout plan, recent visits |
| `/gym-classes` | everyone; members book | the week's classes with places left; book, join the waitlist, cancel |
| `/gym-check-in` | members | where the door code leads: checks the member in and shows the result |

Members land on `/my-gym` after logging in (`role_home_page`), and the pages are also in the portal menu. Every member endpoint finds the member from the logged-in user, never from a parameter. Visitor endpoints are rate limited per IP address.

## Roles and permissions

| Role | Can |
|---|---|
| **Gym Manager** | everything, including cancelling memberships and payments, terminations, extra days, discounts over the front desk limit, downgrades, the sample data and the settings |
| **Gym Front Desk** | members, memberships (create and submit), freezes, payments, check-ins, class bookings and sessions, the kiosk, door code and front desk pages |
| **Gym Trainer** | classes and attendance, personal training, body assessments, workout plans and exercises; reads members |
| **Gym Member** | website only: their own card, bookings, freezes, renewals, progress and workout plan |

- **Health data is field-level protected**: the PAR-Q answers, medical notes and the doctor's clearance are at permission level 1, visible to managers and trainers only. The front desk sees only the computed **Health Check** flag ("Clearance Needed" or "Cleared").
- **Row-level rule**: a trainer with no wider role sees only their own personal training sessions and workout plans (`permission_query_conditions` + `has_permission`).
- Every desk endpoint checks roles or document permissions itself.

## Reports, screens and dashboard

**Desk pages**:
- **Gym Front Desk**: who is inside (live), check-ins and refusals today, today's classes with fill bars and rosters, memberships ending this week (renew), overdue payments (take payment), online sign-ups to activate, birthdays, and members at high risk
- **Check-In Kiosk**, **Door QR Code** and **Class Timetable** (see above)

**Script reports**:

| Report | Shows |
|---|---|
| Gym Membership Expiry | memberships ending in a period, not renewed yet, with contact details, last visit and churn risk |
| Gym Membership Churn | members at the start, new, lost and at the end of each month, churn and retention rates (chart) |
| Gym Churn Risk | members by risk score with the reasons, days since their last visit and visits in 30 days |
| Gym Outstanding Dues | memberships and training packages owing money, with aging buckets (chart) |
| Gym Revenue Summary | payments by month, week or day, split into memberships and personal training and by payment mode |
| Gym Plan Performance | per plan: active members, new sales, renewals, changes to and away from it, freezes, revenue and visits per member per week |
| Gym Attendance Analysis | busiest hours heat map, or day by day |
| Gym Class Utilisation | by class, trainer, time slot, weekday or studio: fill rate, attendance, average class size, no-show rate, late cancels |
| Gym Trainer Performance | classes taught, average attendance and fill, PT sessions and no-shows, class pay, PT pay and the total |

**Dashboard**: 8 number cards (members inside, check-ins today, classes today, active members, new this month, ending this week, high churn risk, outstanding dues) and 4 charts (daily check-ins, members by plan, payments received, bookings by class) on the **GymPulse** workspace.

**Print formats**:
- **Membership Card**: card size, with photo and QR code
- **Membership Agreement**: plan terms in plain language, price build-up, waiver and the member's signature
- **Payment Receipt**
- **Body Assessment**: first, previous and current results side by side
- **Class Roster**: sign-in sheet
- **Workout Plan**

## Automation

| When | Job |
|---|---|
| Every 15 minutes | Finish classes that have ended (no-shows, close waitlists); send class reminders (3 hours before, a setting) |
| Hourly | Check members out automatically after 4 hours (a setting) |
| Daily | Membership and freeze statuses → automatic renewals → renewal reminders → training package expiry → class sessions for the next 14 days → churn scores → "we miss you" emails → birthday emails → trainer certificate reminders |

The daily steps run in that order. Each runs in its own savepoint, so one failure is logged without stopping the rest.

Real-time (Socket.io):
- `gym_check_in` updates the kiosk, front desk and door screens
- `gym_class_update` updates the timetable and open class forms
- `gym_alert` shows desk pop-ups, for example when an online sign-up is waiting

Events are published after the transaction commits, and only to desk users.

## ERPNext integration (optional)

With ERPNext installed, GymPulse adds:
- an **Accounting** tab in GymPulse Settings: Post Payments to ERPNext, Company, Cost Center, Membership Income Account, Personal Training Income Account, Tax Account
- an **Account** field on each Gym Payment Mode
- a **Journal Entry** link on Gym Payment

When posting is on, each submitted payment becomes a draft Journal Entry:
- the payment mode's account is debited
- the income accounts are credited with the net amount, split between memberships and personal training
- the tax inside each payment goes to the tax account

Cancelling the payment deletes a draft entry, and refuses while the entry is submitted. Cancelling or deleting the Journal Entry clears the link. The fields are added on install and on every migrate, so ERPNext can also be installed later.

## API

Desk (`gym_pulse.api`, role and permission checked):

| Method | Does |
|---|---|
| `kiosk_scan(code, branch, zone)` / `check_in_member(member, branch, zone)` / `check_out(check_in)` | check-in and check-out |
| `kiosk_status(branch)` / `front_desk(branch)` / `door_code(branch, zone)` | data for the live pages |
| `renew_membership` / `plan_change_preview` / `change_plan` / `terminate_membership` / `add_membership_days` | membership actions |
| `freeze_preview` / `create_freeze` | freezes |
| `amounts_due(member)` / `record_payment(...)` / `activate_membership(...)` | payments |
| `timetable(...)` / `session_roster` / `book_member` / `cancel_booking` / `mark_attendance` / `complete_session` / `cancel_session` / `create_sessions` | classes |
| `move_session` / `move_pt_session` | calendar drag and drop |
| `set_pt_status` / `member_progress` / `subscriptions_for` | coaching |

Website (`gym_pulse.member_api`): `check_promo` and `join` (visitors, rate limited), `book_class`, `cancel_class`, `request_freeze`, `renew_online`, `self_check_in` (members, POST only).

## Running tests

```bash
bench --site your-site.local set-config allow_tests true
bench --site your-site.local run-tests --app gym_pulse
```

The suite covers:
- **`tests/test_calculations.py`** (38 tests, pure functions, no database needed):
  - plan dates, inclusive and exclusive tax, promo and credit order, payment states, oldest-first allocation
  - membership and member statuses, renewal reminders, renewal start, upgrade credit
  - freeze rules, windows and statuses
  - opening and access hours, every check-in rule in order, desk alerts, scan parsing, the rotating door token
  - schedule dates, booking window, capacity and waitlist, late cancellation, waitlist cut-off, no-show pause
  - trainer hours, training packages and pay, BMI, resting energy and blood pressure
  - churn risk, period merging, monthly churn, weekly streak
- **Gym Membership** (9 tests): price and member summary, renewal, a freeze moving the renewal (and back on cancel), freeze rules, upgrade credit, overlaps, one trial per person, cancellation with payments, referral reward.
- **Gym Check In** (6 tests): allowed and repeat scans, logged refusals, a visit pack running out, overdue payment, frozen membership, class attendance from a check-in.
- **Gym Class Booking** (5 tests): waitlist when full, moving up on cancellation, late cancellation, monthly allowance, no-show pause for online booking.
- **Gym Payment** (3 tests): part payment and cancellation, overpayment, oldest-first sharing.
- **Gym PT Session** (2 tests): package limit, trainer double booking.

Integration tests build a small gym of their own (an always-open branch, a studio, a trainer, a class and four plans) inside the test transaction and roll it back after each test.

## Project structure

```
gym_pulse/
├── gym_pulse/
│   ├── hooks.py                    # apps screen, assets, install hooks, portal menu, row-level permissions, scheduler, JE hooks, jinja
│   ├── install.py                  # roles, branch, zones, plans, classes, PT packages, exercises, settings, ERPNext fields
│   ├── api.py                      # desk endpoints: check-in, front desk, memberships, payments, classes, coaching
│   ├── member_api.py               # website endpoints: join, promo check, bookings, freeze, renew, self check-in
│   ├── tasks.py                    # 15-minute, hourly and daily jobs
│   ├── utils/
│   │   ├── calculations.py         # pure rules: dates, prices, freezes, check-in decision, door token, bookings, body metrics, churn
│   │   ├── memberships.py          # membership engine: pricing, statuses, extra days, renewals, plan changes, summaries
│   │   ├── access.py               # check-in engine: lookups, decision, kiosk card, check-out, door code, occupancy
│   │   ├── classes.py              # sessions, schedules, booking rules, waitlist, attendance, timetable, roster
│   │   ├── payments.py             # allocations and paid / outstanding amounts
│   │   ├── coaching.py             # PT packages and sessions, body assessments, trainers
│   │   ├── retention.py            # churn scores, win-back and birthday emails, certificate reminders, churn periods
│   │   ├── accounting.py           # optional ERPNext Journal Entry per payment
│   │   ├── demo.py                 # Load Sample Data
│   │   └── qr.py, emails.py, messages.py, notify.py, permissions.py, settings.py, dashboard.py, jinja.py
│   ├── gym_setup/                  # settings, branches, zones, studios, closures, payment modes
│   ├── gym_memberships/            # members, plans, memberships, freezes, promo codes, payments, workspace, 6 reports, 3 print formats
│   ├── gym_access/                 # check-ins, Check-In Kiosk + Door QR Code + Front Desk pages, Attendance Analysis
│   ├── gym_classes/                # class types, schedules, sessions, bookings, Class Timetable, calendar, Class Utilisation, roster
│   ├── gym_coaching/               # trainers, PT, assessments, exercises, workout plans, calendar, Trainer Performance, 2 print formats
│   ├── public/                     # desk + web CSS, shared JS (dialogs, roster, status colours, alerts), logo
│   ├── templates/emails/           # membership, renewal reminder, freeze, class booking, we miss you, birthday, receipt
│   ├── www/                        # /gym-plans, /join, /my-gym, /gym-classes, /gym-check-in
│   └── tests/                      # pure rules tests and test data builders
├── pyproject.toml
└── README.md
```

## Technical highlights

- **One check-in engine, three front doors**: kiosk scans, phone scans of a rotating HMAC door code, and desk entries all go through the same pure decision function, with refusals logged.
- **QR codes without extra dependencies**: PyQRCode (bundled with Frappe) draws SVG for the screens, the portal and the PDFs.
- **Membership dates rebuilt from their parts** (plan end + extra days, cut short by a change or termination). Freezes, closures and referral rewards are rows that can be undone, and renewals move with the end date, so memberships never overlap.
- **Pro-rata upgrades** with a live preview, credit capping and booking hand-over.
- **Concurrency-safe class booking**: a row lock on the session, a numbered waitlist, promotion with re-checked rules, and a cut-off before the class.
- **Money always recalculated from source**: paid and outstanding amounts are rebuilt from submitted allocations, and the documents being paid are locked at submit so they can't be overpaid.
- **Field-level privacy for health data** (permission level 1) with a derived flag the front desk can see, plus a row-level rule for trainers.
- **Retention analytics** as tested pure functions: a weighted churn score with stored reasons, and monthly churn from merged membership periods with a grace window.
- **Website for members** with rate-limited visitor endpoints, member identity taken from the session, and a server-side SVG progress chart.
- **Works on first install**:
  - roles, a branch with hours, zones, six plans, class types, PT packages, exercises and payment modes are created on install
  - one-click sample data runs through the real flows
  - email and ERPNext are optional

## Roadmap

- [ ] Online payments for sign-ups and renewals (payment gateway)
- [ ] Recurring monthly billing with direct debit
- [ ] Family and corporate memberships (one payer, several members)
- [ ] Guest passes included in plans
- [ ] Equipment maintenance log for the gym floor
- [ ] SMS / WhatsApp reminders

## Screenshots

_Add screenshots of the Check-In Kiosk (green and red results), the Door QR Code screen, the Front Desk page, the Class Timetable with a roster, a membership with the upgrade preview, the member portal and the churn report here._

## Contributing

Bug reports, ideas and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the development setup, code style and how to run the tests, and use the [issue forms](https://github.com/usama425/GymPulse-/issues/new/choose) to report a bug or request a feature.

Security problems should be reported privately as described in [SECURITY.md](SECURITY.md).

## License

MIT. See [license.txt](license.txt).
