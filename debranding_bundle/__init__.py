# -*- coding: utf-8 -*-
from . import models


def post_init_hook(env):
    env['res.company']._debranding_rename_bot()
