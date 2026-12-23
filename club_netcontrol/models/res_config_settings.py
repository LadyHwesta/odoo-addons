import secrets
from urllib.parse import urlsplit

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    netcontrol_url = fields.Char(
        string="NetControl address", config_parameter="club_netcontrol.url",
        help="The NetControl site your club uses. Leave empty to switch this off.")
    netcontrol_key = fields.Char(
        string="Connection key", config_parameter="club_netcontrol.key", readonly=True)

    netcontrol_report_access = fields.Selection([
        ("members", "Current members"),
        ("portal", "Everyone with a portal account"),
        ("staff", "Staff accounts only"),
    ], string="Net reports in the portal", config_parameter="club_netcontrol.report_access", default="members", required=True)

    @api.constrains("netcontrol_url")
    def _check_netcontrol_url(self):
        for settings in self.filtered("netcontrol_url"):
            parts = urlsplit(settings.netcontrol_url.strip())
            if parts.scheme not in ("http", "https") or not parts.netloc or parts.path.strip("/") or parts.query:
                raise ValidationError(_("The NetControl address should look like https://tracker.netcontrol.online"))

    def set_values(self):
        for settings in self.filtered("netcontrol_url"):
            settings.netcontrol_url = settings.netcontrol_url.strip().rstrip("/")
        super().set_values()
        params = self.env["ir.config_parameter"].sudo()
        if params.get_param("club_netcontrol.url") and not params.get_param("club_netcontrol.key"):
            params.set_param("club_netcontrol.key", secrets.token_urlsafe(32))

    def action_netcontrol_new_key(self):
        self.env["ir.config_parameter"].sudo().set_param("club_netcontrol.key", secrets.token_urlsafe(32))
        return {"type": "ir.actions.client", "tag": "reload"}
