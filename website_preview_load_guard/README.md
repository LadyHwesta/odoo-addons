# Website Preview Load Guard

Opening the Website app sometimes failed with `can't access property
"replaceChildren", ... documentElement is null`, more often on a slow connection
or just after a restart. Odoo clears a hidden helper frame without checking that
it has loaded. This module gives it an empty document first.

It installs itself wherever Website is installed. To see the original error, delay
the body of `/website/iframefallback` by a few seconds.
