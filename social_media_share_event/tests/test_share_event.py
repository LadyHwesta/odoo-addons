# -*- coding: utf-8 -*-
import base64
import io
import json
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time
from PIL import Image

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, TransactionCase, new_test_user, tagged

from odoo.addons.social_media_share.wizards.social_share import social_picture


def picture(size=(400, 200), mode='RGB', kind='PNG'):
    out = io.BytesIO()
    Image.new(mode, size, 'red').save(out, kind)
    return base64.b64encode(out.getvalue())


@tagged('post_install', '-at_install')
class TestShareEvent(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.media = env['social.media'].create({'name': 'Test Media'})
        cls.brand = env['res.company'].create({'name': 'DJ Brand'})
        env.user.company_ids += cls.brand
        env = cls.env = env(context=dict(env.context, allowed_company_ids=(env.company + cls.brand).ids))
        cls.account, cls.other = env['social.account'].create([
            {'name': 'Mine', 'media_id': cls.media.id, 'company_id': env.company.id},
            {'name': 'Brand', 'media_id': cls.media.id, 'company_id': cls.brand.id}])
        cls.start = (fields.Datetime.now() + timedelta(days=30)).replace(hour=20, minute=0, second=0, microsecond=0)
        cls.event = env['event.event'].create({
            'name': 'Winter Dance', 'date_tz': 'America/Los_Angeles', 'company_id': env.company.id,
            'date_begin': cls.start, 'date_end': cls.start + timedelta(hours=4),
            'address_id': env['res.partner'].create({'name': 'River Theater', 'city': 'Guerneville'}).id,
            'description': '<p>Bass music <b>all night</b>.</p>', 'website_published': True})
        cls.sent = []

        def post(self, post_id):
            for line in post_id.post_account_ids.filtered(lambda line: line.state in ('ready', 'failed')):
                with line._publish_guard():
                    line._check_publishable()
                    cls.sent.append(line.message)
                    line._register_publish_success('r%s' % line.id, 'https://social.test/%s' % line.id, False, False)

        cls.classPatch(type(env['social.post.account']), '_action_post', post)

    def setUp(self):
        super().setUp()
        self.sent.clear()

    def _share(self, **toggles):
        wizard = self.env['social.share'].browse(self.event.action_social_share()['res_id'])
        with Form(wizard) as form:
            for name, value in toggles.items():
                form[name] = value
        return wizard

    def _posts(self):
        return self.env['social.post'].search([('share_model', '=', 'event.event'), ('share_id', '=', self.event.id)])

    def test_suggested_text(self):
        text = self.event._social_share_text('facebook')
        self.assertIn('Winter Dance\n', text)
        self.assertIn(' at ', text)
        self.assertIn('River Theater, Guerneville', text)
        self.assertIn('Bass music all night.', text)
        self.assertIn(self.event.website_url, text)
        self.assertNotIn(self.event.website_url, self.event._social_share_text('instagram'))
        self.event.description = '<p>%s</p>' % ('Lots to say here. ' * 60)
        short = self.event._social_share_text('bluesky', 'week')
        self.assertLessEqual(len(short), 300)
        self.assertIn('One week to go: Winter Dance', short)
        self.assertIn(self.event.website_url, short)

    def test_share_now_with_reminders(self):
        wizard = self._share(remind_week=True, remind_day=True)
        self.assertEqual(wizard.account_ids, self.account, "only the event's own company is suggested")
        self.assertEqual(wizard.line_ids.mapped('moment'), ['now', 'week', 'day'])
        wizard.line_ids[0].message = 'My own words'
        wizard.action_share()
        self.assertEqual(self.sent, ['My own words'])
        now, week, day = self._posts().sorted('id')
        self.assertEqual(now.state, 'published')
        self.assertEqual((week.state, day.state), ('planned', 'planned'))
        self.assertEqual(week.send_post_date.date(), self.start.date() - timedelta(days=7))
        self.assertLess(day.send_post_date, self.start)
        self.assertEqual(self.event.social_post_count, 3)
        self.assertIn('Mine', self.env['social.share']._already(self.event))

    def test_changing_the_accounts_keeps_the_wording(self):
        wizard = self._share()
        wizard.line_ids.message = 'My own words'
        with Form(wizard) as form:
            form.account_ids.add(self.other)
        self.assertEqual(len(wizard.line_ids), 2)
        self.assertIn('My own words', wizard.line_ids.mapped('message'))
        with Form(wizard) as form:
            form.account_ids.remove(id=self.account.id)
        self.assertEqual(wizard.line_ids.account_id, self.other)

    def test_reminders_follow_the_event(self):
        self._share(remind_week=True, remind_day=True).action_share()
        week = self._posts().filtered(lambda post: post.share_moment == 'week')
        day = self._posts().filtered(lambda post: post.share_moment == 'day')
        week.message = 'My own reminder'
        old_date = day.send_post_date
        self.event.write({'date_begin': self.start + timedelta(days=2), 'date_end': self.start + timedelta(days=2, hours=4)})
        self.assertEqual(day.send_post_date, old_date + timedelta(days=2))
        self.assertEqual(day.message, self.event._social_share_text(False, 'day'))
        self.assertEqual(day.state, 'planned')
        self.assertEqual(week.state, 'draft', "it was worded by hand, so a person has to check it")
        self.assertEqual(week.message, 'My own reminder')

    def test_cancelled_unpublished_or_deleted_stops_reminders(self):
        for change in ({'kanban_state': 'cancel'}, {'website_published': False}, {'website_visibility': 'link'}):
            self.event.write({'kanban_state': 'normal', 'website_published': True, 'website_visibility': 'public'})
            self._share(remind_week=True).action_share()
            week = self._posts().filtered(lambda post: post.state == 'planned')
            self.assertEqual(len(week), 1)
            self.event.write(change)
            self.assertEqual(week.state, 'cancelled', change)
        self.event.write({'kanban_state': 'normal', 'website_published': True, 'website_visibility': 'public'})
        self._share(remind_week=True).action_share()
        week = self._posts().filtered(lambda post: post.state == 'planned')
        self.event.unlink()
        self.assertEqual(week.state, 'cancelled')

    def test_last_check_when_it_goes_out(self):
        post = self.env['social.post'].create({
            'account_ids': [(6, 0, self.account.ids)], 'message': 'Hi', 'share_model': 'event.event',
            'share_id': self.event.id})
        self.event.website_published = False
        post.action_create_post_account()
        self.assertFalse(self.sent)
        self.assertEqual(post.post_account_ids.state, 'failed')

    def test_scheduled_posts_go_out_on_time(self):
        self._share(remind_week=True).action_share()
        self.sent.clear()
        week = self._posts().filtered(lambda post: post.state == 'planned')
        self.env['social.post']._run_send_post()
        self.assertFalse(self.sent, "not yet")
        with freeze_time(week.send_post_date + timedelta(minutes=1)):
            self.env['social.post']._run_send_post()
            self.env['social.post']._run_send_post()
        self.assertEqual(len(self.sent), 1, "once, not twice")
        self.assertIn('One week to go', self.sent[0])
        self.assertEqual(week.state, 'published')

    def test_what_cannot_be_shared(self):
        self.event.website_published = False
        with self.assertRaises(UserError):
            self.event.action_social_share()
        self.event.write({'website_published': True, 'kanban_state': 'cancel'})
        with self.assertRaises(UserError):
            self.event.action_social_share()

    def test_no_reminders_for_what_has_passed(self):
        self.event.write({'date_begin': fields.Datetime.now() + timedelta(days=3),
                          'date_end': fields.Datetime.now() + timedelta(days=3, hours=2)})
        self.assertEqual(set(self.event._social_share_reminders()), {'day'})

    def test_the_picture(self):
        attachment = self.env['ir.attachment'].create({'name': 'c', 'datas': picture(), 'public': False})
        self.event.cover_properties = json.dumps({'background-image': "url('/web/image/%s-abc')" % attachment.id})
        user = new_test_user(self.env, 'sharer', groups='event.group_event_user,social_media_base.group_social_media_user')
        event = self.event.with_user(user)
        self.assertTrue(self.event._social_share_image())
        attachment.write({'res_model': 'res.partner.bank', 'res_id': 0})
        self.assertFalse(event._social_share_image(), "not a picture this person may open")
        attachment.public = True
        self.assertTrue(event._social_share_image())
        for size in ((300, 900), (1200, 200)):
            raw = social_picture(picture(size, 'RGBA'), 'instagram')
            image = Image.open(io.BytesIO(raw))
            self.assertEqual(image.format, 'JPEG')
            self.assertTrue(0.8 <= image.width / image.height <= 1.91, image.size)
        with self.assertRaises(UserError):
            social_picture(base64.b64encode(b'nope'), False)

    def test_other_peoples_shares_are_private(self):
        wizard = self._share()
        user = new_test_user(self.env, 'sharer', groups='event.group_event_user,social_media_base.group_social_media_user')
        with self.assertRaises(AccessError):
            wizard.with_user(user).read(['record_name'])
        with self.assertRaises(UserError):
            self.event.with_user(user).action_social_share()

    def test_someone_with_their_own_account(self):
        user = new_test_user(self.env, 'sharer', groups='event.group_event_user,social_media_base.group_social_media_user')
        self.account.user_id = user
        event = self.event.with_user(user).with_context(allowed_company_ids=user.company_ids.ids)
        event.env['social.share'].browse(event.action_social_share()['res_id']).action_share()
        self.assertEqual(len(self.sent), 1)
        # Someone who only runs events can still change it.
        week = self._posts()
        editor = new_test_user(self.env, 'editor', groups='event.group_event_manager')
        self.event.with_user(editor).with_context(allowed_company_ids=editor.company_ids.ids).write({'name': 'New Name'})
        self.assertEqual(week.state, 'published')
