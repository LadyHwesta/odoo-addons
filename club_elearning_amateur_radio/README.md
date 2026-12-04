# eLearning: Amateur Radio Club Pack

A pure-data module: installing it drops a ready-built course,
*"Amateur Radio: Licences, Call Signs & Zones"*, into Odoo's **eLearning**
app - the course for the Amateur Radio Club Pack (`club_amateur_radio`).

## What's in the course

Looking up a call sign from the FCC (callook.info), what a lookup
overwrites versus only fills in when blank, the daily expiry-warning sweep
plus its settings, evacuation zones, and what the pack adds to the Club
app's Member Roster and the My Club portal page. A 5-question quiz at the
end.

Screenshots in `static/img/` come from a local test database with sample data.

## Access

Gated (`visibility="members"`, `enroll="invite"`); everyone in
`membership.group_membership_manager` is auto-enrolled via
`enroll_group_ids`. `club_amateur_radio` itself has no dedicated security
group (its fields are visible to any internal user) - the membership
managers group is the closest fit for "whoever actually does this job."

## Dependencies

Only `website_slides` + `club_amateur_radio`.
