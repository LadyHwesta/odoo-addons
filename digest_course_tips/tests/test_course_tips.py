# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestCourseTips(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Other apps bring courses that staff join by themselves (Video Meetings).
        cls.env['slide.channel'].search([]).active = False
        cls.user = cls.env['res.users'].create({
            'name': 'Avery Stone', 'login': 'avery_digest', 'email': 'avery@example.com',
            'group_ids': [(6, 0, [cls.env.ref('base.group_user').id])]})
        cls.course = cls.env['slide.channel'].create({
            'name': 'Client Records', 'is_published': True, 'visibility': 'members',
            'enroll': 'invite'})
        cls.lessons = cls.env['slide.slide'].create([{
            'name': name, 'channel_id': cls.course.id, 'slide_category': 'article',
            'is_published': True, 'sequence': seq,
            'html_content': '<p>%s explained in plain words.</p>' % name,
        } for seq, name in ((1, 'Opening a client'), (2, 'Treatment plans'))])
        cls.other_course = cls.env['slide.channel'].create({
            'name': 'Not Theirs', 'is_published': True, 'visibility': 'members',
            'enroll': 'invite'})
        cls.env['slide.slide'].create({
            'name': 'Someone else', 'channel_id': cls.other_course.id,
            'slide_category': 'article', 'is_published': True, 'html_content': '<p>x</p>'})
        cls.course._action_add_members(cls.user.partner_id)
        cls.digest = cls.env['digest.digest'].create({'name': 'Daily'})

    def _tip(self):
        return self.digest._compute_tips(self.user.company_id, self.user)

    def test_tips_are_lessons_from_their_own_courses_in_order(self):
        first = self._tip()
        self.assertEqual(len(first), 1)
        self.assertIn('From your training: Client Records', first[0])
        self.assertIn('Opening a client', first[0])
        self.assertIn('explained in plain words', first[0])
        self.assertIn('/slides/slide/', first[0])
        self.assertIn('Treatment plans', self._tip()[0])
        self.assertNotIn('Someone else', ''.join(self._tip() + self._tip()))

    def test_after_the_last_lesson_it_starts_again(self):
        self._tip()
        self._tip()
        self.assertIn('Opening a client', self._tip()[0])

    def test_odoos_own_tips_are_left_out(self):
        stock = self.env.ref('digest.digest_tip_digest_0')
        self.assertTrue(stock)
        for tip in self._tip() + self._tip():
            self.assertNotIn('shortcuts', tip)

    def test_a_tip_the_company_wrote_comes_first(self):
        self.env['digest.tip'].create({
            'name': 'Our tip', 'group_id': False,
            'tip_description': '<p class="tip_title">Call clients back the same day</p>'})
        self.assertIn('same day', self._tip()[0])
        self.assertIn('Opening a client', self._tip()[0], "then the lessons")

    def test_previewing_doesnt_use_up_a_lesson(self):
        self.digest._compute_tips(self.user.company_id, self.user, consumed=False)
        self.assertIn('Opening a client', self._tip()[0])

    def test_no_courses_no_tip(self):
        lonely = self.env['res.users'].create({
            'name': 'New Person', 'login': 'new_digest',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id])]})
        self.assertEqual(self.digest._compute_tips(lonely.company_id, lonely), [])
