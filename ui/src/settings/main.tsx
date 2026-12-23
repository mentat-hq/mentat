// The mentat Settings tab: the page (page/page.tsx) in its own editor tab.
import { host, listen } from "./host";
import { mount } from "./page/page";

listen(mount(document.body, host));
host.post({ type: "ready" });
