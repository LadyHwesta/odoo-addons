import logging
import re
from datetime import datetime, timedelta, timezone

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.misc import format_datetime

from .club_netcontrol import NetcontrolError

_logger = logging.getLogger(__name__)

AT_ONCE = 50        # NetControl's limit
RECENT_DAYS = 30    # how long NetControl's later corrections are looked for


def _utc(value):
    return datetime.fromisoformat(value).astimezone(timezone.utc).replace(tzinfo=None) if value else False


def _base_callsign(callsign):
    """W7PAT for W7PAT/M, VE7/W7PAT or W7PAT-9."""
    return max(re.split(r"[/-]", (callsign or "").strip().upper()), key=len)


class ClubNetReport(models.Model):
    """A copy of a finished net from NetControl. Read-only: corrections are
    made there, and come over with the next update."""

    _name = "club.net.report"
    _description = "Net report"
    _order = "started_at desc, id desc"

    name = fields.Char(string="Net", required=True, readonly=True)
    title = fields.Char(readonly=True)
    active = fields.Boolean(default=True, readonly=True)
    # Which NetControl, and which club there: its numbers mean nothing elsewhere.
    source = fields.Char(required=True, readonly=True)
    netcontrol_id = fields.Integer(required=True, readonly=True)
    net_type = fields.Selection([("ham", "Amateur"), ("gmrs", "GMRS")], readonly=True)
    is_activation = fields.Boolean(string="Activation", readonly=True)
    frequency = fields.Char(readonly=True)
    started_at = fields.Datetime(string="Started", required=True, readonly=True, index=True)
    ended_at = fields.Datetime(string="Ended", readonly=True)
    timezone = fields.Char(readonly=True, help="Where the net is, from its schedule in NetControl.")
    duration = fields.Integer(string="Minutes", compute="_compute_duration", store=True)
    ncs_callsign = fields.Char(string="Net Control Call Sign", readonly=True)
    ncs_name = fields.Char(string="Net Control Name", readonly=True)
    ncs_partner_id = fields.Many2one("res.partner", string="Net Control", readonly=True, index="btree_not_null", ondelete="set null")
    broadcast_label = fields.Char(readonly=True)
    broadcaster_callsign = fields.Char(string="Broadcaster Call Sign", readonly=True)
    broadcaster_name = fields.Char(readonly=True)
    broadcaster_partner_id = fields.Many2one("res.partner", string="Broadcaster", readonly=True, ondelete="set null")
    notes = fields.Text(readonly=True)
    checkin_ids = fields.One2many("club.net.checkin", "report_id", string="Check-Ins", readonly=True,
                                  context={"active_test": False})
    checkin_count = fields.Integer(string="Check-Ins Logged", compute="_compute_counts", store=True)
    known_count = fields.Integer(string="In Contacts", compute="_compute_counts", store=True,
                                 help="Check-ins whose call sign belongs to one of your contacts.")
    first_count = fields.Integer(string="First-Timers", compute="_compute_counts", store=True)
    traffic_count = fields.Integer(string="With Traffic", compute="_compute_counts", store=True)

    _source_unique = models.Constraint("unique(source, netcontrol_id)", "This net session is already here.")

    @api.depends("started_at", "ended_at")
    def _compute_duration(self):
        for report in self:
            report.duration = (report.ended_at - report.started_at).total_seconds() // 60 if report.ended_at else 0

    @api.depends("checkin_ids.partner_id", "checkin_ids.is_first", "checkin_ids.has_traffic")
    def _compute_counts(self):
        for report in self:
            checkins = report.checkin_ids
            report.checkin_count = len(checkins)
            report.known_count = len(checkins.filtered("partner_id"))
            report.first_count = len(checkins.filtered("is_first"))
            report.traffic_count = len(checkins.filtered("has_traffic"))

    def _local(self, moment, pattern="EEE, MMM d, yyyy, h:mm a z"):
        """In the net's own time zone, which everybody on it goes by. Portal
        members often have none set."""
        self.ensure_one()
        zone = self.timezone or self.env.user.tz or self.env.company.resource_calendar_id.tz or "UTC"
        try:
            return format_datetime(self.env, moment, tz=zone, dt_format=pattern)
        except (KeyError, ValueError, OSError):
            return format_datetime(self.env, moment, tz="UTC", dt_format=pattern)

    @api.model
    def _portal_can_read(self, user):
        """Settings > Amateur Radio Club decides. Everyone can always see
        their own check-ins."""
        access = self.env["ir.config_parameter"].sudo().get_param("club_netcontrol.report_access", "members")
        partner = user.partner_id.sudo()
        return (user._is_internal() or access == "portal"
                or access == "members" and partner.membership_state in partner._membership_member_states())

    @api.model
    def _cron_update(self):
        if all(self.env["club.netcontrol"]._settings()):
            try:
                self._update()
            except NetcontrolError:
                pass    # logged by _call; the next run catches up

    def action_update(self):
        """The list's Update button, whatever is selected: checks every report, not only the recent ones."""
        if not self.env.user._is_internal():
            raise AccessError(_("Only the club's staff accounts can do this."))
        try:
            self.sudo()._update(everything=True)
        except NetcontrolError as exc:
            if exc.status == 401:
                raise UserError(_("NetControl refused the connection key. Check it under Settings > Amateur Radio Club.")) from exc
            raise UserError(_("NetControl isn't connected or isn't answering right now. Please try again in a few minutes.")) from exc
        return {"type": "ir.actions.client", "tag": "soft_reload"}

    @api.model
    def _update(self, everything=False):
        """Bring over what's new or may have changed. What NetControl no longer
        offers (deleted, or the net isn't shared with the whole club any more)
        is archived, not deleted."""
        netcontrol = self.env["club.netcontrol"]
        source = netcontrol._source()
        listed = {row["id"]: _utc(row["started_at"]) for row in netcontrol._call("reports")}
        reports = self.with_context(active_test=False).search([])
        here = {report.netcontrol_id: report for report in reports if report.source == source}
        recent = fields.Datetime.now() - timedelta(days=RECENT_DAYS)
        wanted = [number for number, started in listed.items()
                  if everything or started >= recent or number not in here or not here[number].active]
        for start in range(0, len(wanted), AT_ONCE):
            for data in netcontrol._call("reports/details", ids=wanted[start:start + AT_ONCE]):
                here[data["id"]] = self._store(source, here.get(data["id"]), data)
        reports.filtered(lambda r: r.active and (r.source != source or r.netcontrol_id not in listed)).active = False
        self._match_contacts(everything)

    @api.model
    def _store(self, source, report, data):
        values = {
            "source": source, "netcontrol_id": data["id"], "active": True, "name": data["net"],
            "started_at": _utc(data["started_at"]), "ended_at": _utc(data["ended_at"]),
            **{name: data[name] or False for name in (
                "title", "timezone", "net_type", "is_activation", "frequency", "notes", "ncs_callsign", "ncs_name",
                "broadcast_label", "broadcaster_callsign", "broadcaster_name")},
        }
        # A different person now, so no longer matched to the old one.
        for role in ("ncs", "broadcaster"):
            if report and report[role + "_callsign"] != values[role + "_callsign"]:
                values[role + "_partner_id"] = False
        if report:
            _write_changed(report, values)
        else:
            report = self.create(values)
        Checkin = self.env["club.net.checkin"].with_context(active_test=False)
        here = {checkin.netcontrol_id: checkin for checkin in Checkin.search([("report_id", "=", report.id)])}
        new = []
        for row in data["checkins"]:
            line = {
                "report_id": report.id, "netcontrol_id": row["id"], "checked_in_at": _utc(row["checked_in_at"]),
                **{name: row[name] or False for name in (
                    "callsign", "name", "signal_report", "comments", "has_traffic", "is_first")},
            }
            checkin = here.pop(row["id"], None)
            if not checkin:
                new.append(line)
                continue
            if checkin.callsign != line["callsign"]:
                line["partner_id"] = False
            _write_changed(checkin, line)
        Checkin.create(new)
        Checkin.union(*here.values()).unlink()
        return report

    @api.model
    def _match_contacts(self, everything=False):
        """Match call signs to contacts. One that's already matched stays with
        that person after they change call signs; it only moves if the call
        sign now belongs to someone else."""
        reports, checkins = self.env["club.net.report"], self.env["club.net.checkin"]
        todo = []
        for records, callsign, name, partner in (
            (checkins, "callsign", "name", "partner_id"),
            (reports, "ncs_callsign", "ncs_name", "ncs_partner_id"),
            (reports, "broadcaster_callsign", "broadcaster_name", "broadcaster_partner_id"),
        ):
            domain = [(callsign, "!=", False)] + ([] if everything else [(partner, "=", False)])
            for record in records.search(domain):
                gmrs = (record if records is reports else record.report_id).net_type == "gmrs"
                todo.append((record, partner, "gmrs_callsign" if gmrs else "callsign", _base_callsign(record[callsign]), record[name]))
        people = {}
        for field in ("callsign", "gmrs_callsign"):
            wanted = {callsign for _r, _p, by, callsign, _n in todo if by == field}
            for person in self.env["res.partner"].search([(field, "in", list(wanted))]) if wanted else ():
                people.setdefault((field, person[field]), []).append(person)
        for record, partner, by, callsign, name in todo:
            found = people.get((by, callsign), [])
            if len(found) > 1:      # a family shares one GMRS licence
                found = [person for person in found if (person.name or "").casefold() == (name or "").strip().casefold()]
            if len(found) == 1 and record[partner] != found[0]:
                record[partner] = found[0]


