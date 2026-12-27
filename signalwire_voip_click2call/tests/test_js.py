# -*- coding: utf-8 -*-
import odoo

from odoo.addons.web.tests.test_js import WebSuite


@odoo.tests.tagged('post_install', '-at_install')
class TestClick2CallJs(WebSuite):

    def get_hoot_filters(self):
        self._test_params = [('+', '@signalwire_voip_click2call')]
        return super().get_hoot_filters()

    def test_signalwire_voip_click2call(self):
        self.test_unit_desktop()
