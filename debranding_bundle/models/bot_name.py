# -*- coding: utf-8 -*-
"""The background account Odoo calls OdooBot, named after the company.

It writes system messages in Discuss and the chatter, so its name and
picture show up everywhere. It becomes "<Company> Bot" with the company's
catch-all address as its email, and the Odoo-branded picture gives way to
a plain initial. Only Odoo's own values are replaced: a name, email or
picture someone set by hand is never touched. A name or email this module
set itself follows the company (a renamed company, a mail domain added
later), so it stays right on a new instance set up step by step.
"""
import base64

from odoo import api, models
from odoo.tools import file_open

STOCK_NAMES = {'OdooBot', 'System'}
STOCK_EMAIL = 'odoobot@example.com'
STOCK_IMAGE = 'mail/static/src/img/odoobot.png'
PARAM_NAME = 'debranding_bundle.bot_auto_name'
PARAM_EMAIL = 'debranding_bundle.bot_auto_email'


class ResCompany(models.Model):
    _inherit = 'res.company'

    @api.model
    def _debranding_rename_bot(self):
        bot = self.env.ref('base.partner_root', raise_if_not_found=False)
        if not bot:
            return
        bot = bot.sudo().with_context(active_test=False)
        params = self.env['ir.config_parameter'].sudo()
        company = (self.env.ref('base.main_company', raise_if_not_found=False)
                   or bot.company_id or self.sudo().search([], limit=1)).sudo()

        vals = {}
        name = f"{company.name} Bot" if company.name else ''
        auto_name = params.get_param(PARAM_NAME)
        if name and bot.name != name and (bot.name in STOCK_NAMES or bot.name == auto_name):
            vals['name'] = name
            params.set_param(PARAM_NAME, name)

        email = company.alias_domain_id.catchall_email or ''
        auto_email = params.get_param(PARAM_EMAIL)
        current = (bot.email or '').strip().lower()
        if email and current != email and current in {STOCK_EMAIL, '', (auto_email or '').lower()}:
            vals['email'] = email
            params.set_param(PARAM_EMAIL, email)

        if bot.image_1920 and bot.image_1920 == self._debranding_stock_bot_image():
            vals['image_1920'] = False
        if vals:
            bot.write(vals)

    @api.model
    def _debranding_stock_bot_image(self):
        try:
            with file_open(STOCK_IMAGE, 'rb') as image:
                return base64.b64encode(image.read())
        except OSError:
            return False

    def write(self, vals):
        result = super().write(vals)
        if {'name', 'alias_domain_id'} & set(vals):
            self._debranding_rename_bot()
        return result


class MailAliasDomain(models.Model):
    _inherit = 'mail.alias.domain'

    @api.model_create_multi
    def create(self, vals_list):
        domains = super().create(vals_list)
        self.env['res.company']._debranding_rename_bot()
        return domains

    def write(self, vals):
        result = super().write(vals)
        if {'name', 'catchall_alias'} & set(vals):
            self.env['res.company']._debranding_rename_bot()
        return result
