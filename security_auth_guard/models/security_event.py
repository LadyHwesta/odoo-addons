# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .security_ip_rule import block_target, is_cloudflare_worker


class SecurityEvent(models.Model):
    """The one unified security log every piece of this module (and
    anything that extends it, e.g. a financial-anomaly monitor) posts
    to - one place to see everything, not a different screen per source.
    """
    _name = "security.event"
    _description = "Security Event"
    _inherit = ["mail.thread"]
    _order = "create_date desc"

    event_type = fields.Selection(
        [("login_cooldown", "Login Cooldown Triggered"),
         ("ip_blocked", "IP Blocked"),
         ("probe_blocked", "Probe Blocked"),
         ("request_refused", "Blocked Address Refused"),
         ("anomaly", "Anomaly")],
        required=True, tracking=True)
    # Info = handled automatically (a block that worked): counted and
    # charted (Blocks Over Time), not listed for review, and deleted after
    # security_auth_guard.info_event_retention_days. Warning/Critical = needs
    # a person: what the Security Events list opens on.
    severity = fields.Selection(
        [("info", "Info"), ("warning", "Warning"), ("critical", "Critical")],
        default="warning", required=True, tracking=True)
    source_ip = fields.Char()
    login = fields.Char(help="The login string involved, if any.")
    partner_id = fields.Many2one("res.partner")
    model_name = fields.Char(
        string="Model", help="Technical name of the affected model, for a "
                              "record-level anomaly.")
    res_id = fields.Integer(string="Record ID")
    detail = fields.Text()
    state = fields.Selection(
        [("new", "New"), ("reviewed", "Reviewed"), ("escalated", "Escalated")],
        default="new", required=True, tracking=True)

    def action_mark_reviewed(self):
        self.write({"state": "reviewed"})

    def action_escalate_to_block(self):
        """Create (or extend) a permanent security.ip_rule block for
        this event's source IP. Manual escalation from the dashboard -
        the automatic version lives on res.users' own cooldown override.
        """
        IpRule = self.env["security.ip_rule"]
        for event in self:
            if not event.source_ip:
                continue
            rule = IpRule._block_ip(
                event.source_ip,
                _("Escalated from security.event #%(id)s", id=event.id))
            if not rule and is_cloudflare_worker(event.source_ip):
                raise UserError(_(
                    "%(ip)s is the address Cloudflare shows for every Worker on "
                    "another Cloudflare account, so blocking it here would cut "
                    "off all of them. Block them in Cloudflare instead: a WAF "
                    "custom rule with (cf.worker.upstream_zone ne \"\").",
                    ip=event.source_ip))
            if not rule:
                raise UserError(_(
                    "%(ip)s belongs to a proxy or private network, so "
                    "blocking it could cut off every visitor behind it. "
                    "Check that the proxy passes on real visitor addresses.",
                    ip=event.source_ip))
        self.write({"state": "escalated"})

    @api.model
    def _count_from_source(self, event_type, ip, since):
        """Events of this type since `since` from the same source as
        `ip`, so an IPv6 client can't reset a count by changing address
        within its /64.
        """
        target = block_target(ip)
        domain = [("event_type", "=", event_type), ("create_date", ">=", since)]
        if ":" not in target:
            return self.sudo().search_count(
                domain + [("source_ip", "in", [ip, target])])
        events = self.sudo().search(domain + [("source_ip", "like", ":")])
        return sum(block_target(e.source_ip) == target for e in events)

    @api.model
    def _notify_critical(self, event):
        """Optional, soft integration: send an SMS for a critical event
        if signalwire_sms/signalwire_voip happens to be installed -
        checked at runtime, never a hard dependency, so this module
        installs standalone anywhere.
        """
        if event.severity != "critical":
            return
        Phone = self.env.get("signalwire.phone_number")
        if Phone is None:
            return
        number = self.env["ir.config_parameter"].sudo().get_param(
            "security_auth_guard.alert_phone_number")
        if not number:
            return
        sender = Phone.sudo().search([], limit=1)
        if not sender:
            return
        try:
            sender.send_sms(
                number, _(
                    "Security alert (%(severity)s): %(detail)s",
                    severity=event.severity, detail=event.detail or event.event_type))
        except Exception:
            # Best-effort - a notification failure must never block the
            # security event itself from being recorded.
            pass

    @api.autovacuum
    def _gc_info_events(self):
        """Handled-automatically events only matter as totals over time, so
        they don't pile up forever (600 in a few weeks on a public site).
        Every window that counts events (30 days at most) is shorter than
        the default 90."""
        days = int(self.env["ir.config_parameter"].sudo().get_param(
            "security_auth_guard.info_event_retention_days", 90) or 90)
        if days < 0:
            return
        self.sudo().search([
            ("severity", "=", "info"),
            ("create_date", "<", fields.Datetime.now() - timedelta(days=max(days, 31))),
        ]).unlink()

    @api.model_create_multi
    def create(self, vals_list):
        events = super().create(vals_list)
        for event in events:
            self._notify_critical(event)
        return events
