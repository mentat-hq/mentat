import { listen, post } from "./host";
import { on } from "./on";
import { mountTestHook } from "./testhook";
import { mountAllowed } from "./views/Allowed";
import { mountAttach } from "./views/Attach";
import { mountComposer } from "./views/Composer";
import { mountContext } from "./views/Context";
import { mountSide } from "./views/Side";
import { mountGilb } from "./views/Gilb";
import { mountHosts } from "./views/Hosts";
import { mountLiveLine } from "./views/LiveLine";
import { mountLog } from "./views/Log";
import { mountModelMenu } from "./views/ModelMenu";
import { mountModePop } from "./views/ModePop";
import { mountModeStrip } from "./views/ModeStrip";
import { mountOverview } from "./views/Overview";
import { mountPickQuote } from "./views/PickQuote";
import { mountQueueBar } from "./views/QueueBar";
import { mountSettings } from "./views/Settings";
import { mountStepPop } from "./views/StepPop";
import { mountUsage } from "./views/Usage";
import { mountWelcome } from "./views/Welcome";
import { mountFirst } from "./first";

// The chat panel: every view draws into its own place in panel.html, from one store (store.ts). Messages come in at on.ts.
for (const mount of [mountLog, mountPickQuote, mountStepPop, mountModeStrip, mountQueueBar, mountLiveLine, mountGilb, mountUsage, mountHosts, mountAllowed, mountModelMenu,
  mountAttach, mountComposer, mountModePop, mountOverview, mountSide, mountContext, mountSettings, mountWelcome, mountFirst, mountTestHook]) mount();
listen(on);
document.body.classList.remove("boot");
post({ type: "webview_ready" });
