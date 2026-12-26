# -*- coding: utf-8 -*-
from odoo import fields, models

from ..tools.sms_api import SmsApiSignalWire


class ResCompany(models.Model):
    _inherit = 'res.company'

    signalwire_sms_number_id = fields.Many2one(
        'signalwire.phone_number', string="Send Texts From", ondelete='set null',
        domain="[('number_use', '=', 'own')]",
        help="Our number that sends Odoo's own texts: the SMS button next to a "
             "phone number, and calendar, event and other reminders. It must be "
             "registered for business texting. Leave it empty to use Odoo's paid "
             "texting service.")

    def _get_sms_api_class(self):
        self.ensure_one()
        if self.sudo().signalwire_sms_number_id:
            return SmsApiSignalWire
        return super()._get_sms_api_class()


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    signalwire_sms_number_id = fields.Many2one(
        related='company_id.signalwire_sms_number_id', readonly=False)
