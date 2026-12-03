# -*- coding: utf-8 -*-
import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError

PIN = re.compile(r'^\d{4,8}$')


class ResUsers(models.Model):
    _inherit = 'res.users'

    # Only the hash is stored, and nobody reads it but the server (sudo).
    signup_kiosk_pin_hash = fields.Char(groups='base.group_system', copy=False)
    signup_kiosk_pin = fields.Char(
        'Signup Kiosk PIN', compute='_compute_signup_kiosk_pin', inverse='_inverse_signup_kiosk_pin',
        help="4 to 8 digits, asked for when you leave a signup kiosk, so the people signing up "
             "can't get into your Odoo. Leave empty to keep the current PIN.")
    signup_kiosk_pin_set = fields.Boolean('Kiosk PIN set', compute='_compute_signup_kiosk_pin')

    @api.depends_context('uid')
    def _compute_signup_kiosk_pin(self):
        for user in self:
            user.signup_kiosk_pin = False  # write-only
            user.signup_kiosk_pin_set = bool(user.sudo().signup_kiosk_pin_hash)

    def _inverse_signup_kiosk_pin(self):
        for user in self:
            pin = (user.signup_kiosk_pin or '').strip()
            if not pin:
                continue
            if not PIN.match(pin):
                raise ValidationError(self.env._("The kiosk PIN is 4 to 8 digits."))
            user.sudo().signup_kiosk_pin_hash = self._crypt_context().hash(pin)

    def _check_signup_kiosk_pin(self, pin):
        self.ensure_one()
        stored = self.sudo().signup_kiosk_pin_hash
        if not stored or not pin:
            return False
        try:
            return self._crypt_context().verify(pin, stored)
        except ValueError:
            return False

    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + ['signup_kiosk_pin', 'signup_kiosk_pin_set']

    @property
    def SELF_WRITEABLE_FIELDS(self):
        return super().SELF_WRITEABLE_FIELDS + ['signup_kiosk_pin']
