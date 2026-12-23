/* Built by ui/build.mjs from ui/src: change the source, not this file.
   Contains solid-js, @solidjs/web and @solidjs/signals (Copyright (c) 2023-2025 Ryan Carniato).
   MIT License

   Copyright (c) 2016-2025 Ryan Carniato

   Permission is hereby granted, free of charge, to any person obtaining a copy
   of this software and associated documentation files (the "Software"), to deal
   in the Software without restriction, including without limitation the rights
   to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
   copies of the Software, and to permit persons to whom the Software is
   furnished to do so, subject to the following conditions:

   The above copyright notice and this permission notice shall be included in all
   copies or substantial portions of the Software.

   THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
   IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
   FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
   AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
   LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
   OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
   SOFTWARE. */
(() => {
  var __defProp = Object.defineProperty;
  var __export = (target, all) => {
    for (var name in all)
      __defProp(target, name, { get: all[name], enumerable: true });
  };

  // src/settings/main.tsx
  var main_exports = {};

  // src/settings/host.ts
  var vscode = acquireVsCodeApi();
  var host = {
    post: (m) => vscode.postMessage(m),
    savedTab: () => vscode.getState()?.tab,
    saveTab: (tab) => vscode.setState({ ...vscode.getState() || {}, tab })
  };
  var listen = (on) => window.addEventListener("message", (e) => on(e.data));

  // node_modules/@solidjs/signals/dist/prod/core/error.js
  var NotReadyError = class extends Error {
    constructor(r) {
      const o = Error;
      const t = o.stackTraceLimit;
      if (t) o.stackTraceLimit = 0;
      super();
      if (t) o.stackTraceLimit = t;
      this.source = r;
    }
  };
  var StatusError = class extends Error {
    constructor(r, o) {
      try {
        var t = String(o instanceof Error ? o.message : o);
      } catch {
      }
      super(t, {
        cause: o
      });
      this.source = r;
    }
  };
  function unwrapStatusError(r) {
    return r instanceof StatusError ? r.cause : r;
  }

  // node_modules/@solidjs/signals/dist/prod/core/constants.js
  var REACTIVE_NONE = 0;
  var REACTIVE_CHECK = 1 << 0;
  var REACTIVE_DIRTY = 1 << 1;
  var REACTIVE_RECOMPUTING_DEPS = 1 << 2;
  var REACTIVE_IN_HEAP = 1 << 3;
  var REACTIVE_IN_HEAP_HEIGHT = 1 << 4;
  var REACTIVE_ZOMBIE = 1 << 5;
  var REACTIVE_DISPOSED = 1 << 6;
  var REACTIVE_JOINED = 1 << 7;
  var REACTIVE_SNAPSHOT_STALE = 1 << 8;
  var REACTIVE_LAZY = 1 << 9;
  var REACTIVE_MANUAL_WRITE = 1 << 10;
  var REACTIVE_FRAME_READ = 1 << 11;
  var REACTIVE_MISSED_WAKE = 1 << 12;
  var REACTIVE_REASK = 1 << 13;
  var REACTIVE_STAGED_READ = 1 << 14;
  var REACTIVE_PROBED = 1 << 15;
  var REACTIVE_LANE_DIRTY = 1 << 16;
  var REACTIVE_LANE_READ = 1 << 17;
  var REACTIVE_SCREEN_READ = 1 << 18;
  var REACTIVE_PROBE_UNANSWERED = 1 << 19;
  var REACTIVE_WINDOW = 1 << 21;
  var REACTIVE_AHEAD = 1 << 20;
  var REACTIVE_RELEASE_AFTER = 1 << 22;
  var REACTIVE_OWNER_READS = 1 << 23;
  var WINDOW_KINDS = 24;
  var CONFIG_OWNED_WRITE = 1 << 0;
  var CONFIG_NO_SNAPSHOT = 1 << 1;
  var CONFIG_TRANSPARENT = 1 << 2;
  var CONFIG_IN_SNAPSHOT_SCOPE = 1 << 3;
  var CONFIG_CHILDREN_FORBIDDEN = 1 << 4;
  var CONFIG_AUTO_DISPOSE = 1 << 5;
  var CONFIG_SYNC = 1 << 6;
  var CONFIG_STAGED = 1 << 7;
  var CONFIG_HELD = 1 << 8;
  var CONFIG_HELD_FRAME = 1 << 20;
  var CONFIG_INPUTS_PUBLISHED = 1 << 10;
  var CONFIG_OVERRIDE = 1 << 11;
  var CONFIG_SLOT_NODE = 1 << 12;
  var CONFIG_MANUAL_WRITE = 1 << 18;
  var CONFIG_STAGED_ERROR = 1 << 21;
  var CONFIG_GUESS = 1 << 13;
  var CONFIG_VERDICT = 1 << 15;
  var CONFIG_REDERIVE = 1 << 14;
  var CONFIG_LAGS = 1 << 19;
  var CONFIG_AUTHORITATIVE = 1 << 17;
  var CONFIG_HAS_SNAPSHOT = 1 << 9;
  var CONFIG_FRESH_READ = 1 << 16;
  var CONFIG_PROMOTED = 1 << 22;
  var CONFIG_FRAME = 1 << 23;
  var CONFIG_MOUNT_AHEAD = 1 << 24;
  var CONFIG_ASYNC = 1 << 29;
  var CONFIG_OWN_PROBE = REACTIVE_WINDOW << 9;
  var CONFIG_AHEAD = REACTIVE_AHEAD << 11;
  var STATUS_NONE = 0;
  var STATUS_PENDING = 1 << 0;
  var STATUS_ERROR = 1 << 1;
  var STATUS_UNINITIALIZED = 1 << 2;
  var STATUS_NO_VALUE = 1 << 3;
  var CAUGHT_REARMED = 2;
  var EFFECT_RENDER = 1;
  var EFFECT_USER = 2;
  var EFFECT_TRACKED = 3;
  var NOT_PENDING = {};
  var NO_SNAPSHOT = {};
  var defaultContext = {};
  var $REFRESH = /* @__PURE__ */ Symbol("refresh");
  var NewSet = Set;

  // node_modules/@solidjs/signals/dist/prod/core/owner.js
  function markDisposal(e) {
    let n = e.pe;
    while (n) {
      n.R |= REACTIVE_ZOMBIE;
      markDisposal(n);
      n = n.Ge;
    }
  }
  var cleanupError;
  function runCleanup(e) {
    try {
      e();
    } catch (e2) {
      cleanupError ||= [e2];
      schedule();
    }
  }
  function rethrowCleanupError(e) {
    const n = cleanupError;
    cleanupError = void 0;
    if (n && !e) throw n[0];
  }
  function unlink(e) {
    const n = e.Me;
    const r = e.Ge;
    if (n !== null) n.Ge = r;
    else e._parent.pe = r;
    if (r !== null) r.Me = n;
    e.Me = null;
  }
  function disposeChildren(e, n = false, r) {
    const t = e.R;
    if (t & REACTIVE_DISPOSED) return;
    if (n) {
      if (!r && e.T !== null && (e.T.me !== null || e.T.Le !== null)) disposeChildren(e, false, true);
      e.R = t | REACTIVE_DISPOSED;
      if (e.X) {
        clearInFlight(e);
        if (e.m & STATUS_PENDING && e.T?.Re != null || t & REACTIVE_FRAME_READ || pendingNodes.length) schedule();
      }
    }
    let l = r ? e.T.me : e.pe;
    if (r) e.T.me = null;
    else e.pe = null;
    while (l) {
      l.l &= ~CONFIG_AUTO_DISPOSE;
      deleteFromHeap(l, dirtyQueue);
      clearDeps(l);
      l.Me = l;
      disposeChildren(l, true);
      l = l.Ge;
    }
    if (!r) e.be = 0;
    if (n && !r && !(t & REACTIVE_ZOMBIE) && e._parent !== null && !(e._parent.R & REACTIVE_DISPOSED)) {
      unlink(e);
    }
    runDisposal(e, r);
    if (n && e.ze) {
      const n2 = e.ze;
      e.ze = void 0;
      runCleanup(n2);
    }
  }
  function linkChild(e, n) {
    const r = e.pe;
    n.Me = null;
    n.Ge = r;
    if (r !== null) r.Me = n;
    e.pe = n;
  }
  function runDisposal(e, n) {
    const r = n ? e.T.Le : e.ke;
    if (!r) return;
    if (n) e.T.Le = null;
    else e.ke = null;
    if (Array.isArray(r)) {
      for (let e2 = r.length - 1; e2 >= 0; e2--) {
        runCleanup(r[e2]);
      }
    } else {
      runCleanup(r);
    }
  }
  function childId(e, n) {
    while (e.l & CONFIG_TRANSPARENT && e._parent) e = e._parent;
    if (e.id != null) return formatId(e.id, n ? e.be++ : e.be);
    throw new Error();
  }
  function getNextChildId(e) {
    return childId(e, true);
  }
  function inheritId(e, n, r) {
    return e?.id ?? (n ? r?.id : r?.id != null ? getNextChildId(r) : void 0);
  }
  function formatId(e, n) {
    const r = n.toString(36), t = r.length - 1;
    return e + (t ? String.fromCharCode(64 + t) : "") + r;
  }
  function getObserver() {
    return tracking ? context : null;
  }
  function getOwner() {
    return context;
  }
  function cleanup(e, n = context) {
    if (!n) return e;
    if (!n.ke) n.ke = e;
    else if (Array.isArray(n.ke)) n.ke.push(e);
    else n.ke = [n.ke, e];
    return e;
  }
  function isDisposed(e) {
    return !!(e.R & REACTIVE_DISPOSED);
  }
  function park(e) {
    const n = e.Ke, r = n?.R & REACTIVE_RECOMPUTING_DEPS && !(e.R & REACTIVE_DISPOSED) && ext(n);
    if (r) {
      unlink(e);
      e.R |= REACTIVE_ZOMBIE;
      e._parent = n;
      markDisposal(e);
      e.Ge = r.me;
      return r.me = e;
    }
  }
  function disposeRootSelf(e = true) {
    if (e && park(this)) return;
    disposeChildren(this, e);
    if (cleanupError && !globalQueue.Y) rethrowCleanupError();
  }
  function createOwner(e) {
    const n = context;
    const r = e?.transparent ?? false;
    const t = {
      id: inheritId(e, r, n),
      l: r ? CONFIG_TRANSPARENT : 0,
      // Present from birth: disposeChildren marks death here on roots too, and
      // a first store of a missing property is a shape transition plus a
      // properties-store allocation per root — on a 100×4 table teardown that
      // was 12 KB and most of disposal's time.
      R: REACTIVE_NONE,
      Qe: true,
      Ke: creatorPass(n),
      pe: null,
      Ge: null,
      Me: null,
      ke: null,
      A: n?.A || defaultContext,
      be: 0,
      T: null,
      _parent: n,
      dispose: disposeRootSelf
    };
    if (n) linkChild(n, t);
    return t;
  }
  function createRoot(e, n) {
    const r = createOwner(n);
    return runWithOwner(r, e, disposeRootSelf.bind(r, true));
  }

  // node_modules/@solidjs/signals/dist/prod/core/scheduler.js
  var laneReadHook = null;
  var laneStageHook = null;
  var laneOutcomeHook = null;
  var laneWriteHook = null;
  var applyGuessesHook = null;
  var laneSeamsHook = null;
  var laneCorrectionsHook = null;
  var endLanesHook = null;
  var lanesBlockedHook = null;
  var laneAdoptHook = null;
  var laneServedHook = null;
  var guessing = false;
  var catchHook = null;
  var freshHook = null;
  var hiddenHook = null;
  var boundarySeamHook = null;
  var heldRunHook = null;
  var storeParkHook = null;
  var storeCommitHook = null;
  function installStoreHooks(e, o) {
    storeParkHook = e;
    storeCommitHook = o;
  }
  var releaseMarksHook = null;
  var releaseAmbientMarksHook = null;
  var observeFlightHook = null;
  var holdWorkHook = null;
  var stageMarkHook = null;
  var keepReadersHook = null;
  var attachHook = null;
  var holdStagingHook = null;
  var revertHook = null;
  var passHook = null;
  var wireExternalSourceHook = void 0;
  var externalUntrackHook = void 0;
  var transactions = [];
  function newTransaction(e, o = null) {
    const n = {
      ln: [],
      rn: [[], []],
      fn: [],
      eo: null,
      _parent: o,
      P: e,
      Pe: null,
      tt: 0,
      nt: false,
      nn: null,
      Ue: false,
      un: false,
      I: null
    };
    if (!e) transactions.push(n);
    return n;
  }
  var passLane = null;
  function setPassLane(e) {
    passLane = e;
  }
  function zombieState(e) {
    let o = e._parent;
    while (o.R & REACTIVE_ZOMBIE) o = o._parent;
    return (o.l & (CONFIG_OVERRIDE | CONFIG_GUESS)) === CONFIG_OVERRIDE || o.i && o.T?.Re?.P ? 1 : o.l & CONFIG_HELD ? 0 : 2;
  }
  var flushTransaction = null;
  var passTx = null;
  function joinPassTx(e, o) {
    if (globalQueue.Y && !o || flushTransaction !== null) return joinFuture(e);
    if (passTx === null) passTx = resolveTx(e);
    else merge(resolveTx(e), passTx);
    schedule();
  }
  function txOf(e) {
    return e.T.Re = resolveTx(e.T.Re);
  }
  function liveTx(e) {
    e = resolveTx(e);
    return transactions.indexOf(e) !== -1 ? e : null;
  }
  function resolveTx(e) {
    while (e.eo !== null) e = e.eo;
    return e;
  }
  function joinFuture(e) {
    if (laneStageHook && e?.P) return;
    const o = e && liveTx(e), n = flushTransaction;
    if (n === null) {
      if (e === null || o) flushTransaction = o || newTransaction(false);
    } else if (o) merge(o, n);
    if (!globalQueue.Y) schedule();
  }
  var adopted = [];
  function merge(e, o) {
    e = resolveTx(e);
    o = resolveTx(o);
    if (e === o || e.P || o.P) return;
    if (observeFlightHook && adopter) adopted.push(e, o.nt);
    e.eo = o;
    o.tt += e.tt;
    o.nt ||= e.nt;
    o.ns ||= e.ns;
    append(o.ln, e.ln);
    append(o.rn[0], e.rn[0]);
    append(o.rn[1], e.rn[1]);
    append(o.fn, e.fn);
    if (e.I !== null) append(o.I ??= [], e.I);
    transactions.splice(transactions.indexOf(e), 1);
  }
  function blocked(e) {
    return e.tt !== 0 || blockedBy(e.ln, e) || !!lanesBlockedHook?.(e);
  }
  var judge = null;
  function blockedBy(e, o, n) {
    for (let t = 0; t < e.length; t++) {
      const l = e[t];
      if (!(l.m & STATUS_PENDING) || l.R & REACTIVE_DISPOSED || l.l & CONFIG_GUESS || l.T.Re !== null && txOf(l) !== o || n && !n(l, o) || // A guess lane's member waiting on re-asks only (`reasks`) keeps what
      // it shows, and a `refresh()` holds nothing new (D-34 ¶3): it does not
      // keep the lane's other work off the screen (#4834: a memo over the
      // shown guess and a fresh answer stayed on its stale committed value).
      guessing && o.P && l.T.se && reasks(l)) continue;
      if (l.i === EFFECT_RENDER) {
        if (!(observeFlightHook && l.l & CONFIG_AHEAD && !o.P) && onScreen(l, judge ?? o)) return true;
        continue;
      }
      for (let e2 = l.o; e2 !== null; e2 = e2.t) {
        const n2 = e2.u;
        if ((n2.i === EFFECT_RENDER && n2.m & STATUS_PENDING && !(observeFlightHook && n2.l & CONFIG_AHEAD && !o.P) || n2.R & REACTIVE_FRAME_READ || n2.l & CONFIG_REDERIVE && n2.m === STATUS_PENDING) && (e2.Ne === n2.de || n2.T?.U != null) && !(n2.R & REACTIVE_DISPOSED) && onScreen(n2, judge ?? o)) return true;
      }
    }
    return false;
  }
  function onScreen(e, o) {
    return !hiddenHook?.(e) && !(e.R & REACTIVE_ZOMBIE && removalStagedBy(e, o));
  }
  function removalStagedBy(e, o) {
    while (e?.R & REACTIVE_ZOMBIE) e = e._parent;
    return e?.l & CONFIG_HELD && e.T?.Re != null && txOf(e) === resolveTx(o);
  }
  var heldTrims = [];
  function heldTrim(e) {
    heldTrims.push(e);
  }
  var deferredZombies = [];
  function deferZombie(e) {
    deleteFromHeap(e, dirtyQueue);
    e.R &= -4;
    deferredZombies.push(e);
  }
  function holdNode(e, o) {
    e.l |= CONFIG_HELD;
    list(e, o);
  }
  function list(e, o) {
    const n = ext(e);
    if (n.Re === o) return;
    n.Re = o;
    o.ln.push(e);
  }
  function holdFrame(e, o) {
    for (let n = e.pe; n !== null; n = n.Ge) {
      if (n.T?.Re?.P) continue;
      if (n.X !== void 0) {
        if (!(n.l & CONFIG_HELD)) holdNode(n, o);
        n.l |= CONFIG_HELD_FRAME;
      }
      holdFrame(n, o);
    }
  }
  function unhold(e) {
    e.T.Re = null;
    e.l &= ~CONFIG_HELD;
  }
  var dirtyQueue = {
    et: new Array(2e3).fill(void 0),
    p: false,
    Fe: 0,
    Et: 0
  };
  var clock = 0;
  var scheduled = false;
  var halted = false;
  var haltNotified = false;
  var syncDepth = 0;
  var actionDepth = 0;
  var question = 0;
  function setQuestion(e) {
    question = e;
  }
  var MAINLINE_QUESTION = 2147483647;
  function schedule() {
    if (halted) {
      notifyHalted();
      return;
    }
    if (scheduled) return;
    scheduled = true;
    if (!syncDepth && !globalQueue.Y) {
      queueMicrotask(flush);
    }
  }
  var ROOT_ERROR_HOOK = /* @__PURE__ */ Symbol.for("solid-js/root-error-hook");
  var HALTED = "[REACTIVITY_HALTED]";
  function haltReactivity(e) {
    if (halted) return;
    halted = true;
    rethrowCleanupError(true);
    let o = HALTED;
    const n = e !== void 0 && globalThis.reportError;
    n || e === void 0 ? console.error(o) : console.error(o, e);
    n && n(e);
  }
  function notifyHalted() {
    if (haltNotified) return;
    haltNotified = true;
    console.error(HALTED);
  }
  var GlobalQueue = class _GlobalQueue {
    rn = [[], []];
    Y = false;
    flush() {
      if (this.Y) return;
      this.Y = true;
      resyncUnflushedCompanions();
      passLane = null;
      passTx = null;
      try {
        sweepDormant();
        if (revertHook) revertHook();
        runHeap(dirtyQueue, _GlobalQueue._e);
        this.settle();
        clock++;
        if (false) ;
        scheduled = dirtyQueue.Et >= dirtyQueue.Fe || pendingNodes.length !== 0;
        this.run(EFFECT_RENDER);
        this.run(EFFECT_USER);
        if (false) ;
        if (false) ;
        if (false) ;
      } finally {
        this.Y = false;
        passTx = null;
      }
    }
    /** L2 — the seam: end of the pure phase. Commit this flush's staged nodes,
     * or park them with the transaction the flush joined; then land every
     * transaction no frame is waiting on. The landing flush is an ordinary
     * flush: the settle walk (async.ts) re-ran the parked readers in its pure
     * phase, and here no flight the transaction holds has a frame deriving
     * from it (`blocked`). */
    settle() {
      if (laneCorrectionsHook?.()) runHeap(dirtyQueue, _GlobalQueue._e);
      const e = flushTransaction;
      flushTransaction = null;
      applyGuessesHook?.(e);
      const o = e !== null && !e.P ? resolveTx(e) : null;
      if (o !== null) {
        const e2 = pendingNodes.length;
        for (let n3 = 0; n3 < e2; n3++) {
          const e3 = pendingNodes[n3];
          if (!(e3.l & (CONFIG_HELD | CONFIG_OVERRIDE)) && (e3.T === null || e3.T.Re === null || !e3.T.Re.P)) {
            if (e3.ue === NOT_PENDING && e3.m & STATUS_UNINITIALIZED && e3.i !== EFFECT_RENDER) continue;
            if (e3.ue !== NOT_PENDING && !(e3.m & (STATUS_PENDING | STATUS_UNINITIALIZED)) && e3.T?.me == null && e3.T?.Le == null && // A recovery to the last good value is a change of answer
            // (D-41): the error it replaces stays the display until it
            // commits, so it is held, not netted.
            !e3.T?.Te && // The comparator last: a pass that created children (an object
            // owning a fresh async memo, #4111) must not have it read them.
            // A NotReady read there is a change (`isSame`).
            isSame(e3, e3.le, e3.ue)) {
              if (e3.T) e3.T.Ve = false;
              e3.ue = NOT_PENDING;
              e3.l &= ~CONFIG_STAGED;
              continue;
            }
            holdNode(e3, o);
          } else if (guessing && e3.l & CONFIG_GUESS)
            merge(txOf(e3)._parent, o);
          if (e3.l & CONFIG_STAGED) holdFrame(e3, o);
        }
        pendingNodes.length = 0;
        storeParkHook?.(o);
        const n2 = deferredZombies.splice(0);
        if (observeFlightHook) {
          n2.sort((e3, o2) => e3.he - o2.he);
          for (const e3 of n2) {
            const o2 = e3.o;
            if ((e3.R & (REACTIVE_DISPOSED | REACTIVE_ZOMBIE)) === REACTIVE_ZOMBIE && e3.l & CONFIG_VERDICT && !(o2 && o2.u === e3._parent && !o2.t) && !(laneStageHook && zombieState(e3) === 1)) recompute(e3);
          }
        }
      } else {
        commitPendingNodes();
        for (let e2 = 0; e2 < heldTrims.length; e2++) {
          const o2 = heldTrims[e2];
          if (o2.T?.U == null && !o2.Ae) trimStaleDeps(o2);
        }
      }
      if (heldTrims.length) heldTrims.length = 0;
      const n = this.rn;
      let t = null;
      if (laneSeamsHook) {
        this.rn = t = [[], []];
        laneSeamsHook(o);
        if (stagedReaders.length) stagedReaders.length = 0;
      }
      this.rn = [[], []];
      for (let e2 = transactions.length - 1; e2 >= 0; e2--) {
        const o2 = transactions[e2];
        if (blocked(o2)) continue;
        if (flushTransaction && resolveTx(flushTransaction) === o2) flushTransaction = null;
        transactions.splice(e2, 1);
        endLanesHook?.(o2);
        land(o2);
        e2 = transactions.length;
      }
      storeCommitHook?.();
      const l = o && liveTx(o);
      releaseAmbientMarksHook?.(l);
      const s2 = l !== null;
      for (let e2 = 0; e2 < 2; e2++) {
        if (s2) append(l.rn[e2], n[e2]);
        this.rn[e2] = s2 || t?.[e2].length || this.rn[e2].length ? (t ? t[e2] : []).concat(s2 ? [] : n[e2], this.rn[e2]) : n[e2];
      }
      if (deferredZombies.length !== 0) {
        const e2 = deferredZombies.splice(0).sort((e3, o2) => e3.he - o2.he);
        for (let o2 = 0; o2 < e2.length; o2++) {
          if (!(e2[o2].R & REACTIVE_DISPOSED)) recompute(e2[o2]);
        }
      }
      boundarySeamHook?.();
    }
    run(e) {
      const o = this.rn[e - 1];
      if (o.length) {
        this.rn[e - 1] = [];
        runQueue(o, e);
      }
    }
    enqueue(e, o, n = passLane) {
      if (e) (n?.P ? n : this).rn[e - 1].push(o);
      schedule();
    }
    /** Status reaching the root: pending is absorbed (the root mount defers —
     * dev records it for the ASYNC_OUTSIDE_LOADING_BOUNDARY FYI); an error is
     * unhandled (`false` → the caller halts).
     *
     * L2: this is where a transaction is registered. Pending that reaches an
     * observer (a render effect: the frame) is a frame that cannot show — the
     * flush parks, and the transaction waits on the flight while a frame
     * derives from it (`blocked`). Pending nobody observes holds nothing: a
     * memo in flight that no frame reads is not a frame waiting. (Base: the
     * queue's `_asyncReporters`, INV-3's one registration site.)
     *
     * A boundary between the observer and the root (boundaries.ts) is asked
     * first: a fallback catches what is not ready under it, and the root
     * never hears of it. */
    notify(e, o, n, t) {
      if (catchHook?.(e, n & o, t)) return true;
      if (o & STATUS_PENDING) {
        if (n & STATUS_PENDING) {
          if (passLane === null) joinFuture(null);
        }
        return true;
      }
      return false;
    }
  };
  function reruns(e) {
    let o;
    for (let n = 0; n < e.fn.length; n++) {
      const t = e.fn[n];
      const l = t.T?.U?.source;
      if (t.R & REACTIVE_DISPOSED || t.m & STATUS_ERROR && (t.i || !(t.l & CONFIG_FRAME)) && l !== t && (l?.m ?? STATUS_ERROR) & STATUS_ERROR) continue;
      if (t.R & REACTIVE_FRAME_READ || observeFlightHook && t.l & CONFIG_VERDICT) {
        o = 1;
        if (!e.P) t.R &= ~REACTIVE_FRAME_READ;
        t.Ae = false;
        for (let e2 = t.pe; e2 !== null; e2 = e2.Ge) if (e2.i) e2.Ae = false;
        laneAdoptHook?.(t);
        enqueueSub(t);
      }
    }
    e.fn.length = 0;
    return o;
  }
  function land(e) {
    const o = reruns(e);
    if (releaseMarksHook && e.I !== null) releaseMarksHook(e.I);
    for (let o2 = 0; o2 < e.ln.length; o2++) {
      const n = e.ln[o2];
      if (n.T.Re === null || txOf(n) !== e) continue;
      n.T.Re = null;
      commitPendingNode(n);
    }
    if (o) globalQueue.rn[1].push(() => releaseQueues(e));
    else releaseQueues(e);
  }
  function releaseQueues(e) {
    for (let o = 0; o < 2; o++) {
      append(globalQueue.rn[o], e.rn[o]);
      e.rn[o] = [];
    }
  }
  function append(e, o) {
    for (let n = 0; n < o.length; n++) e.push(o[n]);
  }
  var pendingNodes = [];
  var heldRewrites = [];
  var stagedReaders = [];
  function staleReader(e, o) {
    o.fn.push(e);
    e.R |= REACTIVE_FRAME_READ;
  }
  function queuePendingNode(e) {
    pendingNodes.push(e);
    if (!globalQueue.Y) markUnflushedStaged();
  }
  var notifyEpoch = 0;
  function bumpNotifyEpoch() {
    notifyEpoch++;
  }
  function insertSubs(e) {
    e.we = notifyEpoch;
    const o = e.l;
    const n = (o & CONFIG_HAS_SNAPSHOT) !== 0 && e.T?.De !== void 0;
    for (let o2 = e.o; o2 !== null; o2 = o2.t) {
      const t = o2.u;
      if (t.R & REACTIVE_RECOMPUTING_DEPS && o2.Ne === t.de && (o2 !== t._ || !e.X)) t.R |= REACTIVE_MISSED_WAKE;
      if (n && t.l & CONFIG_IN_SNAPSHOT_SCOPE) {
        t.R |= REACTIVE_SNAPSHOT_STALE;
        continue;
      }
      enqueueSub(t);
      if (t.R & REACTIVE_OWNER_READS) markNode(t._parent, REACTIVE_CHECK);
    }
  }
  function reasks(e, o = new NewSet()) {
    return [...e.T.se ?? [e]].every((n) => n === e ? n.T.Ve : o.has(n) || (o.add(n), reasks(n, o)));
  }
  function laneDirty(e, o) {
    insertSubs(e);
    for (let n = e.o; n !== null; n = n.t) {
      const t = n.u;
      let l = t.T?.Re, s2 = t.i === EFFECT_RENDER;
      if ((t.m & (STATUS_PENDING | STATUS_UNINITIALIZED)) === STATUS_PENDING && !(t.l & CONFIG_OVERRIDE) && (reasks(t) || !t.i && l && !l.P && resolveTx(l) === resolveTx(o._parent))) list(t, l = o);
      if (s2 && e.l & CONFIG_VERDICT) t.l |= CONFIG_VERDICT, t.R &= ~REACTIVE_LANE_DIRTY;
      if (l?.P ? sameLane(l, o) || t.R & REACTIVE_ZOMBIE : t.i) t.R |= REACTIVE_LANE_DIRTY;
    }
  }
  function queueEffectRun(e) {
    e.Ae = true;
    globalQueue.enqueue(e.i, e);
  }
  function sameLane(e, o) {
    return e === o || e.nn !== null && e.nn === o.nn;
  }
  function applyStaged(e) {
    return e.ue !== NOT_PENDING && (e.le = e.ue, e.ue = NOT_PENDING);
  }
  function superseded(e) {
    return !(e.m & STATUS_UNINITIALIZED) && !!e.T?.Ee && !e.T.Ve && (e.ue = NOT_PENDING, true);
  }
  function commitPendingNode(e) {
    if (!e.X) {
      e.l &= -385;
      applyStaged(e);
      return;
    }
    const o = (e.m & STATUS_PENDING) !== 0 && (e.ue === NOT_PENDING || superseded(e));
    const n = e.l & CONFIG_STAGED_ERROR;
    if (!o && e.T) e.T.Te = null;
    e.l = o ? e.l & -1048833 | CONFIG_INPUTS_PUBLISHED : e.l & -3147137;
    if (n) {
      const o2 = e.ue;
      e.ue = NOT_PENDING;
      e.ie = clock + 1;
      notifyStatus(e, STATUS_ERROR, o2);
    } else if (applyStaged(e)) {
      e.m &= ~STATUS_UNINITIALIZED;
      if (e.T != null) e.T.je = NOT_PENDING;
      if (e.i && e.i !== EFFECT_TRACKED) queueEffectRun(e);
    }
    e.Ie = false;
    if (!o && e.T) e.T.Ve = false;
    e.R &= ~REACTIVE_MANUAL_WRITE;
    if (e.T?.U == null) trimStaleDeps(e);
    if (!(e.m & STATUS_PENDING)) e.m &= ~STATUS_UNINITIALIZED;
    if (!o && e.T && (e.T.me !== null || e.T.Le !== null))
      runWithOwner(e, () => disposeChildren(e, false, true));
  }
  function commitPendingNodes() {
    for (let e = 0; e < pendingNodes.length; e++) {
      const o = pendingNodes[e];
      if (!(o.l & (CONFIG_OVERRIDE | CONFIG_HELD))) commitPendingNode(o);
    }
    pendingNodes.length = 0;
  }
  var globalQueue = new GlobalQueue();
  function flush(e) {
    if (actionDepth > 0) {
      return e ? e() : void 0;
    }
    if (e) {
      syncDepth++;
      try {
        return e();
      } finally {
        try {
          flush();
        } finally {
          syncDepth--;
        }
      }
    }
    if (globalQueue.Y) {
      return;
    }
    if (halted) return;
    while (scheduled) {
      globalQueue.flush();
    }
    rethrowCleanupError();
  }
  function runQueue(e, o) {
    for (const n of e) runItem(n, o);
  }
  function runItem(e, o) {
    typeof e === "function" ? e(o) : GlobalQueue.q(e, o);
  }

  // node_modules/@solidjs/signals/dist/prod/core/heap.js
  function enqueueSub(e) {
    if (dirtyQueue.Fe > e.he) dirtyQueue.Fe = e.he;
    insertIntoHeap(e, dirtyQueue);
  }
  function actualInsertIntoHeap(e, t) {
    const E = creatorPass(e._parent)?.he ?? -1;
    if (E >= e.he) e.he = E + 1;
    const n = e.he;
    const I = t.et[n];
    if (I === void 0) t.et[n] = e;
    else {
      const t2 = I.We;
      t2.ve = e;
      e.We = t2;
      I.We = e;
    }
    if (n > t.Et) t.Et = n;
  }
  function insertIntoHeap(e, t) {
    let E = e.R;
    if (E & (REACTIVE_IN_HEAP | REACTIVE_RECOMPUTING_DEPS)) return;
    if (E & REACTIVE_CHECK) {
      e.R = E & -4 | REACTIVE_DIRTY | REACTIVE_IN_HEAP;
    } else {
      e.R = E | REACTIVE_IN_HEAP;
      if (t.p) markNode(e);
    }
    if (!(E & REACTIVE_IN_HEAP_HEIGHT)) actualInsertIntoHeap(e, t);
  }
  function insertIntoHeapHeight(e, t) {
    let E = e.R;
    if (E & (REACTIVE_IN_HEAP | REACTIVE_RECOMPUTING_DEPS | REACTIVE_IN_HEAP_HEIGHT)) return;
    e.R = E | REACTIVE_IN_HEAP_HEIGHT;
    actualInsertIntoHeap(e, t);
  }
  function deleteFromHeap(e, t) {
    const E = e.R;
    if (!(E & (REACTIVE_IN_HEAP | REACTIVE_IN_HEAP_HEIGHT))) return;
    e.R = E & -25;
    const n = e.he;
    if (e.We === e) t.et[n] = void 0;
    else {
      const E2 = e.ve;
      const I = t.et[n];
      const i = E2 ?? I;
      if (e === I) t.et[n] = E2;
      else e.We.ve = E2;
      i.We = e.We;
    }
    e.We = e;
    e.ve = void 0;
  }
  function markHeap(e) {
    if (e.p) return;
    e.p = true;
    for (let t = 0; t <= e.Et; t++) {
      for (let E = e.et[t]; E !== void 0; E = E.ve) {
        if (E.R & REACTIVE_IN_HEAP) markNode(E);
      }
    }
  }
  function markNode(e, t = REACTIVE_DIRTY) {
    const E = e.R;
    if ((E & (REACTIVE_CHECK | REACTIVE_DIRTY)) >= t) return;
    e.R = E & -4 | t;
    for (let t2 = e.o; t2 !== null; t2 = t2.t) {
      markNode(t2.u, REACTIVE_CHECK);
    }
  }
  function runHeap(e, t) {
    e.p = false;
    for (e.Fe = 0; e.Fe <= e.Et; e.Fe++) {
      let E = e.et[e.Fe];
      while (E !== void 0) {
        if (E.R & REACTIVE_IN_HEAP) t(E);
        else adjustHeight(E, e);
        E = e.et[e.Fe];
      }
    }
    e.Et = 0;
  }
  function adjustHeight(e, t) {
    deleteFromHeap(e, t);
    let E = e.he;
    for (let t2 = e.C; t2; t2 = t2.G) {
      const n = t2.S;
      if (n.X && t2.Ne === e.de && n.he >= E) E = n.he + 1;
    }
    if (e.he !== E) {
      e.he = E;
      liftOwned(e, E);
      for (let E2 = e.o; E2 !== null; E2 = E2.t) if (E2.u !== e._parent) insertIntoHeapHeight(E2.u, t);
    }
  }
  function liftOwned(e, t) {
    for (let E = e.pe; E; E = E.Ge) if (E.Qe) liftOwned(E, t);
    else if (E.he <= t) {
      const e2 = E.R & (REACTIVE_IN_HEAP | REACTIVE_IN_HEAP_HEIGHT);
      deleteFromHeap(E, dirtyQueue);
      E.he = t + 1;
      if (e2) (e2 & REACTIVE_IN_HEAP ? insertIntoHeap : insertIntoHeapHeight)(E, dirtyQueue);
      liftOwned(E, t + 1);
    }
  }

  // node_modules/@solidjs/signals/dist/prod/core/graph.js
  var slotUnobservedHook;
  function setSlotUnobserved(e) {
    slotUnobservedHook = e;
  }
  function unlinkSubs(e) {
    const n = e.S;
    const l = e.G;
    const o = e.t;
    const s2 = e.en;
    if (o !== null) o.en = s2;
    else n.Ze = s2;
    if (s2 !== null) s2.t = o;
    else {
      n.o = o;
      if (o === null) {
        if (n.l & CONFIG_SLOT_NODE) slotUnobservedHook(n);
        else if (n.T?.Ye) runCleanup(n.T.Ye);
        n.X && n.l & CONFIG_AUTO_DISPOSE && !(n.R & REACTIVE_ZOMBIE) && !(n.m & STATUS_PENDING) && (deferredReleases ? deferredReleases.push(n) : unobserved(n));
      }
    }
    return l;
  }
  function trimStaleDeps(e) {
    const n = e._;
    let l = n !== null ? n.G : e.C;
    if (l !== null) {
      do {
        l = unlinkSubs(l);
      } while (l !== null);
      if (n !== null) n.G = null;
      else e.C = null;
    }
  }
  function clearDeps(e) {
    if (e.C) {
      e._ = null;
      trimStaleDeps(e);
    }
  }
  var deferredReleases = null;
  var deferReleases = (e) => deferredReleases = e;
  function unobserved(e) {
    deleteFromHeap(e, dirtyQueue);
    clearDeps(e);
    disposeChildren(e, true);
  }
  var dormantNodes = new NewSet();
  function sweepDormant() {
    if (dormantNodes.size === 0) return;
    for (const e of dormantNodes) {
      if (!e.o && e.l & CONFIG_AUTO_DISPOSE && !(e.m & STATUS_PENDING) && !(e.R & (REACTIVE_DISPOSED | REACTIVE_ZOMBIE))) {
        unobserved(e);
      }
    }
    dormantNodes.clear();
  }
  function link(e, n) {
    const l = n._;
    if (l !== null && l.S === e) return;
    let o = null;
    const s2 = n.R & REACTIVE_RECOMPUTING_DEPS;
    if (s2) {
      o = l !== null ? l.G : n.C;
      if (o !== null && o.S === e) {
        o.Ne = n.de;
        return n._ = o;
      }
    }
    const r = e.Ze;
    if (r !== null && r.u === n && (!s2 || r.Ne === n.de)) return;
    const t = n._ = e.Ze = {
      S: e,
      u: n,
      G: o,
      en: r,
      t: null,
      Ne: n.de
    };
    if (l !== null) l.G = t;
    else n.C = t;
    if (r !== null) r.t = t;
    else e.o = t;
    bumpNotifyEpoch();
  }

  // node_modules/@solidjs/signals/dist/prod/core/async.js
  function addPendingSource(e, n) {
    if (e.T?.se?.has(n)) return false;
    (ext(e).se ??= new NewSet()).add(n);
    return true;
  }
  function removePendingSource(e, n) {
    const t = e.T?.se;
    if (!t?.delete(n)) return false;
    if (!t.size) e.T.se = void 0;
    return true;
  }
  function clearInFlight(e) {
    if (e.T !== null) e.T.Ee = null;
  }
  function clearPendingSources(e) {
    if (e.T !== null) e.T.se = void 0;
  }
  function retryReaches(e, n) {
    for (let t = e.C; t; t = t.G) {
      const e2 = t.S;
      if (!(e2.R & REACTIVE_DISPOSED) && (e2 === n ? e2.m & STATUS_PENDING : e2.T?.se?.has(n))) return true;
    }
    return false;
  }
  function parkLoadingWindow(e, n) {
    ext(e).fe = true;
    if (n.source) addPendingSource(e, n.source);
    if (!(e.m & STATUS_ERROR)) setPendingError(e, n.source, n);
  }
  function setPendingError(e, n, t) {
    if (!n) {
      if (e.T !== null) e.T.U = null;
      return;
    }
    const r = t instanceof NotReadyError && t.source === n ? t : e.T?.U;
    ext(e).U = r instanceof NotReadyError && r.source === n ? r : new NotReadyError(n);
  }
  function forEachDependent(e, n) {
    for (let t = e.o; t !== null; t = t.t) n(t.u, t);
  }
  function walkDependents(e, n) {
    const t = new NewSet();
    const visit = (e2) => {
      const r = t.has(e2);
      if (n(e2, r) !== false && !r) {
        t.add(e2);
        forEachDependent(e2, visit);
      }
    };
    forEachDependent(e, visit);
  }
  function releaseIfSettledUnobserved(e) {
    if (e.X && e.l & CONFIG_AUTO_DISPOSE && !e.o && !(e.R & REACTIVE_ZOMBIE) && !(e.m & STATUS_PENDING)) e.R & REACTIVE_IN_HEAP ? e.R |= REACTIVE_RELEASE_AFTER : unobserved(e);
  }
  function releaseSettledDependents(e) {
    let n;
    walkDependents(e, (e2, t) => {
      if (!t && !e2.o && e2.l & CONFIG_AUTO_DISPOSE) (n ??= []).push(e2);
    });
    if (n) for (const e2 of n) releaseIfSettledUnobserved(e2);
  }
  function stageError(e, n, t) {
    if (!(e.l & CONFIG_HELD || t && e.R & REACTIVE_STAGED_READ && globalQueue.Y && !e.rr) || passLane) return false;
    clearPendingSources(e);
    if (e.T) e.T.fe = false;
    if (!((e.m &= STATUS_ERROR | STATUS_UNINITIALIZED) & STATUS_ERROR)) setPendingError(e);
    e.ue = n instanceof StatusError ? n : new StatusError(e, n);
    e.l |= CONFIG_STAGED | CONFIG_STAGED_ERROR;
    settlePendingSource(e);
    schedule();
    return true;
  }
  function settleErroredDependents(e, n) {
    let t = false;
    walkDependents(e, (e2, r) => {
      if (!r && e2.T?.U === n) {
        enqueueSub(e2);
        t = true;
      }
    });
    if (t) schedule();
  }
  function settlePendingSource(e, n = e) {
    removePendingSource(e, n);
    let t = false;
    let r;
    walkDependents(e, (o, s2) => {
      if (s2 || // Another dependency may still carry the source. Not marked visited: that
      // dependency may be a later branch of this walk.
      n !== e && retryReaches(o, n) || !removePendingSource(o, n))
        return holdWorkHook && (o.l & CONFIG_VERDICT ? enqueueSub(o) : stageMarkHook(o, e)), false;
      o.ie = clock;
      const i = o.T?.se?.values().next().value;
      const u = o.m & STATUS_ERROR;
      if (i) {
        if (!u) setPendingError(o, i);
      } else {
        o.m &= ~STATUS_PENDING;
        if (!u) setPendingError(o);
        if (o.l & CONFIG_HELD && !(n.m & STATUS_PENDING)) joinFuture(txOf(o));
        if (o.T?.fe) {
          enqueueSub(o);
          t = true;
        } else if (storeParkHook) o.rr?.st();
        if (o.T !== null) o.T.fe = false;
        if (!o.o && o.l & CONFIG_AUTO_DISPOSE) (r ??= []).push(o);
        stageMarkHook?.(o, e);
      }
    });
    if (r) for (const e2 of r) releaseIfSettledUnobserved(e2);
    if (t) schedule();
  }
  function isThenable(e) {
    return e != null && typeof e === "object" && typeof e.then === "function";
  }
  function releaseFlightTeardown(e) {
    const n = e.T?.Se;
    if (n != null) {
      e.T.Se = null;
      n();
    }
  }
  function landBySetter(e, n, t, r, o) {
    try {
      t(n);
    } catch (e2) {
      o(e2);
      return false;
    }
    if (!(e.l & CONFIG_HELD)) {
      e.T.Te = null;
      e.l &= ~CONFIG_INPUTS_PUBLISHED;
    }
    if (r) landStatus(e, true);
    return true;
  }
  function handleAsync(e, n, t, r) {
    let o = false;
    let s2 = false;
    if (typeof n === "object" && n !== null) {
      untrack(() => {
        o = n[Symbol.asyncIterator];
        s2 = !o && isThenable(n);
      });
    }
    if (!s2 && !o) {
      if (e.T !== null) {
        e.T.Ee = null;
        if (holdWorkHook) e.l &= ~CONFIG_ASYNC;
      }
      e.Ie = false;
      return n;
    }
    ext(e).Ee = n;
    if (holdWorkHook) e.l |= CONFIG_ASYNC;
    e.T.ce = question || MAINLINE_QUESTION;
    e.T.se = void 0;
    let i;
    const handleError = (t2) => {
      if (e.T?.Ee !== n) return;
      let o2 = t2 instanceof NotReadyError;
      if (o2 && e.Ie) {
        clearInFlight(e);
        parkLoadingWindow(e, t2);
        e.ie = clock;
        return;
      }
      if (o2 || !stageError(e, t2)) {
        notifyStatus(e, o2 ? STATUS_PENDING : STATUS_ERROR, t2);
        if (!o2) disposeChildren(e, false, true);
      }
      if (o2) settlePendingSource(e);
      e.ie = clock;
      if (!o2) releaseSettledDependents(e);
      r?.(t2, o2);
    };
    const asyncWrite = (r2, o2) => {
      if (e.T?.Ee !== n) return;
      if (e.R & REACTIVE_DIRTY && !(holdWorkHook && e.m & STATUS_UNINITIALIZED)) return;
      const s3 = holdWorkHook && pendingNodes.some((e2) => e2.ue !== NOT_PENDING);
      const i2 = e.m & STATUS_UNINITIALIZED;
      landStatus(e);
      if (t) {
        if (!t(r2, i2, handleError)) return;
      } else {
        setSignal(e, () => r2);
      }
      if (e.ue === NOT_PENDING) {
        e.Ie = false;
        trimStaleDeps(e);
      }
      settlePendingSource(e);
      schedule();
      if (o2 || !s3) flush();
      o2?.();
    };
    const settleAutodispose = () => {
      if (e.l & CONFIG_AUTO_DISPOSE && !e.o && !(e.m & STATUS_PENDING)) {
        unobserved(e);
        return true;
      }
      return false;
    };
    const consumeIterator = (t2, r2) => {
      const o2 = t2[Symbol.asyncIterator]();
      let s3 = false;
      let u2 = false;
      let f = !r2;
      const close = () => {
        if (u2) return;
        u2 = true;
        try {
          const e2 = o2.return?.();
          if (isThenable(e2)) e2.then(void 0, () => {
          });
        } catch {
        }
      };
      cleanup(close, r2);
      ext(e).Se = close;
      const iterateOrRelease = () => {
        try {
          if (!settleAutodispose()) iterate();
        } catch (e2) {
          handleError(e2);
        }
      };
      const iterate = () => {
        let t3, r3, l2 = false, a = false, S = true;
        const E = o2.next();
        const c = isThenable(E) ? E : {
          then: (e2) => void e2(E)
        };
        c.then((r4) => {
          if (S && f) {
            t3 = r4;
            l2 = true;
            if (r4.done) u2 = true;
          } else if (e.T?.Ee !== n) {
            return;
          } else if (!r4.done) {
            s3 = true;
            asyncWrite(r4.value, iterateOrRelease);
          } else {
            u2 = true;
            if (s3) {
              schedule();
              flush();
            } else {
              asyncWrite(void 0);
            }
            settleAutodispose();
          }
        }, (t4) => {
          if (S && f) {
            r3 = t4;
            a = true;
          } else if (e.T?.Ee === n) {
            u2 = true;
            handleError(t4);
            settleAutodispose();
          }
        });
        S = false;
        if (a) {
          u2 = true;
          handleError(r3);
          if (f) throw r3;
          return true;
        }
        if (l2 && !t3.done) {
          i = t3.value;
          s3 = true;
          return iterate();
        }
        return l2 && t3.done;
      };
      const l = iterate();
      f = false;
      return s3 || l;
    };
    let u = null;
    const flattenIfIterable = (e2, n2) => {
      let t2 = false;
      if (typeof e2 === "object" && e2 !== null) {
        untrack(() => {
          t2 = e2[Symbol.asyncIterator];
        });
      }
      if (!t2) return false;
      i = void 0;
      const r2 = consumeIterator(e2, n2);
      if (!n2) u = r2;
      return true;
    };
    if (s2) {
      let t2 = false, r2 = false, o2, s3 = true;
      n.then((r3) => {
        if (s3) {
          i = r3;
          t2 = true;
        } else {
          try {
            if (e.T?.Ee === n && !(e.R & REACTIVE_DISPOSED) && flattenIfIterable(r3, e)) return;
            asyncWrite(r3);
          } catch (e2) {
            handleError(e2);
          }
          settleAutodispose();
        }
      }, (e2) => {
        if (s3) {
          o2 = e2;
          r2 = true;
        } else {
          handleError(e2);
          settleAutodispose();
        }
      });
      s3 = false;
      if (r2) {
        handleError(o2);
        throw o2;
      } else if (!t2) {
        u = false;
      } else if (!flattenIfIterable(i)) {
        e.Ie = false;
      }
    }
    if (o) flattenIfIterable(n);
    if (u !== null) {
      if (!u) {
        if (e.Ie) return e.le;
        throw new NotReadyError(context);
      }
      e.Ie = false;
    }
    return i;
  }
  function clearStatus(e, n = false) {
    if (e.T?.se) clearPendingSources(e);
    if (e.T?.fe) e.T.fe = false;
    e.m = n ? 0 : e.m & STATUS_UNINITIALIZED;
    if (e.T?.U) setPendingError(e);
    const t = statusNotifierOf(e);
    if (t) t.call(e);
  }
  function landStatus(e, n = false) {
    const t = e.T?.se;
    if (t && (t.delete(e), t.size)) {
      e.T.fe = false;
      if (n) e.m = STATUS_PENDING;
      setPendingError(e, t.values().next().value);
    } else clearStatus(e, n);
  }
  function notifyStatus(e, n, t) {
    if (n === STATUS_ERROR && !(t instanceof StatusError) && !(t instanceof NotReadyError)) t = new StatusError(e, t);
    const r = n === STATUS_PENDING && t instanceof NotReadyError && t.source;
    if (r) {
      if (e.m & STATUS_ERROR) e.T.Te = e.T.U;
      addPendingSource(e, r);
    } else clearPendingSources(e);
    e.m = n | (n === STATUS_ERROR ? e.m & (STATUS_UNINITIALIZED | STATUS_NO_VALUE) ? STATUS_NO_VALUE : 0 : n === STATUS_PENDING && e.m & STATUS_NO_VALUE ? STATUS_UNINITIALIZED : e.m & STATUS_UNINITIALIZED);
    if (r) setPendingError(e, r, t);
    else ext(e).U = t;
    if (guessing && n === STATUS_PENDING && e.l & CONFIG_GUESS) {
      if (passLane === null && !(e.R & REACTIVE_REASK)) {
        joinFuture(txOf(e)._parent);
        forEachDependent(e, (e2, n2) => {
          if (n2.Ce === e2.de) enqueueSub(e2), schedule();
        });
      }
      return;
    }
    const o = statusNotifierOf(e);
    if (o) {
      o.call(e);
      return;
    }
    propagateStatus(e, n, t);
  }
  function propagateStatus(e, n, t) {
    const r = n === STATUS_PENDING && t instanceof NotReadyError && t.source;
    forEachDependent(e, (o, s2) => {
      o.ie = clock;
      if (o.l & CONFIG_REDERIVE || holdWorkHook && (o.l & CONFIG_VERDICT || r && o.l & CONFIG_STAGED_ERROR) && !(r && holdWorkHook(o, e)) || n === STATUS_PENDING && s2.Ne !== o.de) {
        if (n !== STATUS_PENDING && removePendingSource(o, e)) settlePendingSource(o, e);
        enqueueSub(o);
        schedule();
        return;
      }
      if (r && o.T?.se?.has(r)) {
        if (passLane === null && (o.l & (CONFIG_HELD | CONFIG_OVERRIDE)) === CONFIG_HELD && globalQueue.Y && !freshHook?.(o, r.ie === clock)) joinFuture(txOf(o));
        return;
      }
      if (r || n !== STATUS_PENDING && (o.T?.U !== t || o.T?.se)) {
        if (laneStageHook && passLane !== null) laneStageHook(o, passLane, true, e);
        else {
          queuePendingNode(o);
          if (n === STATUS_PENDING && (o.l & (CONFIG_HELD | CONFIG_OVERRIDE)) === CONFIG_HELD && !o.i) if (guessing && o.m & STATUS_PENDING && reasks(o))
            unhold(o);
          else joinFuture(txOf(o));
        }
        notifyStatus(o, n, t);
        o.rr?.st(n, t);
      }
    });
  }

  // node_modules/@solidjs/signals/dist/prod/core/core.js
  GlobalQueue._e = (e) => {
    let t;
    if (e.i === EFFECT_TRACKED) {
      deleteFromHeap(e, dirtyQueue);
      e.Ae = true;
      globalQueue.enqueue(EFFECT_USER, e.Z);
    } else if (e.R & REACTIVE_ZOMBIE && !(e.R & REACTIVE_LANE_DIRTY)) deferZombie(e);
    else if (laneStageHook && e.R & REACTIVE_ZOMBIE && (t = zombieState(e))) {
      if (t > 1) deferZombie(e);
      else {
        deleteFromHeap(e, dirtyQueue);
        e.R &= -65540;
      }
    } else if (!(laneAdoptHook && e.T?.He && laneAdoptHook(e, 1))) recompute(e);
  };
  var tracking = false;
  var context = null;
  var snapshotCaptureActive = false;
  var laneRoot;
  var snapshotSources = null;
  function ownerInSnapshotScope(e) {
    while (e) {
      if (e.Oe) return true;
      e = e._parent;
    }
    return false;
  }
  function recompute(e, t = false) {
    bumpNotifyEpoch();
    const n = e.i;
    let o;
    let E = NOT_PENDING;
    const s2 = passLane;
    const r = laneRoot;
    const l = laneStageHook && (laneRoot = t && (s2 || r));
    if (laneAdoptHook && !t && e.T) {
      const t2 = e.T.He;
      if (t2 ? t2 !== e.T.Ee && (e.T.He = void 0, 1) : e.l & CONFIG_OVERRIDE && !(e.R & REACTIVE_LANE_DIRTY)) laneAdoptHook(e, 2);
    }
    if (laneStageHook) {
      const n2 = t ? creatorPass(context) : null;
      const o2 = n2?.R | 0;
      if (o2 & REACTIVE_PROBED || n2 && (n2.l & CONFIG_MOUNT_AHEAD && n2.m & STATUS_UNINITIALIZED || n2.i === EFFECT_RENDER && n2._ && hasDep(n2, (e2) => e2.l & CONFIG_VERDICT, n2._))) e.l |= CONFIG_MOUNT_AHEAD;
      setPassLane((e.R & REACTIVE_LANE_DIRTY || (e.l & (CONFIG_OVERRIDE | CONFIG_GUESS)) === CONFIG_OVERRIDE) && e.T?.Re?.P ? e.T.Re : (
        // Loose `!=`: false with no creator lane (undefined == null).
        s2?._parent.Pe != s2 && o2 & REACTIVE_RECOMPUTING_DEPS ? s2 : null
      ));
    }
    const i = e.l & CONFIG_STAGED_ERROR;
    let a;
    if (!t) {
      deleteFromHeap(e, dirtyQueue);
      if (laneStageHook && !n && (e.m & STATUS_PENDING || (e.l & (CONFIG_ASYNC | CONFIG_OWN_PROBE | CONFIG_HELD)) === (CONFIG_ASYNC | CONFIG_HELD))) e.l &= ~CONFIG_VERDICT;
      if (e.T !== null) {
        e.T.Ee = null;
        releaseFlightTeardown(e);
      }
      if (e.l & CONFIG_HELD) {
        const t2 = txOf(e);
        if (t2.P || e.l & CONFIG_LAGS) ;
        else if (!(e.l & (CONFIG_VERDICT | EFFECT_RENDER << 23)) || observeFlightHook && !(e.l & EFFECT_RENDER << 23) && bornInto(e, t2)) joinPassTx(t2, freshHook?.(e, e.m & STATUS_UNINITIALIZED));
        else if (t2 !== flushTransaction && !(e.m & STATUS_UNINITIALIZED || e.l & CONFIG_HELD_FRAME)) {
          if ((E = e.ue) !== NOT_PENDING) insertSubs(e);
          e.ue = NOT_PENDING;
          e.l &= ~CONFIG_HELD;
        }
      }
      if (n === EFFECT_TRACKED || e.l & CONFIG_STAGED) {
        const t2 = deferredReleases;
        deferReleases(o = []);
        disposeChildren(e);
        deferReleases(t2);
      } else if (e.pe !== null || e.ke !== null) parkChildren(e);
      if (passHook) {
        a = e.C !== null;
        if (e.T !== null && (e.l & CONFIG_STAGED_ERROR || e.T.Ft !== void 0)) passHook(e);
      }
      if (e.l & CONFIG_STAGED_ERROR) {
        e.ue = NOT_PENDING;
        e.l ^= CONFIG_STAGED_ERROR;
      }
    }
    const _ = e.m & (STATUS_UNINITIALIZED | STATUS_NO_VALUE);
    const I = e.m & STATUS_ERROR && e.T?.U;
    const N = (e.m & STATUS_PENDING) !== 0;
    const u = N && e.T?.se;
    const f = e.T?.se?.has(e);
    let T = false;
    let S = (e.R & REACTIVE_REASK) !== 0 && !(e.T !== null && !e.T.Ve && (e.m & STATUS_PENDING || e.ue !== NOT_PENDING && !e.T.Ht && !(e.R & REACTIVE_MANUAL_WRITE)));
    const A = context;
    context = e;
    e._ = null;
    e.de++;
    const c = e.R & REACTIVE_RELEASE_AFTER;
    const R = e.R & REACTIVE_REASK;
    e.R = REACTIVE_RECOMPUTING_DEPS | e.R & (REACTIVE_ZOMBIE | REACTIVE_REASK);
    e.ie = clock;
    let C = e.ue !== NOT_PENDING ? e.ue : e.le;
    let O = e.he;
    let d = false;
    let D = false;
    let p = tracking;
    tracking = true;
    try {
      if (e.l & CONFIG_SYNC) {
        C = e.X(C);
        if (e.T !== null) e.T.Ee = null;
        e.Ie = false;
      } else {
        const t2 = e.T?.Ee;
        const n2 = e.X(C);
        const o2 = typeof n2 === "object" && n2 !== null;
        const E2 = e.T?.Ee !== t2;
        if (false) ;
        C = E2 || !o2 ? n2 : handleAsync(e, n2);
        if (!E2 && !o2) {
          if (e.T !== null) {
            e.T.Ee = null;
            if (holdWorkHook) e.l &= ~CONFIG_ASYNC;
          }
          e.Ie = false;
        }
      }
      if ((e.m !== 0 || e.T !== null) && !(laneServedHook && e.m & STATUS_PENDING && laneServedHook(e, null, true))) clearStatus(e, t);
    } catch (t2) {
      const n2 = t2 instanceof NotReadyError;
      if (holdWorkHook && (!n2 || e.Ie)) e.l &= ~CONFIG_ASYNC;
      if (n2 && e.Ie) {
        parkLoadingWindow(e, t2);
      } else {
        if (n2 || !(T = stageError(e, t2, true))) {
          if (n2) ext(e).fe = true;
          notifyStatus(e, n2 ? STATUS_PENDING : STATUS_ERROR, t2);
          if (n2 && f && !e.T?.Ee) settlePendingSource(e);
        }
        if ((n2 || T) && u) {
          for (const t3 of u) if (t3 !== e && (t3.R & REACTIVE_DISPOSED || !(e.T?.se?.has(t3) && (t3.m & STATUS_PENDING || retryReaches(e, t3))))) settlePendingSource(e, t3);
        }
      }
    } finally {
      tracking = p;
      if (laneStageHook) laneRoot = r;
      d = (e.R & REACTIVE_MISSED_WAKE) !== 0;
      D = !!(e.R & (l ? s2 || n || !(e.m & STATUS_PENDING) ? REACTIVE_JOINED | REACTIVE_STAGED_READ : 0 : REACTIVE_JOINED));
      if (observeFlightHook) e.l = e.l & 1073709055 | e.R & REACTIVE_PROBED | (e.R & REACTIVE_WINDOW) << 9 | (e.R & REACTIVE_AHEAD) << 11;
      e.R = e.R & (REACTIVE_ZOMBIE | REACTIVE_DISPOSED | REACTIVE_FRAME_READ | REACTIVE_STAGED_READ | REACTIVE_LANE_READ | REACTIVE_SCREEN_READ | REACTIVE_PROBE_UNANSWERED) | (t ? e.R & REACTIVE_SNAPSHOT_STALE : 0);
      context = A;
      if (o) for (const e2 of o) releaseIfSettledUnobserved(e2);
      if (a && !S && e.m & STATUS_PENDING) S = !!passHook(e, 1);
      if (e.T !== null) e.T.Ve = S && ((e.m & STATUS_PENDING) !== 0 || e.ue !== NOT_PENDING);
    }
    if (e.R & REACTIVE_DISPOSED) {
      clearDeps(e);
      clearInFlight(e);
      if (laneStageHook) setPassLane(s2);
      return;
    }
    let G = !laneStageHook ? null : passLane;
    const F = !!e.T?.U || T;
    if (laneStageHook && G !== null) {
      if (laneStageHook(e, G, t, F)) setPassLane(G);
      else G = null;
    }
    if (!F) {
      const o2 = e.ue === NOT_PENDING;
      const E2 = !o2 ? e.ue : e.le;
      const s3 = flushTransaction ?? passTx;
      const r2 = o2 && _ && !n || !!e.T?.Te || // In a flush that joined a hold, a recovery to the last good value is a
      // change of answer (D-41, S-53).
      !!(I && s3) || !!i || // Lane work on a node a held pass created has no screen: its value is a
      // change (F-11, #3835).
      G !== null && e._parent?.l & CONFIG_HELD || !isSame(e, E2, C);
      if (n && r2 && // A stale lane reader that computed what it last applied owes no run.
      !(e.R & REACTIVE_SCREEN_READ && !e.Ae && Object.is(e.ge, C)) && // A re-staging pass owes no run: the commit replays the effect (#3802).
      o2) {
        e.Ae = !e.T?.U;
        if (!t) globalQueue.enqueue(n, e, G);
      }
      if (laneOutcomeHook && !t && G === null && e.l & CONFIG_GUESS && laneOutcomeHook(e, C, F, R)) ;
      else if (F) ;
      else if (r2) {
        if (G !== null) {
          if (n && e.ue === NOT_PENDING) e.le = C;
          else e.ue = C;
          if (t && !n) e.m |= STATUS_UNINITIALIZED;
        } else if (t ? !(s3 !== null && (D || creatorPass(A)?.R & REACTIVE_JOINED)) : n && e.ue === NOT_PENDING) {
          e.le = C;
        } else {
          e.ue = C;
          if (S) ext(e).Ve = true;
          if (I) e.T.Te = I;
          if (t) {
            holdNode(e, s3);
            e.m |= STATUS_UNINITIALIZED;
            freshHook?.(e, !l && flushTransaction);
          }
        }
        if (e.o !== null) G !== null ? laneDirty(e, G) : insertSubs(e);
      } else if (e.he != O) {
        for (let t2 = e.o; t2 !== null; t2 = t2.t) insertIntoHeapHeight(t2.u, dirtyQueue);
      }
      if (!r2 && !e.T?.U) {
        if (I) settleErroredDependents(e, I);
        if (u) {
          for (const t2 of u) if (t2 !== e) settlePendingSource(e, t2);
        }
      }
      if (f && !(e.m & (STATUS_PENDING | STATUS_UNINITIALIZED))) settlePendingSource(e);
    }
    if (t && G === null && D && e.m & STATUS_PENDING) {
      const t2 = flushTransaction ?? passTx;
      t2 && !t2.P && (n && freshHook?.(e) === CAUGHT_REARMED || holdNode(e, t2));
    }
    if (!e.T?.U && (G !== null || e.ue === NOT_PENDING) && !(n && e.Ae)) {
      if (t || n === EFFECT_TRACKED) trimStaleDeps(e);
      else heldTrim(e);
    }
    if (e.ue !== NOT_PENDING || e.T !== null && (e.T.me !== null || e.T.Le !== null) || (e.m & (STATUS_PENDING | STATUS_UNINITIALIZED)) !== 0 && (!t || (e.m & STATUS_PENDING) !== 0)) {
      e.l |= CONFIG_STAGED;
      if (G === null) queuePendingNode(e);
    }
    if (laneStageHook) setPassLane(s2);
    if (d) {
      enqueueSub(e);
      schedule();
    }
    if (keepReadersHook && E !== NOT_PENDING && Object.is(C, E)) keepReadersHook(e);
    if (c) releaseIfSettledUnobserved(e);
  }
  function updateIfNecessary(e) {
    if (e.R & (REACTIVE_RECOMPUTING_DEPS | REACTIVE_DISPOSED)) return;
    if (e.R & REACTIVE_CHECK) {
      for (let t = e.C; t; t = t.G) {
        const n = t.S;
        if (n.X) {
          updateIfNecessary(n);
        }
        if (e.R & REACTIVE_DIRTY) {
          break;
        }
      }
    }
    if (e.R & REACTIVE_DIRTY || e.m & STATUS_PENDING && e.T?.U && !(guessing && e.l & CONFIG_GUESS) && e.ie < clock && !e.T?.Ee) {
      recompute(e);
    }
    e.R = e.R & (REACTIVE_SNAPSHOT_STALE | REACTIVE_IN_HEAP | REACTIVE_IN_HEAP_HEIGHT | REACTIVE_ZOMBIE | REACTIVE_DISPOSED | REACTIVE_MANUAL_WRITE | REACTIVE_FRAME_READ | REACTIVE_STAGED_READ | REACTIVE_LANE_READ | REACTIVE_SCREEN_READ | REACTIVE_PROBE_UNANSWERED);
  }
  function computed(e, t) {
    const n = t?.transparent ?? false;
    const o = t !== null && typeof t === "object" && "loadingValue" in t;
    const E = {
      id: inheritId(t, n, context),
      l: (n ? CONFIG_TRANSPARENT : 0) | (t?.ownedWrite ? CONFIG_OWNED_WRITE : 0) | (!context || t?.lazy ? CONFIG_AUTO_DISPOSE : 0) | (t?.sync ? CONFIG_SYNC : 0) | (t?.ae ? CONFIG_NO_SNAPSHOT : 0) | (t?.xe ?? 0) | (snapshotCaptureActive && ownerInSnapshotScope(context) ? CONFIG_IN_SNAPSHOT_SCOPE : 0),
      ye: t?.equals ?? isEqual,
      ke: null,
      A: context?.A ?? defaultContext,
      be: 0,
      X: e,
      le: o ? t.loadingValue : void 0,
      he: 0,
      ve: void 0,
      We: null,
      C: null,
      _: null,
      de: 0,
      o: null,
      Ze: null,
      _parent: context,
      Ge: null,
      Me: null,
      pe: null,
      R: t?.lazy ? REACTIVE_LAZY : REACTIVE_NONE,
      m: o ? 0 : STATUS_UNINITIALIZED,
      ie: clock,
      ue: NOT_PENDING,
      we: -1,
      Ie: o,
      // Cold fields live in `_x`: past ~39 in-object fields creation cost ~4x (§12).
      T: null
    };
    if (t?.unobserved) ext(E).Ye = t.unobserved;
    setupComputedNode(E, t);
    return E;
  }
  function ext(e) {
    return e.T ??= {
      Ee: null,
      Se: null,
      U: void 0,
      fe: void 0,
      se: void 0,
      Ye: void 0,
      De: void 0,
      me: null,
      Le: null,
      Re: null,
      Ve: false,
      je: NOT_PENDING,
      Be: -1,
      ce: 0,
      Ue: false,
      I: 0,
      Te: null
    };
  }
  var adopter = null;
  function joinPass(e, t) {
    if (observeFlightHook && !flushTransaction) adopter = e, adopted.length = 0;
    e.R |= REACTIVE_JOINED;
    if (t.m & STATUS_UNINITIALIZED || e.i !== EFFECT_RENDER) joinPassTx(txOf(t), !e.i && e.m & STATUS_UNINITIALIZED || freshHook?.(e));
  }
  function frameRead(e, t) {
    const n = observeFlightHook && e.l & CONFIG_VERDICT;
    const o = laneStageHook && passLane !== null;
    if (laneStageHook && e.l & CONFIG_MOUNT_AHEAD && e.m & STATUS_UNINITIALIZED && (!o || t.m & STATUS_PENDING)) {
      joinPass(e, t);
      return false;
    }
    if (!(n && holdStagingHook(e, t)) && !((!o || e.m & STATUS_UNINITIALIZED && t.m & STATUS_PENDING) && !n && (!(e.l & EFFECT_RENDER << 23) || t.l & CONFIG_INPUTS_PUBLISHED))) {
      const E = txOf(t);
      if (o && passLane.over && resolveTx(passLane.over) === E && !n) return false;
      if (!(!o && E === flushTransaction && !n || bornInto(e, E))) {
        staleReader(e, E);
        if (o || n) laneServedHook(e, t);
        return true;
      }
    }
    joinPass(e, t);
    return false;
  }
  function bornInto(e, t) {
    return (e.m & STATUS_UNINITIALIZED || e.l & CONFIG_HELD_FRAME) && e.l & CONFIG_HELD && txOf(e) === t;
  }
  function hasDep(e, t, n) {
    for (let o = e.C; o !== null; o = o === n ? null : o.G) if (t(o.S)) return 1;
  }
  var fresh;
  function readsFresh(e, t) {
    return t.ue !== NOT_PENDING && e.l & CONFIG_VERDICT && !hasDep(e, (e2) => e2 === t);
  }
  function creatorPass(e) {
    return e !== null && e.Qe ? e.Ke : e;
  }
  function parkChildren(e) {
    markDisposal(e);
    const t = ext(e);
    t.Le = e.ke;
    t.me = e.pe;
    e.ke = null;
    e.pe = null;
    e.be = 0;
  }
  function createEffectNode(e, t, n, o, E) {
    const s2 = E?.transparent ?? false;
    const r = {
      id: inheritId(E, s2, context),
      l: (
        // CONFIG_FRAME for a render effect.
        o << 23 | (s2 ? CONFIG_TRANSPARENT : 0) | (E?.ownedWrite ? CONFIG_OWNED_WRITE : 0) | (E?.sync ? CONFIG_SYNC : 0) | (E?.xe ?? 0) | (snapshotCaptureActive && ownerInSnapshotScope(context) ? CONFIG_IN_SNAPSHOT_SCOPE : 0)
      ),
      ye: false,
      ke: null,
      A: context?.A ?? defaultContext,
      be: 0,
      X: e,
      le: void 0,
      he: 0,
      ve: void 0,
      We: null,
      C: null,
      _: null,
      de: 0,
      o: null,
      Ze: null,
      _parent: context,
      Ge: null,
      Me: null,
      pe: null,
      R: REACTIVE_LAZY,
      m: STATUS_UNINITIALIZED,
      ie: clock,
      ue: NOT_PENDING,
      we: -1,
      Ie: false,
      Ae: false,
      ge: void 0,
      qe: t,
      Je: n,
      ze: void 0,
      i: o,
      T: null
    };
    if (E?.unobserved) ext(r).Ye = E.unobserved;
    setupComputedNode(r, lazyOptions);
    return r;
  }
  var effectStatusNotify = null;
  function setEffectStatusNotify(e) {
    effectStatusNotify = e;
  }
  function statusNotifierOf(e) {
    return e.i ? effectStatusNotify : null;
  }
  var lazyOptions = {
    lazy: true
  };
  function setupComputedNode(e, t) {
    e.We = e;
    const n = creatorPass(context);
    if (context) linkChild(context, e);
    if (n) e.he = n.he + 1;
    wireExternalSourceHook?.(e);
    !t?.lazy && recompute(e, true);
    if (snapshotCaptureActive && !t?.lazy) {
      if (!(e.m & STATUS_PENDING) && !(e.l & CONFIG_NO_SNAPSHOT)) takeSnapshot(e, e.le);
    }
  }
  function signal(e, t) {
    const n = {
      ye: t?.equals ?? isEqual,
      l: (t?.ownedWrite ? CONFIG_OWNED_WRITE : 0) | (t?.ae ? CONFIG_NO_SNAPSHOT : 0),
      le: e,
      o: null,
      Ze: null,
      ie: clock,
      ue: NOT_PENDING,
      // No `_time`/`_fn`/`_statusFlags`: stores make one signal per touched leaf,
      // so signal bytes are store bytes. Missing reads falsy on shared paths (§12e).
      we: -1,
      T: null
    };
    if (t?.unobserved) ext(n).Ye = t.unobserved;
    if (snapshotCaptureActive && !(n.l & CONFIG_NO_SNAPSHOT)) takeSnapshot(n, e);
    return n;
  }
  function isEqual(e, t) {
    return e === t;
  }
  function slotSignal(e, t, n, o, E) {
    const s2 = {
      ye: t,
      l: CONFIG_OWNED_WRITE | CONFIG_SLOT_NODE,
      le: e,
      o: null,
      Ze: null,
      ie: clock,
      ue: NOT_PENDING,
      we: -1,
      T: null,
      O: n,
      Xe: o,
      acc: E,
      px: void 0,
      pxv: void 0
    };
    return s2;
  }
  var verdict = null;
  function untrack(e, t) {
    const n = tracking;
    tracking = false;
    try {
      if (externalUntrackHook) return externalUntrackHook(e);
      return e();
    } finally {
      tracking = n;
    }
  }
  var refOwner = 0;
  function runRefCallback(e) {
    const t = refOwner;
    refOwner = context;
    try {
      if (false) ;
      else untrack(e);
    } finally {
      refOwner = t;
    }
  }
  var spectating = false;
  function prepareComputed(e, t) {
    if (e.R & REACTIVE_LAZY) {
      e.R &= ~REACTIVE_LAZY;
      recompute(e, true);
    } else if (e.R & REACTIVE_DISPOSED) {
      if (e.l & CONFIG_AUTO_DISPOSE) {
        const t2 = e._parent;
        if (t2 !== null) {
          if (t2.R & REACTIVE_DISPOSED) {
            e.l &= ~CONFIG_AUTO_DISPOSE;
            return;
          }
          if (!(e.R & REACTIVE_ZOMBIE)) linkChild(t2, e);
        }
        recompute(e, true);
      }
    } else ;
  }
  function readerSeesCommitted(e, t) {
    return !t || e.ue === NOT_PENDING || t.l & CONFIG_CHILDREN_FORBIDDEN;
  }
  var unflushedStaged = false;
  function markUnflushedStaged() {
    unflushedStaged = true;
  }
  function unflushedValue(e) {
    if (globalQueue.Y || e.ue === NOT_PENDING || e.l & CONFIG_PROMOTED) return NOT_PENDING;
    if (e.l & CONFIG_HELD) return e.T.Be === clock ? e.T.je : NOT_PENDING;
    return e.le;
  }
  function stashFlushed(e) {
    const t = e.T;
    if (t.Be !== clock) {
      if (revertHook) heldRewrites.push(e);
      t.je = e.ue;
      t.Be = clock;
      unflushedStaged = true;
    }
  }
  var promotedWrites = [];
  function markLateLinker(e) {
    e.R |= REACTIVE_MISSED_WAKE;
    return true;
  }
  function resyncUnflushedCompanions() {
    unflushedStaged = false;
    if (promotedWrites.length !== 0) {
      for (const e of promotedWrites) e.l &= ~CONFIG_PROMOTED;
      promotedWrites.length = 0;
    }
  }
  function pullComputed(e, t) {
    if (e.he >= dirtyQueue.Fe || e.R & REACTIVE_CHECK) {
      markNode(t);
      markHeap(dirtyQueue);
      updateIfNecessary(e);
    } else if (t.l & CONFIG_FRESH_READ) updateIfNecessary(e);
    const n = e.he;
    if (e._parent === t) e.R |= REACTIVE_OWNER_READS;
    else if (n >= t.he) liftOwned(t, t.he = n + 1);
  }
  function servesStaged(e, t, n) {
    return passLane === null && e.m & n.m & STATUS_UNINITIALIZED && t.ue !== NOT_PENDING && !(t.l & (CONFIG_HELD | CONFIG_STAGED_ERROR)) && !e.i && (e.R & REACTIVE_MISSED_WAKE || e.ue === NOT_PENDING && e.T?.$e !== clock && (!(e.m & STATUS_PENDING) || e.T?.se?.delete(n.T.U.source)) && (ext(e).$e = clock, e.R |= REACTIVE_MISSED_WAKE));
  }
  function read(e) {
    let t = creatorPass(context);
    if (verdict !== null) {
      return verdict(e, t);
    }
    if (typeof e.X === "function") {
      prepareComputed(e);
    }
    if (!e.X && e.T?.De === void 0 && !snapshotCaptureActive && (!unflushedStaged || e.ue === NOT_PENDING) && // F-10, see readNodeFast
    !(e.l & CONFIG_OVERRIDE) && // lanes: the slow path's one arm
    true) {
      if (t) {
        if (laneStageHook) fresh = tracking && readsFresh(t, e);
        if (tracking) link(e, t);
        if (e.l & CONFIG_HELD && !(t.l & CONFIG_CHILDREN_FORBIDDEN)) {
          if (frameRead(t, e)) {
            return e.le;
          }
        }
      }
      if (!t || e.ue === NOT_PENDING || t.l & CONFIG_CHILDREN_FORBIDDEN) {
        return e.le;
      }
      const n2 = e.ue === e.le && Object.is(e.ue, e.le);
      if (n2 || (observeFlightHook && t.l & CONFIG_VERDICT || laneStageHook && passLane?.folded) && stagedScreen(t, e)) {
        return e.le;
      }
      stagedRead(t);
      return e.ue;
    }
    let n = false;
    let o;
    if (t) {
      if (laneStageHook) fresh = tracking && readsFresh(t, e);
      if (tracking) {
        o = link(e, t);
        if (e.X) {
          pullComputed(e, t);
          if (observeFlightHook && (t.m & STATUS_UNINITIALIZED ? t.l & CONFIG_HELD || flushTransaction : t.l & CONFIG_HELD_FRAME)) {
            if (t.i === EFFECT_RENDER && e.l & CONFIG_VERDICT && !(e.m & (STATUS_PENDING | STATUS_UNINITIALIZED))) t.R |= REACTIVE_AHEAD;
            if ((e.l & (CONFIG_VERDICT | CONFIG_FRAME | CONFIG_ASYNC | CONFIG_OWN_PROBE)) === CONFIG_VERDICT && !(t.l & CONFIG_ASYNC)) {
              const n2 = resolveTx(t.l & CONFIG_HELD ? txOf(t) : flushTransaction), o2 = ext(e);
              if (o2.Dt !== n2) {
                o2.Dt = n2;
                recompute(e);
              }
            }
          }
          if (observeFlightHook && !t.i) t.R |= e.l & CONFIG_VERDICT & (e.m & STATUS_PENDING && (t.l & CONFIG_STAGED || t.m & STATUS_UNINITIALIZED) ? t.l : -1);
        }
      }
      if (e.l & CONFIG_HELD && !(e.l & CONFIG_OVERRIDE) && !(t.l & CONFIG_CHILDREN_FORBIDDEN)) {
        if (e.m & STATUS_UNINITIALIZED) joinPass(t, e);
        else n = frameRead(t, e);
      }
    }
    if (laneReadHook && e.l & CONFIG_OVERRIDE) {
      const n2 = laneReadHook(t, e);
      if (n2 !== NOT_PENDING) return n2;
    }
    if (snapshotCaptureActive && t && t.l & CONFIG_IN_SNAPSHOT_SCOPE) {
      const n2 = e.T?.De;
      if (n2 !== void 0 && !(e.m & STATUS_ERROR)) {
        const o2 = n2 === NO_SNAPSHOT ? void 0 : n2;
        const E2 = e.ue !== NOT_PENDING ? e.ue : e.le;
        if (E2 !== o2 && (context !== refOwner || tracking)) t.R |= REACTIVE_SNAPSHOT_STALE;
        return o2;
      }
    }
    if (laneStageHook && e.m & STATUS_PENDING && !n && !(e.l & CONFIG_OVERRIDE) && !(e.m & STATUS_UNINITIALIZED)) {
      if (t !== null && t.l & CONFIG_VERDICT && !(t.l & CONFIG_MOUNT_AHEAD && t.m & STATUS_UNINITIALIZED)) n = observeFlightHook(t, e);
      else if (passLane !== null && (!(t?.m & STATUS_UNINITIALIZED) || bornOfLaneRerun(t)))
        n = laneServedHook(t, e, true);
    }
    if (e.m & STATUS_PENDING && !n) {
      if (t) {
        if (!(t.l & CONFIG_CHILDREN_FORBIDDEN || refOwner !== 0 && !tracking) || e.m & STATUS_UNINITIALIZED) {
          if (observeFlightHook && servesStaged(t, e, e)) {
            return e.ue;
          }
          if (!tracking && !spectating && e !== t) link(e, t);
          throw e.T?.U;
        }
      } else if (e.m & STATUS_UNINITIALIZED) {
        throw e.T?.U;
      }
    }
    if (e.X && e.m & STATUS_ERROR) {
      if (o && e.ie < clock && !(e.R & REACTIVE_ZOMBIE)) {
        recompute(e);
        return read(e);
      }
      if (!n && e.l & CONFIG_STAGED_ERROR) serve(e, t);
      throw e.T?.U;
    }
    if (n || !t) throwShown(e);
    const E = serve(e, n ? null : t);
    if (!t && typeof e.X === "function" && e.l & CONFIG_AUTO_DISPOSE && !(e.m & STATUS_PENDING) && !e.o) {
      dormantNodes.add(e);
      schedule();
    }
    return E;
  }
  function bornOfLaneRerun(e) {
    const t = e._parent;
    return passLane._parent?.Pe !== passLane && t?.X && !(t.m & STATUS_UNINITIALIZED | t.l & CONFIG_FRAME);
  }
  function throwShown(e) {
    if (e.T?.Te) {
      throw e.T.Te;
    }
  }
  function serve(e, t) {
    if (e.ue !== NOT_PENDING && e.m & STATUS_UNINITIALIZED && (!t || spectating || t.l & CONFIG_CHILDREN_FORBIDDEN)) {
      if (refOwner !== 0) {
        const t2 = creatorPass(context);
        if (t2 && e.l & CONFIG_HELD && bornInto(t2, txOf(e))) {
          return e.ue;
        }
      }
      throw new NotReadyError(null);
    }
    const n = t && unflushedStaged ? unflushedValue(e) : NOT_PENDING;
    if (n !== NOT_PENDING) {
      markLateLinker(t);
      return n;
    }
    if (readerSeesCommitted(e, t) || observeFlightHook && t.l & CONFIG_VERDICT && !(e.m & STATUS_UNINITIALIZED) && stagedScreen(t, e) && !throwShown(e)) {
      return e.le;
    }
    stagedRead(t, e);
    if (e.l & CONFIG_STAGED_ERROR) {
      throw e.ue;
    }
    return e.ue;
  }
  function stagedRead(e, t) {
    if (!(t?.m & STATUS_UNINITIALIZED)) {
      if (laneServedHook && passLane !== null) laneServedHook(e, null);
      e.R |= REACTIVE_STAGED_READ;
      if (laneSeamsHook && (passLane !== null || e.i && e.l & CONFIG_VERDICT)) stagedReaders.push(e);
    }
  }
  function stagedScreen(e, t) {
    if (flushTransaction === null || bornInto(e, flushTransaction) || (t?.l & (CONFIG_HELD | CONFIG_OVERRIDE)) === CONFIG_HELD || // This flush's own write read by a pass with an inherited posture is the
    // frame's derivation (D-25, #4544).
    observeFlightHook && holdStagingHook(e, t)) return false;
    if (laneStageHook && t && fresh && passLane && e.R >> WINDOW_KINDS != 1) passLane.Gt = 1;
    staleReader(e, flushTransaction);
    return true;
  }
  function notePromotedWrite(e) {
    if (globalQueue.Y || e.l & CONFIG_PROMOTED) return;
    e.l |= CONFIG_PROMOTED;
    promotedWrites.push(e);
  }
  function captureWriteSnapshot(e, t) {
    if (e.l & CONFIG_NO_SNAPSHOT || e.X !== void 0 || e.T?.De !== void 0) return;
    takeSnapshot(e, t);
  }
  function takeSnapshot(e, t) {
    ext(e).De = t === void 0 ? NO_SNAPSHOT : t;
    e.l |= CONFIG_HAS_SNAPSHOT;
    snapshotSources.add(e);
  }
  var writeHook = null;
  function isSame(e, t, n) {
    if (e.ye === isEqual) return t === n;
    try {
      return e.ye && e.ye(t, n);
    } catch (t2) {
      if (!(t2 instanceof NotReadyError)) return notifyStatus(e, STATUS_ERROR, t2), true;
    }
  }
  function setSignal(e, t) {
    if (writeHook !== null) writeHook(e);
    const n = e.ue === NOT_PENDING ? e.le : e.ue;
    if (typeof t === "function") t = t(n);
    if (laneWriteHook && e.l & CONFIG_OVERRIDE) return laneWriteHook(e, t);
    if (e.l & CONFIG_HELD) joinFuture(txOf(e));
    const o = observeFlightHook ? e.ye !== isEqual : null;
    const E = !!(e.m & STATUS_UNINITIALIZED) || !!e.T?.Te || (o === false ? n !== t : !isSame(e, n, t));
    if (!E) return t;
    if (snapshotCaptureActive) captureWriteSnapshot(e, n);
    const s2 = e.ue !== NOT_PENDING;
    if (!s2) queuePendingNode(e);
    else if (e.l & CONFIG_HELD && !globalQueue.Y) stashFlushed(e);
    e.ue = o && s2 && !(e.m & STATUS_UNINITIALIZED || e.T?.Te) && isSame(e, e.le, t) ? e.le : t;
    if (context !== null) notePromotedWrite(e);
    if (e.X !== void 0) e.ie = clock;
    if (s2 && e.we === notifyEpoch) return t;
    insertSubs(e);
    schedule();
    return t;
  }
  function setMemo(e, t) {
    const n = e.l & CONFIG_HELD && !(e.R & REACTIVE_MANUAL_WRITE) && txOf(e) !== flushTransaction;
    if (n && typeof t === "function") {
      const n2 = t(e.le);
      t = () => n2;
    }
    if (e.m & STATUS_ERROR) {
      e.T.Te = e.T.U;
      notifyStatus(e, STATUS_NONE);
    }
    t = setSignal(e, t);
    e.l &= ~CONFIG_STAGED_ERROR;
    if (n) {
      e.R = e.R & ~REACTIVE_CHECK | REACTIVE_DIRTY;
      insertIntoHeap(e, dirtyQueue);
      schedule();
    } else if (e.ue !== NOT_PENDING) e.R |= REACTIVE_MANUAL_WRITE;
    return t;
  }
  function runWithOwner(e, t, n) {
    const o = context;
    const E = tracking;
    context = e;
    tracking = false;
    try {
      return n === void 0 ? t() : t(n);
    } finally {
      context = o;
      tracking = E;
    }
  }
  function staleValues(e, t = true) {
    try {
      return e();
    } finally {
    }
  }

  // node_modules/@solidjs/signals/dist/prod/core/identities.js
  var signalHook = null;

  // node_modules/@solidjs/signals/dist/prod/core/effect.js
  function effect(e, t, E, f) {
    const u = !!f?.user;
    const o = createEffectNode(e, t, E, u ? EFFECT_USER : EFFECT_RENDER, f);
    recompute(o, true);
    f?.defer ? applyStaged(o) : o.ue === NOT_PENDING && (o.T?.Re?.P || o.i === EFFECT_USER || f?.schedule ? globalQueue.enqueue(o.i, o, o.T?.Re) : (
      // Type 0: the synchronous first render, not a queued run (D-19).
      runEffect(o, 0)
    ));
  }
  function notifyEffectStatus() {
    const e = this.m;
    const t = this.T?.U;
    if (e & STATUS_ERROR) {
      globalQueue.notify(this, STATUS_PENDING, 0);
      if (this.i === EFFECT_USER) {
        if (this.m & STATUS_ERROR) queueEffectRun(this);
        return;
      }
      escalate(this, unwrapStatusError(t));
    } else if (
      // A user effect's run owed for a pass a new question has since made
      // pending is for a world that will not commit (F-1, F-2): void — the
      // effect re-runs when that question settles (`settlePendingSource`). A
      // quiet re-ask keeps it: the pass still answers the question asked (F-9).
      this.i === EFFECT_USER
    ) {
      if (e & STATUS_PENDING && this.Ae && !t?.source?.T?.Ve) ext(this).fe = !(this.Ae = false);
    } else if (this.i === EFFECT_RENDER) {
      globalQueue.notify(this, STATUS_PENDING | STATUS_ERROR, e, t);
    }
  }
  function escalate(e, t, E) {
    if (!globalQueue.notify(e, STATUS_ERROR, STATUS_ERROR)) {
      haltReactivity(t);
      throw t;
    }
  }
  function runEffect(e, t) {
    if (!e.Ae || e.R & REACTIVE_DISPOSED) return;
    if (t && heldRunHook?.(e)) return;
    if (t && attachHook?.(e)) return;
    if (e.m & STATUS_ERROR && e.i === EFFECT_USER) {
      const t2 = unwrapStatusError(e.T?.U);
      e.ge = e.le;
      e.Ae = false;
      try {
        e.Je ? e.Je(t2, () => {
          const t3 = e.ze;
          e.ze = void 0;
          t3?.();
        }) : console.error(t2);
      } catch (t3) {
        escalate(e, t3);
      }
      return;
    }
    const E = e.T?.U == null;
    const f = e.ze;
    e.ze = void 0;
    try {
      f?.();
      const t2 = e.qe(e.le, e.ge);
      if (false) ;
      e.ze = typeof t2 === "function" ? t2 : void 0;
    } catch (t2) {
      ext(e).U = new StatusError(e, t2);
      e.m |= STATUS_ERROR;
      escalate(e, t2);
    } finally {
      e.ge = e.le;
      e.Ae = false;
      if (E) trimStaleDeps(e);
    }
  }
  GlobalQueue.q = runEffect;
  function trackedEffect(e, t) {
    let E = false, f;
    const run = () => {
      if (!u.Ae || u.R & REACTIVE_DISPOSED) return;
      if (heldRunHook?.(u)) return;
      const e2 = notifyEpoch;
      E = false;
      try {
        u.Ae = false;
        recompute(u);
      } finally {
      }
      for (let t2 = u.C; t2 !== null; t2 = t2.G) {
        const o = t2.S;
        if (o.ue !== NOT_PENDING && !(o.l & CONFIG_OVERRIDE) && (o.ue !== o.le || !Object.is(o.ue, o.le))) {
          if (o.l & CONFIG_HELD) {
            if (!E) {
              E = true;
              txOf(o).rn[EFFECT_USER - 1].push(f ||= () => {
                if (E) {
                  u.Ae = true;
                  run();
                }
              });
            }
          } else if (o.we <= e2 || o.X) {
            enqueueSub(u);
            schedule();
            break;
          }
        }
      }
    };
    const u = computed(() => {
      const t2 = u.ze;
      u.ze = void 0;
      t2?.();
      const E2 = staleValues(e);
      u.ze = typeof E2 === "function" ? E2 : void 0;
    }, {
      ...t,
      lazy: true
    });
    u.ze = void 0;
    u.l = u.l & ~CONFIG_AUTO_DISPOSE | CONFIG_CHILDREN_FORBIDDEN;
    u.Ae = true;
    u.i = EFFECT_TRACKED;
    u.Z = run;
    enqueueSub(u);
    schedule();
  }
  setEffectStatusNotify(notifyEffectStatus);

  // node_modules/@solidjs/signals/dist/prod/store/types.js
  var $TRACK = /* @__PURE__ */ Symbol(0);
  var $TARGET = /* @__PURE__ */ Symbol(0);
  var $PROXY = /* @__PURE__ */ Symbol(0);
  var $RECORD = /* @__PURE__ */ Symbol(0);
  var rawValues = /* @__PURE__ */ new WeakSet();
  var rawValuesUsed = false;
  var $STORE = /* @__PURE__ */ Symbol(0);
  var storeKeys = null;
  function installStoreKeys(e) {
    storeKeys = e;
  }
  function isRawValue(e) {
    return rawValuesUsed && rawValues.has(e);
  }
  function markRaw(e) {
    if (typeof e === "function") {
      if (e.prototype) wrappableProtos.set(e.prototype, false);
    } else if (isWrappable(e)) {
      rawValuesUsed = true;
      rawValues.add(e);
    }
    return e;
  }
  function markRawOne(e) {
    if (isWrappable(e)) {
      if (e[$STORE] !== void 0) return;
      rawValuesUsed = true;
      rawValues.add(e);
    }
  }
  function markRawIngest(e) {
    if (Array.isArray(e)) {
      for (let r = 0, a = e.length; r < a; r++) markRawOne(e[r]);
    } else {
      for (const r in e) markRawOne(e[r]);
    }
  }
  var OBJECT_PROTO = Object.prototype;
  var wrappableProtos = /* @__PURE__ */ new WeakMap();
  function isWrappable(e) {
    if (e == null || typeof e !== "object") return false;
    const r = Object.getPrototypeOf(e);
    if (r === OBJECT_PROTO || r === null) return true;
    if (Array.isArray(e)) return true;
    let a = wrappableProtos.get(r);
    if (a === void 0) {
      a = Object.prototype.toString.call(e) === "[object Object]" && (typeof Node === "undefined" || !(e instanceof Node)) && isWrappable(r);
      wrappableProtos.set(r, a);
    }
    return a;
  }
  var writeOverride = false;
  function setWriteOverride(e) {
    writeOverride = e;
  }

  // node_modules/@solidjs/signals/dist/prod/store/parents.js
  var storeParents = /* @__PURE__ */ new WeakMap();

  // node_modules/@solidjs/signals/dist/prod/signals.js
  function accessor(e) {
    const t = read.bind(null, e);
    t[$REFRESH] = e;
    return t;
  }
  function createSignal(e, t) {
    if (typeof e === "function") {
      const r2 = computed(e, t);
      r2.l &= ~CONFIG_AUTO_DISPOSE;
      return [accessor(r2), setMemo.bind(null, r2)];
    }
    const r = signal(e, t);
    if (signalHook !== null) signalHook(r);
    return [accessor(r), setSignal.bind(null, r)];
  }
  function createMemo(e, t) {
    return accessor(computed(e, t));
  }
  function createEffect(e, t, r) {
    effect(e, t.effect || t, t.error, {
      user: true,
      ...r
    });
  }
  function createRenderEffect(e, t, r) {
    effect(e, t, void 0, r);
  }
  function onSettled(e) {
    const t = getOwner();
    t && !(t.l & CONFIG_CHILDREN_FORBIDDEN) ? trackedEffect(() => untrack(e), void 0) : globalQueue.enqueue(EFFECT_USER, function fire() {
      if (dirtyQueue.Et >= dirtyQueue.Fe) return globalQueue.enqueue(EFFECT_USER, fire);
      e();
    });
  }

  // node_modules/@solidjs/signals/dist/prod/map.js
  function mapArray(t, e, i) {
    const s2 = typeof i?.keyed === "function" ? i.keyed : void 0;
    const n = e.length > 1;
    const r = e;
    const o = {
      H: createOwner(),
      it: 0,
      st: t,
      ot: [],
      ft: r,
      ht: [],
      ln: [],
      Xe: s2,
      ct: s2 || i?.keyed === false ? [] : void 0,
      lt: n && i?.keyed !== false ? [] : void 0,
      ut: i?.keyed === false,
      L: i?.fallback
    };
    const f = computed(updateKeyedMap.bind(o), void 0);
    f.l &= ~CONFIG_AUTO_DISPOSE;
    return accessor(f);
  }
  var pureOptions = {
    ownedWrite: true
  };
  function trySmallMove(t, e, i, s2) {
    const n = t.ot;
    const r = t.it - 1;
    const o = [];
    const f = [];
    const h = [];
    let c = 256;
    let a = s2;
    let l = s2;
    while (a <= r && l <= i - 1) {
      const t2 = n[a];
      const s3 = e[l];
      if (t2 === s3) {
        const t3 = a;
        do {
          l++;
        } while (++a <= r && l < i && n[a] === e[l]);
        h.push(t3, l - a + t3, a - t3);
        continue;
      }
      let u = -1;
      let d = Math.min(32 - o.length, r - a, c);
      for (let t3 = 1; t3 <= d; t3++) {
        if (n[a + t3] === s3) {
          u = t3;
          break;
        }
      }
      c -= u === -1 ? d : u;
      let w = -1;
      d = Math.min(32 - f.length, i - 1 - l, c);
      for (let i2 = 1; i2 <= d; i2++) {
        if (e[l + i2] === t2) {
          w = i2;
          break;
        }
      }
      c -= w === -1 ? d : w;
      if (u !== -1 && (w === -1 || u <= w)) {
        while (u-- > 0) o.push(a++);
        continue;
      }
      if (w !== -1) {
        while (w-- > 0) f.push(l++);
        continue;
      }
      if (c <= 0 || o.length === 32 || f.length === 32) return false;
      o.push(a++);
      f.push(l++);
    }
    for (; a <= r; a++) {
      if (o.length === 32) return false;
      o.push(a);
    }
    for (; l <= i - 1; l++) {
      if (f.length === 32) return false;
      f.push(l);
    }
    return commitSmallMove(t, e, i, s2, o, f, h);
  }
  function commitSmallMove(t, e, i, s2, n, r, o) {
    const f = t.ot;
    let h;
    let c;
    let a;
    if (r.length !== 0) {
      a = new Array(n.length);
      for (c = 0; c < r.length; c++) {
        let t2 = -1;
        for (h = 0; h < n.length; h++) {
          if (!a[h] && f[n[h]] === e[r[c]]) {
            t2 = h;
            break;
          }
        }
        if (t2 === -1) return false;
        a[t2] = true;
        r[c] = r[c] << 6 | t2;
      }
    }
    for (h = 0; h < n.length; h++) {
      const t2 = f[n[h]];
      if (t2 === void 0) return false;
      for (c = s2 - 1; (c = f.indexOf(t2, c + 1)) !== -1; ) if (!n.includes(c)) return false;
    }
    const l = t.ht;
    const u = t.ln;
    const d = l.slice(0, i);
    const w = u.slice(0, i);
    for (let t2 = 0; t2 < o.length; t2 += 3) {
      const e2 = o[t2];
      const i2 = o[t2 + 1];
      if (e2 !== i2) {
        for (let s3 = 0; s3 < o[t2 + 2]; s3++) {
          d[i2 + s3] = l[e2 + s3];
          w[i2 + s3] = u[e2 + s3];
        }
      }
    }
    for (c = 0; c < r.length; c++) {
      const t2 = r[c] >> 6;
      const e2 = n[r[c] & 63];
      d[t2] = l[e2];
      w[t2] = u[e2];
    }
    t.ht = d;
    t.ln = w;
    t.it = i;
    t.ot = e;
    for (h = 0; h < n.length; h++) {
      if (a === void 0 || !a[h]) u[n[h]].dispose();
    }
    return true;
  }
  function stageRemoval(t, e, i, s2, n, r, o, f, h) {
    const c = t.Xe;
    const a = t.ot;
    const l = t.ln;
    const u = [];
    let d = i;
    for (let w = i; w <= n; d++, w++) {
      const n2 = c ? c(e[w]) : e[w];
      while (d <= s2 && (c ? c(a[d]) : a[d]) !== n2) u.push(l[d++]);
      if (d > s2) {
        o.fill(void 0);
        return null;
      }
      r[w] = t.ht[d];
      o[w - i] = l[d];
      if (f) f[w - i] = t.ct[d];
      if (h) h[w - i] = t.lt[d];
    }
    for (; d <= s2; d++) u.push(l[d]);
    return u;
  }
  function commitWindow(t, e, i, s2, n, r, o, f, h) {
    const c = t.ln;
    const a = t.ct;
    const l = t.lt;
    const u = t.it;
    const d = i - u;
    let w, p;
    if (d > 0) {
      c.length = i;
      if (a) a.length = i;
      if (l) l.length = i;
      for (w = u - 1, p = i - 1; w > n; w--, p--) {
        c[p] = c[w];
        if (a) a[p] = a[w];
        if (l) l[p] = l[w];
      }
    } else if (d < 0) {
      for (w = n + 1, p = r + 1; w < u; w++, p++) {
        c[p] = c[w];
        if (a) a[p] = a[w];
        if (l) l[p] = l[w];
      }
      c.length = i;
      if (a) a.length = i;
      if (l) l.length = i;
    }
    for (p = s2; p <= r; p++) {
      c[p] = o[p - s2];
      if (a) writeRow(a[p] = f[p - s2], e[p]);
      if (l) setSignal(l[p] = h[p - s2], p);
    }
    for (p = r + 1; p < i; p++) {
      if (a) writeRow(a[p], e[p]);
      if (l && d !== 0) setSignal(l[p], p);
    }
  }
  var writeRow = (t, e) => t.le === e && t.ue === NOT_PENDING || setSignal(t, e);
  function updateKeyedMap() {
    this.H.Ke = getOwner();
    let t = this.st() || [];
    t[$TRACK];
    const e = t.length;
    laneRows(this);
    runWithOwner(this.H, updateKeyedRows.bind(this, t, e));
    return this.ht;
  }
  function bindings(t, e) {
    for (let i = t.pe; i !== null; i = i.Ge) e = bindings(i, i.i !== EFFECT_RENDER ? e : i.m & STATUS_UNINITIALIZED ? e | (i.l & CONFIG_HELD && 1) : e | 2);
    return e;
  }
  function laneRows(t) {
    if (!laneStageHook || passLane === null || !(t.H.Ke.l & CONFIG_HELD)) return;
    let e = 0, i;
    for (let s2 = 0; s2 < t.it; s2++) {
      if (bindings(t.ln[s2], 0) === 1) {
        disposeChildren(t.ln[s2], true);
        i ||= [t.ot, t.ct, t.lt, t.ln, t.ht = t.ht.slice()];
        e || t.wt >= 0 && t.wt++;
      } else {
        if (i) for (const t2 of i) t2 && (t2[e] = t2[s2]);
        e++;
      }
    }
    if (i) {
      for (const t2 of i) t2 && (t2.length = e);
      t.it = e;
    }
  }
  function updateKeyedRows(t, e) {
    const i = t.slice(0);
    let s2, n, r, o, f, h = this.ct ? this.ut ? () => {
      o[r] = signal(i[n], pureOptions);
      return this.ft(accessor(o[r]), n);
    } : () => {
      o[r] = signal(i[n], pureOptions);
      f && (f[r] = signal(n, pureOptions));
      return this.ft(accessor(o[r]), f ? accessor(f[r]) : void 0);
    } : this.lt ? () => {
      const t2 = i[n];
      f[r] = signal(n, pureOptions);
      return this.ft(t2, accessor(f[r]));
    } : () => {
      const t2 = i[n];
      return this.ft(t2);
    };
    if (e === 0) {
      if (this.it !== 0) {
        for (const t2 of this.ln) t2.dispose();
        this.ln = [];
        this.ot = [];
        this.ht = [];
        this.it = 0;
        this.ct && (this.ct = []);
        this.lt && (this.lt = []);
      }
      if (this.L && !this.ht.length) {
        this.ln[0] && disposeChildren(this.ln[0], true);
        this.ht[0] = runWithOwner(this.ln[0] = createOwner(), this.L);
      }
    } else if (this.it === 0) {
      const t2 = new Array(e);
      const c = new Array(e);
      o = this.ct && new Array(e);
      f = this.lt && new Array(e);
      try {
        for (n = 0; n < e; n++) {
          r = n;
          t2[n] = runWithOwner(c[n] = createOwner(), h);
        }
      } catch (t3) {
        for (s2 = 0; s2 <= n; s2++) c[s2] && disposeChildren(c[s2], true);
        throw t3;
      }
      if (this.ln[0]) this.ln[0].dispose();
      this.ht = t2;
      this.ln = c;
      o && (this.ct = o);
      f && (this.lt = f);
      this.ot = i;
      this.it = e;
    } else {
      let t2, c, a, l, u, d, w, p, m, O;
      for (t2 = 0, c = Math.min(this.it, e); t2 < c && (this.ot[t2] === i[t2] || this.ct && compare(this.Xe, this.ot[t2], i[t2])); t2++) {
        if (this.ct) writeRow(this.ct[t2], i[t2]);
      }
      for (c = this.it - 1, a = e - 1; c >= t2 && a >= t2 && (this.ot[c] === i[a] || this.ct && compare(this.Xe, this.ot[c], i[a])); c--, a--) ;
      if (t2 === e && this.it === e) {
        this.ot = i;
        return;
      }
      if (e <= this.it && c - t2 > 64 && this.ct === void 0 && this.lt === void 0) {
        const s3 = t2 + (a - t2 >> 1);
        const n2 = i[s3];
        const r2 = Math.min(c, s3 + 32);
        let o2 = Math.max(t2, s3 - 32);
        while (o2 <= r2 && this.ot[o2] !== n2) o2++;
        if (o2 <= r2 && trySmallMove(this, i, e, t2)) return;
      }
      const _ = e - this.it;
      const y = a - t2 + 1;
      const A = new Array(e);
      const R = new Array(y);
      o = this.ct ? new Array(y) : void 0;
      f = this.lt ? new Array(y) : void 0;
      const g2 = _ < 0 ? stageRemoval(this, i, t2, c, a, A, R, o, f) : null;
      if (g2 !== null) {
        if (g2.length !== 0) p = g2;
      } else {
        d = /* @__PURE__ */ new Map();
        w = new Array(y);
        for (n = a; n >= t2; n--) {
          l = i[n];
          u = this.Xe ? this.Xe(l) : l;
          s2 = d.get(u);
          w[n - t2] = s2 === void 0 ? -1 : s2;
          d.set(u, n);
        }
        for (s2 = t2; s2 <= c; s2++) {
          l = this.ot[s2];
          u = this.Xe ? this.Xe(l) : l;
          n = d.get(u);
          if (n !== void 0 && n !== -1) {
            A[n] = this.ht[s2];
            R[n - t2] = this.ln[s2];
            o && (o[n - t2] = this.ct[s2]);
            f && (f[n - t2] = this.lt[s2]);
            n = w[n - t2];
            d.set(u, n);
          } else {
            (p ??= []).push(this.ln[s2]);
          }
        }
        try {
          for (n = t2; n <= a; n++) {
            if (R[n - t2] !== void 0) continue;
            (m ??= []).push(R[n - t2] = createOwner());
            if (false) ;
            r = n - t2;
            A[n] = runWithOwner(R[n - t2], h);
          }
        } catch (t3) {
          if (m) for (s2 = 0; s2 < m.length; s2++) disposeChildren(m[s2], true);
          throw t3;
        }
      }
      for (s2 = 0; s2 < t2; s2++) A[s2] = this.ht[s2];
      for (n = a + 1; n < e; n++) A[n] = this.ht[n - _];
      commitWindow(this, i, e, t2, c, a, R, o, f);
      this.ht = A;
      this.it = e;
      this.ot = i;
      if (p) for (s2 = 0; s2 < p.length; s2++) p[s2].dispose();
    }
  }
  function compare(t, e, i) {
    return t ? t(e) === t(i) : true;
  }

  // node_modules/@solidjs/signals/dist/prod/store/hooks.js
  var affectsHooks = null;

  // node_modules/@solidjs/signals/dist/prod/store/store.js
  var $S = /* @__PURE__ */ Symbol();
  var $DEEP = /* @__PURE__ */ Symbol();
  setSlotUnobserved(release);
  var staged = null;
  installStoreHooks(() => {
  }, () => {
    const e = staged;
    staged = null;
    if (e !== null) for (const n of e) release(n);
  });
  function release(e, n) {
    if (e.o !== null) return;
    if (e.ue !== NOT_PENDING || e.l & (CONFIG_OVERRIDE | CONFIG_HELD | CONFIG_GUESS)) return void (staged ??= /* @__PURE__ */ new Set()).add(e);
    if (e.T !== null && !n) return void (laneCarried ??= /* @__PURE__ */ new Set()).add(e);
    const t = e.O;
    const r = e.Xe;
    if (r === $TRACK) {
      if (t.k !== e || t.l && e.le !== t.v) return;
      t.k = null;
    } else if (r === $DEEP) {
      if (t.dv !== e) return;
      t.dv = null;
    } else if (t.n?.[r] === e) {
      if (!Object.is(e.le, seed(t, r))) return;
      delete t.n[r];
      t.q--;
    } else if (t.h?.[r] === e) {
      if (t.c !== null || e.le !== (valueOf(t, r) !== ABSENT)) return;
      delete t.h[r];
      t.q--;
    } else return;
    if (t.q === 0) {
      t.n = t.h = null;
      if (t.rr !== null && t.k === null) t.rr.live.delete(t);
    }
  }
  var laneCarried = null;
  var ABSENT = /* @__PURE__ */ Symbol(0);
  var DELEGATE = {};
  var targets = /* @__PURE__ */ new WeakMap();
  var hasOwn = Object.prototype.hasOwnProperty;
  var lookupGetter = Object.prototype.__lookupGetter__;
  var propertyIsEnumerable = Object.prototype.propertyIsEnumerable;
  var writing = 0;
  var guess = null;
  var guessed = null;
  var under = null;
  var echo = null;
  var userWrite = false;
  var directCommit = false;
  var isStoreProxy = (e) => e !== null && typeof e === "object" && e[$STORE] !== void 0;
  function wrapStore(e, n = null, t = null) {
    const r = n?.map ?? targets;
    let o = r.get(e);
    if (o === void 0) {
      if (isStoreProxy(e)) {
        const r2 = e[$STORE].rr;
        if (n === null || r2 === n || t === null) return e;
        return n.map.get(chainSlot(t, e, false)).p;
      }
      const i = Array.isArray(e);
      o = {
        v: e,
        n: null,
        h: null,
        k: null,
        p: null,
        r: i,
        rr: n,
        dk: null,
        gone: false,
        pl: void 0,
        mk: null,
        dv: null,
        s: false,
        c: null,
        cv: null,
        hd: null,
        // Every field up front: one hidden class for every target.
        w: false,
        ws: 0,
        rt: null,
        x: false,
        q: 0,
        o: null,
        l: i && !!n?.opt,
        da: null,
        ks: null,
        over: false,
        lg: null,
        u: t,
        d: false,
        sv: null
      };
      const l = i ? [] : {};
      l[$S] = o;
      o.rt = t === null ? o : t.rt;
      o.p = new Proxy(l, BASE);
      r.set(e, o);
    }
    return o.p;
  }
  var wrap = wrapStore;
  var held = (e, n) => !isStoreProxy(n) ? n : e.rr === null ? n[$STORE].rr === null ? n[$STORE].v : n : n[$STORE].rr === e.rr ? n[$STORE].v : chainSlot(e, n);
  function reach(e, n) {
    if (writing !== 0 && e.rr === null && e.ws === session) {
      const e2 = n[$STORE];
      if (e2) e2.ws = session;
    }
    return n;
  }
  function child(e, n) {
    if (e.s) {
      const t2 = e.rr === null || !isWrappable(n) ? void 0 : e.rr.map.get(isStoreProxy(n) && n[$STORE].rr !== e.rr ? chainSlot(e, n, false) : n);
      return t2 !== void 0 && t2.c !== null ? t2.p : n;
    }
    if (!isWrappable(n) || isRawValue(n)) return n;
    const t = wrap(n, e.rr, e);
    reach(e, t);
    return t;
  }
  var scopes = [];
  var session = 0;
  var sessions = 0;
  var scopeOf = (e) => e.rr ?? e.rt;
  function inDraft(e) {
    if (writing !== 0) {
      const n = scopeOf(e);
      if (scopes[0] === n || scopes.includes(n) || e.rr === null && e.ws === session) return true;
      if (userWrite && e.rr?.ow && !scopes[scopes.length - 1].opt) return true;
    }
    return writeOverride && e.rr !== null;
  }
  var unwrapStore = (e) => isStoreProxy(e) ? e[$STORE].v : e;
  var writerView = false;
  var placed = /* @__PURE__ */ new WeakMap();
  var draftRead = null;
  function peek(e, n, t = 0) {
    if (writerView && guessed !== null && n.rr?.opt) return guessed(e);
    if (guessed !== null && n.rr?.opt && inDraft(n)) {
      if (userWrite) {
        const r = guessed(e);
        if (t && context === null) {
          const o = t === 1 ? placed.get(n.v) : void 0;
          if (o !== void 0) {
            const n2 = isWrappable(o[1]) ? o[1][e.Xe] : void 0;
            if (isWrappable(r)) r !== n2 && placed.set(r, [o[0], n2]);
            else if (!Object.is(r, n2)) read(o[0]);
          }
          if (e.l & CONFIG_GUESS && (t === 1 || r === ABSENT !== (under(e) === ABSENT))) read(e);
        }
        return r;
      }
      if (e.l & CONFIG_GUESS) return under(e);
    }
    if (inDraft(n)) {
      if (e.ue === NOT_PENDING) return e.le;
      if (t === 1 && userWrite && (e.l & (CONFIG_HELD | CONFIG_OVERRIDE)) === CONFIG_HELD) draftRead = txOf(e);
      return e.ue;
    }
    if (standing !== null && stoodIn(e, context)) return e.le;
    return tracking || false ? untrack(() => read(e)) : read(e);
  }
  function seed(e, n) {
    return e.c !== null ? DELEGATE : hasOwn.call(e.v, n) ? e.v[n] : ABSENT;
  }
  var chainEq = (e, n) => (t, r) => {
    const through = (t2) => t2 === DELEGATE ? untrack(() => innerValue(e, n)) : t2;
    return Object.is(through(t), through(r));
  };
  var innerValue = (e, n) => inner(e, () => valueOf(e.c[$STORE], n));
  function nodeOf(e, n, t = seed(e, n)) {
    const r = e.n ??= /* @__PURE__ */ Object.create(null);
    let o = r[n];
    if (o === void 0) {
      o = r[n] = slot(e, t, e.c !== null ? chainEq(e, n) : Object.is, n);
      e.q = (e.q || 0) + 1;
      if (!hasOwn.call(e.v, n)) e.x = true;
      if (e.rr !== null) e.rr.live.add(e);
    }
    return o;
  }
  function holdsKeys(e) {
    const n = e.k;
    const t = getObserver();
    if (n === null || t === null || inDraft(e)) return false;
    const r = n.Ze;
    return r !== null && r.u === t && (!(t.R & REACTIVE_RECOMPUTING_DEPS) || r.Ne === t.de);
  }
  var obsParent = storeParents;
  function rootOf(e) {
    for (let n; (n = obsParent.get(e)) !== void 0; ) e = n[0];
    return e;
  }
  function noteParent(e, n, t) {
    const r = e?.[$STORE];
    if (r !== void 0 && r !== n && !obsParent.has(r) && rootOf(n) !== r) obsParent.set(r, [n, t]);
  }
  function slot(e, n, t, r) {
    for (let n2 = e; n2 !== null && !n2.d; n2 = n2.u) n2.d = true;
    const o = slotSignal(n, t, e, r, false);
    if (e.rr !== null) o.l |= CONFIG_NO_SNAPSHOT;
    if (affectsHooks !== null) affectsHooks.ro(e, o, r);
    return o;
  }
  GlobalQueue.so = {
    node: (e, n) => e.l && L.ix(n) !== -2 ? keyNode(e) : nodeOf(e, n),
    target: (e, n) => isStoreProxy(e) ? e[$STORE] : isWrappable(e) ? (n?.map ?? targets).get(e) : void 0,
    keys: keysOf,
    value: valueOf,
    sub: (e) => subChains.get(e)?.values() ?? [],
    view: (e) => void (writerView = e)
  };
  function valueOf(e, n, t = 0) {
    if (e.l) {
      const r2 = L.ix(n);
      if (r2 !== -2) return L.value(e, r2, t);
    }
    const r = e.n?.[n];
    const o = r !== void 0 ? peek(r, e, t) : seed(e, n);
    return o === DELEGATE ? innerValue(e, n) : o;
  }
  function keysOf(e) {
    const n = e.n;
    if (e.r) {
      if (!e.w && !e.x && e.c === null && e.k === null) return ownOf(e.v);
      const t2 = valueOf(e, "length");
      const r2 = [];
      for (let n2 = 0; n2 < t2; n2++) if (valueOf(e, n2) !== ABSENT) r2.push("" + n2);
      r2.push("length");
      const meta = (e2) => e2 !== "length" && !isIndex(e2);
      for (const n2 of e.mk ??= Reflect.ownKeys(e.v).filter(meta)) if (valueOf(e, n2) !== ABSENT) r2.push(n2);
      if (n !== null) {
        for (const t3 of Reflect.ownKeys(n)) if (meta(t3) && !hasOwn.call(e.v, t3) && peek(n[t3], e, 2) !== ABSENT) r2.push(t3);
      }
      return r2;
    }
    if (e.c !== null) {
      const t2 = keysOf(e.c[$STORE]).filter((n2) => valueOf(e, n2) !== ABSENT);
      if (n !== null) {
        for (const r2 of Reflect.ownKeys(n)) if (!t2.includes(r2) && valueOf(e, r2) !== ABSENT) t2.push(r2);
      }
      return t2;
    }
    const t = ownOf(e.v);
    if (n === null || !(e.gone || e.x)) return t;
    const r = e.gone ? t.filter((t2) => n[t2] === void 0 || peek(n[t2], e, 2) !== ABSENT) : t;
    const o = r.length;
    if (e.x) {
      for (const t2 of Reflect.ownKeys(n)) if (!hasOwn.call(e.v, t2) && peek(n[t2], e, 2) !== ABSENT) r.push(t2);
    }
    return ordered(r, o);
  }
  var CHAINED = [];
  var L = null;
  function keyNode(e) {
    if (e.k === null) {
      e.k = e.l ? slot(e, e.c !== null ? CHAINED : e.v, L.eq(e), $TRACK) : slot(e, 0, isEqual, $TRACK);
      if (e.rr !== null) e.rr.live.add(e);
    }
    return e.k;
  }
  function track(e) {
    if (!inDraft(e) && getObserver() !== null) {
      read(keyNode(e));
      if (e.ks) for (const [n, t] of e.ks) t.l & (CONFIG_GUESS | CONFIG_OVERRIDE) || n === question ? read(t) : e.ks.delete(n);
    }
  }
  function put(e, n, t) {
    for (let n2 = e; n2 !== null && n2.sv !== null; n2 = n2.u) n2.sv = null;
    if (directCommit) {
      n.le = typeof t === "function" ? t(n.le) : t;
      return;
    }
    if (guess !== null && userWrite && e.rr?.opt) {
      guess(n, t);
      (e.rr.g ??= /* @__PURE__ */ new Set()).add(n);
    } else {
      if (userWrite && e.rr?.node && (n.l & (CONFIG_HELD | CONFIG_MANUAL_WRITE)) === CONFIG_HELD && txOf(n) !== flushTransaction) heldHit = e.rr.node;
      setSignal(n, t);
      if (e.dv !== null && n !== e.dv) setSignal(e.dv, (e2) => e2 + 1);
      if (e.rr !== null) userWrite ? n.l |= CONFIG_MANUAL_WRITE : (n.l &= ~CONFIG_MANUAL_WRITE, holdWithDerive(e, n));
      if (holdIn !== null && n.ue !== NOT_PENDING && !(n.l & (CONFIG_HELD | CONFIG_OVERRIDE))) holdNode(n, holdIn);
      if (!userWrite && !e.rr?.opt && flushTransaction === null && n.l & CONFIG_HELD) joinFuture(txOf(n));
    }
  }
  var holdIn = null;
  var bumpFor = null;
  var bumped = false;
  function write(e, n, t, r = write) {
    if (userWrite && e.c !== null && e.rr !== null && !e.rr.opt) e.r ? privatize(e) : overlays(e.rr).has(e) || overlays(e.rr).set(e, null);
    if (e.l) {
      const r2 = L.ix(n);
      if (r2 !== -2) return L.write(e, r2, t);
    }
    const o = e.n?.[n];
    if ((!e.w || o === void 0) && Object.is(seed(e, n), t)) return;
    if (t === ABSENT) e.gone = true;
    const i = o ?? nodeOf(e, n);
    let l = r !== write ? r : peek(i, e);
    if (l === DELEGATE) l = innerValue(e, n);
    if (echo !== null && userWrite && e.rr?.opt && isWrappable(t)) {
      const e2 = i.l & CONFIG_GUESS ? under(i) : i.le;
      if (e2 !== t && echo(e2, t)) t = e2;
    }
    if (Object.is(l, t) && (userWrite || !(i.l & CONFIG_GUESS))) {
      if (userWrite && guessed !== null && i.l & CONFIG_GUESS && context === null) read(i);
      return;
    }
    put(e, i, typeof t === "function" ? () => t : t);
    e.w = true;
    const s2 = e.h?.[n];
    if (s2 !== void 0) put(e, s2, t !== ABSENT);
    if (e.k !== null && !e.l && (e.r ? n !== "length" : l === ABSENT || t === ABSENT)) {
      if (bumpFor === e) return void (bumped = true);
      let n2 = e.k;
      if (userWrite && guess !== null && !e.r && e.rr?.opt && n2.l & CONFIG_GUESS && n2.T.ce !== question) {
        const t2 = e.ks ??= /* @__PURE__ */ new Map();
        let r2 = t2.get(question);
        if (r2 === void 0) {
          t2.set(question, r2 = slot(e, 0, isEqual, $TRACK));
          forEachDependent(n2, (e2) => link(r2, e2));
        }
        n2 = r2;
      }
      put(e, n2, (e2) => e2 + 1);
    }
  }
  function linkedTo(e, n) {
    for (let t = n.o; t !== null; t = t.t) if (t.u === e) return true;
    return false;
  }
  function feeds(e, n) {
    for (let t = e.C; t; t = t.G) {
      const e2 = t.S;
      if (e2 === n || e2.he > n.he && feeds(e2, n)) return true;
    }
    return false;
  }
  var stands = () => false;
  var serving = null;
  var standing = null;
  var stoodIn;
  function pullFamily(e) {
    const n = e.rr.node;
    if (n === null || inDraft(e)) return;
    const t = context;
    if (t?.o && feeds(n, t)) return;
    if (n.m & (STATUS_PENDING | STATUS_ERROR) || n.l & CONFIG_STAGED_ERROR) {
      if (verdict === null && n.m & STATUS_PENDING) {
        const n2 = stands(e);
        if (n2) return void (n2 === 2 ? serving = context : n2 === 3 && (standing = context));
      }
      if (t !== null && t.i === EFFECT_RENDER && n.m & STATUS_PENDING && n.l & CONFIG_HELD && flushTransaction !== txOf(n) && !linkedTo(t, n)) return;
      if (t?.C !== void 0 && n.l & CONFIG_STAGED_ERROR) link(n, t);
      if (observeFlightHook && n.l & CONFIG_VERDICT && !(n.R & EFFECT_RENDER << 21) && tracking) {
        for (let e2 = n.C; e2; e2 = e2.G) if (e2.S.m & STATUS_PENDING) read(e2.S);
      }
      read(n);
    } else {
      let t2 = context;
      if (t2?.Qe) t2 = t2.Ke;
      if (t2) pullComputed(n, t2);
      untrack(() => read(n));
      if (observeFlightHook && n.l & CONFIG_VERDICT && !(n.R & EFFECT_RENDER << 21) && tracking) {
        const t3 = e.rr;
        t3.w = 0;
        for (let e2 = n.C; e2; e2 = e2.G) if (e2.S.m & STATUS_PENDING) t3.w = 1, read(e2.S);
      }
    }
  }
  function holdWithDerive(e, n) {
    const t = e.rr.node;
    if (laneStageHook && passLane !== null && n.ue !== NOT_PENDING && !(n.l & CONFIG_OVERRIDE)) {
      const t2 = passLane;
      list(n, t2);
      n.l |= CONFIG_OVERRIDE;
      if (n !== e.k) for (let e2 = n.o; e2 !== null; e2 = e2.t) {
        const n2 = e2.u;
        const r = n2.T?.Re;
        if (r?.P ? r === t2 || r.nn !== null && r.nn === t2.nn || n2.R & REACTIVE_ZOMBIE : n2.i) n2.R |= REACTIVE_LANE_DIRTY;
      }
      return;
    }
    if (t !== null && t.l & CONFIG_HELD && n.ue !== NOT_PENDING && !(n.l & (CONFIG_HELD | CONFIG_OVERRIDE))) {
      holdNode(n, txOf(t));
      n.T.Ve = t.T.Ve;
    }
  }
  function pairLate(e, n) {
    const t = n.le;
    const r = n.ue;
    const o = e.rr;
    const i = e.r ? o.key : null;
    if (e.s || i === void 0 || !isWrappable(t) || !isWrappable(r) || Array.isArray(t) !== Array.isArray(r) || protoOf(t) !== protoOf(r) || i !== null && i(t) !== i(r) || o.map.has(t) || o.map.has(r)) return;
    for (const n2 of Reflect.ownKeys({
      ...e.v,
      ...e.n
    })) {
      const o2 = e.n[n2];
      const i2 = o2 ? o2.le : e.v[n2];
      if (i2 === r || (o2 && o2.ue !== NOT_PENDING ? o2.ue : i2) === t) return;
    }
    if (!stageRow(o, t, r, n)) return;
    n.ue = NOT_PENDING;
    n.l &= ~CONFIG_HELD;
  }
  function stageRow(e, n, t, r) {
    const o = wrap(n, e)[$STORE];
    if (o.rr !== e) return false;
    const i = r.T;
    for (const e2 of Reflect.ownKeys({
      ...n,
      ...t
    })) {
      const r2 = hasOwn.call(t, e2) ? t[e2] : ABSENT;
      if (!Object.is(hasOwn.call(n, e2) ? n[e2] : ABSENT, r2)) {
        const n2 = nodeOf(o, e2);
        n2.ue = r2;
        holdNode(n2, i.Re);
        n2.T.Ve = i.Ve;
      }
    }
    o.w = o.gone = true;
    return true;
  }
  function storeRunDirect(e) {
    const n = directCommit;
    directCommit = true;
    try {
      e();
    } finally {
      directCommit = n;
    }
  }
  function writeSlot(e, n, t) {
    if (e.r) {
      const r = valueOf(e, "length");
      if (n === "length") {
        for (let n2 = t; n2 < r; n2++) write(e, n2, ABSENT);
      } else if (isIndex(n)) {
        if (+n >= r) write(e, "length", +n + 1);
      }
    }
    write(e, n, t);
  }
  function famGuessing(e) {
    if (e.g) {
      for (const n of e.g) if (carries(n)) return true;
    }
    return false;
  }
  var Box = class {
    d;
    constructor(e) {
      this.d = e;
    }
  };
  var carries = (e) => e != null && (e.l & CONFIG_OVERRIDE) !== 0;
  function hasGuess(e) {
    if (carries(e.k)) return true;
    if (e.n !== null) {
      for (const n of Reflect.ownKeys(e.n)) if (carries(e.n[n])) return true;
    }
    return false;
  }
  var polluting = (e, n) => n === "__proto__" || n === "prototype" || n === "constructor" && inDraft(e);
  var protoOf = Object.getPrototypeOf;
  var arraySlice = Array.prototype.slice;
  function storeSlice(e, n) {
    if (e || n !== void 0) return arraySlice.call(this, e, n);
    const t = this[$STORE], r = this.length, o = new Array(r), i = tracking && context !== null, l = t.rr === null && t.c === null && (!i || standing === null) && (getObserver() !== null || (verdict === null || affectsHooks === null) && true) && !inDraft(t);
    for (let e2 = 0, n2, s2; e2 < r; e2++) {
      if (l && (s2 = t.n?.[e2]) !== void 0) {
        n2 = i ? read(s2) : peek(s2, t, 1);
        if (n2 === null || typeof n2 !== "object") {
          if (n2 !== ABSENT) {
            o[e2] = n2;
            continue;
          }
        } else if (s2.pxv === n2) {
          o[e2] = s2.px;
          continue;
        } else if (!(n2 instanceof Box)) {
          const r2 = child(t, n2);
          if (signalHook !== null) noteParent(r2, t, e2);
          o[e2] = s2.px = r2;
          s2.pxv = n2;
          continue;
        }
      }
      if ((n2 = this[e2]) !== void 0 || e2 in this) o[e2] = n2;
    }
    return o;
  }
  function frameRead2(e, n, t) {
    let r;
    if (standing !== null && t && stoodIn(n, context)) link(n, context), staleReader(context, txOf(n)), r = n.le;
    else r = t ? read(n) : peek(n, e, 1);
    if (serving !== null && serving === context && n.l & CONFIG_GUESS) r = guessed(n);
    return r;
  }
  var ownOf = (e) => {
    const n = Object.getOwnPropertyNames(e), t = Object.getOwnPropertySymbols(e);
    return t.length ? n.concat(t) : n;
  };
  var NONE = /* @__PURE__ */ Object.create(null);
  var isIndex = (e) => typeof e === "string" && "" + (+e >>> 0) === e;
  var ordered = (e, n) => isIndex(e[n]) ? Reflect.ownKeys(Object.fromEntries(e.map((e2) => [e2, 0]))) : e;
  var protoNode = (e) => e.o ??= slot(e, protoOf(e.v), Object.is, "[[Prototype]]");
  var protoNow = (e) => e.o ? peek(e.o, e) : protoOf(e.v);
  function ownKeysOf(e) {
    if (e.c !== null) return CHAIN.ownKeys({
      [$S]: e
    });
    if (verdict !== null && affectsHooks !== null && getObserver() === null) affectsHooks.io(e, void 0);
    if (e.rr !== null) pullFamily(e);
    track(e);
    return keysOf(e);
  }
  installStoreKeys(ownKeysOf);
  var BASE = {
    get(e, n, t) {
      const r = e[$S];
      if (verdict !== null && affectsHooks !== null && getObserver() === null) affectsHooks.io(r, typeof n === "symbol" ? void 0 : n);
      if (r.c !== null) return CHAIN.get(e, n, t);
      const o = typeof n === "symbol";
      if (o) {
        if (n === $STORE) return r;
        if (n === $PROXY) return t;
        if (n === $TARGET || n === $RECORD) return void 0;
        if (n === $REFRESH) return r.rr?.node ?? void 0;
      }
      if (r.rr !== null) pullFamily(r);
      if (o && n === $TRACK) return track(r), void 0;
      const i = tracking && context !== null && !inDraft(r);
      let l = r.n?.[n];
      if (r.l && !o) {
        const e2 = L.ix(n);
        if (e2 !== -2) return L.get(r, e2, i);
      }
      if (l === void 0) {
        const e2 = hasOwn.call(r.v, n);
        if (!e2 && polluting(r, n)) return void 0;
        let o2 = r.v;
        if (!e2 && !r.r && (r.o || protoOf(r.v) !== Object.prototype)) o2 = (i ? read(protoNode(r)) : protoNow(r)) ?? NONE;
        if (e2 ? !i && lookupGetter.call(r.v, n) !== void 0 : n in o2) {
          const e3 = Reflect.get(o2, n, t);
          return typeof e3 === "function" ? e3 === arraySlice ? storeSlice : e3 : child(r, e3);
        }
        if (!i) {
          if (!e2) return void 0;
          const t2 = child(r, r.v[n]);
          if (signalHook !== null) noteParent(t2, r, n);
          return t2;
        }
        l = nodeOf(r, n, e2 && lookupGetter.call(r.v, n) !== void 0 ? new Box(Object.getOwnPropertyDescriptor(r.v, n)) : seed(r, n));
      }
      if ((l.l & (CONFIG_HELD | CONFIG_GUESS)) === CONFIG_HELD && r.rr !== null) pairLate(r, l);
      const s2 = frameRead2(r, l, i);
      if (s2 === null || typeof s2 !== "object")
        return s2 !== ABSENT ? s2 : polluting(r, n) ? void 0 : Reflect.get(protoOf(r.v) ?? {}, n, t);
      if (l.pxv === s2) return reach(r, l.px);
      if (s2 instanceof Box) return s2.d.get ? s2.d.get.call(t) : child(r, s2.d.value);
      const u = child(r, s2);
      if (signalHook !== null) noteParent(u, r, n);
      l.px = u;
      l.pxv = s2;
      return u;
    },
    has(e, n) {
      const t = e[$S];
      if (t.c !== null) return CHAIN.has(e, n);
      if (verdict !== null && affectsHooks !== null && getObserver() === null) affectsHooks.io(t, n);
      if (n === $STORE || n === $PROXY || n === $TRACK) return true;
      if (t.rr !== null) pullFamily(t);
      if (t.l) {
        const e2 = L.ix(n);
        if (e2 !== -2) return L.has(t, e2, !inDraft(t) && getObserver() !== null);
      }
      if (!inDraft(t) && getObserver() !== null) {
        const e2 = t.h ??= /* @__PURE__ */ Object.create(null);
        if (e2[n] === void 0) {
          const r2 = t.n?.[n];
          const o = r2 !== void 0 && !(r2.l & CONFIG_OVERRIDE) && r2.ue !== NOT_PENDING;
          const i = o ? r2.le !== ABSENT : r2 !== void 0 ? peek(r2, t, 2) !== ABSENT : hasOwn.call(t.v, n);
          const l = e2[n] = slot(t, i, isEqual, n);
          if (o && r2.ue !== ABSENT !== i) {
            l.ue = !i;
            const e3 = r2.T?.Re;
            if (e3) list(l, e3), l.l |= r2.l & CONFIG_HELD;
            else queuePendingNode(l);
          }
          t.q = (t.q || 0) + 1;
          if (t.rr !== null) t.rr.live.add(t);
        }
        return read(e2[n]);
      }
      if (t.n?.[n] === void 0) return n in t.v;
      const r = valueOf(t, n, 2);
      return r !== ABSENT || !hasOwn.call(t.v, n) && n in t.v;
    },
    ownKeys: (e) => ownKeysOf(e[$S]),
    getOwnPropertyDescriptor(e, n) {
      const t = e[$S];
      if (t.c !== null) return CHAIN.getOwnPropertyDescriptor(e, n);
      if (verdict !== null && affectsHooks !== null && getObserver() === null) affectsHooks.io(t, n);
      if (t.r && n === "length") return {
        value: valueOf(t, n),
        writable: true,
        enumerable: false,
        configurable: !Array.isArray(e)
      };
      const r = holdsKeys(t) || BASE.has(e, n) ? valueOf(t, n) : ABSENT;
      if (r === ABSENT) return void 0;
      if (r instanceof Box) return r.d.get || r.d.set ? {
        ...r.d,
        configurable: true
      } : {
        ...r.d,
        value: child(t, r.d.value),
        configurable: true
      };
      const o = Object.getOwnPropertyDescriptor(t.v, n);
      if (o && (o.get || o.set)) return o.configurable = true, o;
      return {
        value: child(t, r),
        writable: true,
        enumerable: o ? o.enumerable : true,
        configurable: true
      };
    },
    defineProperty(e, n, t) {
      const r = e[$S];
      if (!inDraft(r)) return true;
      if (n === "__proto__") return true;
      if (!t.get && !t.set && t.enumerable !== false && t.writable !== false) writeSlot(r, n, held(r, t.value));
      else write(r, n, new Box(t.get || t.set ? t : {
        ...t,
        value: unwrapStore(t.value)
      }));
      return true;
    },
    set(e, n, t) {
      const r = e[$S];
      if (!inDraft(r)) return true;
      if (n === "__proto__") return true;
      if (r.c !== null && r.c[$STORE].rr?.node?.m & STATUS_UNINITIALIZED) return true;
      if (r.s) return rawStore(t), writeSlot(r, n, t), true;
      const o = r.c !== null && isStoreProxy(t) && unwrapStore(t) === valueOf(r.c[$STORE], n) ? t[$STORE].v : held(r, t);
      if (r.rr?.opt && !userWrite && guessed !== null && isWrappable(o)) {
        const e2 = valueOf(r, n);
        let t2 = isWrappable(e2) ? r.rr.map.get(e2) : void 0;
        const i = r.rr.key;
        const l = i ? i(o) : void 0;
        if (t2 === void 0 || t2.r !== Array.isArray(o) || !famGuessing(r.rr) || r.l && l !== void 0 && keyAt(i, t2) !== l) {
          t2 = void 0;
          if (l !== void 0) {
            for (const e3 of r.rr.live) if (e3 !== r && e3.r === Array.isArray(o) && hasGuess(e3) && i(e3.p) === l) {
              t2 = e3;
              break;
            }
          }
        }
        if (t2 !== void 0) {
          reconcileStore(t2.p, o, r.rr.key ?? null, 0);
          if (e2 !== t2.v) writeSlot(r, n, t2.v);
          return true;
        }
        if (l !== void 0 && r.l && carries(r.k)) for (const e3 of L.screen(r)) {
          const t3 = isWrappable(e3) ? r.rr.map.get(e3)?.c : null;
          if (t3 && i(t3) === l) return reconcileStore(t3, o, i, 0), writeSlot(r, n, chainSlot(r, t3)), true;
        }
      }
      writeSlot(r, n, o);
      return true;
    },
    deleteProperty(e, n) {
      const t = e[$S];
      if (inDraft(t)) write(t, n, ABSENT);
      return true;
    },
    getPrototypeOf: (e) => protoNow(e[$S]),
    setPrototypeOf: () => false
  };
  var inner = (e, n) => {
    if (!inDraft(e)) return n();
    const t = writerView;
    writerView ||= userWrite;
    try {
      return untrack(n);
    } finally {
      writerView = t;
    }
  };
  function chainTracked(e) {
    if (inDraft(e) || getObserver() === null) return false;
    read(e.cv ??= slot(e, 0, isEqual, $PROXY));
    return true;
  }
  function chainHas(e, n) {
    if (n === $STORE || n === $PROXY || n === $TRACK) return true;
    if (e.rr !== null) pullFamily(e);
    const t = chainTracked(e);
    if (e.l) {
      const r2 = L.ix(n);
      if (r2 !== -2) return L.has(e, r2, t);
    }
    let r = e.n?.[n];
    if (r === void 0 && t) r = nodeOf(e, n);
    const o = r === void 0 ? DELEGATE : t ? read(r) : peek(r, e);
    return o === DELEGATE ? inner(e, () => n in e.c) : o !== ABSENT;
  }
  function chainGet(e, n, t) {
    if (n === $STORE) return e;
    if (n === $PROXY) return t;
    if (n === $REFRESH) return e.rr?.node ?? void 0;
    if (e.rr !== null) pullFamily(e);
    const r = chainTracked(e);
    if (n === $TRACK) return track(e), inner(e, () => e.c[$TRACK]);
    if (e.l) {
      const t2 = L.ix(n);
      if (t2 !== -2) return L.get(e, t2, r);
    }
    let o = e.n?.[n];
    const i = e.c[$STORE];
    if (o === void 0 && !hasOwn.call(i.v, n) && i.n?.[n] === void 0 && n in i.v) return e.c[n];
    if (o === void 0 && r) o = nodeOf(e, n);
    const l = o === void 0 ? DELEGATE : r ? read(o) : peek(o, e);
    if (r && l !== DELEGATE && o.l & CONFIG_GUESS) inner(e, () => e.c[n]);
    if (l === DELEGATE) {
      const t2 = inner(e, () => e.c[n]);
      return e.rr !== null && isStoreProxy(t2) && t2[$STORE].rr !== e.rr ? subChain(e, n, t2) : t2;
    }
    return l === ABSENT ? void 0 : child(e, l);
  }
  var CHAIN = {
    get: (e, n, t) => chainGet(e[$S], n, t),
    has: (e, n) => chainHas(e[$S], n),
    ownKeys(e) {
      const n = e[$S];
      if (n.rr !== null) pullFamily(n);
      if (chainTracked(n)) track(n), Reflect.ownKeys(n.c);
      return keysOf(n);
    },
    getOwnPropertyDescriptor(e, n) {
      const t = e[$S];
      if (t.r && n === "length") return {
        value: valueOf(t, n),
        writable: true,
        enumerable: false,
        configurable: false
      };
      if (!chainHas(t, n)) return void 0;
      return {
        value: chainGet(t, n, t.p),
        writable: true,
        enumerable: true,
        configurable: true
      };
    }
  };
  var subChains = /* @__PURE__ */ new WeakMap();
  var rowChains = /* @__PURE__ */ new WeakMap();
  var chainRaws = /* @__PURE__ */ new WeakSet();
  function subChain(e, n, t) {
    let r = subChains.get(e);
    if (r === void 0) subChains.set(e, r = /* @__PURE__ */ new Map());
    const o = t[$STORE].r;
    let i;
    if (e.r && (i = rowChains.get(e)) === void 0) rowChains.set(e, i = /* @__PURE__ */ new WeakMap());
    let l = i !== void 0 ? i.get(t) : r.get(n);
    if (!l && e.l && i) l = L.pair(e, t, i);
    if (l === void 0 || l.r !== o) {
      const n2 = o ? [] : {};
      chainRaws.add(n2);
      wrapStore(n2, e.rr, e);
      l = e.rr.map.get(n2);
      if (i !== void 0) i.set(t, l);
    }
    if (r.get(n) !== l) r.set(n, l);
    if (l.c !== null || !l.w) chainTo(l, t);
    return l.p;
  }
  var chainStore = (e, n) => chainTo(e[$STORE], n);
  function chainTo(e, n) {
    if (e.c === n) return;
    const t = e.c;
    e.c = n;
    giveWay(e, t === null);
  }
  function giveWay(e, n) {
    if (e.n !== null) for (const n2 of Reflect.ownKeys(e.n)) put(e, e.n[n2], () => DELEGATE);
    if (e.l ? e.k !== null : n && e.k !== null) put(e, e.k, e.l ? () => CHAINED : (e2) => e2 + 1);
    if (e.cv !== null) put(e, e.cv, (e2) => e2 + 1);
  }
  var overlays = (e) => e.ov ??= /* @__PURE__ */ new Map();
  function answered(e) {
    const n = e.rr.ov;
    if (n === void 0 || userWrite) return;
    for (const [t, r] of n) {
      let o = t;
      while (o !== null && o !== e) o = o.u;
      if (o === null) continue;
      n.delete(t);
      if (t.c === null) r !== null && chainTo(t, r);
      else giveWay(t, true);
    }
  }
  function privatize(e) {
    const n = e.c[$STORE];
    overlays(e.rr).set(e, e.c);
    unchain(e, (t) => {
      const r = valueOf(n, t);
      return isWrappable(r) && !n.s && !isRawValue(r) ? unwrapStore(subChain(e, t, child(n, r))) : r;
    });
  }
  function chainSlot(e, n, t = true) {
    const r = e.rr.cm ??= /* @__PURE__ */ new WeakMap();
    let o = r.get(n);
    if (o === void 0) {
      r.set(n, o = Array.isArray(n) ? [] : {});
      chainRaws.add(o);
      wrapStore(o, e.rr, e);
      chainTo(e.rr.map.get(o), n);
    } else if (t) {
      const t2 = e.rr.map.get(o);
      chainTo(t2, n);
      answered(t2);
    }
    return o;
  }
  function unchain(e, n = (n2) => valueOf(e.c[$STORE], n2)) {
    const t = e.c[$STORE];
    const fix = (e2, t2) => {
      if (e2.le === DELEGATE) e2.le = n(t2);
      if (e2.ue === DELEGATE) e2.ue = n(t2);
    };
    if (e.n !== null) for (const n2 of Reflect.ownKeys(e.n)) fix(e.n[n2], n2);
    const row = (n2) => e.l && L.ix(n2) !== -2;
    for (const n2 of keysOf(t)) if (e.n?.[n2] === void 0 && !row(n2)) fix(nodeOf(e, n2), n2);
    for (const n2 of ownOf(e.v)) if (e.n?.[n2] === void 0 && !row(n2)) nodeOf(e, n2, ABSENT);
    if (e.l) L.unchain(e, keysOf(t), n);
    e.c = null;
    e.w = e.gone = true;
    if (e.cv !== null) put(e, e.cv, (e2) => e2 + 1);
  }
  function replace(e, n) {
    if (n === e.v && e.n === null && e.k === null) return;
    for (const t of keysOf(e)) if (!hasOwn.call(n, t)) write(e, t, ABSENT);
    for (const t of ownOf(n)) write(e, t, e.s ? n[t] : held(e, n[t]));
  }
  function storeSetter(e, n, t = true) {
    if (writeHook !== null) writeHook(e);
    const r = userWrite;
    userWrite = t;
    const o = L === null ? 0 : L.mark();
    const i = e[$STORE];
    scopes.push(scopeOf(i));
    writing++;
    const l = session, s2 = i.ws;
    i.ws = session = ++sessions;
    let u;
    try {
      u = n(e);
      if (false) ;
      if (u !== void 0 && u !== e && isWrappable(u)) {
        const n2 = e[$STORE];
        replace(n2, unwrapStore(u));
      }
    } finally {
      if (L !== null) L.close(o);
      if (!--writing && draftRead !== null) joinFuture(draftRead), draftRead = null;
      scopes.pop();
      session = l;
      i.ws = s2;
      userWrite = r;
    }
    const f = heldHit;
    if (f !== null && writing === 0) {
      heldHit = null;
      if (!(f.R & REACTIVE_DIRTY)) {
        f.R = f.R & ~REACTIVE_CHECK | REACTIVE_DIRTY;
        insertIntoHeap(f, dirtyQueue);
        schedule();
      }
    }
  }
  var heldHit = null;
  function makeStore(e, n, t) {
    const r = unwrapStore(e);
    if (n) {
      if (Array.isArray(r)) for (const e2 of r) rawStore(e2);
      else for (const e2 in r) rawStore(r[e2]);
    }
    const o = wrap(r);
    if (signalHook !== null) signalHook(o[$STORE]);
    if (n) o[$STORE].s = true;
    return [o, (e2) => storeSetter(o, e2)];
  }
  function rawStore(e) {
    if (!isWrappable(e) || isStoreProxy(e)) return;
    markRaw(e);
  }
  function listRoot(e) {
    const n = e[$STORE];
    if (!n.r && n.c === null) {
      n.rr.map.set(n.v = [], n);
      n.r = true;
      if (n.l = !!n.rr.opt) L.root(n);
    }
  }
  function reconcileStore(e, n, t, r = 1) {
    return reconcileTarget(e[$STORE], n, t, r);
  }
  var sentFor = null;
  var sentSet = null;
  function resent(e, n, t) {
    if (e.r) {
      if (n.length < 9) return n.includes(t);
      if (sentFor !== n) sentFor = n, sentSet = new Set(n);
      return sentSet.has(t);
    }
    for (const e2 in n) if (n[e2] === t) return true;
    return false;
  }
  var curOf = (e, n) => !e.w && e.c === null ? seed(e, n) : valueOf(e, n);
  function keyOf(e, n, t) {
    if (!isWrappable(t)) return void 0;
    const r = e.get(t);
    return r !== void 0 && (r.w || r.c !== null) ? keyAt(n, r) : n(t);
  }
  function keyAt(e, n) {
    const t = e.k;
    if (t !== void 0 && n.c === null && n.o === null) {
      const e2 = valueOf(n, t);
      if (e2 === ABSENT ? !(t in n.v) : e2 === null || typeof e2 !== "object") return e2 === ABSENT ? void 0 : e2;
    }
    return e(n.p);
  }
  var kept = (e, n, t, r, o) => e.rr === null && t.get(r)?.sv === o && !t.has(o) && !resent(e, n, r);
  function merge2(e, n, t, r, o, i, l) {
    if (o === i) {
      if (isWrappable(i)) {
        const n2 = t.get(o);
        if (n2?.w) n2.ws = e.ws, reconcileTarget(n2, i, r, 0), n2.w = false;
      }
      return i;
    }
    if (typeof i !== "object" || i === null) return i;
    if (e.rr === null && t.get(o) === void 0 && !isStoreProxy(i)) return i;
    if (kept(e, n, t, o, i)) return o;
    if (e.rr !== null && isStoreProxy(i) && i[$STORE].rr !== e.rr) return chainSlot(e, i);
    if (isStoreProxy(i) && isStoreProxy(i = held(e, i))) return i;
    if (o === i || !isWrappable(o) || !isWrappable(i) || Array.isArray(o) !== Array.isArray(i)) return i;
    const s2 = t.get(o);
    if (s2 === void 0 || s2.c !== null || t.has(i) || resent(e, n, o)) return i;
    if (!s2.d && r !== null && e.rr === null && !l) return i;
    if (r !== null && !l) {
      const e2 = s2.w || s2.c !== null ? keyAt(r, s2) : r(o);
      if (e2 !== void 0 && e2 !== r(i)) return i;
    }
    s2.ws = e.ws;
    reconcileTarget(s2, i, r, 0);
    if (e.rr === null) s2.sv = i;
    return o;
  }
  function reconcileTarget(e, n, t, r) {
    const o = e.p;
    if (r === 1 && e.rr !== null) {
      if (isStoreProxy(n) && n[$STORE].rr !== e.rr) return chainTo(e, n), answered(e);
      if (e.c !== null) unchain(e);
    }
    n = unwrapStore(n);
    if (n === e.v && e.n === null && !(e.l && (e.k !== null || e.da !== null))) return;
    if (r && t !== null) {
      const i2 = t(o);
      if (i2 !== void 0 && i2 !== t(n)) {
        if (r > 1) throw new Error("");
        return replace(e, n);
      }
    }
    if (e.s && e.rr === null) {
      if (e.r) {
        const t2 = valueOf(e, "length");
        for (let t3 = 0; t3 < n.length; t3++) rawStore(n[t3]), write(e, t3, n[t3]);
        for (let r2 = n.length; r2 < t2; r2++) write(e, r2, ABSENT);
        write(e, "length", n.length);
      } else {
        for (const t2 of keysOf(e)) if (!hasOwn.call(n, t2)) write(e, t2, ABSENT);
        for (const t2 of ownOf(n)) rawStore(n[t2]), write(e, t2, n[t2]);
      }
      return;
    }
    const i = e.rr?.map ?? targets;
    if (e.r) {
      const r2 = curOf(e, "length");
      const o2 = sentFor, l2 = sentSet;
      const s3 = bumpFor, u2 = bumped;
      if (e.rr === null) bumpFor = e, bumped = false;
      let f = null;
      let c = null;
      let a = null;
      let d = null;
      for (let o3 = 0; o3 < n.length; o3++) {
        const l3 = n[o3];
        let s4 = o3 >= r2 ? ABSENT : d !== null ? d[o3] : void 0;
        if (o3 < r2 && d === null) s4 = !e.w && e.c === null && (s4 = e.v[o3]) !== void 0 ? s4 : curOf(e, o3);
        let u3 = o3 < r2 ? s4 : void 0;
        if (u3 === l3 && (typeof l3 !== "object" || l3 === null || !i.get(l3)?.w)) continue;
        if ((l3 != null || s4 === ABSENT) && kept(e, n, i, u3, l3)) continue;
        const E = t !== null && isWrappable(l3) ? t(l3) : void 0;
        if (E !== void 0 && (a !== null && o3 < r2 ? a[o3] : keyOf(i, t, u3)) !== E) {
          if (f === null) {
            f = /* @__PURE__ */ new Map();
            a = [];
            d = [];
            for (let n2 = o3; n2 < r2; n2++) {
              const r3 = d[n2] = n2 === o3 ? s4 : curOf(e, n2);
              const l4 = keyOf(i, t, r3);
              a[n2] = l4;
              if (l4 !== void 0 && !f.has(l4)) f.set(l4, r3);
            }
            if (e.l) c = L.made(e, f, (e2) => keyOf(i, t, e2));
            if (guessed !== null && e.rr?.opt && famGuessing(e.rr)) {
              for (const n2 of e.rr.live) if (n2 !== e && hasGuess(n2)) {
                const e2 = keyOf(i, t, n2.v);
                if (e2 !== void 0 && !f.has(e2)) f.set(e2, n2.v);
              }
            }
          }
          u3 = f.get(E);
        }
        const O = holdIn;
        if (c?.has(u3)) holdIn = L.hold(e);
        const S = merge2(e, n, i, t, u3, l3, E !== void 0);
        holdIn = O;
        if (e.rr !== null) write(e, o3, S);
        else if (!Object.is(s4, S)) write(e, o3, S, s4);
      }
      sentFor = o2, sentSet = l2;
      for (let t2 = n.length; t2 < r2; t2++) write(e, t2, ABSENT);
      if (bumpFor === e) {
        const n2 = bumped;
        bumpFor = s3, bumped = u2;
        if (n2 && e.k !== null) put(e, e.k, (e2) => e2 + 1);
      }
      write(e, "length", n.length);
      return;
    }
    if (e.c !== null) {
      for (const t2 of keysOf(e)) if (!hasOwn.call(n, t2)) write(e, t2, ABSENT);
    } else {
      for (const t3 of e.mk ??= ownOf(e.v)) if (!hasOwn.call(n, t3)) write(e, t3, ABSENT);
      const t2 = e.n;
      if (t2 !== null && e.x) {
        for (const r2 of Reflect.ownKeys(t2)) if (!hasOwn.call(e.v, r2) && !hasOwn.call(n, r2)) write(e, r2, ABSENT);
      }
    }
    const l = ownOf(n);
    const s2 = Object.keys(n).length !== l.length;
    for (const r2 of l) {
      const o2 = curOf(e, r2);
      const l2 = n[r2];
      if (s2 && !propertyIsEnumerable.call(n, r2)) {
        if (!(o2 instanceof Box && !o2.d.enumerable && Object.is(o2.d.value, l2))) write(e, r2, new Box({
          value: l2,
          writable: true,
          enumerable: false,
          configurable: true
        }));
      } else if (typeof l2 !== "object" || l2 === null) {
        if (o2 !== l2) write(e, r2, l2, e.rr === null ? o2 : write);
      } else if (o2 !== l2 || i.get(l2)?.w) {
        const s3 = merge2(e, n, i, t, o2 === ABSENT ? void 0 : o2, l2);
        if (e.rr !== null) write(e, r2, s3);
        else if (!Object.is(o2, s3)) write(e, r2, s3, o2);
      }
    }
    const u = protoOf(n);
    if (e.c === null && u !== protoNow(e)) put(e, protoNode(e), () => u), e.w = true;
  }

  // node_modules/@solidjs/signals/dist/prod/store/projection.js
  var storeAsk = null;
  var protoOf2 = Object.getPrototypeOf;
  function wrapDraft(e, t, r, o, n, s2) {
    const mutate = (e2) => {
      if (!t()) return true;
      setWriteOverride(true);
      const o2 = question;
      if (s2 !== void 0) setQuestion(s2());
      try {
        r ? r(e2) : e2();
      } finally {
        setWriteOverride(false);
        setQuestion(o2);
      }
      if (n) n();
      return true;
    };
    const read2 = (e2) => {
      setWriteOverride(true);
      try {
        return e2();
      } finally {
        setWriteOverride(false);
      }
    };
    const i = {
      get(i2, l) {
        const a = read2(() => e[l]);
        return !o && l !== $STORE && isWrappable(a) ? wrapDraft(a, t, r, false, n, s2) : a;
      },
      has: (t2, r2) => read2(() => r2 in e),
      set: (t2, r2, o2) => mutate(() => {
        e[r2] = o2;
      }),
      deleteProperty: (t2, r2) => mutate(() => {
        delete e[r2];
      }),
      ownKeys: () => read2(() => Reflect.ownKeys(e)),
      getPrototypeOf: () => protoOf2(e),
      getOwnPropertyDescriptor(t2, r2) {
        const o2 = read2(() => Reflect.getOwnPropertyDescriptor(e, r2));
        if (o2) {
          o2.configurable = r2 !== "length" || !Array.isArray(t2);
          if (!o2.configurable) o2.writable = true;
        }
        return o2;
      },
      defineProperty: (t2, r2, o2) => mutate(() => {
        Reflect.defineProperty(e, r2, o2);
      })
    };
    return new Proxy(Array.isArray(e) ? [] : {}, i);
  }
  function cloneState(e, t) {
    return t ? Array.isArray(e) ? e.slice() : {
      ...e
    } : JSON.parse(JSON.stringify(e));
  }
  function wakeFamily(e) {
    const t = e.node;
    const r = new NotReadyError(t);
    e.Tt = true;
    const o = storeAsk?.(e);
    forEachFamilyNode(e, (e2) => {
      if (e2.o === null || o?.(e2)) return;
      addPendingSource(e2, t);
      propagateStatus(e2, STATUS_PENDING, r);
    });
  }
  function errorFamily(e, t) {
    forEachFamilyNode(e, (e2) => {
      if (e2.o === null) return;
      forEachDependent(e2, (e3) => {
        e3.m & STATUS_ERROR && e3.T.U === t || enqueueSub(e3);
      });
    });
    schedule();
  }
  function settleFamily(e) {
    if (!e.Tt) return;
    e.Tt = false;
    const t = e.node;
    forEachFamilyNode(e, (e2) => {
      if (e2.o !== null) settlePendingSource(e2, t);
    });
    insertSubs(t);
  }
  function familyStatus(e, t) {
    if (e & STATUS_PENDING) wakeFamily(this);
    else if (!e) settleFamily(this);
    else if (e & STATUS_ERROR) errorFamily(this, t);
  }
  var Live = class extends Set {
    get size() {
      const read2 = (e) => e?.o != null;
      for (const e of this) if (read2(e.k) || [e.n, e.h].some((e2) => e2 && Object.values(e2).some(read2))) return 1;
      return 0;
    }
  };
  function forEachFamilyNode(e, t) {
    for (const r of e.live) {
      const e2 = r.n;
      if (e2 !== null) for (const r2 of Reflect.ownKeys(e2)) t(e2[r2]);
      const o = r.h;
      if (o !== null) for (const e3 of Reflect.ownKeys(o)) t(o[e3]);
      if (r.k !== null) t(r.k);
    }
  }
  function runProjectionComputed(e, t, r, o, n) {
    const s2 = getOwner();
    const i = e[$STORE];
    const l = i.rr;
    const a = l.run = (l.run || 0) + 1;
    if (observeFlightHook && (l.Tt || l.w)) {
      l.w = 0;
      s2.l &= ~CONFIG_VERDICT;
      if (passLane?._parent.Pe === passLane) setPassLane(null);
    }
    let c;
    const u = s2.Ie ? cloneState(i.v, i.s) : null;
    const asking = () => question || (s2.T !== null && s2.T.Ee !== null ? s2.T.ce : 0);
    const f = wrapDraft(
      e,
      () => l.run === a && !isDisposed(s2),
      n,
      i.s,
      // A write after the run returned (a continuation, a callback) arms the
      // drain itself when no landing will.
      () => {
        if (!(s2.m & STATUS_PENDING) && !s2.Ie) schedule();
      },
      asking
    );
    const S = a === 1;
    const pass = () => storeSetter(f, (r2) => {
      c = t(u ?? r2);
      const commit = (t2, n3 = 1) => {
        if (u && (t2 === void 0 || t2 === u)) t2 = cloneState(u, i.s);
        if (t2 !== r2 && t2 !== void 0) {
          const write2 = () => {
            const r3 = question;
            setQuestion(asking());
            try {
              storeSetter(e, (e2) => (Array.isArray(t2) && !isStoreProxy(t2) && listRoot(e2), reconcileStore(e2, t2, l.key ?? null)), false);
            } finally {
              setQuestion(r3);
            }
          };
          o ? o(write2, t2) : write2();
        }
        if ((!S || !(s2.m & STATUS_UNINITIALIZED)) && !(laneServedHook && s2.m & STATUS_PENDING && laneServedHook(s2, null, true))) settleFamily(l);
        if (n3) insertSubs(s2);
      };
      const land2 = (e2, t2, r3) => landBySetter(s2, e2, commit, t2, r3);
      const n2 = handleAsync(s2, c, land2, (e2, t2) => {
        if (S && s2.m & STATUS_UNINITIALIZED) return;
        if (t2) wakeFamily(l);
        else errorFamily(l, e2);
      });
      if (!s2.Ie) commit(n2, s2.m & (STATUS_PENDING | STATUS_ERROR));
    }, false);
    try {
      S ? storeRunDirect(pass) : pass();
    } catch (e2) {
      if (!S) e2 instanceof NotReadyError ? wakeFamily(l) : errorFamily(l, e2);
      throw e2;
    }
    if (s2.m & STATUS_PENDING && s2.T.Ee !== null && !s2.Ie && !S) wakeFamily(l);
    return s2;
  }
  function createProjectionInternal(e, t, r, o) {
    t ||= {};
    let n = null;
    if (isStoreProxy(t)) {
      n = t;
      const e2 = t[$STORE].v;
      t = Array.isArray(e2) ? [] : Object.create(Object.getPrototypeOf(e2));
    }
    const s2 = r?.key === void 0 ? "id" : r.key;
    const i = {
      map: /* @__PURE__ */ new WeakMap(),
      node: null,
      live: new Live(),
      st: familyStatus,
      It: !!r?.shallow,
      opt: o,
      // The row key, for a child paired after the adoption (store.ts
      // `adoptChild`, #3712) as the adoption pairs them.
      key: typeof s2 === "function" ? s2 : s2 === null ? null : (e2) => isWrappable(e2) ? e2[s2] : void 0
    };
    const l = wrapStore(t, i);
    if (n !== null) chainStore(l, n);
    if (i.It) {
      l[$STORE].s = true;
      markRawIngest(t);
    }
    let a;
    if (r?.seedLoadingValue) a = {
      loadingValue: void 0
    };
    if (e) {
      const t2 = computed(() => {
        if (!i.node) i.node = getOwner();
        runProjectionComputed(l, e);
      }, a);
      t2.l &= ~CONFIG_AUTO_DISPOSE;
      i.node = t2;
      t2.rr = i;
    }
    return l;
  }
  function makeDerivedStore(e, t, r) {
    const o = createProjectionInternal(e, t, r);
    o[$STORE].rr.ow = true;
    return [o, (e2) => storeSetter(o, e2)];
  }
  GlobalQueue.k = (e) => {
    const t = e.O?.rr?.node;
    return (t?.m & STATUS_PENDING) !== 0 && !(t.R & REACTIVE_DISPOSED);
  };

  // node_modules/@solidjs/signals/dist/prod/store/index.js
  function createStore(e, r, t) {
    if (typeof e === "function") {
      return makeDerivedStore(e, r, t);
    }
    return makeStore(e, r?.shallow);
  }

  // node_modules/@solidjs/signals/dist/prod/flatten.js
  function flatten(r, t) {
    if (typeof r === "function" && !r.length) {
      if (t?.doNotUnwrap) return r;
      do {
        r = r();
      } while (typeof r === "function" && !r.length);
    }
    if (t?.skipNonRendered && (r == null || r === true || r === false || r === "")) return;
    if (Array.isArray(r)) {
      let e = [];
      if (flattenArray(r, e, t)) {
        return () => {
          let r2 = [];
          flattenArray(e, r2, {
            ...t,
            doNotUnwrap: false
          });
          return r2;
        };
      }
      return e;
    }
    return r;
  }
  function flattenArray(r, t = [], e) {
    let o = null;
    let f = false;
    for (let n = 0; n < r.length; n++) {
      try {
        let o2 = r[n];
        if (typeof o2 === "function" && !o2.length) {
          if (e?.doNotUnwrap) {
            t.push(o2);
            f = true;
            continue;
          }
          do {
            o2 = o2();
          } while (typeof o2 === "function" && !o2.length);
        }
        if (Array.isArray(o2)) {
          f = flattenArray(o2, t, e) || f;
        } else if (e?.skipNonRendered && (o2 == null || o2 === true || o2 === false || o2 === "")) {
        } else t.push(o2);
      } catch (r2) {
        if (!(r2 instanceof NotReadyError)) throw r2;
        o = r2;
      }
    }
    if (o) throw o;
    return f;
  }

  // node_modules/solid-js/dist/solid.js
  var IS_DEV = false;
  var sharedConfig = {
    hydrating: false,
    registry: void 0,
    done: false
  };
  var _createMemo;
  var _createEffect;
  var _hydrateStoreLike;
  var createMemo2 = (...args) => {
    return (_createMemo || createMemo)(...args);
  };
  var createSignal2 = createSignal;
  var createStore2 = (...args) => {
    return typeof args[0] === "function" && sharedConfig.hydrating ? _hydrateStoreLike(createStore, args[0], args[1] ?? {}, args[2]) : createStore(...args);
  };
  var createRoot2 = createRoot;
  var createRenderEffect2 = createRenderEffect;
  var createEffect2 = (...args) => (_createEffect || createEffect)(...args);
  function createComponent(Comp, props, name, loc) {
    return untrack(() => Comp(props || {}));
  }
  var narrowedError = (name) => {
    throw `Stale read from <${name}>.`;
  };
  function For(props) {
    const options = "fallback" in props ? {
      keyed: props.keyed,
      fallback: () => props.fallback
    } : {
      keyed: props.keyed
    };
    return mapArray(() => props.each, props.children, options);
  }
  function Show(props) {
    const keyed = props.keyed;
    const conditionValue = createMemo(() => props.when, void 0);
    const condition = keyed ? conditionValue : createMemo(conditionValue, {
      equals: (a, b) => !a === !b,
      sync: true
    });
    let shown2;
    return createMemo(() => {
      const c = condition(), run = shown2 = {};
      if (c) {
        const child2 = props.children;
        const fn = typeof child2 === "function" && child2.length > 0;
        return fn ? keyed ? untrack(() => child2(c), IS_DEV) : untrack(() => child2(() => {
          verdict && shown2 === run || condition() || narrowedError("Show");
          return conditionValue();
        }), IS_DEV) : child2;
      }
      return props.fallback;
    }, {
      sync: true
    });
  }

  // node_modules/solid-js/dist/internal.js
  var sharedConfig2 = sharedConfig;

  // node_modules/@solidjs/web/dist/web.js
  var $$SLOT = /* @__PURE__ */ Symbol("slot");
  var $$INDEX = /* @__PURE__ */ Symbol("index");
  var transparentOptions = {
    transparent: true,
    sync: true
  };
  var syncOptions = {
    sync: true
  };
  function effect2(fn, effectFn, options) {
    const nodeOptions = options ? {
      sync: true,
      ...options,
      transparent: !options.scope
    } : transparentOptions;
    createRenderEffect2(fn, effectFn, nodeOptions);
  }
  function memo(fn) {
    return getOwner() ? createMemo2(() => fn(), syncOptions) : fn;
  }
  function reconcileArrays(parentNode, a, b, marker) {
    let bLength = b.length, aEnd = a.length, bEnd = bLength, aStart = 0, bStart = 0, stamped, after, index, anchor;
    while (aStart < aEnd && a[aStart] === b[bStart]) {
      aStart++;
      bStart++;
    }
    if (aStart === aEnd && bStart === bEnd) return;
    const mv = parentNode.moveBefore && parentNode.isConnected;
    const slot2 = marker || parentNode;
    const insert2 = (n, ref3) => {
      mv && n.isConnected ? parentNode.moveBefore(n, ref3) : parentNode.insertBefore(n, ref3);
      if (marker || n[$$SLOT]) n[$$SLOT] = slot2;
    };
    if (!aEnd) {
      for (const n of b) insert2(n, marker);
      return;
    }
    const isLive = (n) => n && n.parentNode === parentNode && (!(n = n[$$SLOT]) || n === slot2);
    const ref2 = (k) => {
      while (k < bLength && !isLive(b[k])) k++;
      return b[k] || (after && after.parentNode !== parentNode ? marker || null : after);
    };
    after = isLive(anchor = a[aEnd - 1]) ? anchor.nextSibling : marker || null;
    while (aStart < aEnd || bStart < bEnd) {
      if (a[aStart] === b[bStart]) {
        aStart++;
        bStart++;
        continue;
      }
      while (aEnd > aStart && bEnd > bStart && a[aEnd - 1] === b[bEnd - 1]) {
        aEnd--;
        bEnd--;
      }
      if (aEnd === aStart) {
        anchor = ref2(bEnd);
        while (bStart < bEnd) insert2(b[bStart++], anchor);
      } else if (!isLive(anchor = a[aStart])) aStart++;
      else if (b[bStart] === a[aEnd - 1] && (anchor === b[bEnd - 1] || !stamped && anchor === b[bStart + 1] && a[aStart + 1] === b[bStart + 2])) {
        do {
          insert2(a[--aEnd], anchor);
          bStart++;
        } while (aStart < aEnd - 1 && bStart < bEnd && anchor === b[bEnd - 1] && b[bStart] === a[aEnd - 1]);
      } else if (bStart < bEnd && anchor === b[bEnd - 1] && a[aStart + 1] !== b[bEnd - 2] && isLive(b[bStart]) && isLive(a[aEnd - 1])) {
        insert2(anchor, ref2(bEnd));
        aStart++;
        bEnd--;
      } else {
        if (!stamped) {
          stamped = 1;
          for (index = bStart; index < bEnd; ) b[index][$$INDEX] = index++;
        }
        if ((index = anchor[$$INDEX]) >= 0 && b[index] === anchor) {
          if (bStart < index && index < bEnd) {
            let i = aStart, sequence = 1;
            while (++i < aEnd && i < bEnd && a[i] === b[index + sequence]) sequence++;
            if (sequence > index - bStart) {
              while (bStart < index) insert2(b[bStart++], anchor);
            } else {
              const newNode = b[bStart++];
              aStart++;
              mv ? insert2(newNode, anchor) : parentNode.replaceChild(newNode, anchor);
              if (marker || newNode[$$SLOT]) newNode[$$SLOT] = slot2;
            }
          } else aStart++;
        } else {
          anchor.remove();
          aStart++;
        }
      }
    }
  }
  var EVENT_KEY = "_$$";
  var $$EVENT_OWNER = "_$SOLID_EVENT_OWNER";
  var hasOwn2 = Object.prototype.hasOwnProperty;
  var INNER_OWNED = {};
  var delegatedEvents = /* @__PURE__ */ new Set();
  var delegatedContainers = /* @__PURE__ */ new Map();
  function render(code, element, init, options = {}) {
    let disposer;
    registerDelegatedRoot(element);
    try {
      createRoot2((dispose2) => {
        disposer = dispose2;
        if (options.onError) getOwner()[ROOT_ERROR_HOOK] = options.onError;
        const tree = code();
        if (element === document) effect2(() => flatten(tree), () => {
        });
        else insert(element, () => tree, element.firstChild ? null : void 0, init, {
          ...options.insertOptions,
          schedule: true
        });
      }, {
        id: options.renderId
      });
      flush();
    } catch (err) {
      if (disposer) disposer();
      unregisterDelegatedRoot(element);
      throw err;
    } finally {
    }
    return () => {
      disposer();
      unregisterDelegatedRoot(element);
      element.textContent = "";
    };
  }
  var policy;
  function create(html, bypassGuard, flag) {
    const t = document.createElement("template");
    t.innerHTML = policy ? policy.createHTML(html) : html;
    const node = t.content.firstChild;
    return flag === 2 ? node.firstChild : node;
  }
  function template(html, flag) {
    let node;
    const fn = (bypassGuard) => (node || (node = create(html, bypassGuard, flag)), flag === 1 ? document.importNode(node, true) : node.cloneNode(true));
    return fn;
  }
  function registerDelegatedRoot(root2) {
    registerDelegatedContainer(root2, root2);
  }
  function unregisterDelegatedRoot(root2) {
    unregisterDelegatedContainer(root2, root2);
  }
  function registerDelegatedContainer(container, owner = container) {
    if (!container || !owner) return;
    let state = delegatedContainers.get(container);
    if (!state) delegatedContainers.set(container, state = {
      owners: /* @__PURE__ */ new Map(),
      handlers: /* @__PURE__ */ new Map()
    });
    state.owners.set(owner, (state.owners.get(owner) || 0) + 1);
    delegatedEvents.forEach((name) => attachDelegatedEvent(name, container, state));
  }
  function unregisterDelegatedContainer(container, owner = container) {
    const state = delegatedContainers.get(container);
    if (!state) return;
    const count = state.owners.get(owner);
    if (count > 1) state.owners.set(owner, count - 1);
    else state.owners.delete(owner);
    if (state.owners.size) return;
    state.handlers.forEach((handler, name) => {
      container.removeEventListener(name, resetDelegatedEvent, true);
      container.removeEventListener(name, handler);
    });
    delegatedContainers.delete(container);
  }
  function resetDelegatedEvent(e) {
    delete e[$$EVENT_OWNER];
  }
  function attachDelegatedEvent(name, container, state) {
    if (state.handlers.has(name)) return;
    const handler = (e) => eventHandler(e, container, state);
    state.handlers.set(name, handler);
    container.addEventListener(name, resetDelegatedEvent, true);
    container.addEventListener(name, handler);
  }
  var shadowHost = (node) => node.nodeType === 11 ? node.host : void 0;
  var parentOf = (node) => node._$host || node.parentNode || shadowHost(node);
  function findOwner(node, state) {
    let distance = 0;
    while (node) {
      if (state.owners.has(node)) return {
        owner: node,
        distance
      };
      distance++;
      node = parentOf(node);
    }
  }
  var claimHandlers = null;
  var claimAttributeSets = [];
  function runClaimHandlers(handlers, node) {
    for (let i = 0; i < handlers.length; i++) handlers[i](node);
  }
  function reclaimAttribute(node, name) {
    if (claimHandlers !== null && node._$claimed && claimAttributeSets.some((set3) => set3.includes(name.slice(name.indexOf(":") + 1)))) runClaimHandlers(claimHandlers, node);
  }
  function setAttribute(node, name, value) {
    if (isHydrating(node)) return;
    const selectMultiple = name === "multiple" && node.localName === "select";
    if (value == null || value === false) node.removeAttribute(name);
    else {
      node.setAttribute(name, value === true ? "" : value);
      if (selectMultiple && !node._$multiple) {
        const options = node.options;
        for (let i = 0; i < options.length; i++) {
          if (options[i].defaultSelected) options[i].selected = true;
        }
      }
    }
    if (selectMultiple) node._$multiple = true;
    reclaimAttribute(node, name);
  }
  function className(node, value, prev) {
    if (typeof value === "number") value = "" + value;
    if (typeof prev === "number") prev = "" + prev;
    if (isHydrating(node)) {
      node._$classes = value && typeof value === "object" ? classListToObject(value) : void 0;
      return;
    }
    if (value == null || value === false) {
      if (prev || node._$classes) {
        node.removeAttribute("class");
        node._$classes = void 0;
      }
      return;
    }
    if (typeof value === "string") {
      if (node._$classes) node._$classes = void 0;
      value !== prev && node.setAttribute("class", value);
      return;
    }
    let applied;
    if (typeof prev === "string") {
      applied = {};
      node.removeAttribute("class");
    } else applied = node._$classes || classListToObject(prev || {});
    value = classListToObject(value);
    const classKeys = Object.keys(value);
    const prevKeys = Object.keys(applied);
    let i, len;
    for (i = 0, len = prevKeys.length; i < len; i++) {
      const key = prevKeys[i];
      if (!key || key === "undefined" || hasOwn2.call(value, key)) continue;
      node.classList.remove(key);
    }
    for (i = 0, len = classKeys.length; i < len; i++) {
      const key = classKeys[i], classValue = !!value[key];
      if (!key || key === "undefined" || applied[key] === classValue || !classValue) continue;
      node.classList.add(key);
    }
    node._$classes = value;
  }
  function readShallow(value) {
    if (value === null || typeof value !== "object") return value;
    if (Array.isArray(value)) return value.map(readShallow);
    if (value[$PROXY] !== value) return value;
    const keys = Reflect.ownKeys(value);
    const out = {};
    for (let i = 0; i < keys.length; i++) {
      const k = keys[i];
      if (typeof k === "string") out[k] = value[k];
    }
    return out;
  }
  function setStyleProperty(node, name, value) {
    if (isHydrating(node)) return;
    value != null ? node.style.setProperty(name, value) : node.style.removeProperty(name);
  }
  function applyRef(r, element) {
    Array.isArray(r) ? r.flat(Infinity).forEach((f) => f && f(element)) : r(element);
  }
  function ref(fn, element) {
    const resolved = untrack(fn);
    if (resolved === void 0) return;
    runRefCallback(() => applyRef(resolved, element));
  }
  var SCOPE_OPTIONS = {
    scope: true
  };
  var hydrationRt = null;
  var selectInsert = null;
  var hostRt = null;
  function insert(parent, accessor2, marker, current, options) {
    const multi = marker !== void 0;
    if (multi && !current) current = [];
    if (hydrationRt !== null) current = hydrationRt.claimInitial(parent, multi, current);
    if (typeof accessor2 !== "function") {
      accessor2 = normalize(accessor2, current, multi, true);
      if (typeof accessor2 !== "function") {
        insertExpression(parent, accessor2, current, marker);
        hostRt !== null && options && options.host && hostRt(accessor2, options.host);
        return;
      }
    }
    if (multi && current.length === 0) {
      const placeholder = document.createTextNode("");
      parent.insertBefore(placeholder, marker);
      current = [placeholder];
    }
    let ran = false;
    effect2(
      () => {
        if (hydrationRt !== null) current = hydrationRt.reclaimRegion(current, parent, marker);
        const value = normalize(accessor2(), current, multi, true);
        const again = ran;
        ran = true;
        if (typeof value !== "function") return value;
        const innerOptions = again && !(options && options.schedule) ? {
          ...options,
          schedule: true
        } : options;
        effect2(() => (hydrationRt !== null && (current = hydrationRt.reclaimRegion(current, parent, marker)), normalize(value, current, multi)), (inner2) => {
          current = insertExpression(parent, inner2, current, marker);
          hostRt !== null && options && options.host && hostRt(current, options.host);
        }, innerOptions);
        return INNER_OWNED;
      },
      (value) => {
        if (value === INNER_OWNED) return;
        current = insertExpression(parent, value, current, marker);
        hostRt !== null && options && options.host && hostRt(current, options.host);
      },
      accessor2.$s ? options ? {
        ...options,
        scope: true
      } : SCOPE_OPTIONS : options
    );
  }
  function isHydrating(node) {
    if (!sharedConfig2.hydrating) return false;
    if (sharedConfig2.isClaiming && !sharedConfig2.isClaiming()) return false;
    if (!node || node.isConnected) return true;
    return serverComponentClaims !== null && serverComponentClaims.claimed(node);
  }
  var serverComponentClaims = null;
  function classListToObject(classList) {
    if (Array.isArray(classList)) {
      const result = {};
      flattenClassList(classList, result);
      classList = result;
    }
    if (classList && typeof classList === "object") {
      const result = {}, keys = Object.keys(classList);
      for (let i = 0, len = keys.length; i < len; i++) {
        const key = keys[i];
        if (!classList[key]) continue;
        const classNames = key.trim().split(/\s+/);
        for (let j = 0, nameLen = classNames.length; j < nameLen; j++) classNames[j] && (result[classNames[j]] = true);
      }
      return result;
    }
    return classList;
  }
  function flattenClassList(list3, result) {
    for (let i = 0, len = list3.length; i < len; i++) {
      const item = list3[i];
      if (Array.isArray(item)) flattenClassList(item, result);
      else if (typeof item === "object" && item != null) Object.assign(result, item);
      else if (typeof item !== "boolean" && (item || item === 0)) result[item] = true;
    }
  }
  function eventHandler(e, container, state) {
    if (hydrationRt !== null && hydrationRt.dedupEvent(e)) return;
    const prev = e[$$EVENT_OWNER];
    let resumeNode;
    if (prev) {
      if (prev === true || prev === container || !container.contains(prev)) return;
      resumeNode = prev;
    }
    const owner = state.owners.size === 1 && state.owners.has(container) ? container : findOwner(e.target, state)?.owner;
    if (!owner) return;
    if (owner === resumeNode) return;
    e[$$EVENT_OWNER] = owner;
    let node = resumeNode || e.target;
    const key = EVENT_KEY + e.type;
    const define = (name, value) => Object.defineProperty(e, name, {
      configurable: true,
      value
    });
    const handleNode = () => {
      const handler = node[key];
      if (handler && !node.disabled) {
        define("currentTarget", node);
        const data = node[`${key}Data`];
        data !== void 0 ? handler.call(node, data, e) : typeof handler === "function" ? handler.call(node, e) : handler.handleEvent(e);
        if (e.cancelBubble) return;
      }
      const host3 = shadowHost(node);
      host3 && !host3._$host && node.contains(e.target) && define("target", host3);
      return true;
    };
    const atOwner = () => node === owner || node.parentNode === owner;
    const walkUpTree = () => {
      while (node && handleNode() && !atOwner()) node = parentOf(node);
    };
    if (resumeNode) {
      if (resumeNode === e.target) node = parentOf(resumeNode);
      if (node && node !== owner) walkUpTree();
    } else if (e.composedPath) {
      const path = e.composedPath();
      if (path.length) {
        define("target", path[0]);
        for (let i = 0; i < path.length; i++) {
          node = path[i];
          if (!handleNode()) break;
          if (node._$host) {
            node = node._$host;
            walkUpTree();
            break;
          }
          if (atOwner()) break;
        }
      } else walkUpTree();
    } else walkUpTree();
    delete e.target;
    delete e.currentTarget;
  }
  function keepPending(value, current) {
    if (!sharedConfig2.boundaryScopes?.size || !current?.forEach) return value;
    const items = [].concat(value ?? []);
    let kept2;
    current.forEach((n, k) => {
      const at = items.indexOf(current[k - 1]) + 1;
      if (items.includes(n)) n._$u = 0;
      else if (n._$u && n.data != "" + items[at]) {
        items.splice(at, 0, n);
        kept2 = items;
      }
    });
    return kept2 || value;
  }
  function insertExpression(parent, value, current, marker) {
    if (hydrationRt !== null && isHydrating(parent)) {
      if (value && value !== current) {
        const arr = Array.isArray(value);
        for (const n of arr ? value : [value]) {
          if (n && n.nodeType) {
            if (!isHydrating(n)) return current;
          } else if (arr && (typeof n === "string" || typeof n === "number")) {
            return current;
          }
        }
        if (arr && Array.isArray(current) && value.every((n) => current.includes(n))) {
          current.forEach((n) => value.includes(n) || (n._$u = 1));
          return current;
        }
      }
      return value;
    }
    if (value === current) return value;
    if (hydrationRt !== null && sharedConfig2.hydrating && value && value.length !== 0) {
      const tracked = [].concat(current ?? []);
      const items = [].concat(value);
      if (items.every((n) => (n === tracked[0] && tracked.shift(), n?.parentNode === parent)) && !tracked.length) return value;
    }
    const t = typeof value;
    if (t === "string" || t === "number") {
      const tc = typeof current;
      if (tc === "string" || tc === "number") {
        parent.firstChild.data = value;
      } else {
        if (ownsAllChildren(parent, current)) parent.textContent = value;
        else {
          removeOwnedChildren(parent, current);
          parent.insertBefore(document.createTextNode(value), parent.firstChild);
        }
      }
    } else if (value === void 0) {
      cleanChildren(parent, current, marker);
    } else if (value.nodeType) {
      if (Array.isArray(current)) {
        cleanChildren(parent, current, marker ?? null, value);
      } else if (current != null && current.nodeType) {
        current.parentNode === parent ? parent.replaceChild(value, current) : parent.appendChild(value);
      } else if (current != null && parent.firstChild) {
        parent.replaceChild(value, parent.firstChild);
      } else {
        parent.appendChild(value);
      }
      if (marker || value[$$SLOT]) value[$$SLOT] = marker || parent;
    } else if (Array.isArray(value)) {
      const currentArray = Array.isArray(current);
      for (let i = 0, len = value.length; i < len; i++) {
        const item = value[i], t2 = typeof item;
        if (t2 === "string" || t2 === "number") {
          const prev = currentArray ? current[i] : void 0;
          if (prev && prev.nodeType === 3) {
            const last2 = prev._$d;
            if (last2 !== item && (last2 !== void 0 || prev.data !== "" + item)) prev.data = prev._$d = item;
            value[i] = prev;
          } else value[i] = document.createTextNode(item);
        }
      }
      if (value.length === 0) {
        cleanChildren(parent, current, marker);
      } else if (currentArray) {
        reconcileArrays(parent, current, value, marker);
      } else {
        if (current != null) cleanChildren(parent, current);
        reconcileArrays(parent, [], value);
      }
    } else ;
    selectInsert && selectInsert(parent);
    return value;
  }
  function normalize(value, current, multi, doNotUnwrap) {
    value = flatten(value, {
      skipNonRendered: true,
      doNotUnwrap
    });
    if (doNotUnwrap && typeof value === "function") return value;
    if (multi && !Array.isArray(value)) value = [value != null ? value : ""];
    if (hydrationRt !== null) value = keepPending(value, current);
    if (hydrationRt !== null && sharedConfig2.hydrating && Array.isArray(value)) {
      for (let i = 0, len = value.length; i < len; i++) {
        const item = value[i], prev = current && current[i], t = typeof item;
        if ((t === "string" || t === "number") && prev && prev.nodeType === 3 && isHydrating(prev)) value[i] = prev;
      }
    }
    return value;
  }
  function ownsAllChildren(parent, current) {
    if (current == null) return true;
    if (Array.isArray(current)) {
      return current.length ? parent.firstChild === current[0] && parent.lastChild === current[current.length - 1] : parent.firstChild === null;
    }
    if (current === "") return parent.firstChild === null;
    if (current.nodeType) return parent.firstChild === current && parent.lastChild === current;
    const first = parent.firstChild;
    return first !== null && first.nodeType === 3 && parent.lastChild === first;
  }
  function removeOwnedChildren(parent, current) {
    if (Array.isArray(current)) {
      for (let i = 0; i < current.length; i++) {
        const el = current[i];
        if (el.parentNode === parent) el.remove();
      }
    } else if (current.nodeType) {
      if (current.parentNode === parent) current.remove();
    } else {
      const first = parent.firstChild;
      if (first && first.nodeType === 3) first.remove();
    }
  }
  function cleanChildren(parent, current, marker, replacement) {
    if (marker === void 0) {
      if (ownsAllChildren(parent, current)) return parent.textContent = "";
      return removeOwnedChildren(parent, current);
    }
    if (current.length) {
      let inserted = false;
      for (let i = current.length - 1; i >= 0; i--) {
        const el = current[i];
        if (replacement !== el) {
          const tag = el[$$SLOT];
          const owns = el.parentNode === parent && (!tag || tag === (marker || parent));
          if (replacement && !inserted && !i) owns ? parent.replaceChild(replacement, el) : parent.insertBefore(replacement, marker);
          else if (owns) el.remove();
        } else inserted = true;
      }
    } else if (replacement) parent.insertBefore(replacement, marker);
    if (replacement && (marker || replacement[$$SLOT])) replacement[$$SLOT] = marker || parent;
  }

  // src/settings/page/messages.ts
  var host2 = { post() {
  }, savedTab: () => void 0, saveTab() {
  } };
  var connect = (h) => {
    host2 = h;
  };
  var send = (m) => host2.post(m);

  // src/settings/page/icons.tsx
  var _tmpl$ = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linecap=round stroke-linejoin=round aria-hidden=true>`);
  var _tmpl$2 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=2 stroke-linecap=round><path d="M4 4l8 8M12 4l-8 8">`);
  var _tmpl$3 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=2 stroke-linecap=round stroke-linejoin=round><path d="M3.5 6 8 10.5 12.5 6">`);
  var _tmpl$4 = /* @__PURE__ */ template(`<svg viewBox="0 0 12 12"fill=none stroke=currentColor stroke-width=1.6 stroke-linecap=round stroke-linejoin=round><path d="M3 4.5l3 3 3-3">`);
  var _tmpl$5 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.8 stroke-linecap=round stroke-linejoin=round aria-hidden=true><path d="M3.5 8.5 6.5 11.5 12.5 4.5">`);
  var FOLDER = '<path d="M2 4.5V12.5a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1H8L6.5 3H3a1 1 0 0 0-1 1.5z"/>';
  var BRANCH = '<circle cx="4.5" cy="3.5" r="1.5"/><circle cx="4.5" cy="12.5" r="1.5"/><circle cx="11.5" cy="5.5" r="1.5"/><path d="M4.5 5v6M11.5 7c0 2.5-2 3-5 3.8"/>';
  var P = {
    agent: '<path d="M8 1.5v2M8 12.5v2M1.5 8h2M12.5 8h2"/><rect x="4" y="4" width="8" height="8" rx="2"/>',
    project: FOLDER,
    access: '<path d="M8 1.8 13 3.8v4c0 3-2.2 5.2-5 6.4-2.8-1.2-5-3.4-5-6.4v-4z"/>',
    models: '<ellipse cx="8" cy="4" rx="5" ry="2"/><path d="M3 4v8c0 1.1 2.2 2 5 2s5-.9 5-2V4M3 8c0 1.1 2.2 2 5 2s5-.9 5-2"/>',
    build: BRANCH,
    json: '<path d="M5.5 2.5c-1.5 0-2 .7-2 2v1.5c0 1-.5 1.5-1.5 2 1 .5 1.5 1 1.5 2v1.5c0 1.3.5 2 2 2M10.5 2.5c1.5 0 2 .7 2 2v1.5c0 1 .5 1.5 1.5 2-1 .5-1.5 1-1.5 2v1.5c0 1.3-.5 2-2 2"/>',
    list: '<path d="M5.5 4h8M5.5 8h8M5.5 12h8"/><path d="M2.5 4h.5M2.5 8h.5M2.5 12h.5"/>',
    folder: FOLDER + '<path d="M8 7.5v4M6 9.5h4"/>',
    key: '<circle cx="5.5" cy="10.5" r="3"/><path d="M7.7 8.3 13.5 2.5M11.5 4.5l1.5 1.5"/>',
    edit: '<path d="M10.5 2.5l3 3-8 8H2.5v-3z"/>',
    person: '<circle cx="8" cy="5.5" r="2.8"/><path d="M2.8 14c.6-2.8 2.7-4.3 5.2-4.3s4.6 1.5 5.2 4.3"/>',
    spark: '<path d="M8 1.8 9.4 6.6 14.2 8 9.4 9.4 8 14.2 6.6 9.4 1.8 8 6.6 6.6z"/>',
    eject: '<path d="M8 3 13 9H3z"/><path d="M3 12.5h10"/>',
    trash: '<path d="M2.5 4.5h11M6 4.5V3h4v1.5M4 4.5l.7 9h6.6l.7-9"/>',
    download: '<path d="M8 2.5v8M4.5 7 8 10.5 11.5 7M3 13.5h10"/>',
    home: '<path d="M2.5 7.5 8 2.5l5.5 5"/><path d="M4 6.5v7h8v-7"/>',
    play: '<path d="M5 3.2v9.6L12.5 8z"/>',
    stop: '<rect x="4" y="4" width="8" height="8" rx="1"/>',
    reset: '<path d="M3 8a5 5 0 1 0 1.5-3.6"/><path d="M3 2.5V5h2.5"/>',
    workspace: FOLDER
  };
  var Icon = (p) => (() => {
    var _el$ = _tmpl$();
    effect2(() => P[p.name] || "", (_v$) => {
      _el$.innerHTML = _v$;
    });
    return _el$;
  })();
  var XIcon = () => _tmpl$2();
  var Chevron = () => _tmpl$3();
  var ComboArrow = () => _tmpl$4();
  var Check = () => _tmpl$5();

  // src/settings/page/store.ts
  var [s, set] = createStore2(
    { rows: {}, models: [], hasWorkspace: false, tab: "", changed: {}, needsReload: {} }
  );
  var [layout, setLayout] = createSignal2([]);
  var [rev, setRev] = createSignal2(0);
  function applyState(m) {
    const first = !layout().length;
    if (first) {
      setLayout(m.sections.map((sec) => {
        const cards = [];
        for (const r of sec.rows) {
          const name = r.card || sec.title;
          let c = cards.find((x) => x.name === name);
          if (!c) cards.push(c = { name, keys: [], graph: false });
          c.keys.push(r.key);
          if (r.control === "prs") c.graph = true;
        }
        return { id: "sec-" + sec.id, title: sec.title, cards };
      }));
    }
    set((d) => {
      d.models = m.models || d.models;
      if (first) d.hasWorkspace = m.hasWorkspace;
      for (const sec of m.sections) for (const r of sec.rows) {
        const old = d.rows[r.key];
        if (old) Object.assign(old, r);
        else if (first) d.rows[r.key] = r;
        d.changed[r.key] = Boolean(r.userSet) && !same(r.value, r.defaultValue);
      }
    });
    setRev((n) => n + 1);
    flush();
    return first;
  }
  function setValue(spec, value) {
    const { key, reload } = spec;
    set((d) => {
      const r = d.rows[key];
      if (r) r.value = value;
      if (reload) d.needsReload[key] = true;
    });
    flush();
    send({ type: "set", key, value, reload: Boolean(reload) });
  }
  var same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  var text = (v) => String(v || "");
  var list2 = (v) => Array.isArray(v) ? v.map(String) : [];
  var tf = (on) => on ? "true" : "false";

  // src/settings/page/prs.tsx
  var _tmpl$6 = /* @__PURE__ */ template(`<button class="bar-btn mini pr-refresh"data-tip="Refresh PRs"aria-label="Refresh PRs">`);
  var _tmpl$22 = /* @__PURE__ */ template(`<span class=pr-note role=status>`);
  var _tmpl$32 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$42 = /* @__PURE__ */ template(`<span class=pr-prog>`);
  var _tmpl$52 = /* @__PURE__ */ template(`<button class=pr-opt role=option><span class=pr-title></span><span class=pr-branch></span><!><!><!>`);
  var _tmpl$62 = /* @__PURE__ */ template(`<span class="pr-num pr-ico">`);
  var _tmpl$7 = /* @__PURE__ */ template(`<span class=pr-num>`);
  var _tmpl$8 = /* @__PURE__ */ template(`<span class=pr-ci data-tip="CI green">`);
  var _tmpl$9 = /* @__PURE__ */ template(`<span class=pr-age>`);
  var _tmpl$10 = /* @__PURE__ */ template(`<svg><path></svg>`, 2);
  var _tmpl$11 = /* @__PURE__ */ template(`<svg><circle class=trunk-node cx=14 r=3.5></svg>`, 2);
  var _tmpl$12 = /* @__PURE__ */ template(`<svg><circle class=node r=4.5></svg>`, 2);
  var _tmpl$13 = /* @__PURE__ */ template(`<svg><circle class=halo r=7.5></svg>`, 2);
  var _tmpl$14 = /* @__PURE__ */ template(`<svg><circle class="node installing"r=5.5></svg>`, 2);
  var _tmpl$15 = /* @__PURE__ */ template(`<svg class=graph aria-hidden=true><path class=trunk></path><path class=trunk d="M10 10 L14 3 L18 10"></path><circle class="node base"cx=14 r=5>`);
  var _tmpl$16 = /* @__PURE__ */ template(`<div class=pr-graph><div class=pr-list id=prList role=listbox aria-label="Pull requests"><!><!><!></div><p class=pr-about>`);
  var _tmpl$17 = /* @__PURE__ */ template(`<button class=pr-retry>Retry`);
  var PR_MAX = 6;
  var [g, set2] = createStore2({
    view: "",
    items: [],
    total: 0,
    error: "",
    offline: false,
    spin: false,
    busy: "",
    clock: "0:00",
    hot: "",
    failed: {}
  });
  var last = null;
  var loadedAt = 0;
  var timer;
  var ago = (iso) => {
    const sec = (Date.now() - Date.parse(iso)) / 1e3;
    if (!(sec >= 0)) return "";
    return sec < 3600 ? Math.max(1, Math.round(sec / 60)) + "m" : sec < 86400 ? Math.round(sec / 3600) + "h" : Math.round(sec / 86400) + "d";
  };
  var lastLine = (e) => (e.split("\n").pop() || "").slice(0, 60);
  function load() {
    if (g.busy) return;
    loadedAt = Date.now();
    set2((d) => {
      d.spin = true;
      d.waiting = true;
      if (!last) d.view = "loading";
    });
    flush();
    send({ type: "pr_list" });
  }
  function shown() {
    if (!g.busy && Date.now() - loadedAt > 6e4) load();
  }
  function fill(m) {
    if (m.error) {
      last = null;
      const { error, offline } = m;
      set2((d) => {
        d.waiting = false;
        d.spin = false;
        d.view = "error";
        d.error = String(error);
        d.offline = Boolean(offline);
      });
      flush();
      return;
    }
    last = m;
    const cur = m.current || {}, all = m.prs || [];
    const items = all.slice(0, PR_MAX).map((p) => ({
      ref: String(p.number),
      num: "#" + p.number,
      label: p.title,
      branch: p.branch || "",
      age: p.updated ? ago(p.updated) : "",
      draft: Boolean(p.draft),
      on: cur.pr === p.number,
      update: Boolean(cur.pr === p.number && cur.head && cur.sha && cur.head !== cur.sha)
    }));
    const gone = Boolean(cur.pr) && !all.some((p) => p.number === cur.pr);
    if (gone) items.push({
      ref: String(cur.pr),
      num: "#" + cur.pr,
      label: cur.title || cur.label || "",
      branch: "",
      age: "",
      on: true,
      stale: cur.status || "open"
    });
    items.push({
      ref: "main",
      main: true,
      label: "main",
      branch: cur.pr ? "back to main" : m.dev ? "" : "in mentat dev",
      on: Boolean(m.dev) && !cur.pr,
      hint: Boolean(gone && cur.status && cur.status !== "open")
    });
    set2((d) => {
      d.waiting = false;
      d.spin = false;
      d.view = "list";
      d.items = items;
      d.total = all.length;
      d.failed = {};
      d.hot = d.busy;
    });
    flush();
  }
  function install(it) {
    if (g.busy || it.stale) return;
    const ref2 = it.ref, t0 = Date.now();
    set2((d) => {
      d.busy = d.hot = ref2;
      d.clock = "0:00";
      d.waiting = true;
      delete d.failed[ref2];
    });
    flush();
    timer = window.setInterval(() => {
      const sec = Math.round((Date.now() - t0) / 1e3);
      set2((d) => {
        d.clock = Math.floor(sec / 60) + ":" + String(sec % 60).padStart(2, "0");
      });
    }, 1e3);
    send({
      type: "pr_try",
      ref: ref2
    });
  }
  function done(m) {
    const ref2 = g.busy, { error } = m;
    clearInterval(timer);
    set2((d) => {
      d.busy = "";
      if (!error) return;
      d.waiting = false;
      if (ref2) d.failed[ref2] = lastLine(String(error));
    });
    flush();
    if (!error) fill({
      ...last,
      current: m.current
    });
  }
  var Refresh = () => (() => {
    var _el$ = _tmpl$6();
    _el$.addEventListener("click", () => load());
    insert(_el$, createComponent(Icon, { name: "reset" }));
    effect2(() => {
      return {
        e: !!g.spin,
        t: Boolean(g.busy)
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && _el$.classList.toggle("spin", e);
      t !== _p$?.t && setAttribute(_el$, "disabled", t);
    });
    return _el$;
  })();
  var Note = (p) => (() => {
    var _el$2 = _tmpl$22();
    insert(_el$2, () => {
      return p.text;
    });
    effect2(() => {
      return {
        e: !!Boolean(p.danger),
        t: p.tip
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && _el$2.classList.toggle("danger", e);
      t !== _p$?.t && setAttribute(_el$2, "data-tip", t);
    });
    return _el$2;
  })();
  var Tag = (p) => (() => {
    var _el$3 = _tmpl$32();
    insert(_el$3, () => {
      return p.text;
    });
    effect2(() => {
      return {
        e: readShallow(["pr-tag", p.cls]),
        t: p.tip
      };
    }, ({ e, t }, _p$) => {
      className(_el$3, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$3, "data-tip", t);
    });
    return _el$3;
  })();
  function Tags(p) {
    const failed = () => g.failed[p.it.ref];
    return memo(() => {
      return memo(() => {
        return !p.it.stale;
      })() ? memo(() => {
        return memo(() => {
          return g.busy !== p.it.ref;
        })() ? memo(() => {
          return memo(() => {
            return failed() === void 0;
          })() ? memo(() => {
            return memo(() => {
              return !!p.it.update;
            })() ? createComponent(Tag, {
              text: "update",
              tip: "New commits since you installed"
            }) : createComponent(Show, {
              get when() {
                return p.it.on;
              },
              get children() {
                return createComponent(Tag, {
                  text: "running",
                  tip: "The dev profile runs this"
                });
              }
            });
          }) : createComponent(Tag, {
            text: "Failed",
            get tip() {
              return failed() || "";
            },
            cls: "danger"
          });
        }) : [createComponent(Tag, {
          get text() {
            return g.clock;
          },
          tip: "Installing",
          cls: "clock"
        }), _tmpl$42()];
      }) : createComponent(Tag, {
        get text() {
          return memo(() => {
            return p.it.stale === "open";
          })() ? "CI not green" : p.it.stale || "";
        },
        tip: "Go back to main",
        cls: "warn"
      });
    });
  }
  var Opt = (p) => (() => {
    var _el$5 = _tmpl$52();
    var _el$6 = _el$5.firstChild;
    var _el$7 = _el$6.nextSibling;
    var _el$8 = _el$7.nextSibling;
    var _el$9 = _el$8.nextSibling;
    var _el$10 = _el$9.nextSibling;
    _el$5.addEventListener("click", () => install(p.it));
    insert(_el$5, (() => {
      var _c$ = memo(() => {
        return !!p.it.main;
      });
      return () => {
        return _c$() ? (() => {
          var _el$11 = _tmpl$62();
          insert(_el$11, createComponent(Icon, { name: "home" }));
          return _el$11;
        })() : (() => {
          var _el$12 = _tmpl$7();
          insert(_el$12, () => {
            return p.it.num;
          });
          return _el$12;
        })();
      };
    })(), _el$6);
    insert(_el$6, () => {
      return p.it.label;
    });
    insert(_el$7, () => {
      return p.it.branch;
    });
    insert(_el$5, (() => {
      var _c$2 = memo(() => {
        return !!(!p.it.main && !p.it.stale);
      });
      return () => {
        return _c$2() ? (() => {
          var _el$13 = _tmpl$8();
          insert(_el$13, createComponent(Check, {}));
          return _el$13;
        })() : void 0;
      };
    })(), _el$8);
    insert(_el$5, (() => {
      var _c$3 = memo(() => {
        return !!p.it.age;
      });
      return () => {
        return _c$3() ? (() => {
          var _el$14 = _tmpl$9();
          insert(_el$14, () => {
            return p.it.age;
          });
          return _el$14;
        })() : void 0;
      };
    })(), _el$9);
    insert(_el$5, createComponent(Tags, { get it() {
      return p.it;
    } }), _el$10);
    effect2(() => {
      return {
        e: !!p.it.on,
        t: !!Boolean(p.it.main),
        a: !!Boolean(p.it.hint),
        o: !!Boolean(p.it.stale),
        i: !!(g.busy === p.it.ref),
        n: tf(p.it.on),
        s: p.it.stale || g.busy && g.busy !== p.it.ref ? "true" : void 0,
        h: p.it.ref
      };
    }, ({ e, t, a, o, i, n, s: s2, h }, _p$) => {
      e !== _p$?.e && _el$5.classList.toggle("on", e);
      t !== _p$?.t && _el$5.classList.toggle("main", t);
      a !== _p$?.a && _el$5.classList.toggle("hint", a);
      o !== _p$?.o && _el$5.classList.toggle("stale", o);
      i !== _p$?.i && _el$5.classList.toggle("installing", i);
      n !== _p$?.n && setAttribute(_el$5, "aria-selected", n);
      s2 !== _p$?.s && setAttribute(_el$5, "aria-disabled", s2);
      h !== _p$?.h && setAttribute(_el$5, "data-ref", h);
    });
    return _el$5;
  })();
  var H = 40;
  var X0 = 14;
  var LANE = 24;
  function Lane(p) {
    const at = createMemo2(() => {
      const x = X0 + LANE * (p.n - 1 - p.i), y = p.i * H + H / 2, my = y - 12, mainY = (p.n - 1) * H + H / 2, busy = g.hot === p.it.ref;
      const hot = p.it.on || busy;
      return {
        x,
        y,
        my,
        mainY,
        busy,
        hot,
        cls: "lane" + (hot ? " hot" : "") + (p.it.draft || p.it.stale ? " draft" : "")
      };
    });
    return [
      (() => {
        var _el$15 = _tmpl$10();
        effect2(() => {
          return {
            e: readShallow(at().cls),
            t: `M${X0} ${at().mainY}H${at().x - 8}Q${at().x} ${at().mainY} ${at().x} ${at().mainY - 8}V${at().y}`
          };
        }, ({ e, t }, _p$) => {
          className(_el$15, e, _p$?.e);
          t !== _p$?.t && setAttribute(_el$15, "d", t);
        });
        return _el$15;
      })(),
      memo(() => {
        return memo(() => {
          return !p.it.stale;
        })() ? [
          (() => {
            var _el$16 = _tmpl$10();
            effect2(() => {
              return {
                e: at().cls + " merge",
                t: `M${at().x} ${at().y - 5}V${at().my + 6}Q${at().x} ${at().my} ${at().x - 6} ${at().my}H${X0 + 9}`
              };
            }, ({ e, t }, _p$) => {
              className(_el$16, e, _p$?.e);
              t !== _p$?.t && setAttribute(_el$16, "d", t);
            });
            return _el$16;
          })(),
          (() => {
            var _el$17 = _tmpl$10();
            effect2(() => {
              return {
                e: at().cls + " head-arrow",
                t: `M${X0 + 13} ${at().my - 3.5}L${X0 + 8} ${at().my}L${X0 + 13} ${at().my + 3.5}`
              };
            }, ({ e, t }, _p$) => {
              className(_el$17, e, _p$?.e);
              t !== _p$?.t && setAttribute(_el$17, "d", t);
            });
            return _el$17;
          })(),
          (() => {
            var _el$18 = _tmpl$11();
            effect2(() => at().my, (_v$, _$p) => {
              _v$ !== _$p && setAttribute(_el$18, "cy", _v$);
            });
            return _el$18;
          })()
        ] : void 0;
      }),
      memo(() => {
        return memo(() => {
          return !at().busy;
        })() ? [(() => {
          var _el$19 = _tmpl$12();
          effect2(() => {
            return {
              e: !!p.it.on,
              t: !!at().hot,
              a: at().x,
              o: at().y
            };
          }, ({ e, t, a, o }, _p$) => {
            e !== _p$?.e && _el$19.classList.toggle("on", e);
            t !== _p$?.t && _el$19.classList.toggle("hot", t);
            a !== _p$?.a && setAttribute(_el$19, "cx", a);
            o !== _p$?.o && setAttribute(_el$19, "cy", o);
          });
          return _el$19;
        })(), createComponent(Show, {
          get when() {
            return p.it.on;
          },
          get children() {
            var _el$20 = _tmpl$13();
            effect2(() => {
              return {
                e: at().x,
                t: at().y
              };
            }, ({ e, t }, _p$) => {
              e !== _p$?.e && setAttribute(_el$20, "cx", e);
              t !== _p$?.t && setAttribute(_el$20, "cy", t);
            });
            return _el$20;
          }
        })] : (() => {
          var _el$21 = _tmpl$14();
          effect2(() => {
            return {
              e: at().x,
              t: at().y
            };
          }, ({ e, t }, _p$) => {
            e !== _p$?.e && setAttribute(_el$21, "cx", e);
            t !== _p$?.t && setAttribute(_el$21, "cy", t);
          });
          return _el$21;
        })();
      })
    ];
  }
  function Graph() {
    const n = () => g.items.length, mainY = () => (n() - 1) * H + H / 2;
    var _el$22 = _tmpl$15();
    var _el$23 = _el$22.firstChild;
    var _el$24 = _el$23.nextSibling;
    var _el$25 = _el$24.nextSibling;
    insert(_el$22, createComponent(For, {
      get each() {
        return g.items;
      },
      keyed: (it) => it.ref,
      children: (it, i) => memo(() => {
        return memo(() => {
          return !it().main;
        })() ? createComponent(Lane, {
          get it() {
            return it();
          },
          get i() {
            return i();
          },
          get n() {
            return n();
          }
        }) : void 0;
      })
    }), _el$25);
    effect2(() => {
      return {
        e: X0 + LANE * (n() - 1) + 12,
        t: n() * H,
        a: `M${X0} ${mainY() + 12}V5`,
        o: !!Boolean(g.items[n() - 1]?.on),
        i: mainY()
      };
    }, ({ e, t, a, o, i }, _p$) => {
      e !== _p$?.e && setAttribute(_el$22, "width", e);
      t !== _p$?.t && setAttribute(_el$22, "height", t);
      a !== _p$?.a && setAttribute(_el$23, "d", a);
      o !== _p$?.o && _el$25.classList.toggle("on", o);
      i !== _p$?.i && setAttribute(_el$25, "cy", i);
    });
    return _el$22;
  }
  function onKey(e) {
    const items = Array.from(e.currentTarget.querySelectorAll(".pr-opt"));
    const at = items.findIndex((o) => o === document.activeElement);
    const to = e.key === "ArrowDown" ? items[at + 1] : e.key === "ArrowUp" && at > 0 ? items[at - 1] : void 0;
    if (to) {
      e.preventDefault();
      to.focus();
    }
  }
  var Prs = (p) => (() => {
    var _el$26 = _tmpl$16();
    var _el$27 = _el$26.firstChild;
    var _el$28 = _el$27.firstChild;
    var _el$29 = _el$28.nextSibling;
    var _el$30 = _el$29.nextSibling;
    var _el$31 = _el$27.nextSibling;
    insert(_el$26, (() => {
      var _c$4 = memo(() => {
        return g.view === "list";
      });
      return () => {
        return _c$4() ? createComponent(Graph, {}) : void 0;
      };
    })(), _el$27);
    _el$27.addEventListener("keydown", onKey);
    insert(_el$27, (() => {
      var _c$5 = memo(() => {
        return g.view === "loading";
      });
      return () => {
        return _c$5() ? createComponent(Note, { text: "Loading PRs" }) : void 0;
      };
    })(), _el$28);
    insert(_el$27, (() => {
      var _c$6 = memo(() => {
        return g.view === "error";
      });
      return () => {
        return _c$6() ? memo(() => {
          return memo(() => {
            return !g.offline;
          })() ? [createComponent(Note, {
            text: "Couldn't list PRs",
            get tip() {
              return lastLine(g.error);
            },
            danger: true
          }), (() => {
            var _el$32 = _tmpl$17();
            _el$32.addEventListener("click", () => load());
            return _el$32;
          })()] : createComponent(Note, {
            text: "Unavailable: offline mode is on",
            tip: "Run mentat offline off first"
          });
        }) : void 0;
      };
    })(), _el$29);
    insert(_el$27, (() => {
      var _c$7 = memo(() => {
        return g.view === "list";
      });
      return () => {
        return _c$7() ? [
          createComponent(For, {
            get each() {
              return g.items;
            },
            keyed: (it) => it.ref,
            children: (it) => createComponent(Opt, { get it() {
              return it();
            } })
          }),
          createComponent(Show, {
            get when() {
              return g.total > PR_MAX;
            },
            get children() {
              return createComponent(Note, {
                get text() {
                  return "+" + (g.total - PR_MAX) + " more";
                },
                tip: "Newest " + PR_MAX + " shown"
              });
            }
          }),
          createComponent(Show, {
            get when() {
              return !g.total;
            },
            get children() {
              return createComponent(Note, { text: "No open PRs with green CI" });
            }
          })
        ] : void 0;
      };
    })(), _el$30);
    insert(_el$31, () => {
      return p.spec.description;
    });
    effect2(() => {
      return {
        e: !!Boolean(g.busy),
        t: g.waiting === void 0 ? void 0 : tf(g.waiting),
        a: g.view === "list" ? X0 + LANE * (g.items.length - 1) + 18 + "px" : void 0
      };
    }, ({ e, t, a }, _p$) => {
      e !== _p$?.e && _el$27.classList.toggle("busy", e);
      t !== _p$?.t && setAttribute(_el$27, "aria-busy", t);
      a !== _p$?.a && setStyleProperty(_el$27, "padding-left", a);
    });
    return _el$26;
  })();

  // src/settings/page/controls.tsx
  var _tmpl$18 = /* @__PURE__ */ template(`<button class=toggle role=switch>`);
  var _tmpl$23 = /* @__PURE__ */ template(`<input class=text type=text spellcheck=false>`);
  var _tmpl$33 = /* @__PURE__ */ template(`<div class=combo><button class=combo-btn tabindex=-1></button><div class=combo-list role=listbox>`);
  var _tmpl$43 = /* @__PURE__ */ template(`<span class=combo-empty>No models found`);
  var _tmpl$53 = /* @__PURE__ */ template(`<button class=combo-opt role=option>`);
  var _tmpl$63 = /* @__PURE__ */ template(`<div class=seg role=group>`);
  var _tmpl$72 = /* @__PURE__ */ template(`<div class=seg-about>`);
  var _tmpl$82 = /* @__PURE__ */ template(`<button>`);
  var _tmpl$92 = /* @__PURE__ */ template(`<div class=seg-wrap><div></div><div class=preview>`);
  var _tmpl$102 = /* @__PURE__ */ template(`<div>`);
  var _tmpl$112 = /* @__PURE__ */ template(`<div><div class="turn-rail on"><div class=turn-dots></div><button class="jump-latest on"></button></div><div class=pv-bars>`);
  var _tmpl$122 = /* @__PURE__ */ template(`<button class=turn-dot>`);
  var _tmpl$132 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$142 = /* @__PURE__ */ template(`<div><div class=chips-add><input type=text spellcheck=false autocomplete=off><button>Add</button></div><div class=chips aria-live=polite>`);
  var _tmpl$152 = /* @__PURE__ */ template(`<span class=chip><span></span><button>`);
  var _tmpl$162 = /* @__PURE__ */ template(`<button class=act><span>`);
  var _tmpl$172 = /* @__PURE__ */ template(`<div class=acts>`);
  var _tmpl$182 = /* @__PURE__ */ template(`<div class=acts><span class=ver>`);
  var _tmpl$19 = /* @__PURE__ */ template(`<div><div class=pills role=group></div><div class=pill-about role=status>`);
  var _tmpl$20 = /* @__PURE__ */ template(`<button class=pill><span class=pill-n></span><span>`);
  var Toggle = (p) => (() => {
    var _el$ = _tmpl$18();
    _el$.addEventListener("click", () => setValue(p.spec, !p.spec.value));
    effect2(() => {
      return {
        e: p.spec.label,
        t: tf(p.spec.value)
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && setAttribute(_el$, "aria-label", e);
      t !== _p$?.t && setAttribute(_el$, "aria-checked", t);
    });
    return _el$;
  })();
  function Input(p) {
    let input;
    const commit = () => {
      const v = input.value.trim();
      if (v !== text(p.spec.value)) setValue(p.spec, v);
    };
    createEffect2(() => [rev(), p.spec.value], ([, v]) => {
      if (document.activeElement !== input) input.value = v == null ? "" : String(v);
    });
    var _el$2 = _tmpl$23();
    _el$2.addEventListener("keydown", (e) => {
      p.onKey?.(e);
      if (e.key === "Enter") {
        e.preventDefault();
        commit();
        input.blur();
      }
    });
    _el$2.addEventListener("change", commit);
    ref(() => {
      return (el) => {
        input = el;
        p.ref?.(el);
      };
    }, _el$2);
    effect2(() => {
      return {
        e: !!Boolean(p.spec.mono),
        t: p.spec.placeholder || "",
        a: p.spec.label
      };
    }, ({ e, t, a }, _p$) => {
      e !== _p$?.e && _el$2.classList.toggle("mono", e);
      t !== _p$?.t && setAttribute(_el$2, "placeholder", t);
      a !== _p$?.a && setAttribute(_el$2, "aria-label", a);
    });
    return _el$2;
  }
  var Combo = (p) => {
    let wrap2, input, box;
    const [open, setOpen] = createSignal2(false);
    const opts = () => {
      const fixed = p.spec.fixed || [];
      return [...fixed, ...s.models.filter((m) => !fixed.includes(m))];
    };
    const show = (on) => {
      setOpen(on);
      flush();
    };
    const items = () => Array.from(box.querySelectorAll(".combo-opt"));
    onSettled(() => {
      const away = (e) => {
        if (!(e.target instanceof Node && wrap2.contains(e.target))) show(false);
      };
      document.addEventListener("click", away);
      return () => document.removeEventListener("click", away);
    });
    const pick = (e, v) => {
      e.stopPropagation();
      input.value = v;
      show(false);
      if (v !== text(p.spec.value)) setValue(p.spec, v);
    };
    const onListKey = (e) => {
      const all = items(), at = all.findIndex((o) => o === document.activeElement);
      if (e.key === "ArrowDown" && at < all.length - 1) {
        e.preventDefault();
        all[at + 1]?.focus();
      }
      if (e.key === "ArrowUp") {
        e.preventDefault();
        (at > 0 ? all[at - 1] : input)?.focus();
      }
      if (e.key === "Escape") {
        show(false);
        input.focus();
      }
    };
    var _el$3 = _tmpl$33();
    var _el$4 = _el$3.firstChild;
    var _el$5 = _el$4.nextSibling;
    ref(() => {
      return (el) => {
        wrap2 = el;
      };
    }, _el$3);
    insert(_el$3, createComponent(Input, {
      get spec() {
        return p.spec;
      },
      ref: (el) => {
        input = el;
      },
      onKey: (e) => {
        if (e.key === "ArrowDown") {
          e.preventDefault();
          show(true);
          items()[0]?.focus();
        }
        if (e.key === "Escape") show(false);
      }
    }), _el$4);
    _el$4.addEventListener("click", (e) => {
      e.stopPropagation();
      show(!open());
    });
    insert(_el$4, createComponent(ComboArrow, {}));
    _el$5.addEventListener("keydown", onListKey);
    ref(() => {
      return (el) => {
        box = el;
      };
    }, _el$5);
    insert(_el$5, (() => {
      var _c$ = memo(() => {
        return !!open();
      });
      return () => {
        return _c$() ? createComponent(For, {
          get each() {
            return opts();
          },
          get fallback() {
            return _tmpl$43();
          },
          children: (v) => (() => {
            var _el$7 = _tmpl$53();
            _el$7.addEventListener("click", (e) => pick(e, v));
            insert(_el$7, v || "default");
            effect2(() => !!(v === text(p.spec.value)), (_v$, _$p) => {
              _v$ !== _$p && _el$7.classList.toggle("on", _v$);
            });
            return _el$7;
          })()
        }) : void 0;
      };
    })());
    effect2(() => {
      return {
        e: !!open(),
        t: "Choose " + p.spec.label
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && _el$3.classList.toggle("open", e);
      t !== _p$?.t && setAttribute(_el$4, "aria-label", t);
    });
    return _el$3;
  };
  var Text = (p) => memo(() => {
    return memo(() => {
      return p.spec.suggest === "models";
    })() ? createComponent(Combo, { get spec() {
      return p.spec;
    } }) : createComponent(Input, { get spec() {
      return p.spec;
    } });
  });
  var Segmented = (p) => {
    const [hover, setHover] = createSignal2(() => {
      rev();
      return null;
    });
    const look = (v) => {
      setHover(v);
      flush();
    };
    const now = () => hover() ?? text(p.spec.value);
    const about = () => p.spec.options?.find((o) => o.value === now())?.about || "";
    const Choices = () => [(() => {
      var _el$8 = _tmpl$63();
      insert(_el$8, createComponent(For, {
        get each() {
          return p.spec.options;
        },
        keyed: (o) => o.value,
        children: (o) => (() => {
          var _el$10 = _tmpl$82();
          _el$10.addEventListener("click", () => {
            if (p.spec.value !== o().value) {
              setValue(p.spec, o().value);
              look(null);
            }
          });
          _el$10.addEventListener("mouseleave", () => look(null));
          _el$10.addEventListener("focus", () => look(o().value));
          _el$10.addEventListener("mouseenter", () => look(o().value));
          insert(_el$10, () => {
            return o().value;
          });
          effect2(() => tf(o().value === p.spec.value), (_v$, _$p) => {
            _v$ !== _$p && setAttribute(_el$10, "aria-pressed", _v$);
          });
          return _el$10;
        })()
      }));
      effect2(() => p.spec.label, (_v$, _$p) => {
        _v$ !== _$p && setAttribute(_el$8, "aria-label", _v$);
      });
      return _el$8;
    })(), (() => {
      var _el$9 = _tmpl$72();
      insert(_el$9, about);
      return _el$9;
    })()];
    return memo(() => {
      return memo(() => {
        return p.spec.preview === "rail";
      })() ? (() => {
        var _el$11 = _tmpl$92();
        var _el$12 = _el$11.firstChild;
        var _el$13 = _el$12.nextSibling;
        insert(_el$12, createComponent(Choices, {}));
        insert(_el$13, createComponent(RailPreview, { get value() {
          return now();
        } }));
        return _el$11;
      })() : (() => {
        var _el$14 = _tmpl$102();
        insert(_el$14, createComponent(Choices, {}));
        return _el$14;
      })();
    });
  };
  function RailPreview(p) {
    return createComponent(Show, {
      get when() {
        return p.value || "line";
      },
      keyed: true,
      children: (v) => {
        const worm = v === "sandworm", isDots = v === "dots";
        const n = isDots ? 8 : 7;
        let dots;
        onSettled(() => {
          if (worm) shapeWorm(dots.children);
          else if (isDots) shapeDots(dots.children);
        });
        var _el$15 = _tmpl$112();
        var _el$16 = _el$15.firstChild;
        var _el$17 = _el$16.firstChild;
        var _el$18 = _el$17.nextSibling;
        var _el$19 = _el$16.nextSibling;
        ref(() => {
          return (el) => {
            dots = el;
          };
        }, _el$17);
        insert(_el$17, createComponent(For, {
          get each() {
            return [...Array(n).keys()];
          },
          children: (i) => (() => {
            var _el$20 = _tmpl$122();
            _el$20.classList.toggle("active", !!(i === n - 3));
            return _el$20;
          })()
        }));
        insert(_el$18, createComponent(Chevron, {}));
        insert(_el$19, createComponent(For, {
          each: [
            {
              w: 70,
              right: false
            },
            {
              w: 50,
              right: true
            },
            {
              w: 62,
              right: false
            },
            {
              w: 56,
              right: true
            },
            {
              w: 44,
              right: false
            }
          ],
          children: (b) => (() => {
            var _el$21 = _tmpl$132();
            effect2(() => {
              return {
                e: b.w + "%",
                t: b.right ? "auto" : void 0
              };
            }, ({ e, t }, _p$) => {
              e !== _p$?.e && setStyleProperty(_el$21, "width", e);
              t !== _p$?.t && setStyleProperty(_el$21, "margin-left", t);
            });
            return _el$21;
          })()
        }));
        effect2(() => "pv " + (worm ? "rail-worm rail-head" : isDots ? "rail-dots" : "rail-line"), (_v$, _$p) => {
          className(_el$15, _v$, _$p);
        });
        return _el$15;
      }
    });
  }
  var Chips = (p) => {
    let input, box;
    const items = () => list2(p.spec.value);
    const add = () => {
      const have = items(), fresh2 = [];
      for (const raw of input.value.split(/[\n,]/)) {
        const c = raw.trim().replace(/\s+/g, " ");
        if (!c) continue;
        const el = box.children[have.indexOf(c)];
        if (el) {
          el.classList.add("flash");
          el.scrollIntoView({ block: "nearest" });
          setTimeout(() => el.classList.remove("flash"), 700);
        } else if (!fresh2.includes(c)) fresh2.push(c);
      }
      input.value = "";
      input.focus();
      if (!fresh2.length) return;
      setValue(p.spec, [...have, ...fresh2]);
      box.scrollTop = box.scrollHeight;
    };
    var _el$22 = _tmpl$142();
    var _el$23 = _el$22.firstChild;
    var _el$24 = _el$23.firstChild;
    var _el$25 = _el$24.nextSibling;
    var _el$26 = _el$23.nextSibling;
    _el$24.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        add();
      }
    });
    ref(() => {
      return (el) => {
        input = el;
      };
    }, _el$24);
    _el$25.addEventListener("click", add);
    ref(() => {
      return (el) => {
        box = el;
      };
    }, _el$26);
    insert(_el$26, createComponent(For, {
      get each() {
        return items();
      },
      children: (cmd, i) => (() => {
        var _el$27 = _tmpl$152();
        var _el$28 = _el$27.firstChild;
        var _el$29 = _el$28.nextSibling;
        setAttribute(_el$27, "data-tip", cmd);
        insert(_el$28, cmd);
        _el$29.addEventListener("click", () => setValue(p.spec, items().filter((_, at) => at !== i())));
        setAttribute(_el$29, "data-tip", "Remove " + cmd);
        setAttribute(_el$29, "aria-label", "Remove " + cmd);
        insert(_el$29, createComponent(XIcon, {}));
        return _el$27;
      })()
    }));
    effect2(() => {
      return {
        e: p.spec.placeholder || "",
        t: "Add to " + p.spec.label,
        a: !items().length
      };
    }, ({ e, t, a }, _p$) => {
      e !== _p$?.e && setAttribute(_el$24, "placeholder", e);
      t !== _p$?.t && setAttribute(_el$24, "aria-label", t);
      a !== _p$?.a && setAttribute(_el$26, "hidden", a);
    });
    return _el$22;
  };
  function ActBtn(p) {
    const [width, setWidth] = createSignal2("");
    let timer2;
    const arm = (w) => {
      clearTimeout(timer2);
      setWidth(w);
      flush();
    };
    var _el$30 = _tmpl$162();
    var _el$31 = _el$30.firstChild;
    _el$30.addEventListener("click", (e) => {
      if (p.danger && !width()) {
        arm(e.currentTarget.getBoundingClientRect().width + "px");
        timer2 = window.setTimeout(() => arm(""), 3e3);
        return;
      }
      if (width()) arm("");
      p.onGo();
    });
    insert(_el$30, createComponent(Icon, { get name() {
      return p.icon;
    } }), _el$31);
    insert(_el$31, (() => {
      var _c$2 = memo(() => {
        return !!width();
      });
      return () => {
        return _c$2() ? "Sure?" : p.label;
      };
    })());
    effect2(() => {
      return {
        e: !!Boolean(p.danger),
        t: !!Boolean(width()),
        a: width() || void 0,
        o: p.disabled,
        i: p.hidden,
        n: p.tip
      };
    }, ({ e, t, a, o, i, n }, _p$) => {
      e !== _p$?.e && _el$30.classList.toggle("danger", e);
      t !== _p$?.t && _el$30.classList.toggle("armed", t);
      a !== _p$?.a && setStyleProperty(_el$30, "min-width", a);
      o !== _p$?.o && setAttribute(_el$30, "disabled", o);
      i !== _p$?.i && setAttribute(_el$30, "hidden", i);
      n !== _p$?.n && setAttribute(_el$30, "data-tip", n);
    });
    return _el$30;
  }
  var act = (action2) => () => send({
    type: "action",
    action: action2
  });
  var Action = (p) => (() => {
    var _el$32 = _tmpl$172();
    insert(_el$32, createComponent(ActBtn, {
      get label() {
        return p.spec.button || "Open";
      },
      get icon() {
        return p.spec.icon || "edit";
      },
      get danger() {
        return p.spec.danger;
      },
      onGo: () => send({
        type: "action",
        action: p.spec.action || ""
      })
    }));
    return _el$32;
  })();
  var Service = (p) => (() => {
    var _el$33 = _tmpl$172();
    insert(_el$33, (() => {
      var _c$3 = memo(() => {
        return !!p.spec.ollama?.running;
      });
      return () => {
        return _c$3() ? createComponent(ActBtn, {
          label: "Stop",
          icon: "stop",
          danger: true,
          get onGo() {
            return act("stop");
          }
        }) : createComponent(ActBtn, {
          label: "Start",
          icon: "play",
          get onGo() {
            return act("start");
          }
        });
      };
    })());
    return _el$33;
  })();
  var Unload = (p) => {
    const loaded = () => p.spec.ollama?.loaded || [];
    const off = () => Boolean(p.spec.ollama?.known) && !loaded().length;
    var _el$34 = _tmpl$172();
    insert(_el$34, createComponent(ActBtn, {
      label: "Unload",
      icon: "eject",
      get onGo() {
        return act("unload");
      },
      get disabled() {
        return off();
      },
      get tip() {
        return memo(() => {
          return !!off();
        })() ? "Nothing loaded" : "Unload " + (p.spec.model || loaded()[0] || "the model");
      }
    }));
    return _el$34;
  };
  var Version = (p) => {
    const differs = () => Boolean(p.spec.agentVersion && p.spec.agentVersion !== p.spec.value);
    var _el$35 = _tmpl$182();
    var _el$36 = _el$35.firstChild;
    insert(_el$36, (() => {
      var _c$4 = memo(() => {
        return !!differs();
      });
      return () => {
        return _c$4() ? `ext ${text(p.spec.value)} · agent ${p.spec.agentVersion}` : text(p.spec.value);
      };
    })());
    insert(_el$35, createComponent(ActBtn, {
      label: "Update",
      icon: "download",
      get hidden() {
        return !differs();
      },
      get onGo() {
        return act("update");
      }
    }), null);
    effect2(() => !!differs(), (_v$, _$p) => {
      _v$ !== _$p && _el$36.classList.toggle("off", _v$);
    });
    return _el$35;
  };
  var Sources = (p) => {
    const on = () => list2(p.spec.value);
    const stuck = (v) => Boolean(p.spec.locked) || on().includes(v) && on().length === 1;
    var _el$37 = _tmpl$19();
    var _el$38 = _el$37.firstChild;
    var _el$39 = _el$38.nextSibling;
    insert(_el$38, createComponent(For, {
      get each() {
        return p.spec.options;
      },
      keyed: (o) => o.value,
      children: (o) => (() => {
        var _el$40 = _tmpl$20();
        var _el$41 = _el$40.firstChild;
        var _el$42 = _el$41.nextSibling;
        _el$40.addEventListener("click", () => {
          const v = o().value;
          if (!stuck(v)) send({
            type: "source",
            source: v,
            on: !on().includes(v)
          });
        });
        insert(_el$41, (() => {
          var _c$5 = memo(() => {
            return !!on().includes(o().value);
          });
          return () => {
            return _c$5() ? on().indexOf(o().value) + 1 : "";
          };
        })());
        insert(_el$42, () => {
          return o().label;
        });
        effect2(() => {
          return {
            e: o().value,
            t: tf(on().includes(o().value)),
            a: stuck(o().value) ? "true" : void 0
          };
        }, ({ e, t, a }, _p$) => {
          e !== _p$?.e && setAttribute(_el$40, "data-source", e);
          t !== _p$?.t && setAttribute(_el$40, "aria-pressed", t);
          a !== _p$?.a && setAttribute(_el$40, "aria-disabled", a);
        });
        return _el$40;
      })()
    }));
    insert(_el$39, () => {
      return !p.spec.locked && on().length === 1 ? "One must stay on" : "";
    });
    effect2(() => p.spec.label, (_v$, _$p) => {
      _v$ !== _$p && setAttribute(_el$38, "aria-label", _v$);
    });
    return _el$37;
  };
  var CONTROLS = {
    toggle: Toggle,
    text: Text,
    segmented: Segmented,
    chips: Chips,
    action: Action,
    version: Version,
    service: Service,
    unload: Unload,
    sources: Sources,
    prs: Prs
  };

  // src/settings/page/page.tsx
  var _tmpl$21 = /* @__PURE__ */ template(`<div class=meta><!><!>`);
  var _tmpl$24 = /* @__PURE__ */ template(`<button class="mini-ico ws"data-tip="Set for this workspace · clear"aria-label="Set for this workspace. Clear the workspace value">`);
  var _tmpl$34 = /* @__PURE__ */ template(`<button class=mini-ico data-tip="Changed · reset to default"aria-label="Reset to default">`);
  var _tmpl$44 = /* @__PURE__ */ template(`<span class=reload-note>Applies after a reload<button class=mini>Reload window`);
  var _tmpl$54 = /* @__PURE__ */ template(`<div class=row><div><div class=label><span></span></div><!><!>`);
  var _tmpl$64 = /* @__PURE__ */ template(`<div class="row graph-row">`);
  var _tmpl$73 = /* @__PURE__ */ template(`<p class=desc>`);
  var _tmpl$83 = /* @__PURE__ */ template(`<div class=card><h2><!><!>`);
  var _tmpl$93 = /* @__PURE__ */ template(`<section class=section role=tabpanel>`);
  var _tmpl$103 = /* @__PURE__ */ template(`<button class=tab role=tab><span>`);
  var _tmpl$113 = /* @__PURE__ */ template(`<button class=bar-btn>`);
  var PR_ROW = "action:try_pr";
  var root;
  var part = (id) => {
    const el = root.querySelector("#" + id);
    if (!el) throw new Error("no #" + id);
    return el;
  };
  var Meta = (p) => (() => {
    var _el$ = _tmpl$21();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.nextSibling;
    insert(_el$, (() => {
      var _c$ = memo(() => {
        return !!p.spec.workspaceSet;
      });
      return () => {
        return _c$() ? (() => {
          var _el$4 = _tmpl$24();
          _el$4.addEventListener("click", () => send({
            type: "reset",
            key: p.spec.key,
            scope: "workspace"
          }));
          insert(_el$4, createComponent(Icon, { name: "workspace" }));
          return _el$4;
        })() : createComponent(Show, {
          get when() {
            return s.changed[p.spec.key];
          },
          get children() {
            var _el$5 = _tmpl$34();
            _el$5.addEventListener("click", () => send({
              type: "reset",
              key: p.spec.key,
              scope: "user"
            }));
            insert(_el$5, createComponent(Icon, { name: "reset" }));
            return _el$5;
          }
        });
      };
    })(), _el$2);
    insert(_el$, (() => {
      var _c$2 = memo(() => {
        return !!p.spec.reload;
      });
      return () => {
        return _c$2() ? (() => {
          var _el$6 = _tmpl$44();
          var _el$7 = _el$6.firstChild;
          var _el$8 = _el$7.nextSibling;
          _el$8.addEventListener("click", () => send({ type: "reload_window" }));
          effect2(() => !!Boolean(s.needsReload[p.spec.key]), (_v$, _$p) => {
            _v$ !== _$p && _el$6.classList.toggle("on", _v$);
          });
          return _el$6;
        })() : void 0;
      };
    })(), _el$3);
    return _el$;
  })();
  function status(spec) {
    if (spec.control !== "service") return spec.description || "";
    const o = spec.ollama || {};
    return !o.known ? "" : !o.running ? "Not running" : "Running" + (o.loaded?.length ? " · " + o.loaded.join(", ") + " loaded" : "");
  }
  function Row(p) {
    const is = (...kinds) => kinds.includes(p.spec.control);
    const wide = () => is("chips", "segmented", "sources");
    const live = () => is("service", "version");
    const Control = () => createComponent(Show, {
      get when() {
        return CONTROLS[p.spec.control] || CONTROLS.text;
      },
      keyed: true,
      children: (C) => createComponent(C, { get spec() {
        return p.spec;
      } })
    });
    return memo(() => {
      return memo(() => {
        return !is("prs");
      })() ? (() => {
        var _el$9 = _tmpl$54();
        var _el$10 = _el$9.firstChild;
        var _el$11 = _el$10.firstChild;
        var _el$12 = _el$11.firstChild;
        var _el$13 = _el$11.nextSibling;
        var _el$14 = _el$13.nextSibling;
        insert(_el$12, () => {
          return p.spec.label;
        });
        insert(_el$11, createComponent(Meta, { get spec() {
          return p.spec;
        } }), null);
        insert(_el$10, (() => {
          var _c$3 = memo(() => {
            return !!live();
          });
          return () => {
            return _c$3() ? (() => {
              var _el$16 = _tmpl$73();
              insert(_el$16, () => {
                return status(p.spec);
              });
              return _el$16;
            })() : void 0;
          };
        })(), _el$13);
        insert(_el$10, (() => {
          var _c$4 = memo(() => {
            return !!wide();
          });
          return () => {
            return _c$4() ? createComponent(Control, {}) : void 0;
          };
        })(), _el$14);
        insert(_el$9, (() => {
          var _c$5 = memo(() => {
            return !wide();
          });
          return () => {
            return _c$5() ? createComponent(Control, {}) : void 0;
          };
        })(), null);
        effect2(() => {
          return {
            e: !!wide(),
            t: "set-" + p.spec.key,
            a: live() ? void 0 : p.spec.description || void 0
          };
        }, ({ e, t, a }, _p$) => {
          e !== _p$?.e && _el$9.classList.toggle("wide", e);
          t !== _p$?.t && setAttribute(_el$9, "id", t);
          a !== _p$?.a && setAttribute(_el$12, "data-tip", a);
        });
        return _el$9;
      })() : (() => {
        var _el$15 = _tmpl$64();
        insert(_el$15, createComponent(Control, {}));
        effect2(() => "set-" + p.spec.key, (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$15, "id", _v$);
        });
        return _el$15;
      })();
    });
  }
  var CardBox = (p) => (() => {
    var _el$17 = _tmpl$83();
    var _el$18 = _el$17.firstChild;
    var _el$19 = _el$18.firstChild;
    var _el$20 = _el$19.nextSibling;
    insert(_el$18, () => {
      return p.card.name;
    }, _el$19);
    insert(_el$18, (() => {
      var _c$6 = memo(() => {
        return !!p.card.graph;
      });
      return () => {
        return _c$6() ? createComponent(Refresh, {}) : void 0;
      };
    })(), _el$20);
    insert(_el$17, createComponent(For, {
      get each() {
        return p.card.keys;
      },
      children: (key) => createComponent(Show, {
        get when() {
          return s.rows[key];
        },
        children: (spec) => createComponent(Row, { get spec() {
          return spec();
        } })
      })
    }), null);
    effect2(() => !!p.card.graph, (_v$, _$p) => {
      _v$ !== _$p && _el$17.classList.toggle("graph-card", _v$);
    });
    return _el$17;
  })();
  var Sections = () => createComponent(For, {
    get each() {
      return layout();
    },
    children: (sec) => (() => {
      var _el$21 = _tmpl$93();
      insert(_el$21, createComponent(For, {
        get each() {
          return sec.cards;
        },
        children: (card) => createComponent(CardBox, { card })
      }));
      effect2(() => {
        return {
          e: sec.id,
          t: String(sec.cards.length),
          a: s.tab !== sec.id
        };
      }, ({ e, t, a }, _p$) => {
        e !== _p$?.e && setAttribute(_el$21, "id", e);
        t !== _p$?.t && setAttribute(_el$21, "data-cards", t);
        a !== _p$?.a && setAttribute(_el$21, "hidden", a);
      });
      return _el$21;
    })()
  });
  var Tabs = () => createComponent(For, {
    get each() {
      return layout();
    },
    children: (sec) => (() => {
      var _el$22 = _tmpl$103();
      var _el$23 = _el$22.firstChild;
      _el$22.addEventListener("click", () => showTab(sec.id));
      insert(_el$22, createComponent(Icon, { get name() {
        return sec.id.slice(4);
      } }), _el$23);
      insert(_el$23, () => {
        return sec.title;
      });
      effect2(() => {
        return {
          e: sec.id,
          t: sec.title,
          a: tf(s.tab === sec.id),
          o: s.tab === sec.id ? "0" : "-1"
        };
      }, ({ e, t, a, o }, _p$) => {
        e !== _p$?.e && setAttribute(_el$22, "data-sec", e);
        t !== _p$?.t && setAttribute(_el$22, "aria-label", t);
        a !== _p$?.a && setAttribute(_el$22, "aria-selected", a);
        o !== _p$?.o && setAttribute(_el$22, "tabindex", o);
      });
      return _el$22;
    })()
  });
  var BarBtn = (p) => (() => {
    var _el$24 = _tmpl$113();
    _el$24.addEventListener("click", () => p.onGo());
    insert(_el$24, createComponent(Icon, { get name() {
      return p.icon;
    } }));
    effect2(() => {
      return {
        e: !!Boolean(p.strong),
        t: p.id,
        a: p.tip,
        o: p.tip
      };
    }, ({ e, t, a, o }, _p$) => {
      e !== _p$?.e && _el$24.classList.toggle("strong", e);
      t !== _p$?.t && setAttribute(_el$24, "id", t);
      a !== _p$?.a && setAttribute(_el$24, "data-tip", a);
      o !== _p$?.o && setAttribute(_el$24, "aria-label", o);
    });
    return _el$24;
  })();
  var BarEnd = () => memo(() => {
    return memo(() => {
      return !!layout().length;
    })() ? [
      createComponent(BarBtn, {
        id: "openUserJson",
        icon: "json",
        tip: "Open user settings.json",
        onGo: () => send({
          type: "open_json",
          scope: "user"
        })
      }),
      createComponent(Show, {
        get when() {
          return s.hasWorkspace;
        },
        get children() {
          return createComponent(BarBtn, {
            id: "openWsJson",
            icon: "workspace",
            tip: "Open workspace settings.json",
            onGo: () => send({
              type: "open_json",
              scope: "workspace"
            })
          });
        }
      }),
      createComponent(BarBtn, {
        id: "navUpdate",
        icon: "download",
        tip: "Update mentat",
        strong: true,
        onGo: () => send({
          type: "action",
          action: "update"
        })
      })
    ] : void 0;
  });
  function showTab(want) {
    const id = layout().some((sec) => sec.id === want) ? want : "sec-agent";
    set((d) => {
      d.tab = id;
    });
    flush();
    host2.saveTab(id);
    if (sectionOf(PR_ROW) === id) shown();
  }
  var sectionOf = (key) => layout().find((sec) => sec.cards.some((c) => c.keys.includes(key)))?.id;
  function onTabKey(e) {
    const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0, all = layout();
    if (!step || !all.length) return;
    e.preventDefault();
    const to = all[(all.findIndex((sec) => sec.id === s.tab) + step + all.length) % all.length];
    if (!to) return;
    showTab(to.id);
    root.querySelector(`#secNav [data-sec="${to.id}"]`)?.focus();
  }
  var statusTimer;
  function flashStatus(t) {
    const el = part("status");
    el.textContent = t;
    el.classList.add("on");
    clearTimeout(statusTimer);
    statusTimer = window.setTimeout(() => el.classList.remove("on"), 1600);
  }
  var MODES = {
    ask: "m-ask",
    edit: "m-edit",
    auto: "m-auto",
    "shai-hulud": "m-worm"
  };
  function setMode(mode) {
    root.classList.remove(...Object.values(MODES));
    root.classList.add(MODES[mode || ""] || "m-edit");
  }
  function focusRow(key) {
    const tab = sectionOf(key), el = document.getElementById("set-" + key);
    if (!tab || !el) return;
    showTab(tab);
    el.scrollIntoView({ block: "nearest" });
    el.classList.add("flash");
    setTimeout(() => el.classList.remove("flash"), 900);
    if (key === PR_ROW) return;
    (el.querySelector("input") || el.querySelector(".toggle, .seg button"))?.focus();
  }
  function onHost(m) {
    switch (m.type) {
      case "state":
        if (applyState(m)) showTab(host2.savedTab() || "sec-agent");
        break;
      case "mode":
        setMode(m.mode);
        break;
      case "models":
        set((d) => {
          d.models = m.models || [];
        });
        flush();
        break;
      case "saved":
        flashStatus("Saved");
        break;
      case "prs":
        if (sectionOf(PR_ROW)) fill(m);
        break;
      case "pr_done":
        if (sectionOf(PR_ROW)) done(m);
        break;
      case "focus":
        focusRow(m.key);
        break;
    }
  }
  function mount(into, h) {
    root = into;
    connect(h);
    render(() => createComponent(Tabs, {}), part("secNav"));
    render(() => createComponent(Sections, {}), part("sections"));
    render(() => createComponent(BarEnd, {}), part("barEnd"));
    part("secNav").addEventListener("keydown", onTabKey);
    return onHost;
  }

  // src/settings/main.tsx
  listen(mount(document.body, host));
  host.post({ type: "ready" });

  // src/settings/selftest.tsx
  var selftest_exports = {};
  __export(selftest_exports, {
    draws: () => draws
  });

  // src/shared/selftest.tsx
  var _tmpl$25 = /* @__PURE__ */ template(`<button type=button>`);
  function draws() {
    const [n, setN] = createSignal2(1);
    const box = document.createElement("div"), shown2 = [];
    const stop = render(() => (() => {
      var _el$ = _tmpl$25();
      _el$.addEventListener("click", () => setN((x) => x + 1));
      insert(_el$, n);
      effect2(() => n(), (_v$, _$p) => {
        _v$ !== _$p && setAttribute(_el$, "data-n", _v$);
      });
      return _el$;
    })(), box);
    const button = box.querySelector("button");
    const look = () => {
      flush();
      shown2.push(`${button?.dataset.n}${box.textContent}`);
    };
    look();
    setN(5);
    look();
    button?.click();
    look();
    stop();
    return shown2.join();
  }

  // src/settings/settings.js
  window.mentatViews = { main: main_exports, selftest: selftest_exports };
})();
