import type { Ev } from "../events";
import { post } from "../host";

// STUB, lane C: SSH hosts, a section of the Overview.
export function onHosts(_ev: Ev<"hosts">): void {}
export function onSshActivity(_ev: Ev<"ssh_activity">): void {}
export function mountHosts(): void { post({ type: "hosts" }); }
