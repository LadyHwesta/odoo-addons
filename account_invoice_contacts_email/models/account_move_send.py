# -*- coding: utf-8 -*-
from odoo import api, models


class AccountMoveSend(models.AbstractModel):
    _inherit = 'account.move.send'

    @api.model
    def _get_default_mail_partner_ids(self, move, mail_template, mail_lang):
        partners = super()._get_default_mail_partner_ids(move, mail_template, mail_lang)
        if move.is_sale_document(include_receipts=True):
            partners |= move._invoicing_contacts()
            if not partners.filtered('email'):
                partners |= move._customer_side_followers()
        if not self.env.context.get('allow_partners_without_mail'):
            partners = partners.filtered('email')
        return partners
