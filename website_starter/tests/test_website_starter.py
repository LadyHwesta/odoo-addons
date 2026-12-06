# -*- coding: utf-8 -*-
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestWebsiteStarter(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env['website'].get_current_website()
        cls.company = cls.website.company_id
        cls.company.write({
            'name': 'Riverbend Wellness', 'phone': '+1 707-555-0142',
            'email': 'hello@riverbend.example.com', 'street': '12 Willow Lane',
            'city': 'Santa Rosa', 'zip': '95404',
            'country_id': cls.env.ref('base.us').id,
        })
        cls.calendar = cls.env['resource.calendar'].create({
            'name': 'Opening hours', 'company_id': cls.company.id,
            'attendance_ids': [
                (0, 0, {'name': d, 'dayofweek': str(d), 'hour_from': 9, 'hour_to': 12,
                        'day_period': 'morning'}) for d in range(5)] + [
                (0, 0, {'name': d, 'dayofweek': str(d), 'hour_from': 12, 'hour_to': 13,
                        'day_period': 'lunch'}) for d in range(5)] + [
                (0, 0, {'name': d, 'dayofweek': str(d), 'hour_from': 13, 'hour_to': 17,
                        'day_period': 'afternoon'}) for d in range(4)] + [
                (0, 0, {'name': 'sat', 'dayofweek': '5', 'hour_from': 10, 'hour_to': 14,
                        'day_period': 'morning'})],
        })
        cls.website.write({'starter_hours_calendar_id': cls.calendar.id,
                           'starter_tagline': 'Massage and herbal care'})

    def _home_view(self):
        pages = self.env['website.page'].search(
            [('url', '=', '/')] + self.website.website_domain())
        return (pages.filtered(lambda p: p.website_id == self.website)[:1] or pages[:1]).view_id

    def test_configurator_off(self):
        self.assertTrue(self.website.configurator_done)
        new = self.env['website'].create({'name': 'Second site'})
        self.assertTrue(new.configurator_done)

    def test_opening_hours(self):
        hours = [(d, h.replace('\u202f', ' ')) for d, h in self.website._starter_opening_hours()]
        self.assertEqual(hours, [
            ('Mon – Thu', '9:00 AM – 12:00 PM, 1:00 PM – 5:00 PM'),
            ('Fri', '9:00 AM – 12:00 PM'),
            ('Sat', '10:00 AM – 2:00 PM'),
        ])

    def test_build_pages_live_facts(self):
        self.website._starter_build_pages()
        home = self._home_view()
        self.assertEqual(home.website_id, self.website)
        self.assertTrue(home.arch_updated, 'protected from Odoo module updates')
        res = self.url_open('/')
        self.assertEqual(res.status_code, 200)
        for text in ('Riverbend Wellness', 'Massage and herbal care', '12 Willow Lane',
                     '+1 707-555-0142', 'Opening hours', 'Get directions', 'Copyright &copy; Riverbend Wellness'):
            self.assertIn(text, res.text)
        for placeholder in ('info@yourcompany.example.com', '555-555-5556', 'Company name',
                            'My Website</a>'):
            self.assertNotIn(placeholder, res.text)
        # No logo uploaded yet: the business name stands in for it.
        self.assertRegex(res.text, r'navbar-brand[^>]*>\s*Riverbend Wellness')
        # Company facts are live: change the phone, the site follows.
        self.company.phone = '+1 707-555-0199'
        res = self.url_open('/contactus')
        self.assertIn('+1 707-555-0199', res.text)
        self.assertIn('contactus_form', res.text)
        self.assertNotIn('3575 Fake Buena Vista Avenue', res.text)

    def test_edited_page_is_kept(self):
        self.website._starter_build_pages()
        home = self._home_view()
        home.write({'arch_db': home.arch_db.replace('oe_structure_starter_home_middle', 'my_own_section')})
        skipped = self.website._starter_build_pages()
        self.assertIn('Home', skipped)
        self.assertIn('my_own_section', self._home_view().arch_db)
        # Rebuilding an unedited page is fine.
        self.assertNotIn('Contact Us', skipped)

    def test_set_up_all_names_website(self):
        self.website.name = 'My Website'
        self.website.action_starter_set_up_all()
        self.assertEqual(self.website.name, 'Riverbend Wellness')

    def test_footer_switched(self):
        self.website._starter_build_pages()
        View = self.env['ir.ui.view'].with_context(website_id=self.website.id, active_test=False)
        views = View.search([('key', 'in', ['website.footer_custom', 'website_starter.footer_starter'])]
                            + self.website.website_domain()).filter_duplicate()
        self.assertEqual({v.key: v.active for v in views},
                         {'website.footer_custom': False, 'website_starter.footer_starter': True})

    def test_rebuild_menu_keeps_own_items(self):
        top = self.website.menu_id
        own = self.env['website.menu'].create({
            'name': 'Gift Cards', 'url': '/gift-cards', 'parent_id': top.id,
            'website_id': self.website.id, 'sequence': 85})
        self.website._starter_rebuild_menu()
        self.website._starter_rebuild_menu()  # twice: no duplicates
        items = self.env['website.menu'].search([('parent_id', '=', top.id)])
        urls = items.mapped('url')
        self.assertEqual(urls.count('/'), 1)
        self.assertEqual(urls.count('/contactus'), 1)
        self.assertIn(own, items)
        self.assertEqual(own.name, 'Gift Cards')

    def test_apply_look(self):
        self.website.write({'starter_palette': 'custom', 'starter_color_primary': '#336699',
                            'starter_color_secondary': '#cc8833', 'starter_fonts': 'classic'})
        self.website._starter_apply_look()
        custom = self.env['ir.attachment'].search([
            ('url', 'like', '/_custom/%user_color_palette.scss'),
            ('website_id', '=', self.website.id)])
        self.assertTrue(custom)
        self.assertIn('#336699', custom.raw.decode())
        values = self.env['ir.attachment'].search([
            ('url', 'like', '/_custom/%user_values.scss'), ('website_id', '=', self.website.id)])
        self.assertIn("'Noto Serif'", values.raw.decode())
