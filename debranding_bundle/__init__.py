# -*- coding: utf-8 -*-
from . import controllers
from . import models


def post_init_hook(env):
    env['res.company']._debranding_rename_bot()
    env['digest.digest']._debranding_rename_digests()
