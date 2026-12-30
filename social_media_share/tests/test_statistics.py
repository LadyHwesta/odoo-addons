# -*- coding: utf-8 -*-
from datetime import date, datetime, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import TransactionCase, freeze_time, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestStatistics(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.poster = new_test_user(
            cls.env, 'stat_poster', groups='base.group_user,social_media_base.group_social_media_user', tz='America/Los_Angeles')
        cls.site = cls.env['website'].create({
            'name': 'Band', 'domain': 'https://band.example.com', 'company_id': cls.env.company.id})
        cls.account = cls.env['social.account'].create({
            'name': 'Mine', 'user_id': cls.poster.id, 'follower_count': 10,
            'media_id': cls.env['social.media'].create({'name': 'Test Media'}).id})

    def line(self, published, **counts):
        return self.env['social.post.account'].create({
            'account_id': self.account.id, 'message': 'Hi', 'state': 'posted', 'published_date': published, **counts})

    def days(self):
        return {row.date: row for row in self.env['social.account.statistics'].search([('account_id', '=', self.account.id)])}

    def count(self, moment):
        with freeze_time(moment), patch.object(self.env.registry['social.account'], '_update_account_data', lambda account: None):
            self.account._refresh_window_statistics()

    def test_what_was_gained_each_day(self):
        line = self.line('2026-03-01 20:00:00', like_count=5, comment_count=1)
        self.count('2026-03-04 10:30:00')   # 2:30 in the morning in California
        first = self.days()
        self.assertEqual((first[date(2026, 3, 1)].like_count, first[date(2026, 3, 1)].interactions_count), (5, 6))
        self.assertEqual(sum(row.new_followers for row in first.values()), 0)   # ten it already had
        line.like_count = 8
        self.account.follower_count = 12
        self.count('2026-03-05 10:30:00')
        row = self.days()[date(2026, 3, 4)]
        self.assertEqual((row.like_count, row.comment_count, row.new_followers), (3, 0, 2))
        # Again the same afternoon, from the Update button: nothing twice.
        self.count('2026-03-05 22:00:00')
        self.assertEqual(sum(row.like_count for row in self.days().values()), 8)
        line.like_count = 9
        self.count('2026-03-05 23:00:00')
        self.assertEqual(self.days()[date(2026, 3, 5)].like_count, 1)

    def test_views_that_start_later(self):
        """The first count of an old post's views isn't one busy day."""
        line = self.line('2026-03-01 20:00:00', like_count=5)
        self.count('2026-03-04 10:30:00')
        line.write({'impression_count': 300, 'like_count': 6})
        self.count('2026-03-08 10:30:00')
        line.impression_count = 310
        self.count('2026-03-10 10:30:00')
        days = self.days()
        self.assertEqual(days[date(2026, 3, 1)].impression_count, 300)
        self.assertEqual(sum(row.impression_count for row in days.values()), 310)
        self.assertEqual(days[date(2026, 3, 1)].like_count, 5)

    def test_totals_come_from_the_posts(self):
        line = self.line(fields.Datetime.now(), like_count=5)
        self.count(datetime.now())
        line.like_count = 7
        self.account.compute_dashboard_statistics()
        self.assertEqual(self.account.like_count, 7)

    def test_one_failure_does_not_stop_the_count(self):
        self.line(datetime.now() - timedelta(days=1), like_count=2)

        def broken(account):
            raise ValueError("no answer")
        with patch.object(self.env.registry['social.account'], '_update_account_data', broken), self.assertLogs(level='ERROR'):
            self.account._refresh_window_statistics()
        self.assertEqual(sum(row.like_count for row in self.days().values()), 2)

    def tracked(self, message):
        post = self.env['social.post'].with_user(self.poster).create({
            'account_ids': [(6, 0, self.account.ids)], 'message': message,
            'campaign_id': self.env['utm.campaign'].with_user(self.poster).create({'name': 'Spring Tour'}).id})
        line = self.env['social.post.account'].with_user(self.poster).create({
            'post_id': post.id, 'account_id': self.account.id, 'message': message, 'state': 'ready'})
        line._shorten_message_links()
        return line

    def test_links_carry_the_name_of_their_website(self):
        line = self.tracked('See https://www.band.example.com/blog/new and more')
        link = line._tracked_links()
        self.assertEqual(line.message, 'See https://band.example.com/r/%s and more' % link.code)
        self.assertEqual(link.url, 'https://www.band.example.com/blog/new')
        # Trying again after a failure leaves them alone.
        message = line.message
        line._shorten_message_links()
        self.assertEqual((line.message, line._tracked_links()), (message, link))

    def test_clicks_are_counted_by_day(self):
        line = self.tracked('https://band.example.com/blog/new')
        code = line._tracked_links().code
        for number in range(3):
            self.env['link.tracker.click'].sudo().add_click(code, ip='192.0.2.%s' % number, country_code='US')
        self.assertEqual(line.link_click_count, 3)
        self.count(datetime.now())
        self.count(datetime.now() + timedelta(minutes=5))
        self.assertEqual(sum(row.click_count for row in self.days().values()), 3)

    def test_nothing_is_tracked_without_a_campaign(self):
        post = self.env['social.post'].create({'account_ids': [(6, 0, self.account.ids)], 'message': 'https://band.example.com/x'})
        line = self.env['social.post.account'].create({
            'post_id': post.id, 'account_id': self.account.id, 'message': post.message, 'state': 'ready'})
        line._shorten_message_links()
        self.assertEqual(line.message, 'https://band.example.com/x')