def _write_changed(record, values):
    changed = {name: value for name, value in values.items()
               if (record[name].id if record._fields[name].type == "many2one" else record[name]) != value}
    if changed:
        record.write(changed)


class ClubNetCheckin(models.Model):
    _name = "club.net.checkin"
    _description = "Net check-in"
    _order = "checked_in_at, id"
    _rec_name = "callsign"

    report_id = fields.Many2one("club.net.report", string="Net Report", required=True, readonly=True, index=True, ondelete="cascade")
    active = fields.Boolean(related="report_id.active", store=True)
    net_name = fields.Char(string="Net", related="report_id.name", store=True)
    netcontrol_id = fields.Integer(required=True, readonly=True)
    callsign = fields.Char(string="Call Sign", required=True, readonly=True, index=True)
    name = fields.Char(readonly=True)
    partner_id = fields.Many2one("res.partner", string="Contact", readonly=True, index="btree_not_null", ondelete="set null")
    checked_in_at = fields.Datetime(string="Checked In", required=True, readonly=True)
    signal_report = fields.Char(readonly=True)
    comments = fields.Text(readonly=True)
    has_traffic = fields.Boolean(string="Traffic", readonly=True)
    is_first = fields.Boolean(string="First Time", readonly=True, help="Their first check-in on this net.")


class ResPartner(models.Model):
    _inherit = "res.partner"

    net_checkin_count = fields.Integer(string="Net Check-Ins", compute="_compute_net_checkin_count", groups="base.group_user")

    def _compute_net_checkin_count(self):
        counts = dict(self.env["club.net.checkin"]._read_group([("partner_id", "in", self.ids)], ["partner_id"], ["__count"]))
        for partner in self:
            partner.net_checkin_count = counts.get(partner, 0)

    def action_net_checkins(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window", "name": _("Net Check-Ins"), "res_model": "club.net.checkin",
            "view_mode": "list,pivot,graph", "domain": [("partner_id", "=", self.id)],
        }
