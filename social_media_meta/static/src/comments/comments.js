import { Component, onWillStart, useState } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useAutofocus, useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { SocialKanbanRecord } from "@social_media_base/js/views/kanban/social_kanban_record.esm";

const { DateTime } = luxon;

/** The comments on one Facebook or Instagram post. Nothing here is saved in Odoo. */
export class SocialComments extends Component {
    static template = "social_media_meta.Comments";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        // Shown as a whole page, a reload only keeps what's in the address.
        this.lineId = this.props.action.params?.line_id || this.props.resId;
        this.state = useState({
            loaded: false, busy: false, problem: "", data: { comments: [] },
            text: "", answering: null, answer: "",
        });
        useAutofocus({ refName: "answer" });
        this.props.updateActionState?.({ resId: this.lineId });
        onWillStart(() => {
            if (this.lineId) {
                this.load();   // Meta can be slow: show the window already.
            } else {
                this.state.problem = _t("Open the comments from a post on the dashboard.");
            }
        });
    }

    call(method, ...args) {
        return this.orm.silent.call("social.post.account", method, [[this.lineId], ...args]);
    }

    async load() {
        await this.run(async () => {
            const data = await this.call("comments_read");
            if (!data.problem) {
                this.state.data = data;
                this.state.loaded = true;
            }
            return data;
        });
    }

    /** One thing at a time. True if it worked. */
    async run(work) {
        if (this.state.busy) {
            return false;
        }
        this.state.busy = true;
        this.state.problem = "";
        try {
            const { problem } = await work();
            this.state.problem = problem || "";
            return !problem;
        } finally {
            this.state.busy = false;
        }
    }

    when(comment) {
        const time = DateTime.fromISO(comment.time);
        return time.isValid ? time.toLocaleString(DateTime.DATETIME_MED) : "";
    }

    startAnswer(comment) {
        this.state.answering = comment.id;
        this.state.answer = "";
    }

    async sendComment() {
        if (await this.run(() => this.call("comments_send", this.state.text))) {
            this.state.text = "";
            await this.sent();
        }
    }

    async sendAnswer(comment) {
        if (await this.run(() => this.call("comments_send", this.state.answer, comment.id, comment.key))) {
            this.state.answering = null;
            this.state.answer = "";
            await this.sent();
        }
    }

    async sent() {
        this.notification.add(_t("Posted on %s.", this.state.data.network), { type: "success" });
        await this.load();
    }

    remove(comment) {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Delete this comment?"),
            body: comment.replies.length
                ? _t("It and its replies are removed from %s for everyone. This can't be undone.", this.state.data.network)
                : _t("It's removed from %s for everyone. This can't be undone.", this.state.data.network),
            confirmLabel: _t("Delete"),
            confirmClass: "btn-danger",
            confirm: async () => {
                if (await this.run(() => this.call("comments_delete", comment.id, comment.key))) {
                    await this.load();
                }
            },
            cancel: () => {},
        });
    }
}

registry.category("actions").add("social_media_meta.comments", SocialComments);

// A click anywhere on a card opens the post on its network. Not this one.
patch(SocialKanbanRecord.prototype, {
    async onGlobalClick(ev) {
        if (!ev.target.closest(".o_social_comments_button")) {
            return super.onGlobalClick(...arguments);
        }
    },
});
