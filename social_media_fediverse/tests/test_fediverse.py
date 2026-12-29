# -*- coding: utf-8 -*-
import io
from datetime import timedelta
from unittest.mock import patch

from PIL import Image

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, HttpCase, new_test_user, tagged

from odoo.addons.social_media_fediverse.models.social_account import fediverse_html

DELIVERY = 'odoo.addons.activitypub.models.activitypub_delivery.post_activity'
AP = {'Accept': 'application/activity+json'}


@tagged('post_install', '-at_install')
class TestFediverse(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        env['ir.config_parameter'].sudo().set_param('activitypub.enabled', 'True')
        cls.website = env['website'].search([], limit=1)
        cls.website.domain = 'https://dj.example.com'
        cls.actor = env['activitypub.actor'].create({
            'website_id': cls.website.id, 'username': 'events', 'name': 'DJ Events'})
        env['activitypub.follower'].create({
            'actor_id': cls.actor.id, 'follower_uri': 'https://remote.example/users/bob',
            'inbox_url': 'https://remote.example/users/bob/inbox', 'state': 'accepted'})
        cls.media = env.ref('social_media_fediverse.social_media_fediverse')
        cls.account = env['social.account'].browse(cls._connect(env, cls.actor)['res_id'])

    @classmethod
    def _connect(cls, env, actor):
        return env['wizard.social.account'].create({
            'media_id': cls.media.id, 'fediverse_actor_id': actor.id}).action_associate_social_account()

    def _post(self, message='Come along', **values):
        post = self.env['social.post'].create({
            'account_ids': [(6, 0, self.account.ids)], 'message': message, **values})
        post.action_create_post_account()
        return post

    def _path(self, url):
        return url.removeprefix('https://dj.example.com')

    def test_connecting(self):
        self.assertEqual(self.account.username, 'events@dj.example.com')
        self.assertEqual(self.account.follower_count, 1)
        self.assertEqual(self.account.company_id, self.website.company_id)
        self.assertEqual(self._connect(self.env, self.actor)['res_id'], self.account.id, "Not a second one")
        self.env['ir.config_parameter'].sudo().set_param('activitypub.enabled', 'False')
        with self.assertRaises(UserError):
            self._connect(self.env, self.actor)

    def test_only_managers_speak_for_the_website(self):
        user = new_test_user(self.env, 'poster', groups='base.group_user,social_media_base.group_social_media_user')
        with self.assertRaises(AccessError):
            self._connect(self.env(user=user), self.actor)
        self.account.user_id = user
        with self.assertRaises(AccessError):
            self.account.with_user(user).write({'fediverse_actor_id': self.actor.id})
        # Posting with an account they were given is fine.
        post = self.env['social.post'].with_user(user).create({
            'account_ids': [(6, 0, self.account.ids)], 'message': 'Hello'})
        post.action_create_post_account()
        self.assertEqual(post.state, 'published')

    def test_html(self):
        html, tags = fediverse_html(
            'A <b> & B\nTonight\n\nhttps://a.com/x?a=1&b=2#top. (https://a.com/y)\n\n#DrumAndBass #DrumAndBass C#4 #1')
        self.assertEqual(tags, ['DrumAndBass'])
        self.assertIn('<p>A &lt;b&gt; &amp; B<br>Tonight</p>', html)
        self.assertIn('href="https://a.com/x?a=1&amp;b=2#top"', html)
        self.assertIn('</a>. (<a href="https://a.com/y"', html)
        self.assertIn('https://a.com/y</a>)</p>', html)
        self.assertIn('C#4 #1</p>', html)

    def test_posting(self):
        out = io.BytesIO()
        Image.new('RGB', (80, 40), 'red').save(out, 'JPEG')
        picture = self.env['ir.attachment'].create({
            'name': 'a.jpg', 'raw': out.getvalue(), 'mimetype': 'image/jpeg', 'description': 'A red flyer'})
        post = self._post('Come along\n\n#Techno', image_ids=[(6, 0, picture.ids)])
        self.assertEqual(post.state, 'published')
        line = post.post_account_ids
        with patch(DELIVERY, return_value=(202, 'ok')) as sent:
            self.env['activitypub.delivery']._cron_deliver()
        inbox, activity = sent.call_args[0][:2]
        self.assertEqual(inbox, 'https://remote.example/users/bob/inbox')
        self.assertEqual(activity['type'], 'Create')
        note = activity['object']
        self.assertEqual((note['type'], note['id']), ('Note', line.remote_ref))
        self.assertEqual(note['attributedTo'], self.actor.actor_url)
        self.assertEqual(note['tag'], [{'type': 'Hashtag', 'name': '#Techno'}])
        self.assertEqual(note['attachment'][0]['name'], 'A red flyer')
        # Anyone can fetch the post and its picture, but nothing else that way.
        self.assertEqual(self.url_open(self._path(note['id']), headers=AP).json()['content'], note['content'])
        fetched = self.url_open(self._path(note['attachment'][0]['url']))
        self.assertEqual((fetched.status_code, fetched.content), (200, out.getvalue()))
        other = self.env['ir.attachment'].create({'name': 'b', 'raw': b'private'})
        self.assertEqual(self.url_open(f'/social_fediverse/{line.id}/{other.id}').status_code, 404)

        remote = self.env['activitypub.remote.actor'].new({'uri': 'https://remote.example/users/bob'})
        mine = self.env['activitypub.object'].search([('uri', '=', line.remote_ref)])
        reply = self.env['activitypub.object'].create({
            'uri': 'https://remote.example/1', 'in_reply_to_uri': mine.uri, 'payload': {'content': '<p>See you there</p>'}})
        mine._ap_on_reply(reply, remote)
        self.assertIn('See you there', post.message_ids[0].body)
        self.env['activitypub.interaction']._record_reaction(mine, remote.uri, 'like', 'x')
        self.account._refresh_post_statistics(line)
        self.assertEqual((line.like_count, line.comment_count, line.share_count), (1, 1, 0))

        address = self._path(note['attachment'][0]['url'])
        line.action_delete_post_account()
        gone = self.env['activitypub.activity'].search([('object_id', '=', mine.id)], limit=1)
        self.assertEqual((gone.activity_type, gone.delivery_ids.state), ('Delete', 'pending'))
        self.assertTrue(mine.deleted)
        self.assertEqual(self.url_open(address).status_code, 404)

    def test_switched_off(self):
        self.env['ir.config_parameter'].sudo().set_param('activitypub.enabled', 'False')
        post = self._post()
        self.assertTrue(post.message_error)
        self.assertEqual(post.post_account_ids.state, 'failed')
        self.assertFalse(self.env['activitypub.object'].search([('source_model', '=', 'social.post.account')]))

    def _event(self, **values):
        Event = self.env.get('event.event')
        if Event is None or 'activitypub_actor_id' not in Event or not hasattr(Event, 'action_social_share'):
            self.skipTest("Needs the event add-ons")
        begin = fields.Datetime.now() + timedelta(days=30)
        return Event.create({
            'name': 'Big Night', 'date_begin': begin, 'date_end': begin + timedelta(hours=4),
            'website_published': True, 'website_id': self.website.id, **values})

    def test_sharing_an_event(self):
        event = self._event()
        share = self.env['social.share'].browse(event.action_social_share()['res_id'])
        self.assertIn(self.account, share.account_ids)
        self.assertFalse(share.covered)
        share.account_ids = self.account
        share._sync_lines()
        share.action_share()
        post = self.env['social.post'].search([('share_model', '=', 'event.event'), ('share_id', '=', event.id)])
        self.assertEqual(post.state, 'published')
        note = self.env['activitypub.object'].search([('uri', '=', post.post_account_ids.remote_ref)])
        self.assertEqual(note._human_url(), event._social_share_url())
        event.name = 'Bigger Night'
        self.assertEqual(self.env['activitypub.activity'].search_count([('object_id', '=', note.id)]), 1)

    def test_no_double_announcement(self):
        event = self._event(activitypub_actor_id=self.actor.id)
        share = self.env['social.share'].browse(event.action_social_share()['res_id'])
        share.account_ids = self.account
        share._sync_lines()
        self.assertFalse(share.line_ids)
        self.assertIn('events@dj.example.com', share.covered)
        with self.assertRaisesRegex(UserError, 'by itself'):
            share.action_share()
        with Form(share) as form:
            form.remind_day = True
        self.assertEqual(share.line_ids.mapped('moment'), ['day'])
        share.action_share()
        self.assertEqual(self.env['social.post'].search([('share_id', '=', event.id)]).state, 'planned')
