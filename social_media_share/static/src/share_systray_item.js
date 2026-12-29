import { Component, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { session } from "@web/session";
import { useBus, useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { WebsiteSystrayItem } from "@website/client_actions/website_preview/website_systray_item";

/** The Share button next to the Published slider, on pages that can be shared. */
export class ShareSystrayItem extends Component {
    static template = "social_media_share.ShareSystrayItem";
    static props = {};

    setup() {
        this.website = useService("website");
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ record: this.record, busy: false });
        useBus(registry.category("website_systray"), "CONTENT-UPDATED", () => {
            this.state.record = this.record;
        });
    }

    get record() {
        const record = this.website.currentWebsite?.metadata.mainObject;
        return record && (session.social_share_models || []).includes(record.model) ? record : null;
    }

    async onClick() {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const { model, id } = this.state.record;
            const action = await this.orm.call(model, "action_social_share", [[id]], {
                context: user.context,
            });
            await this.action.doAction(action);
        } finally {
            this.state.busy = false;
        }
    }
}

patch(WebsiteSystrayItem, {
    components: { ...WebsiteSystrayItem.components, ShareSystrayItem },
});
