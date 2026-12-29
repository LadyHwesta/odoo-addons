# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestGroups(TransactionCase):

    def test_administrators_have_the_app_and_others_dont(self):
        manager = 'social_media_base.group_social_media_manager'
        menu = self.env.ref('social_media_base.social_root_menu')
        admin = new_test_user(self.env, 'share_admin', groups='base.group_user,base.group_system')
        staff = new_test_user(self.env, 'share_staff', groups='base.group_user')
        self.assertTrue(admin.has_group(manager))
        self.assertIn(menu.id, self.env['ir.ui.menu'].with_user(admin)._visible_menu_ids())
        self.assertFalse(staff.has_group('social_media_base.group_social_media_user'))
        self.assertNotIn(menu.id, self.env['ir.ui.menu'].with_user(staff)._visible_menu_ids())
