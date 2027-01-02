# -*- coding: utf-8 -*-
"""What each account gained, day by day.

The networks only say how many likes a post has now, so once a day (and when
someone presses Update) this compares each post with the last time it was
counted and files the difference under the day it happened."""
import logging
from collections import defaultdict
from datetime import datetime, time, timedelta

import psycopg2
import pytz

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

TRIES = 3
COUNTED = {
    'like_count': 'counted_likes', 'comment_count': 'counted_comments',
    'share_count': 'counted_shares', 'impression_count': 'counted_impressions',
}


class SocialPostAccount(models.Model):
    _inherit = 'social.post.account'

    counted_on = fields.Datetime(readonly=True, copy=False)
    counted_likes = fields.Integer(readonly=True, copy=False)
    counted_comments = fields.Integer(readonly=True, copy=False)
    counted_shares = fields.Integer(readonly=True, copy=False)
    counted_impressions = fields.Integer(readonly=True, copy=False)


class SocialAccountStatistics(models.Model):
    _inherit = 'social.account.statistics'

    click_count = fields.Integer(string="Clicks")
    like_count = fields.Integer(string="Likes")
    comment_count = fields.Integer(string="Comments")
    share_count = fields.Integer(string="Shares")
    impression_count = fields.Integer(string="Views")
    interactions_count = fields.Integer(
        string="Interactions", compute='_compute_interactions_count', store=True,
        help="Likes, comments, shares and clicks together.")
    new_followers = fields.Integer(help="Followers gained that day, less those lost.")

    @api.depends('click_count', 'like_count', 'comment_count', 'share_count')
    def _compute_interactions_count(self):
        for day in self:
            day.interactions_count = day.click_count + day.like_count + day.comment_count + day.share_count


class SocialAccount(models.Model):
    _inherit = 'social.account'

    counted_on = fields.Datetime(readonly=True, copy=False)
    counted_followers = fields.Integer(readonly=True, copy=False)

    def _refresh_window_statistics(self):
        refreshed = super()._refresh_window_statistics()
        for account in self:
            with account._account_guard("Error refreshing the followers of the account %s"):
                account._update_account_data()
            with account._account_guard("Error counting the day of the account %s"):
                account._count_day()
        return refreshed

    @api.model
    def _run_refresh_post_statistics(self):
        """One account at a time, each saved before the next. Someone using
        an account meanwhile makes that one start over, not all of them."""
        accounts = self.sudo().search(self._get_check_media_updates_domain() + [('need_update', '=', False)])
        refreshed, cron = self.env['social.post.account'], self.env['ir.cron']
        cron._commit_progress(remaining=len(accounts))
        for account in accounts:
            for left in reversed(range(TRIES)):
                try:
                    lines = account._refresh_window_statistics()
                    cron._commit_progress(1)
                    refreshed |= lines
                    break
                except psycopg2.OperationalError as error:
                    if not self._is_concurrency_error(error):
                        raise
                    self.env.cr.rollback()
                    if not left:
                        _logger.warning("The account %s was in use, so its statistics wait for the next run.", account.id)
                        cron._commit_progress(1)
        return refreshed

    def _refresh_account_statistics(self):
        """The totals on the dashboard come from the posts, and the clicks
        from their links. Adding the days up would lag behind.

        This runs whenever the dashboard opens, so it only writes what
        changed: a write gets in the way of a refresh under way."""
        refreshed = False
        counters = self._interaction_count_fields() + ['impression_count']
        for account in self.sudo():
            if account.counted_on:
                values = account._account_statistics_from_posts(counters)
                if values is not None:
                    values['click_count'] = self.env['link.tracker.click'].sudo().search_count(
                        [('social_post_account_id.account_id', '=', account.id)])
            else:
                values = account._account_statistics_from_series(counters)
                if values is None:
                    values = account._account_statistics_from_posts(counters)
            if values is None:
                continue
            changed = {field: value for field, value in values.items() if account[field] != value}
            if changed:
                account.write(changed)
            refreshed = True
        return refreshed

    def _statistics_day(self, moment):
        zone = pytz.timezone(self.user_id.tz or self.company_id.partner_id.tz or 'UTC')
        return pytz.utc.localize(moment).astimezone(zone).date()

    def _count_day(self):
        self.ensure_one()
        account, now = self.sudo(), fields.Datetime.now()
        # What came in since the last count is filed under the day most of it
        # happened: a count at 2 in the morning is about yesterday.
        since = account.counted_on
        today = account._statistics_day(now)
        middle = account._statistics_day(since + (now - since) / 2 if since else now)
        days = defaultdict(lambda: defaultdict(int))
        days[middle]   # a day without news is a zero, not a gap
        for line in self.env['social.post.account'].sudo().search([('account_id', '=', account.id), ('state', '=', 'posted')]):
            out = min(account._statistics_day(line.published_date or line.create_date), today)
            values = {}
            for field, counted in COUNTED.items():
                if line[field] != line[counted]:
                    # Counted for the first time: that belongs with the post.
                    # Views can start later than the rest.
                    first = not line.counted_on or (field == 'impression_count' and not line[counted])
                    day = out if first else middle
                    days[day][field] += line[field] - line[counted]
                    values[counted] = line[field]
            if values or not line.counted_on:
                line.write(dict(values, counted_on=now))
        if since:
            days[middle]['new_followers'] += account.follower_count - account.counted_followers

        Statistics = self.env['social.account.statistics'].sudo()
        there = {row.date: row for row in Statistics.search([('account_id', '=', account.id), ('date', 'in', list(days))])}
        rows = {day: {field: gained + (there[day][field] if day in there else 0) for field, gained in gains.items()}
                for day, gains in days.items()}
        # The clicks are Odoo's own, each with its time: count them afresh.
        start = account._statistics_day(since) if since else None
        for day, clicks in account._clicks_by_day(start).items():
            rows.setdefault(day, {})['click_count'] = clicks
        account._write_statistics_rows(rows)
        account.write({'counted_on': now, 'counted_followers': account.follower_count})

    def _clicks_by_day(self, start):
        domain = [('social_post_account_id.account_id', '=', self.id)]
        if start:
            domain.append(('create_date', '>=', datetime.combine(start, time()) - timedelta(days=1)))
        clicks = defaultdict(int)
        for click in self.env['link.tracker.click'].sudo().search(domain):
            day = self._statistics_day(click.create_date)
            if not start or day >= start:
                clicks[day] += 1
        return clicks
