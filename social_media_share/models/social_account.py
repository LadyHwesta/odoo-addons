# -*- coding: utf-8 -*-
from odoo import api, models
from odoo.http import request


class SocialAccount(models.Model):
    _inherit = 'social.account'

    def _social_share_covered(self, record):
        """Whether something else already announces this record from this very
        account. Then only reminders are suggested for it."""
        self.ensure_one()
        return False

    def _connect_company(self):
        """The company chosen in the connect window, for the request that comes
        back from the other site. That one would use the person's usual one."""
        path = request.httprequest.path if request else ''
        if not (path.startswith('/social_') and path.endswith('/callback')):
            return self.env['res.company']
        company = self.env['res.company'].browse(request.session.get('social_connect_company')).exists()
        return company & self.env.user.company_ids

    @api.model
    def _find_account_to_associate(self, media_type, remote_ref, username=None):
        company = self._connect_company()
        records = self.with_company(company) if company else self
        return super(SocialAccount, records)._find_account_to_associate(media_type, remote_ref, username=username)

    @api.model_create_multi
    def create(self, vals_list):
        company = self._connect_company()
        if company:
            vals_list = [{'company_id': company.id, **vals} for vals in vals_list]
        return super().create(vals_list)
