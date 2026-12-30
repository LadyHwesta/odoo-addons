# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    social_media_meta_url = fields.Char(string="Address", config_parameter='social_media_meta.relay_url')
    social_media_meta_key = fields.Char(string="Key", config_parameter='social_media_meta.relay_key')
