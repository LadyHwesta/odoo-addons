# -*- coding: utf-8 -*-
from collections import defaultdict

from odoo import models

# Each text is its own request to the phone service. Small batches keep a
# delivery report from arriving before the batch it belongs to is saved.
BATCH_SIZE = 10


class SmsSms(models.Model):
    _inherit = 'sms.sms'

    def _split_by_api(self):
        """Texts of a company with its own number go out from that number."""
        by_company = defaultdict(self.browse)
        for sms in self:
            by_company[sms._get_sms_company()] += sms
        others = self.browse()
        for company, texts in by_company.items():
            if company.sudo().signalwire_sms_number_id:
                api = company._get_sms_api_class()(self.env)
                api._set_company(company)
                yield api, texts
            else:
                others += texts
        if others:
            yield from super(SmsSms, others)._split_by_api()

    def _get_send_batch_size(self):
        size = super()._get_send_batch_size()
        if self.env['res.company'].sudo().search_count(
                [('signalwire_sms_number_id', '!=', False)], limit=1):
            return min(size, BATCH_SIZE)
        return size
