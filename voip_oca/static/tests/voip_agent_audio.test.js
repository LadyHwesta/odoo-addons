import {describe, expect, test} from "@odoo/hoot";
import {VoipAgent} from "@voip_oca/services/voip_agent_service.esm";
import {patchWithCleanup} from "@web/../tests/web_test_helpers";

describe.current.tags("headless");

const failing = (name) => ({
    play: () => Promise.reject(new DOMException("no sound", name)),
});
const agentWith = (values) => Object.assign(Object.create(VoipAgent.prototype), values);

test("a sound stopped before it has loaded is not an error", async () => {
    patchWithCleanup(console, {warn: () => expect.step("warn")});
    const agent = agentWith({
        toneAudio: failing("AbortError"),
        voip: {tones: {dialtone: "x.mp3"}},
    });
    agent.playTone("dialtone");
    await agent._playAudio(agent.toneAudio, () => expect.step("blocked"));
    expect.verifySteps([]);
});

test("a call whose sound the browser blocks tells the user", async () => {
    patchWithCleanup(console, {warn: () => expect.step("warn")});
    const agent = agentWith({
        callAudio: failing("NotAllowedError"),
        notification: {add: () => expect.step("notification")},
    });
    await agent._playCallAudio();
    expect.verifySteps(["warn", "notification"]);
});
