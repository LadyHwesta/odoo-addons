import logging
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

from odoo import api, models
from odoo.tools.misc import format_date

_logger = logging.getLogger(__name__)

TIMEOUT = 10


class NetcontrolError(Exception):
    """`status` is NetControl's answer, or 0 if there wasn't a usable one."""

    def __init__(self, status):
        super().__init__(status)
        self.status = status


class ClubNetcontrol(models.AbstractModel):
    """Asks NetControl things, usually on a member's behalf. It checks what the
    member may do and keeps the only list of sign-ups, so none are kept here."""

    _name = "club.netcontrol"
    _description = "NetControl connection"

    @api.model
    def _settings(self):
        params = self.env["ir.config_parameter"].sudo()
        return [params.get_param("club_netcontrol." + name) for name in ("url", "key", "club")]

    @api.model
    def _source(self):
        """Which NetControl, and which club on it."""
        url, _key, club = self._settings()
        return "%s/%s" % (url, club)

    @api.model
    def _call(self, path, user=None, **data):
        url, key, club = self._settings()
        if not (url and key and club):
            raise NetcontrolError(0)
        if user:
            data["subject"] = self.env["club.netcontrol.code"].sudo()._person(user.sudo())["subject"]
        try:
            response = requests.post("%s/club/%s/%s" % (url, club, path), json=data, timeout=TIMEOUT,
                                     headers={"Authorization": "Bearer " + key}, allow_redirects=False)
            if response.status_code >= 300:
                raise NetcontrolError(response.status_code)
            return response.json() if response.content else {}
        except (requests.RequestException, ValueError) as exc:
            _logger.warning("NetControl didn't answer properly: %s", exc)
            raise NetcontrolError(0) from exc

    @api.model
    def _slots(self, user):
        """Upcoming dates, or None if the member's account isn't connected."""
        answer = self._call("slots", user)
        if not answer.get("connected"):
            return None
        for slot in answer["slots"]:
            slot["when"] = self._when(slot["date"], slot["time"], slot["timezone"])
        return answer["slots"]

    @api.model
    def _when(self, date, time, timezone):
        """In the net's own time zone, the one everybody on it goes by."""
        start = datetime.strptime("%s %s" % (date, time), "%Y-%m-%d %H:%M")
        try:
            zone = start.replace(tzinfo=ZoneInfo(timezone)).tzname()
        except (KeyError, ValueError, OSError):
            zone = timezone
        return "%s, %s %s" % (format_date(self.env, start.date(), date_format="EEE, MMM d"), start.strftime("%I:%M %p").lstrip("0"), zone)
