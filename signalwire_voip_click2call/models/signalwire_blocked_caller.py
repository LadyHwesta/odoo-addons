# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


def caller_digits(number):
    """The last 10 digits of a phone number, the same matching rule as
    res.users._signalwire_match_partner: +1 (208) 555-0100, 2085550100
    and 12085550100 are the same caller."""
    return ''.join(filter(str.isdigit, number or ''))[-10:]


class SignalWireBlockedCaller(models.Model):
    """A caller whose calls to any of our numbers are refused before they
    are answered: no ringing, no voicemail, no receptionist panel entry."""
    _name = 'signalwire.blocked_caller'
    _description = 'Blocked Caller'
    _order = 'last_call_date desc, id desc'
    _rec_name = 'phone_number'

    phone_number = fields.Char(required=True)
    digits = fields.Char(compute='_compute_digits', store=True, index=True)
    note = fields.Char(help="Why this caller is blocked, e.g. \"Fake Google listing calls\".")
    call_count = fields.Integer(
        string="Calls Refused", readonly=True, default=0,
        help="Calls from this number refused since it was blocked.")
    last_call_date = fields.Datetime(string="Last Refused Call", readonly=True)

    _digits_unique = models.Constraint(
        'UNIQUE(digits)', "This caller is already blocked.")

    @api.depends('phone_number')
    def _compute_digits(self):
        for blocked in self:
            blocked.digits = caller_digits(blocked.phone_number) or False

    @api.constrains('digits')
    def _check_digits(self):
        for blocked in self:
            if not blocked.digits or len(blocked.digits) < 7:
                raise ValidationError(_("Enter a full phone number to block."))

    @api.model
    def _find(self, number):
        digits = caller_digits(number)
        if len(digits) < 7:
            return self.browse()
        return self.search([('digits', '=', digits)], limit=1)

    def _record_refused_call(self):
        for blocked in self:
            blocked.write({
                'call_count': blocked.call_count + 1,
                'last_call_date': fields.Datetime.now(),
            })
