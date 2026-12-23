import base64
import hashlib
import hmac
import secrets

from odoo import api, fields, models

CODE_SECONDS = 60


def _sha256(value):
    return hashlib.sha256(value.encode()).hexdigest()


class ClubNetcontrolCode(models.TransientModel):
    """A one-time code that the member's browser carries to NetControl, which
    trades it here for who they are. Worthless on its own: the trade also
    needs the connection key, and the secret behind `challenge` that only the
    NetControl that started this sign-in has. Only its hash is kept."""

    _name = "club.netcontrol.code"
    _description = "NetControl one-time sign-in code"
    _transient_max_hours = 1.0

    code_hash = fields.Char(required=True, index=True)
    challenge = fields.Char(required=True)
    user_id = fields.Many2one("res.users", required=True, ondelete="cascade")

    @api.model
    def _issue(self, user, challenge):
        code = secrets.token_urlsafe(32)
        self.create({"code_hash": _sha256(code), "challenge": challenge, "user_id": user.id})
        return code

    @api.model
    def _redeem(self, code, verifier):
        """The user the code was made for, or an empty set. Deleting and
        reading in one statement means it can't be used twice at once."""
        self.flush_model()
        self.env.cr.execute(
            """DELETE FROM club_netcontrol_code WHERE code_hash = %s
               RETURNING user_id, challenge, create_date > (now() at time zone 'UTC') - %s * interval '1 second'""",
            (_sha256(code), CODE_SECONDS))
        row = self.env.cr.fetchone()
        self.invalidate_model()
        users = self.env["res.users"]
        if not row or not row[2]:
            return users
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        if not hmac.compare_digest(challenge.encode(), row[1].encode()):
            return users
        return users.browse(row[0]).filtered("active")

    # What NetControl is told, and nothing more.
    @api.model
    def _person(self, user):
        partner = user.partner_id
        return {
            # Ids start over in a rebuilt database; its uuid doesn't repeat.
            "subject": "%s:%s" % (self.env["ir.config_parameter"].get_param("database.uuid"), user.id),
            "name": partner.name,
            # The sign-in address first: members can edit the other themselves.
            "email": user.login if "@" in user.login else partner.email,
            "callsign": partner.callsign,
            "current_member": partner.membership_state in partner._membership_member_states(),
        }
