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
  var __export = (target, all2) => {
    for (var name2 in all2)
      __defProp(target, name2, { get: all2[name2], enumerable: true });
  };

  // src/panel/main.tsx
  var main_exports = {};

  // src/panel/host.ts
  var vscode = acquireVsCodeApi();
  function post(m2) {
    vscode.postMessage(JSON.parse(JSON.stringify(m2)));
  }
  function saved() {
    return vscode.getState() || {};
  }
  function save(part4) {
    vscode.setState({ ...saved(), ...part4 });
  }
  function listen(on2) {
    window.addEventListener("message", ({ data: data2 }) => {
      const t = data2?.type;
      if (typeof t === "string") on2(data2);
    });
  }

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
      const s3 = l !== null;
      for (let e2 = 0; e2 < 2; e2++) {
        if (s3) append(l.rn[e2], n[e2]);
        this.rn[e2] = s3 || t?.[e2].length || this.rn[e2].length ? (t ? t[e2] : []).concat(s3 ? [] : n[e2], this.rn[e2]) : n[e2];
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
      let l = t.T?.Re, s3 = t.i === EFFECT_RENDER;
      if ((t.m & (STATUS_PENDING | STATUS_UNINITIALIZED)) === STATUS_PENDING && !(t.l & CONFIG_OVERRIDE) && (reasks(t) || !t.i && l && !l.P && resolveTx(l) === resolveTx(o._parent))) list(t, l = o);
      if (s3 && e.l & CONFIG_VERDICT) t.l |= CONFIG_VERDICT, t.R &= ~REACTIVE_LANE_DIRTY;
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
    const s3 = e.en;
    if (o !== null) o.en = s3;
    else n.Ze = s3;
    if (s3 !== null) s3.t = o;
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
    const s3 = n.R & REACTIVE_RECOMPUTING_DEPS;
    if (s3) {
      o = l !== null ? l.G : n.C;
      if (o !== null && o.S === e) {
        o.Ne = n.de;
        return n._ = o;
      }
    }
    const r = e.Ze;
    if (r !== null && r.u === n && (!s3 || r.Ne === n.de)) return;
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
    const visit2 = (e2) => {
      const r = t.has(e2);
      if (n(e2, r) !== false && !r) {
        t.add(e2);
        forEachDependent(e2, visit2);
      }
    };
    forEachDependent(e, visit2);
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
    walkDependents(e, (o, s3) => {
      if (s3 || // Another dependency may still carry the source. Not marked visited: that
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
    let s3 = false;
    if (typeof n === "object" && n !== null) {
      untrack(() => {
        o = n[Symbol.asyncIterator];
        s3 = !o && isThenable(n);
      });
    }
    if (!s3 && !o) {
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
      const s4 = holdWorkHook && pendingNodes.some((e2) => e2.ue !== NOT_PENDING);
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
      if (o2 || !s4) flush();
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
      let s4 = false;
      let u2 = false;
      let f = !r2;
      const close3 = () => {
        if (u2) return;
        u2 = true;
        try {
          const e2 = o2.return?.();
          if (isThenable(e2)) e2.then(void 0, () => {
          });
        } catch {
        }
      };
      cleanup(close3, r2);
      ext(e).Se = close3;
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
            s4 = true;
            asyncWrite(r4.value, iterateOrRelease);
          } else {
            u2 = true;
            if (s4) {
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
          s4 = true;
          return iterate();
        }
        return l2 && t3.done;
      };
      const l = iterate();
      f = false;
      return s4 || l;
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
    if (s3) {
      let t2 = false, r2 = false, o2, s4 = true;
      n.then((r3) => {
        if (s4) {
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
        if (s4) {
          o2 = e2;
          r2 = true;
        } else {
          handleError(e2);
          settleAutodispose();
        }
      });
      s4 = false;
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
    forEachDependent(e, (o, s3) => {
      o.ie = clock;
      if (o.l & CONFIG_REDERIVE || holdWorkHook && (o.l & CONFIG_VERDICT || r && o.l & CONFIG_STAGED_ERROR) && !(r && holdWorkHook(o, e)) || n === STATUS_PENDING && s3.Ne !== o.de) {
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
    const s3 = passLane;
    const r = laneRoot;
    const l = laneStageHook && (laneRoot = t && (s3 || r));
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
        s3?._parent.Pe != s3 && o2 & REACTIVE_RECOMPUTING_DEPS ? s3 : null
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
      D = !!(e.R & (l ? s3 || n || !(e.m & STATUS_PENDING) ? REACTIVE_JOINED | REACTIVE_STAGED_READ : 0 : REACTIVE_JOINED));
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
      if (laneStageHook) setPassLane(s3);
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
      const s4 = flushTransaction ?? passTx;
      const r2 = o2 && _ && !n || !!e.T?.Te || // In a flush that joined a hold, a recovery to the last good value is a
      // change of answer (D-41, S-53).
      !!(I && s4) || !!i || // Lane work on a node a held pass created has no screen: its value is a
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
        } else if (t ? !(s4 !== null && (D || creatorPass(A)?.R & REACTIVE_JOINED)) : n && e.ue === NOT_PENDING) {
          e.le = C;
        } else {
          e.ue = C;
          if (S) ext(e).Ve = true;
          if (I) e.T.Te = I;
          if (t) {
            holdNode(e, s4);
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
    if (laneStageHook) setPassLane(s3);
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
    const s3 = E?.transparent ?? false;
    const r = {
      id: inheritId(E, s3, context),
      l: (
        // CONFIG_FRAME for a render effect.
        o << 23 | (s3 ? CONFIG_TRANSPARENT : 0) | (E?.ownedWrite ? CONFIG_OWNED_WRITE : 0) | (E?.sync ? CONFIG_SYNC : 0) | (E?.xe ?? 0) | (snapshotCaptureActive && ownerInSnapshotScope(context) ? CONFIG_IN_SNAPSHOT_SCOPE : 0)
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
    const s3 = {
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
    return s3;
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
    const s3 = e.ue !== NOT_PENDING;
    if (!s3) queuePendingNode(e);
    else if (e.l & CONFIG_HELD && !globalQueue.Y) stashFlushed(e);
    e.ue = o && s3 && !(e.m & STATUS_UNINITIALIZED || e.T?.Te) && isSame(e, e.le, t) ? e.le : t;
    if (context !== null) notePromotedWrite(e);
    if (e.X !== void 0) e.ie = clock;
    if (s3 && e.we === notifyEpoch) return t;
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
    const run2 = () => {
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
                  run2();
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
    u.Z = run2;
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
    const s3 = typeof i?.keyed === "function" ? i.keyed : void 0;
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
      Xe: s3,
      ct: s3 || i?.keyed === false ? [] : void 0,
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
  function trySmallMove(t, e, i, s3) {
    const n = t.ot;
    const r = t.it - 1;
    const o = [];
    const f = [];
    const h = [];
    let c = 256;
    let a = s3;
    let l = s3;
    while (a <= r && l <= i - 1) {
      const t2 = n[a];
      const s4 = e[l];
      if (t2 === s4) {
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
        if (n[a + t3] === s4) {
          u = t3;
          break;
        }
      }
      c -= u === -1 ? d : u;
      let w2 = -1;
      d = Math.min(32 - f.length, i - 1 - l, c);
      for (let i2 = 1; i2 <= d; i2++) {
        if (e[l + i2] === t2) {
          w2 = i2;
          break;
        }
      }
      c -= w2 === -1 ? d : w2;
      if (u !== -1 && (w2 === -1 || u <= w2)) {
        while (u-- > 0) o.push(a++);
        continue;
      }
      if (w2 !== -1) {
        while (w2-- > 0) f.push(l++);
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
    return commitSmallMove(t, e, i, s3, o, f, h);
  }
  function commitSmallMove(t, e, i, s3, n, r, o) {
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
      for (c = s3 - 1; (c = f.indexOf(t2, c + 1)) !== -1; ) if (!n.includes(c)) return false;
    }
    const l = t.ht;
    const u = t.ln;
    const d = l.slice(0, i);
    const w2 = u.slice(0, i);
    for (let t2 = 0; t2 < o.length; t2 += 3) {
      const e2 = o[t2];
      const i2 = o[t2 + 1];
      if (e2 !== i2) {
        for (let s4 = 0; s4 < o[t2 + 2]; s4++) {
          d[i2 + s4] = l[e2 + s4];
          w2[i2 + s4] = u[e2 + s4];
        }
      }
    }
    for (c = 0; c < r.length; c++) {
      const t2 = r[c] >> 6;
      const e2 = n[r[c] & 63];
      d[t2] = l[e2];
      w2[t2] = u[e2];
    }
    t.ht = d;
    t.ln = w2;
    t.it = i;
    t.ot = e;
    for (h = 0; h < n.length; h++) {
      if (a === void 0 || !a[h]) u[n[h]].dispose();
    }
    return true;
  }
  function stageRemoval(t, e, i, s3, n, r, o, f, h) {
    const c = t.Xe;
    const a = t.ot;
    const l = t.ln;
    const u = [];
    let d = i;
    for (let w2 = i; w2 <= n; d++, w2++) {
      const n2 = c ? c(e[w2]) : e[w2];
      while (d <= s3 && (c ? c(a[d]) : a[d]) !== n2) u.push(l[d++]);
      if (d > s3) {
        o.fill(void 0);
        return null;
      }
      r[w2] = t.ht[d];
      o[w2 - i] = l[d];
      if (f) f[w2 - i] = t.ct[d];
      if (h) h[w2 - i] = t.lt[d];
    }
    for (; d <= s3; d++) u.push(l[d]);
    return u;
  }
  function commitWindow(t, e, i, s3, n, r, o, f, h) {
    const c = t.ln;
    const a = t.ct;
    const l = t.lt;
    const u = t.it;
    const d = i - u;
    let w2, p;
    if (d > 0) {
      c.length = i;
      if (a) a.length = i;
      if (l) l.length = i;
      for (w2 = u - 1, p = i - 1; w2 > n; w2--, p--) {
        c[p] = c[w2];
        if (a) a[p] = a[w2];
        if (l) l[p] = l[w2];
      }
    } else if (d < 0) {
      for (w2 = n + 1, p = r + 1; w2 < u; w2++, p++) {
        c[p] = c[w2];
        if (a) a[p] = a[w2];
        if (l) l[p] = l[w2];
      }
      c.length = i;
      if (a) a.length = i;
      if (l) l.length = i;
    }
    for (p = s3; p <= r; p++) {
      c[p] = o[p - s3];
      if (a) writeRow(a[p] = f[p - s3], e[p]);
      if (l) setSignal(l[p] = h[p - s3], p);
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
    for (let s3 = 0; s3 < t.it; s3++) {
      if (bindings(t.ln[s3], 0) === 1) {
        disposeChildren(t.ln[s3], true);
        i ||= [t.ot, t.ct, t.lt, t.ln, t.ht = t.ht.slice()];
        e || t.wt >= 0 && t.wt++;
      } else {
        if (i) for (const t2 of i) t2 && (t2[e] = t2[s3]);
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
    let s3, n, r, o, f, h = this.ct ? this.ut ? () => {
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
        for (s3 = 0; s3 <= n; s3++) c[s3] && disposeChildren(c[s3], true);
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
      let t2, c, a, l, u, d, w2, p, m2, O;
      for (t2 = 0, c = Math.min(this.it, e); t2 < c && (this.ot[t2] === i[t2] || this.ct && compare(this.Xe, this.ot[t2], i[t2])); t2++) {
        if (this.ct) writeRow(this.ct[t2], i[t2]);
      }
      for (c = this.it - 1, a = e - 1; c >= t2 && a >= t2 && (this.ot[c] === i[a] || this.ct && compare(this.Xe, this.ot[c], i[a])); c--, a--) ;
      if (t2 === e && this.it === e) {
        this.ot = i;
        return;
      }
      if (e <= this.it && c - t2 > 64 && this.ct === void 0 && this.lt === void 0) {
        const s4 = t2 + (a - t2 >> 1);
        const n2 = i[s4];
        const r2 = Math.min(c, s4 + 32);
        let o2 = Math.max(t2, s4 - 32);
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
        w2 = new Array(y);
        for (n = a; n >= t2; n--) {
          l = i[n];
          u = this.Xe ? this.Xe(l) : l;
          s3 = d.get(u);
          w2[n - t2] = s3 === void 0 ? -1 : s3;
          d.set(u, n);
        }
        for (s3 = t2; s3 <= c; s3++) {
          l = this.ot[s3];
          u = this.Xe ? this.Xe(l) : l;
          n = d.get(u);
          if (n !== void 0 && n !== -1) {
            A[n] = this.ht[s3];
            R[n - t2] = this.ln[s3];
            o && (o[n - t2] = this.ct[s3]);
            f && (f[n - t2] = this.lt[s3]);
            n = w2[n - t2];
            d.set(u, n);
          } else {
            (p ??= []).push(this.ln[s3]);
          }
        }
        try {
          for (n = t2; n <= a; n++) {
            if (R[n - t2] !== void 0) continue;
            (m2 ??= []).push(R[n - t2] = createOwner());
            if (false) ;
            r = n - t2;
            A[n] = runWithOwner(R[n - t2], h);
          }
        } catch (t3) {
          if (m2) for (s3 = 0; s3 < m2.length; s3++) disposeChildren(m2[s3], true);
          throw t3;
        }
      }
      for (s3 = 0; s3 < t2; s3++) A[s3] = this.ht[s3];
      for (n = a + 1; n < e; n++) A[n] = this.ht[n - _];
      commitWindow(this, i, e, t2, c, a, R, o, f);
      this.ht = A;
      this.it = e;
      this.ot = i;
      if (p) for (s3 = 0; s3 < p.length; s3++) p[s3].dispose();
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
    const s3 = e.h?.[n];
    if (s3 !== void 0) put(e, s3, t !== ABSENT);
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
    for (let e2 = 0, n2, s3; e2 < r; e2++) {
      if (l && (s3 = t.n?.[e2]) !== void 0) {
        n2 = i ? read(s3) : peek(s3, t, 1);
        if (n2 === null || typeof n2 !== "object") {
          if (n2 !== ABSENT) {
            o[e2] = n2;
            continue;
          }
        } else if (s3.pxv === n2) {
          o[e2] = s3.px;
          continue;
        } else if (!(n2 instanceof Box)) {
          const r2 = child(t, n2);
          if (signalHook !== null) noteParent(r2, t, e2);
          o[e2] = s3.px = r2;
          s3.pxv = n2;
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
      const s3 = frameRead2(r, l, i);
      if (s3 === null || typeof s3 !== "object")
        return s3 !== ABSENT ? s3 : polluting(r, n) ? void 0 : Reflect.get(protoOf(r.v) ?? {}, n, t);
      if (l.pxv === s3) return reach(r, l.px);
      if (s3 instanceof Box) return s3.d.get ? s3.d.get.call(t) : child(r, s3.d.value);
      const u = child(r, s3);
      if (signalHook !== null) noteParent(u, r, n);
      l.px = u;
      l.pxv = s3;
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
    const row2 = (n2) => e.l && L.ix(n2) !== -2;
    for (const n2 of keysOf(t)) if (e.n?.[n2] === void 0 && !row2(n2)) fix(nodeOf(e, n2), n2);
    for (const n2 of ownOf(e.v)) if (e.n?.[n2] === void 0 && !row2(n2)) nodeOf(e, n2, ABSENT);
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
    const l = session, s3 = i.ws;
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
      i.ws = s3;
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
    const s3 = t.get(o);
    if (s3 === void 0 || s3.c !== null || t.has(i) || resent(e, n, o)) return i;
    if (!s3.d && r !== null && e.rr === null && !l) return i;
    if (r !== null && !l) {
      const e2 = s3.w || s3.c !== null ? keyAt(r, s3) : r(o);
      if (e2 !== void 0 && e2 !== r(i)) return i;
    }
    s3.ws = e.ws;
    reconcileTarget(s3, i, r, 0);
    if (e.rr === null) s3.sv = i;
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
      const s4 = bumpFor, u2 = bumped;
      if (e.rr === null) bumpFor = e, bumped = false;
      let f = null;
      let c = null;
      let a = null;
      let d = null;
      for (let o3 = 0; o3 < n.length; o3++) {
        const l3 = n[o3];
        let s5 = o3 >= r2 ? ABSENT : d !== null ? d[o3] : void 0;
        if (o3 < r2 && d === null) s5 = !e.w && e.c === null && (s5 = e.v[o3]) !== void 0 ? s5 : curOf(e, o3);
        let u3 = o3 < r2 ? s5 : void 0;
        if (u3 === l3 && (typeof l3 !== "object" || l3 === null || !i.get(l3)?.w)) continue;
        if ((l3 != null || s5 === ABSENT) && kept(e, n, i, u3, l3)) continue;
        const E = t !== null && isWrappable(l3) ? t(l3) : void 0;
        if (E !== void 0 && (a !== null && o3 < r2 ? a[o3] : keyOf(i, t, u3)) !== E) {
          if (f === null) {
            f = /* @__PURE__ */ new Map();
            a = [];
            d = [];
            for (let n2 = o3; n2 < r2; n2++) {
              const r3 = d[n2] = n2 === o3 ? s5 : curOf(e, n2);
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
        else if (!Object.is(s5, S)) write(e, o3, S, s5);
      }
      sentFor = o2, sentSet = l2;
      for (let t2 = n.length; t2 < r2; t2++) write(e, t2, ABSENT);
      if (bumpFor === e) {
        const n2 = bumped;
        bumpFor = s4, bumped = u2;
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
    const s3 = Object.keys(n).length !== l.length;
    for (const r2 of l) {
      const o2 = curOf(e, r2);
      const l2 = n[r2];
      if (s3 && !propertyIsEnumerable.call(n, r2)) {
        if (!(o2 instanceof Box && !o2.d.enumerable && Object.is(o2.d.value, l2))) write(e, r2, new Box({
          value: l2,
          writable: true,
          enumerable: false,
          configurable: true
        }));
      } else if (typeof l2 !== "object" || l2 === null) {
        if (o2 !== l2) write(e, r2, l2, e.rr === null ? o2 : write);
      } else if (o2 !== l2 || i.get(l2)?.w) {
        const s4 = merge2(e, n, i, t, o2 === ABSENT ? void 0 : o2, l2);
        if (e.rr !== null) write(e, r2, s4);
        else if (!Object.is(o2, s4)) write(e, r2, s4, o2);
      }
    }
    const u = protoOf(n);
    if (e.c === null && u !== protoNow(e)) put(e, protoNode(e), () => u), e.w = true;
  }

  // node_modules/@solidjs/signals/dist/prod/store/projection.js
  var storeAsk = null;
  var protoOf2 = Object.getPrototypeOf;
  function wrapDraft(e, t, r, o, n, s3) {
    const mutate = (e2) => {
      if (!t()) return true;
      setWriteOverride(true);
      const o2 = question;
      if (s3 !== void 0) setQuestion(s3());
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
        return !o && l !== $STORE && isWrappable(a) ? wrapDraft(a, t, r, false, n, s3) : a;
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
    const s3 = getOwner();
    const i = e[$STORE];
    const l = i.rr;
    const a = l.run = (l.run || 0) + 1;
    if (observeFlightHook && (l.Tt || l.w)) {
      l.w = 0;
      s3.l &= ~CONFIG_VERDICT;
      if (passLane?._parent.Pe === passLane) setPassLane(null);
    }
    let c;
    const u = s3.Ie ? cloneState(i.v, i.s) : null;
    const asking = () => question || (s3.T !== null && s3.T.Ee !== null ? s3.T.ce : 0);
    const f = wrapDraft(
      e,
      () => l.run === a && !isDisposed(s3),
      n,
      i.s,
      // A write after the run returned (a continuation, a callback) arms the
      // drain itself when no landing will.
      () => {
        if (!(s3.m & STATUS_PENDING) && !s3.Ie) schedule();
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
        if ((!S || !(s3.m & STATUS_UNINITIALIZED)) && !(laneServedHook && s3.m & STATUS_PENDING && laneServedHook(s3, null, true))) settleFamily(l);
        if (n3) insertSubs(s3);
      };
      const land3 = (e2, t2, r3) => landBySetter(s3, e2, commit, t2, r3);
      const n2 = handleAsync(s3, c, land3, (e2, t2) => {
        if (S && s3.m & STATUS_UNINITIALIZED) return;
        if (t2) wakeFamily(l);
        else errorFamily(l, e2);
      });
      if (!s3.Ie) commit(n2, s3.m & (STATUS_PENDING | STATUS_ERROR));
    }, false);
    try {
      S ? storeRunDirect(pass) : pass();
    } catch (e2) {
      if (!S) e2 instanceof NotReadyError ? wakeFamily(l) : errorFamily(l, e2);
      throw e2;
    }
    if (s3.m & STATUS_PENDING && s3.T.Ee !== null && !s3.Ie && !S) wakeFamily(l);
    return s3;
  }
  function createProjectionInternal(e, t, r, o) {
    t ||= {};
    let n = null;
    if (isStoreProxy(t)) {
      n = t;
      const e2 = t[$STORE].v;
      t = Array.isArray(e2) ? [] : Object.create(Object.getPrototypeOf(e2));
    }
    const s3 = r?.key === void 0 ? "id" : r.key;
    const i = {
      map: /* @__PURE__ */ new WeakMap(),
      node: null,
      live: new Live(),
      st: familyStatus,
      It: !!r?.shallow,
      opt: o,
      // The row key, for a child paired after the adoption (store.ts
      // `adoptChild`, #3712) as the adoption pairs them.
      key: typeof s3 === "function" ? s3 : s3 === null ? null : (e2) => isWrappable(e2) ? e2[s3] : void 0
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
  function children(fn) {
    const c = createMemo(fn, {
      lazy: true
    });
    const memo2 = createMemo(() => flatten(c()), {
      lazy: true,
      sync: true
    });
    memo2.toArray = () => {
      const v3 = memo2();
      return Array.isArray(v3) ? v3 : v3 != null ? [v3] : [];
    };
    return memo2;
  }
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
  function createComponent(Comp, props, name2, loc) {
    return untrack(() => Comp(props || {}));
  }
  var narrowedError = (name2) => {
    throw `Stale read from <${name2}>.`;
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
    let shown7;
    return createMemo(() => {
      const c = condition(), run2 = shown7 = {};
      if (c) {
        const child2 = props.children;
        const fn = typeof child2 === "function" && child2.length > 0;
        return fn ? keyed ? untrack(() => child2(c), IS_DEV) : untrack(() => child2(() => {
          verdict && shown7 === run2 || condition() || narrowedError("Show");
          return conditionValue();
        }), IS_DEV) : child2;
      }
      return props.fallback;
    }, {
      sync: true
    });
  }
  function Switch(props) {
    const chs = children(() => props.children);
    const switchFunc = createMemo(() => {
      const mps = chs.toArray();
      let func = () => void 0;
      for (let i = 0; i < mps.length; i++) {
        const index = i;
        const mp = mps[i];
        if (mp == null) continue;
        const prevFunc = func;
        const conditionValue = createMemo(() => prevFunc() ? void 0 : mp.when, void 0);
        const condition = mp.keyed ? conditionValue : createMemo(conditionValue, {
          equals: (a, b) => !a === !b,
          sync: true
        });
        func = () => {
          const prev = prevFunc();
          if (prev) return prev;
          const c = condition();
          return c ? [index, c, conditionValue, mp] : void 0;
        };
      }
      return func;
    }, {
      sync: true
    });
    let shown7;
    return createMemo(() => {
      const sel = shown7 = switchFunc()();
      if (!sel) return props.fallback;
      const [index, value, conditionValue, mp] = sel;
      const child2 = mp.children;
      const fn = typeof child2 === "function" && child2.length > 0;
      return fn ? mp.keyed ? untrack(() => child2(value), IS_DEV) : untrack(() => child2(() => {
        verdict && shown7 === sel || untrack(switchFunc)()?.[0] === index || narrowedError("Match");
        return conditionValue();
      }), IS_DEV) : child2;
    }, {
      sync: true
    });
  }
  function Match(props) {
    return props;
  }

  // src/shared/format.ts
  function fmtElapsed(sec) {
    if (sec < 60) return sec + "s";
    if (sec < 3600) return Math.floor(sec / 60) + "m " + String(sec % 60).padStart(2, "0") + "s";
    return Math.floor(sec / 3600) + "h " + String(Math.floor(sec / 60) % 60).padStart(2, "0") + "m";
  }
  var clock2 = (at2) => new Date(at2).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  function shortDur(seconds) {
    const s3 = Math.max(0, Math.floor(seconds));
    return s3 < 60 ? s3 + "s" : s3 < 3600 ? Math.floor(s3 / 60) + "m" : s3 >= 86400 ? Math.floor(s3 / 86400) + "d" : Math.floor(s3 / 3600) + "h" + String(Math.floor(s3 % 3600 / 60)).padStart(2, "0");
  }
  function fmtDur(ms) {
    const s3 = ms / 1e3;
    return s3 < 10 ? s3.toFixed(1) + "s" : fmtElapsed(Math.round(s3));
  }
  function firstLine(t) {
    return ((t || "").split("\n").map((x) => x.trim()).find(Boolean) || "").slice(0, 120);
  }
  function shortTitle(text2) {
    let t = firstLine(text2).replace(/^\/\S+\s*/, "") || "Work on the request";
    if (t.length > 60) t = t.slice(0, 60).replace(/\s+\S*$/, "") + "…";
    return t.charAt(0).toUpperCase() + t.slice(1);
  }
  function cleanOut(t) {
    return (t || "").replace(/\x1b\[[0-9;?]*[A-Za-z]/g, "").replace(/\r\n/g, "\n").replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/g, "");
  }

  // src/panel/store.ts
  var [s, set] = createStore2({
    now: Date.now(),
    busy: false,
    stopping: false,
    hasOrchestrator: false,
    incognito: false,
    curMode: "edit",
    autoPreset: null,
    handsOffFolders: null,
    log: [],
    welcome: false,
    editing: null,
    pastJobs: [],
    jobs: [],
    curJob: 0,
    splitJob: 0,
    editorJob: 0,
    pop: null,
    live: { action: "Thinking", label: "", detail: false, time: "", needs: false, play: "" },
    curAction: "Thinking",
    stall: "",
    gilb: false,
    queuedTasks: [],
    queuePaused: false,
    shownDiff: "",
    runs: {},
    shownRun: "",
    quote: "",
    pendingImages: [],
    drafting: false,
    modelName: "",
    ctxTotal: 32768,
    ctxEstimate: 0,
    ctxUsed: 0,
    pastChats: [],
    chatNow: null
  });
  function put2(change2) {
    set((x) => {
      change2(x);
    });
    flush();
  }
  var v = {
    isPlan: false,
    pickedMode: void 0,
    // a mode clicked before the agent's "ready" event: that event must not undo it
    clearsDrawn: 0,
    // chats the panel emptied itself, before the agent's own "cleared" comes back
    quotePin: saved().quotePin ?? -1,
    // set by __mentat.pin(), so mockups and their real renders show the same quote
    lastEventAt: Date.now(),
    runStart: 0,
    workStart: 0,
    runAsk: 0,
    // the message (an item) that began the run, 0 while nothing runs
    curPhase: "",
    toolName: "",
    toolCmd: "",
    cmdOpen: false,
    curReply: 0,
    // the reply being streamed (an item), 0 for none
    curRaw: "",
    // its text so far
    curShown: 0,
    // how much of it is drawn
    pendingThink: "",
    cpJob: 0,
    // the last job with checkpoints: an undo made after its run still shows there
    ovFrom: false,
    // the open worker was opened from the Overview, so Back returns there
    pinnedLook: saved().quotePin === void 0 ? null : true
    // pinned with the quote: a test window counts as looked at
  };
  var jobEvents = /* @__PURE__ */ new Map();
  var itemEl = /* @__PURE__ */ new Map();
  var markEl = /* @__PURE__ */ new Map();
  var jobOf = (id) => s.jobs.find((j) => j.id === id);
  var curJob = () => s.curJob ? jobOf(s.curJob) : void 0;
  function putJob(id, change2) {
    put2((x) => {
      const j = x.jobs.find((y) => y.id === id);
      if (j) change2(j);
    });
  }
  var ids = 0;
  var newId = () => ++ids;
  function add(item, after = 0) {
    const id = newId();
    put2((x) => {
      const at2 = after ? x.log.findIndex((i) => i.id === after) : -1;
      x.log.splice(at2 < 0 ? x.log.length : at2 + 1, 0, { ...item, id });
    });
    return id;
  }
  function putItem(id, k, change2) {
    put2((x) => {
      const i = x.log.find((y) => y.id === id);
      if (i && is(i, k)) change2(i);
    });
  }
  function is(i, k) {
    return i.k === k;
  }
  function all(k) {
    const out = [];
    for (const i of s.log) if (is(i, k)) out.push(i);
    return out;
  }
  function ofLog(read2) {
    const log2 = s.log;
    void log2.length;
    return untrack(() => read2(log2));
  }
  function drop(id) {
    put2((x) => {
      const at2 = x.log.findIndex((i) => i.id === id);
      if (at2 >= 0) x.log.splice(at2, 1);
    });
    itemEl.delete(id);
  }
  function setLog(items2) {
    itemEl.clear();
    put2((x) => {
      x.log = items2;
    });
  }
  var ovPending = () => ofLog(() => all("card")).filter((c) => c.state === "open");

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
  var $$EVENT_TUPLE = /* @__PURE__ */ Symbol();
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
    let state2 = delegatedContainers.get(container);
    if (!state2) delegatedContainers.set(container, state2 = {
      owners: /* @__PURE__ */ new Map(),
      handlers: /* @__PURE__ */ new Map()
    });
    state2.owners.set(owner, (state2.owners.get(owner) || 0) + 1);
    delegatedEvents.forEach((name2) => attachDelegatedEvent(name2, container, state2));
  }
  function unregisterDelegatedContainer(container, owner = container) {
    const state2 = delegatedContainers.get(container);
    if (!state2) return;
    const count2 = state2.owners.get(owner);
    if (count2 > 1) state2.owners.set(owner, count2 - 1);
    else state2.owners.delete(owner);
    if (state2.owners.size) return;
    state2.handlers.forEach((handler, name2) => {
      container.removeEventListener(name2, resetDelegatedEvent, true);
      container.removeEventListener(name2, handler);
    });
    delegatedContainers.delete(container);
  }
  function resetDelegatedEvent(e) {
    delete e[$$EVENT_OWNER];
  }
  function attachDelegatedEvent(name2, container, state2) {
    if (state2.handlers.has(name2)) return;
    const handler = (e) => eventHandler(e, container, state2);
    state2.handlers.set(name2, handler);
    container.addEventListener(name2, resetDelegatedEvent, true);
    container.addEventListener(name2, handler);
  }
  var shadowHost = (node) => node.nodeType === 11 ? node.host : void 0;
  var parentOf = (node) => node._$host || node.parentNode || shadowHost(node);
  function findOwner(node, state2) {
    let distance = 0;
    while (node) {
      if (state2.owners.has(node)) return {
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
  function reclaimAttribute(node, name2) {
    if (claimHandlers !== null && node._$claimed && claimAttributeSets.some((set5) => set5.includes(name2.slice(name2.indexOf(":") + 1)))) runClaimHandlers(claimHandlers, node);
  }
  function claimElement(node, owner) {
    if (claimHandlers !== null && !node._$claimed) {
      node._$claimed = true;
      if (owner === void 0) runClaimHandlers(claimHandlers, node);
      else runWithOwner(owner, () => runClaimHandlers(claimHandlers, node));
    }
    return node;
  }
  function setAttribute(node, name2, value) {
    if (isHydrating(node)) return;
    const selectMultiple = name2 === "multiple" && node.localName === "select";
    if (value == null || value === false) node.removeAttribute(name2);
    else {
      node.setAttribute(name2, value === true ? "" : value);
      if (selectMultiple && !node._$multiple) {
        const options = node.options;
        for (let i = 0; i < options.length; i++) {
          if (options[i].defaultSelected) options[i].selected = true;
        }
      }
    }
    if (selectMultiple) node._$multiple = true;
    reclaimAttribute(node, name2);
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
  function addEvent(node, name2, handler, delegate) {
    if (delegate) {
      const key = EVENT_KEY + name2;
      let data2;
      if (Array.isArray(handler)) {
        data2 = handler[1];
        node[key] = handler[0];
      } else node[key] = handler;
      node[`${key}Data`] = data2;
      return;
    }
    if (Array.isArray(handler)) {
      const handlerFn = handler[0];
      const listener = (e) => handlerFn.call(node, handler[1], e);
      listener[$$EVENT_TUPLE] = handler;
      node.addEventListener(name2, listener);
      return listener;
    }
    node.addEventListener(name2, handler, typeof handler !== "function" && handler);
    return handler;
  }
  function style(node, value, prev) {
    if (isHydrating(node)) return;
    if (!value) {
      if (prev || node._$styles) {
        setAttribute(node, "style");
        node._$styles = void 0;
      }
      return;
    }
    const nodeStyle = node.style;
    if (typeof value === "string") {
      node._$styles = void 0;
      return nodeStyle.cssText = value;
    }
    if (typeof prev === "string") {
      nodeStyle.cssText = "";
      prev = void 0;
    }
    let applied = node._$styles;
    if (!applied) {
      applied = node._$styles = prev ? {
        ...prev
      } : {};
    }
    let v3, s3;
    for (s3 in applied) {
      if (!hasOwn2.call(value, s3) || value[s3] == null) {
        nodeStyle.removeProperty(s3);
        delete applied[s3];
      }
    }
    for (s3 in value) {
      if (!hasOwn2.call(value, s3)) continue;
      v3 = value[s3];
      if (v3 != null && v3 !== applied[s3]) {
        nodeStyle.setProperty(s3, v3);
        applied[s3] = v3;
      }
    }
  }
  function readShallow(value) {
    if (value === null || typeof value !== "object") return value;
    if (Array.isArray(value)) return value.map(readShallow);
    if (value[$PROXY] !== value) return value;
    const keys2 = Reflect.ownKeys(value);
    const out = {};
    for (let i = 0; i < keys2.length; i++) {
      const k = keys2[i];
      if (typeof k === "string") out[k] = value[k];
    }
    return out;
  }
  function setStyleProperty(node, name2, value) {
    if (isHydrating(node)) return;
    value != null ? node.style.setProperty(name2, value) : node.style.removeProperty(name2);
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
      const result = {}, keys2 = Object.keys(classList);
      for (let i = 0, len = keys2.length; i < len; i++) {
        const key = keys2[i];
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
  function eventHandler(e, container, state2) {
    if (hydrationRt !== null && hydrationRt.dedupEvent(e)) return;
    const prev = e[$$EVENT_OWNER];
    let resumeNode;
    if (prev) {
      if (prev === true || prev === container || !container.contains(prev)) return;
      resumeNode = prev;
    }
    const owner = state2.owners.size === 1 && state2.owners.has(container) ? container : findOwner(e.target, state2)?.owner;
    if (!owner) return;
    if (owner === resumeNode) return;
    e[$$EVENT_OWNER] = owner;
    let node = resumeNode || e.target;
    const key = EVENT_KEY + e.type;
    const define = (name2, value) => Object.defineProperty(e, name2, {
      configurable: true,
      value
    });
    const handleNode = () => {
      const handler = node[key];
      if (handler && !node.disabled) {
        define("currentTarget", node);
        const data2 = node[`${key}Data`];
        data2 !== void 0 ? handler.call(node, data2, e) : typeof handler === "function" ? handler.call(node, e) : handler.handleEvent(e);
        if (e.cancelBubble) return;
      }
      const host2 = shadowHost(node);
      host2 && !host2._$host && node.contains(e.target) && define("target", host2);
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
    const items2 = [].concat(value ?? []);
    let kept2;
    current.forEach((n, k) => {
      const at2 = items2.indexOf(current[k - 1]) + 1;
      if (items2.includes(n)) n._$u = 0;
      else if (n._$u && n.data != "" + items2[at2]) {
        items2.splice(at2, 0, n);
        kept2 = items2;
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
      const items2 = [].concat(value);
      if (items2.every((n) => (n === tracked[0] && tracked.shift(), n?.parentNode === parent)) && !tracked.length) return value;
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
    const first2 = parent.firstChild;
    return first2 !== null && first2.nodeType === 3 && parent.lastChild === first2;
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
      const first2 = parent.firstChild;
      if (first2 && first2.nodeType === 3) first2.remove();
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

  // src/shared/dom.ts
  function byId(id, kind = HTMLElement) {
    const e = document.getElementById(id);
    if (!(e instanceof kind)) throw new Error("no #" + id + " on this page");
    return e;
  }
  var lessMotion = () => document.body.classList.contains("vscode-reduce-motion") || matchMedia("(prefers-reduced-motion: reduce)").matches;
  function closest(e, sel) {
    const x = e.target instanceof Element ? e.target.closest(sel) : null;
    return x instanceof HTMLElement ? x : null;
  }
  function nodes(html) {
    const t = document.createElement("template");
    t.innerHTML = html;
    return Array.from(t.content.childNodes);
  }
  function watch(value, apply3) {
    createRoot2(() => createEffect2(value, (v3) => {
      apply3(v3);
    }));
  }

  // src/shared/chat/icons.tsx
  var _tmpl$ = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-linecap=round stroke-linejoin=round><path>`);
  var _tmpl$2 = /* @__PURE__ */ template(`<svg class=ctx-ring viewBox="0 0 14 14"><circle class=bg cx=7 cy=7 r=5.2>`);
  var _tmpl$3 = /* @__PURE__ */ template(`<svg><circle class=fg cx=7 cy=7 r=5.2></svg>`, 2);
  var _tmpl$4 = /* @__PURE__ */ template(`<svg class=m-ico viewBox="0 0 24 24"fill=none><path d="M12 2C12.6 7.5 16.5 11.4 22 12C16.5 12.6 12.6 16.5 12 22C11.4 16.5 7.5 12.6 2 12C7.5 11.4 11.4 7.5 12 2Z"fill=currentColor>`);
  var _tmpl$5 = /* @__PURE__ */ template(`<svg class=m-ico viewBox="0 0 24 24"fill=none><path d="M12 2.5L19.8 7V17L12 21.5L4.2 17V7L12 2.5Z"stroke=currentColor stroke-width=2 fill=none></path><path d="M12 7L16.2 12L12 17L7.8 12L12 7Z"fill=currentColor>`);
  var _tmpl$6 = /* @__PURE__ */ template(`<svg class=m-ico viewBox="0 0 24 24"fill=none stroke=var(--m-teal) stroke-width=1.9><circle cx=12 cy=12 r=8.5></circle><path d="M12 3.5v17M4.6 7.8l14.8 8.4M19.4 7.8L4.6 16.2"opacity=0.85></path><circle cx=12 cy=12 r=2.6 fill=var(--vscode-editor-background)>`);
  var _tmpl$7 = /* @__PURE__ */ template(`<svg class=m-ico viewBox="0 0 24 24"fill=none><circle cx=12 cy=12 r=6 fill=currentColor opacity=0.6>`);
  var MORE = "M4 8h.01M8 8h.01M12 8h.01";
  var DOWN = "M8 3v9.6M4.7 9.2c1.7.7 2.8 1.8 3.3 3.4.5-1.6 1.6-2.7 3.3-3.4";
  var RIGHT = "M3.4 8h9.2M9.2 4.7c.7 1.7 1.8 2.8 3.4 3.3-1.6.5-2.7 1.6-3.4 3.3";
  var UP = "M8 12.6V3M4.7 6.4c1.7-.7 2.8-1.8 3.3-3.4.5 1.6 1.6 2.7 3.3 3.4";
  var ENTER = "M12.6 4v2.6a2 2 0 0 1-2 2H4M6.4 6C5.8 7.4 5 8.2 3.6 8.6 5 9 5.8 9.8 6.4 11.2";
  var LEFT = "M12.6 8H3.4M6.8 4.7C6.1 6.4 5 7.5 3.4 8c1.6.5 2.7 1.6 3.4 3.3";
  var UNDO = "M6.6 3C5.9 4.7 4.8 5.8 3.2 6.3c1.6.5 2.7 1.6 3.4 3.3M3.4 6.3h5.4a3.5 3.5 0 0 1 0 7H6";
  var REDO = "M9.4 3c.7 1.7 1.8 2.8 3.4 3.3-1.6.5-2.7 1.6-3.4 3.3M12.6 6.3H7.2a3.5 3.5 0 0 0 0 7H10";
  var BURST = "M8 2v3M8 11v3M2 8h3M11 8h3M4 4l2 2M10 10l2 2M12 4l-2 2M6 10l-2 2";
  var ROCKET = ["M13.6 2.4c-4.2 0-6.8 2.1-8.2 5.4l2.8 2.8c3.3-1.4 5.4-4 5.4-8.2z", "M5.6 7.4 2.6 8 4.4 5.6 7 5.2M8.6 10.4 8 13.4l2.4-1.8.4-2.6M4.6 11.4 2.6 13.4"];
  var LineIcon = (p) => (() => {
    var _el$ = _tmpl$();
    var _el$2 = _el$.firstChild;
    effect2(() => {
      return {
        e: p.w,
        t: p.d
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && setAttribute(_el$, "stroke-width", e);
      t !== _p$?.t && setAttribute(_el$2, "d", t);
    });
    return _el$;
  })();
  var RING_LEN = 2 * Math.PI * 5.2;
  var Ring = (p) => (() => {
    var _el$3 = _tmpl$2();
    insert(_el$3, (() => {
      var _c$ = memo(() => {
        return p.pct > 0;
      });
      return () => {
        return _c$() ? (() => {
          var _el$5 = _tmpl$3();
          effect2(() => {
            return {
              e: RING_LEN.toFixed(2),
              t: (RING_LEN * (1 - p.pct)).toFixed(2)
            };
          }, ({ e, t }, _p$) => {
            e !== _p$?.e && setAttribute(_el$5, "stroke-dasharray", e);
            t !== _p$?.t && setAttribute(_el$5, "stroke-dashoffset", t);
          });
          return _el$5;
        })() : void 0;
      };
    })(), null);
    return _el$3;
  })();
  var Gemma = () => _tmpl$4();
  var Qwen = () => _tmpl$5();
  var Gpt = () => _tmpl$6();
  var Other = () => _tmpl$7();
  function family(name2) {
    const low3 = name2.toLowerCase();
    if (low3.includes("gemma") || low3.includes("gemini")) return "gemma";
    if (low3.includes("qwen")) return "qwen";
    return low3.includes("gpt") ? "gpt" : "";
  }
  var ModelIcon = (p) => memo(() => {
    return memo(() => {
      return family(p.name) !== "gemma";
    })() ? memo(() => {
      return memo(() => {
        return family(p.name) !== "qwen";
      })() ? memo(() => {
        return memo(() => {
          return family(p.name) !== "gpt";
        })() ? createComponent(Other, {}) : createComponent(Gpt, {});
      }) : createComponent(Qwen, {});
    }) : createComponent(Gemma, {});
  });

  // src/shared/Keycap.tsx
  var _tmpl$8 = /* @__PURE__ */ template(`<kbd class=keys aria-hidden=true>`);
  var _tmpl$22 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.8 stroke-linecap=round stroke-linejoin=round>`);
  var _tmpl$32 = /* @__PURE__ */ template(`<span>`);
  var MAC = navigator.platform.startsWith("Mac");
  var CHORD = MAC ? "Cmd Enter" : "Ctrl Enter";
  var CHORD_NAME = MAC ? "Meta+Enter" : "Control+Enter";
  var isChord = (e) => e.key === "Enter" && !e.shiftKey && !e.altKey && !e.isComposing && (MAC ? e.metaKey && !e.ctrlKey : e.ctrlKey && !e.metaKey);
  var DRAWN = {
    Enter: `<path d="${ENTER}"/>`,
    Shift: '<path d="M8 3 3.4 8h2.4v4.4h4.4V8h2.4z"/>'
  };
  var Keycap = (p) => (() => {
    var _el$ = _tmpl$8();
    insert(_el$, createComponent(For, {
      get each() {
        return p.keys.split(" ");
      },
      keyed: false,
      children: (k) => memo(() => {
        return memo(() => {
          return k() in DRAWN;
        })() ? (() => {
          var _el$2 = _tmpl$22();
          effect2(() => DRAWN[k()], (_v$) => {
            _el$2.innerHTML = _v$;
          });
          return _el$2;
        })() : (() => {
          var _el$3 = _tmpl$32();
          insert(_el$3, k);
          return _el$3;
        })();
      })
    }));
    return _el$;
  })();

  // src/panel/first.ts
  var first = "";
  var isFirst = () => !!first && input.value === first;
  function setFirst(text2) {
    if (text2 !== first && isFirst()) setInput(text2);
    first = text2;
  }
  function offerFirst() {
    if (first && !input.value) setInput(first);
  }
  function dropFirst() {
    if (isFirst()) setInput("");
  }
  function focusFirst() {
    if (!isFirst() || document.activeElement !== document.body) return;
    input.setSelectionRange(first.length, first.length);
    input.focus({ preventScroll: true });
  }
  function mountFirst() {
    first = input.value;
    syncSendState();
    requestAnimationFrame(() => {
      if (document.hasFocus()) focusFirst();
    });
    window.addEventListener("focus", focusFirst);
  }

  // src/panel/place.ts
  var has = (cls) => document.body.classList.contains(cls);
  var inTab = has("in-tab");
  var isDetails = has("details");

  // src/shared/chat/Composer.tsx
  var _tmpl$9 = /* @__PURE__ */ template(`<div class=composer-wrap><div><textarea rows=1></textarea><div class=composer-bar><button data-tip="Send (Enter)"aria-label=Send></button></div></div><!>`);
  var MAX_HEIGHT = 140;
  function Composer(p) {
    const [text2, setText] = createSignal2("");
    let input2;
    function fit() {
      if (!input2) return;
      input2.style.height = "";
      if (input2.value) input2.style.height = Math.min(MAX_HEIGHT, input2.scrollHeight) + "px";
    }
    function put5(value) {
      if (input2) input2.value = value;
      setText(value);
    }
    function submit() {
      const value = input2 ? input2.value.trim() : "";
      if (!value || p.disabled) return;
      p.onSend(value);
      put5("");
      fit();
    }
    var _el$ = _tmpl$9();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.firstChild;
    var _el$4 = _el$3.nextSibling;
    var _el$5 = _el$4.firstChild;
    var _el$6 = _el$2.nextSibling;
    insert(_el$, () => {
      return p.top;
    }, _el$2);
    _el$3.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        submit();
      }
    });
    _el$3.addEventListener("input", (e) => {
      setText(e.currentTarget.value);
      fit();
    });
    ref(() => {
      return (el) => {
        input2 = el;
        p.handle({
          input: el,
          sendText: (t) => {
            put5(t);
            submit();
          }
        });
      };
    }, _el$3);
    _el$5.addEventListener("click", submit);
    insert(_el$5, createComponent(LineIcon, {
      d: ENTER,
      w: 1.4
    }));
    insert(_el$, () => {
      return p.children;
    }, _el$6);
    effect2(() => {
      return {
        e: readShallow(["composer-card", p.cls.card]),
        t: readShallow(p.cls.input),
        a: p.placeholder,
        o: p.disabled,
        i: readShallow([
          "icon-btn send-btn",
          p.cls.send,
          { ready: !p.disabled && !!text2().trim() }
        ])
      };
    }, ({ e, t, a, o, i }, _p$) => {
      className(_el$2, e, _p$?.e);
      className(_el$3, t, _p$?.t);
      a !== _p$?.a && setAttribute(_el$3, "placeholder", a);
      o !== _p$?.o && setAttribute(_el$3, "disabled", o);
      className(_el$5, i, _p$?.i);
    });
    return _el$;
  }

  // src/shared/chat/Logo.tsx
  var _tmpl$10 = /* @__PURE__ */ template(`<svg><g class=lg-turn><g transform="rotate(-45 12 12)"><path class=lg-a d="M22 7 H10 Q7 7 7 10 V17"></path><path class=lg-b d="M2 17 H14 Q17 17 17 14 V7"></path></g><path class=lg-slash pathLength=1 d="M14 4.5 10 19.5"></svg>`, 2);
  var _tmpl$23 = /* @__PURE__ */ template(`<svg><g class=lg-code><g transform="rotate(-45 12 12)"stroke-dasharray="0 7.4 14 40"><path transform="translate(-2.1 -2.1)"d="M22 7 H10 Q7 7 7 10 V17"></path><path transform="translate(2.1 2.1)"d="M2 17 H14 Q17 17 17 14 V7"></path></g><path d="M14 4.5 10 19.5"></svg>`, 2);
  var LogoShapes = () => [_tmpl$10(), _tmpl$23()];

  // src/shared/chat/Live.tsx
  var _tmpl$11 = /* @__PURE__ */ template(`<svg class="work-icon active"viewBox="0 0 24 24"fill=none stroke=currentColor stroke-width=2.6 stroke-linecap=butt>`);
  var _tmpl$24 = /* @__PURE__ */ template(`<div class=live-status><div class=live-lines><span class=live-act></span><span class=live-quote></span></div><span class=live-time>`);
  var Sigil = (p) => (() => {
    var _el$ = _tmpl$11();
    insert(_el$, createComponent(LogoShapes, {}));
    effect2(() => p.play || void 0, (_v$, _$p) => {
      _v$ !== _$p && setAttribute(_el$, "data-play", _v$);
    });
    return _el$;
  })();
  var Live2 = (p) => (() => {
    var _el$2 = _tmpl$24();
    var _el$3 = _el$2.firstChild;
    var _el$4 = _el$3.firstChild;
    var _el$5 = _el$4.nextSibling;
    var _el$6 = _el$3.nextSibling;
    _el$2.addEventListener("keydown", (e) => {
      if (e.key === "Enter") p.onClick?.();
    });
    _el$2.addEventListener("click", () => p.onClick?.());
    insert(_el$2, () => {
      return p.icon ?? createComponent(Sigil, { get play() {
        return p.play;
      } });
    }, _el$3);
    insert(_el$4, () => {
      return p.act;
    });
    insert(_el$5, () => {
      return p.detail ?? p.quote;
    });
    insert(_el$6, () => {
      return p.time;
    });
    effect2(() => {
      return {
        e: !!p.on,
        t: p.ids?.box,
        a: p.button ? "button" : void 0,
        o: p.button ? 0 : void 0,
        i: p.ids?.act,
        n: !!(p.detail !== void 0),
        s: p.ids?.detail,
        h: p.detail ?? p.quote,
        r: p.ids?.time
      };
    }, ({ e, t, a, o, i, n, s: s3, h, r }, _p$) => {
      e !== _p$?.e && _el$2.classList.toggle("on", e);
      t !== _p$?.t && setAttribute(_el$2, "id", t);
      a !== _p$?.a && setAttribute(_el$2, "role", a);
      o !== _p$?.o && setAttribute(_el$2, "tabindex", o);
      i !== _p$?.i && setAttribute(_el$4, "id", i);
      n !== _p$?.n && _el$5.classList.toggle("detail", n);
      s3 !== _p$?.s && setAttribute(_el$5, "id", s3);
      h !== _p$?.h && setAttribute(_el$5, "data-tip", h);
      r !== _p$?.r && setAttribute(_el$6, "id", r);
    });
    return _el$2;
  })();

  // src/shared/chat/Rail.tsx
  var _tmpl$12 = /* @__PURE__ */ template(`<div class=turn-rail><div class=turn-dots></div><button class=jump-latest data-tip="Jump to latest"aria-label="Jump to latest">`);
  var Rail = (p) => (() => {
    var _el$ = _tmpl$12();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.nextSibling;
    ref(() => {
      return (el) => p.ref(el);
    }, _el$);
    insert(_el$3, createComponent(LineIcon, {
      d: DOWN,
      w: 1.4
    }));
    return _el$;
  })();

  // src/shared/chat/scroller.ts
  function part(rail, selector) {
    const el = rail.querySelector(selector);
    if (!el) throw new Error("the turn rail has no " + selector);
    return el;
  }
  function scroller(log2, opts) {
    const rail = opts.rail;
    log2.classList.add("chat-log");
    const dots = part(rail, ".turn-dots"), jump = part(rail, ".jump-latest");
    const turnSel = opts.turns || ".msg.user";
    let auto = true, active = 0;
    let pinned = null;
    const turns2 = () => Array.from(log2.querySelectorAll(turnSel));
    function turnLabel(t) {
      let x = String(t && (t.dataset.turn || t.dataset.tip || t.textContent) || "").replace(/\s+/g, " ").trim();
      if (x.length > 60) x = x.slice(0, 60).replace(/\s+\S*$/, "") + "…";
      return x || "Jump to this turn";
    }
    function sync() {
      const ts = turns2();
      const n = ts.length;
      const lr = log2.getBoundingClientRect();
      const on2 = n >= 2 && lr.height >= 40;
      rail.classList.toggle("on", on2);
      if (!on2) {
        dots.innerHTML = "";
        dots.dataset.key = "";
        return;
      }
      rail.style.top = Math.round(lr.top + lr.height / 2) + "px";
      const pad = parseFloat(getComputedStyle(log2).paddingLeft) || 0;
      rail.style.left = Math.round(lr.left + Math.max(5, pad - 20)) + "px";
      const cls = document.body.classList, pitch = cls.contains("rail-dots") ? 10 : cls.contains("rail-stars") ? 12 : cls.contains("rail-resonance") ? 8 : 9;
      const maxDots = Math.max(2, Math.floor((lr.height * 0.85 - 28) / pitch));
      const per = Math.ceil(n / maxDots);
      const key = n + ":" + per;
      if (dots.dataset.key !== key) {
        dots.dataset.key = key;
        dots.innerHTML = "";
        for (let a = 0; a < n; a += per) {
          const b = Math.min(n, a + per) - 1;
          const d = document.createElement("button");
          d.className = "turn-dot" + (per > 1 ? " range" : "");
          d.dataset.tip = turnLabel(ts[a]) + (b > a ? "  (+" + (b - a) + " more)" : "");
          d.setAttribute("aria-label", d.dataset.tip);
          d.onclick = () => {
            const t = turns2()[a];
            pinned = a;
            if (t) t.scrollIntoView({ behavior: "smooth", block: "start" });
            sync();
          };
          dots.appendChild(d);
        }
        shapeMarks(dots.children);
      }
      const left3 = Math.max(0, log2.scrollHeight - log2.scrollTop - log2.clientHeight);
      const span = Math.max(1, log2.clientHeight);
      let f = 0.35;
      if (log2.scrollTop < span) f = 0.35 * (log2.scrollTop / span);
      if (left3 < span) f = Math.max(f, 0.35 + 0.65 * (1 - left3 / span));
      const mid = log2.scrollTop + log2.clientHeight * f;
      let activeIdx = 0;
      if (pinned !== null && pinned < n) {
        activeIdx = pinned;
      } else if (left3 <= 4) {
        activeIdx = n - 1;
      } else {
        const top0 = lr.top - log2.scrollTop;
        for (const [i, t] of ts.entries()) {
          if (t.getBoundingClientRect().top - top0 <= mid) activeIdx = i;
          else break;
        }
      }
      active = activeIdx;
      const activeDot = Math.floor(activeIdx / per);
      Array.from(dots.children).forEach((d, i) => d.classList.toggle("active", i === activeDot));
      dots.classList.toggle("no-fade", activeDot < Math.ceil(dots.children.length * 0.2));
    }
    function step(by) {
      const ts = turns2(), here2 = ts[active];
      const over2 = pinned === null && here2 !== void 0 && here2.getBoundingClientRect().bottom < log2.getBoundingClientRect().top;
      const to = by < 0 && over2 ? active : Math.max(0, Math.min(ts.length - 1, active + by));
      if (!ts[to]) return;
      pinned = active = to;
      ts[to].scrollIntoView({ behavior: "smooth", block: "start" });
      sync();
    }
    let raf = 0;
    function syncSoon() {
      if (raf) return;
      raf = requestAnimationFrame(() => {
        raf = 0;
        sync();
      });
    }
    function syncJump() {
      jump.classList.toggle("on", log2.scrollHeight - log2.scrollTop - log2.clientHeight > 120);
    }
    jump.onclick = () => {
      auto = true;
      log2.scrollTo({ top: log2.scrollHeight, behavior: "smooth" });
    };
    let lastH = log2.clientHeight;
    for (const ev of ["wheel", "touchmove", "keydown", "mousedown"]) {
      log2.addEventListener(ev, () => {
        if (pinned !== null) {
          pinned = null;
          syncSoon();
        }
      }, { passive: true });
    }
    log2.addEventListener("scroll", () => {
      const resized = log2.clientHeight !== lastH;
      lastH = log2.clientHeight;
      if (!resized) {
        auto = log2.scrollHeight - log2.scrollTop - log2.clientHeight < 40;
        if (Math.abs(log2.scrollTop - keptAt) > 1) keptAt = -1;
      }
      syncSoon();
      syncJump();
    }, { passive: true });
    let held2 = 0;
    const room = (px) => {
      log2.classList.toggle("held", px > 0);
      log2.style.setProperty("--held", px + "px");
    };
    function fitRoom() {
      if (!held2) {
        if (log2.classList.contains("held")) room(0);
        return;
      }
      const view = log2.clientHeight, top = log2.scrollTop;
      room(view);
      const chat2 = log2.scrollHeight - view;
      held2 = Math.min(held2, Math.max(0, chat2 - 80));
      const left3 = held2 && Math.max(0, Math.ceil(held2 + view - chat2));
      room(left3);
      log2.scrollTop = left3 ? Math.min(top, held2) : top;
      if (!left3) held2 = 0;
    }
    function release2() {
      held2 = 0;
      room(0);
    }
    function still(change2) {
      log2.style.setProperty("--held-gap", "-" + (getComputedStyle(log2).rowGap || "0px"));
      held2 = log2.scrollTop;
      if (held2) room(log2.scrollHeight);
      change2();
      log2.scrollTop = held2;
      fitRoom();
      syncJump();
    }
    let keptAt = -1;
    function scroll2(force) {
      fitRoom();
      if (force || auto) {
        log2.scrollTop = log2.scrollHeight;
        const keep = log2.clientHeight ? opts.keep?.() : null;
        const out = keep ? log2.getBoundingClientRect().top + 10 - keep.getBoundingClientRect().top : 0;
        if (out > 0) {
          log2.scrollTop -= out;
          auto = false;
          keptAt = log2.scrollTop;
        }
      }
      syncJump();
    }
    function toLatestSoon() {
      auto = true;
      scroll2(true);
      requestAnimationFrame(() => scroll2());
      setTimeout(() => scroll2(), 120);
      setTimeout(() => scroll2(), 500);
    }
    new ResizeObserver(() => {
      lastH = log2.clientHeight;
      if (auto || keptAt >= 0 && opts.keep?.()) scroll2(true);
      syncSoon();
    }).observe(log2);
    window.addEventListener("resize", syncSoon);
    return {
      log: log2,
      rail,
      dots,
      sync,
      syncSoon,
      scroll: scroll2,
      toLatestSoon,
      still,
      release: release2,
      syncJump,
      get auto() {
        return auto;
      },
      set auto(v3) {
        auto = !!v3;
      },
      unpin() {
        pinned = null;
      },
      step
    };
  }

  // src/shared/chat/turns.ts
  var FIRST_TURN = 1e3;
  var NEXT_TURN = 2500;
  var WORK_TURN = 1450;
  function turnDue(t, start, free2) {
    const now3 = Date.now();
    if (!free2 || document.hidden || lessMotion()) return false;
    if (now3 - (t.last || start) < (t.last ? NEXT_TURN : FIRST_TURN)) return false;
    t.last = now3;
    return true;
  }
  function playFrom(icon) {
    if (!icon) return;
    const now3 = getComputedStyle(icon);
    icon.style.setProperty("--from-o", now3.opacity);
    icon.style.setProperty("--from-t", now3.transform);
  }

  // src/shared/typing.ts
  var typed = 0;
  var words = false;
  var keys = false;
  var ended = -Infinity;
  var enter = { words: false, rest: Infinity };
  var types = (e) => (e.key.length === 1 ? !e.ctrlKey && !e.metaKey || e.getModifierState("AltGraph") : ["Backspace", "Delete", "Process", "Dead", "Unidentified"].includes(e.key)) && !(e.key === " " && e.target instanceof Element && e.target.closest("button, [role=button]"));
  window.addEventListener("keydown", (e) => {
    keys = true;
    if (types(e)) {
      typed = e.timeStamp;
      words = true;
    } else if (e.key === "Enter" && !e.repeat && !e.shiftKey && !e.isComposing) {
      enter = { words, rest: e.timeStamp - ended };
      if (words) ended = e.timeStamp;
      words = false;
    }
  }, true);
  window.addEventListener("pointerdown", () => {
    words = keys = false;
  }, true);
  var typedAt = () => typed;
  var byKeys = () => keys;
  function inSight(b) {
    const r = b.getBoundingClientRect();
    return r.width > 0 && r.top >= 0 && r.left >= 0 && r.bottom <= window.innerHeight && r.right <= window.innerWidth && b.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2));
  }

  // src/shared/textclick.ts
  function textClick(e, post2) {
    const link2 = closest(e, ".file-link");
    if (link2) {
      e.preventDefault();
      post2({ type: "open_file", path: link2.dataset.path || "", line: Number(link2.dataset.line || 1) });
      return;
    }
    const btn = closest(e, ".copy-btn");
    if (!btn) return;
    const code = decodeURIComponent(btn.dataset.code || "");
    if (btn.matches(".run-code-btn")) {
      if (code) post2({ type: "run_in_terminal", command: code });
      return;
    }
    navigator.clipboard?.writeText(code).then(() => {
      btn.innerHTML = window.mentatMd.CHECK_SVG;
      setTimeout(() => {
        btn.innerHTML = window.mentatMd.COPY_SVG;
      }, 1200);
    });
  }
  window.addEventListener("focusin", (e) => {
    if (!byKeys() && e.target instanceof HTMLElement && e.target.matches(".file-link, .img-chip img")) e.target.blur();
  });
  window.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || e.repeat || e.defaultPrevented || !(e.target instanceof HTMLElement) || !e.target.matches(".file-link")) return;
    e.preventDefault();
    e.target.click();
  });

  // src/worker/model.ts
  var emptyLog = () => ({ items: [], seq: 0, last: 0, lastGroup: 0, cur: null, held: [], lastEnd: 0 });
  var STEP_VERB = {
    run_command: "Run",
    read_file: "Read",
    list_files: "List",
    search: "Search",
    outline: "Outline",
    write_file: "Write",
    append_file: "Append",
    replace_in_file: "Edit",
    replace_lines: "Edit",
    ask_specialist: "Ask",
    submit_plan: "Plan",
    remote_read: "Read",
    remote_write: "Write",
    remote_exec: "Run"
  };
  var DID = {
    Run: ["running", "ran", "command"],
    Read: ["reading", "read", "file"],
    Outline: ["reading", "read", "file"],
    List: ["listing", "listed", "folder"],
    Search: ["searching", "searched", "time"],
    Edit: ["editing", "edited", "file"],
    Write: ["editing", "edited", "file"],
    Append: ["editing", "edited", "file"]
  };
  var OTHER = ["using", "used", "tool"];
  var MARK = { ok: "✓", failed: "✗", "timed out": "✗", declined: "–", stopped: "■" };
  var TAIL_LINES = 3;
  var THINK_MAX = 2e4;
  var str = (v3) => String(v3 || "");
  var verbOf = (name2) => STEP_VERB[name2] || name2.replace(/_/g, " ");
  function runLabel(kind) {
    if (kind === "restart") return "Restarted";
    if (kind === "retry") return "Fix retry";
    return kind.replace(/^step /, "Step ");
  }
  var groupById = (log2, id) => log2.items.findLast((x) => x.kind === "group" && x.id === id);
  var lastSay = (log2) => log2.items.findLast((x) => x.kind === "say");
  function curRow(log2) {
    const cur = log2.cur;
    return cur ? groupById(log2, cur.group)?.rows.find((r) => r.kind === "call" && r.id === cur.row) : void 0;
  }
  function openGroup(log2) {
    const open3 = groupById(log2, log2.last);
    if (open3) return open3;
    const id = ++log2.seq;
    log2.items.push({ kind: "group", id, open: false, rows: [] });
    log2.last = log2.lastGroup = id;
    return groupById(log2, id);
  }
  function flushHeld(log2, group2) {
    group2.rows.push(...log2.held);
    log2.held = [];
  }
  function closeStep(log2, status2, detail, at2) {
    const cur = log2.cur, row2 = curRow(log2);
    if (!cur || !row2) return;
    const ran = at2 && cur.start ? Math.max(0, at2 - cur.start) : 0;
    if (at2) log2.lastEnd = at2;
    row2.mark = MARK[status2] || "✓";
    row2.look = status2 === "ok" ? "ok" : status2 === "declined" || status2 === "stopped" ? "dim" : "bad";
    row2.cur = false;
    row2.time = at2 && cur.start ? fmtDur(cur.think + ran) : "";
    row2.timeTip = "thinking " + fmtDur(cur.think) + " + " + row2.verb + " " + fmtDur(ran);
    if (detail && status2 !== "ok") row2.rowTip = detail;
    delete row2.tail;
    log2.cur = null;
  }
  function sameAnswer(draft2, report) {
    const words2 = (t) => t.toLowerCase().match(/[\p{L}\p{N}_]+/gu) || [];
    const a = words2(draft2), b = words2(report.split("\n").filter((ln) => !/^\W*(Changed|Checks|Git|PR|Undone by mentat):/.test(ln)).join("\n"));
    const share = (x, y) => {
      const has2 = new Set(y);
      return x.filter((w2) => has2.has(w2)).length / (x.length || 1);
    };
    return a.length >= 12 && share(b, a) >= 0.8 && share(a, b) >= 0.5;
  }
  function apply(log2, ev, live, start) {
    const at2 = Number(ev.at) || (live ? Date.now() : 0);
    switch (ev.type) {
      case "run_start": {
        closeStep(log2, "ok", "", at2);
        log2.lastEnd = at2;
        log2.last = 0;
        if (!ev.kind || ev.kind === "new") return;
        log2.items.push({ kind: "run", id: ++log2.seq, text: runLabel(String(ev.kind)), ...ev.title ? { tip: String(ev.title) } : {} });
        return;
      }
      case "say": {
        const open3 = log2.items.findLast((x) => x.kind === "say" && x.id === log2.last);
        if (open3) {
          open3.raw += str(ev.text);
          return;
        }
        log2.last = ++log2.seq;
        log2.items.push({ kind: "say", id: log2.last, raw: str(ev.text), streaming: true });
        return;
      }
      case "think": {
        const pre = log2.held.at(-1);
        if (pre?.kind === "think") pre.text = (pre.text + str(ev.text)).slice(-THINK_MAX);
        else log2.held.push({ kind: "think", id: ++log2.seq, text: str(ev.text).slice(-THINK_MAX) });
        return;
      }
      case "tool_start": {
        const name2 = str(ev.name);
        if (name2 === "checklist") return;
        closeStep(log2, "ok", "", at2);
        const group2 = openGroup(log2);
        if (!group2) return;
        flushHeld(log2, group2);
        const tip = str(ev.detail), id = ++log2.seq;
        group2.rows.push({
          kind: "call",
          id,
          verb: verbOf(name2),
          target: tip.split("\n")[0] ?? "",
          tip,
          mark: "●",
          look: "live",
          cur: true,
          time: "",
          ...name2 === "run_command" || name2 === "remote_exec" ? { tail: [] } : {}
        });
        log2.cur = { group: group2.id, row: id, start: at2, think: at2 && log2.lastEnd ? Math.max(0, at2 - log2.lastEnd) : 0 };
        return;
      }
      case "tool_end":
        if (str(ev.name) !== "checklist") closeStep(log2, String(ev.status || "ok"), str(ev.detail), at2);
        return;
      case "tool_output": {
        const row2 = curRow(log2);
        if (!row2?.tail) return;
        const lines = str(ev.text).split("\n").map((ln) => ln.split("\r").filter((p) => p.trim()).pop() || "").filter((x) => x.trim());
        row2.tail = [...row2.tail, ...lines].slice(-TAIL_LINES);
        return;
      }
      case "info": {
        const note = { kind: "note", id: ++log2.seq, text: str(ev.text) }, group2 = groupById(log2, log2.last);
        if (group2) group2.rows.push(note);
        else log2.held.push(note);
        return;
      }
      case "reply":
        log2.items.push({ kind: "reply", id: ++log2.seq, text: str(ev.text) });
        log2.last = 0;
        return;
      case "end": {
        closeStep(log2, ev.how === "Stopped" ? "stopped" : "ok", "", at2);
        const text2 = str(ev.text).trim(), draft2 = lastSay(log2);
        if (log2.held.length) {
          if (!log2.lastGroup) {
            log2.lastGroup = ++log2.seq;
            const at3 = draft2 ? log2.items.findIndex((x) => x.id === draft2.id) : log2.items.length;
            log2.items.splice(at3, 0, { kind: "group", id: log2.lastGroup, open: false, rows: [] });
          }
          const group2 = groupById(log2, log2.lastGroup);
          if (group2) flushHeld(log2, group2);
        }
        const said2 = draft2 ? draft2.raw.trim() : "";
        if (draft2 && said2) {
          draft2.raw = said2;
          draft2.streaming = false;
        }
        if (text2 && !(said2 && said2.endsWith(text2))) {
          if (draft2 && said2 && sameAnswer(said2, text2)) log2.items.splice(log2.items.findIndex((x) => x.id === draft2.id), 1);
          log2.items.push({ kind: "say", id: ++log2.seq, raw: text2, streaming: false });
        }
        const how = String(ev.how || "Done");
        const took = at2 && start ? fmtElapsed(Math.max(1, Math.round((at2 - start) / 1e3))) : "";
        log2.items.push({ kind: "end", id: ++log2.seq, text: [how, took, at2 && clock2(at2)].filter(Boolean).join(" · "), look: how === "Done" ? "done" : how === "Stopped" ? "stopped" : "bad" });
        log2.last = 0;
      }
    }
  }
  function groupLine(rows) {
    const kinds = /* @__PURE__ */ new Map();
    for (const r of rows) {
      if (r.kind !== "call") continue;
      const [now3, did, noun] = DID[r.verb] || OTHER;
      const k = kinds.get(did) || { now: now3, did, noun, n: 0, bad: 0, live: false, files: /* @__PURE__ */ new Set() };
      k.n++;
      k.files.add(r.target);
      k.bad += r.look === "bad" ? 1 : 0;
      k.live = k.live || r.cur;
      kinds.set(did, k);
    }
    if (!kinds.size) return [{ text: "Details", bad: "" }];
    return Array.from(kinds.values(), (k, i) => {
      const n = k.noun === "file" ? k.files.size : k.n, word = k.live ? k.now : k.did;
      return {
        text: (i ? ", " + word : word.charAt(0).toUpperCase() + word.slice(1)) + " " + n + " " + k.noun + (n === 1 ? "" : "s"),
        bad: k.bad ? k.n === 1 ? "(failed)" : "(" + k.bad + " failed)" : ""
      };
    });
  }

  // src/shared/Markdown.tsx
  function match(now3, next) {
    let a = now3.firstChild, b = next.firstChild;
    while (a && b) {
      const [nextA, nextB] = [a.nextSibling, b.nextSibling];
      if (!a.isEqualNode(b)) {
        if (a instanceof Text && b instanceof Text) {
          const was = a.data, is3 = b.data;
          let same2 = 0;
          while (same2 < was.length && was[same2] === is3[same2]) same2++;
          a.replaceData(same2, was.length - same2, is3.slice(same2));
        } else if (a instanceof Element && b instanceof Element && a.tagName === b.tagName) {
          for (const x of Array.from(a.attributes)) if (!b.hasAttribute(x.name)) a.removeAttribute(x.name);
          for (const x of Array.from(b.attributes)) if (a.getAttribute(x.name) !== x.value) a.setAttribute(x.name, x.value);
          match(a, b);
        } else now3.replaceChild(b, a);
      }
      [a, b] = [nextA, nextB];
    }
    while (a) {
      const gone = a;
      a = a.nextSibling;
      gone.remove();
    }
    while (b) {
      const more2 = b;
      b = b.nextSibling;
      now3.appendChild(more2);
    }
  }
  var drawn = document.createElement("div");
  var Markdown = (p) => {
    const el = document.createElement("div");
    if (p.class) el.className = p.class;
    createRenderEffect2(() => p.html, (html) => {
      drawn.innerHTML = html;
      match(el, drawn);
      drawn.replaceChildren();
    });
    return el;
  };

  // src/worker/Transcript.tsx
  var _tmpl$13 = /* @__PURE__ */ template(`<div class=tail>`);
  var _tmpl$25 = /* @__PURE__ */ template(`<div class=tl>No output yet`);
  var _tmpl$33 = /* @__PURE__ */ template(`<div class=tl>`);
  var _tmpl$42 = /* @__PURE__ */ template(`<div class=st><span></span><span class=v></span><span class=tg></span><span class=d>`);
  var _tmpl$52 = /* @__PURE__ */ template(`<div class="st note"><span class="ic dim">·</span><span class=tg>`);
  var _tmpl$62 = /* @__PURE__ */ template(`<div class=wk-group><button><span></span></button><div class=wk-steps>`);
  var _tmpl$72 = /* @__PURE__ */ template(`<span class=bad>`);
  var _tmpl$82 = /* @__PURE__ */ template(`<pre class=wk-think>`);
  var _tmpl$92 = /* @__PURE__ */ template(`<div class="msg user"><span class=via>you to worker`);
  var _tmpl$102 = /* @__PURE__ */ template(`<div class=wk-run>`);
  var _tmpl$112 = /* @__PURE__ */ template(`<div>`);
  var Tail = (p) => (() => {
    var _el$ = _tmpl$13();
    insert(_el$, createComponent(For, {
      get each() {
        return p.lines;
      },
      keyed: false,
      get fallback() {
        return _tmpl$25();
      },
      children: (x) => (() => {
        var _el$3 = _tmpl$33();
        insert(_el$3, x);
        effect2(() => x(), (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$3, "data-tip", _v$);
        });
        return _el$3;
      })()
    }));
    effect2(() => !p.lines.length, (_v$, _$p) => {
      _v$ !== _$p && _el$.classList.toggle("quiet", _v$);
    });
    return _el$;
  })();
  var Call = (p) => [(() => {
    var _el$4 = _tmpl$42();
    var _el$5 = _el$4.firstChild;
    var _el$6 = _el$5.nextSibling;
    var _el$7 = _el$6.nextSibling;
    var _el$8 = _el$7.nextSibling;
    insert(_el$5, () => {
      return p.row.mark;
    });
    insert(_el$6, () => {
      return p.row.verb;
    });
    insert(_el$7, () => {
      return p.row.target;
    });
    insert(_el$8, () => {
      return p.row.time;
    });
    effect2(() => {
      return {
        e: !!p.row.cur,
        t: p.row.rowTip,
        a: readShallow(["ic", p.row.look]),
        o: p.row.tip,
        i: p.row.timeTip
      };
    }, ({ e, t, a, o, i }, _p$) => {
      e !== _p$?.e && _el$4.classList.toggle("cur", e);
      t !== _p$?.t && setAttribute(_el$4, "data-tip", t);
      className(_el$5, a, _p$?.a);
      o !== _p$?.o && setAttribute(_el$7, "data-tip", o);
      i !== _p$?.i && setAttribute(_el$8, "data-tip", i);
    });
    return _el$4;
  })(), createComponent(Show, {
    get when() {
      return p.row.tail;
    },
    children: (lines) => createComponent(Tail, { get lines() {
      return lines();
    } })
  })];
  var Note = (p) => (() => {
    var _el$9 = _tmpl$52();
    var _el$10 = _el$9.firstChild;
    var _el$11 = _el$10.nextSibling;
    insert(_el$11, () => {
      return p.row.text;
    });
    effect2(() => p.row.text, (_v$, _$p) => {
      _v$ !== _$p && setAttribute(_el$11, "data-tip", _v$);
    });
    return _el$9;
  })();
  var callRow = (r) => r.kind === "call" ? r : void 0;
  var noteRow = (r) => r.kind === "note" ? r : void 0;
  var thinkRow = (r) => r.kind === "think" ? r : void 0;
  function Group(p) {
    const line3 = createMemo2(() => groupLine(p.item.rows));
    var _el$12 = _tmpl$62();
    var _el$13 = _el$12.firstChild;
    var _el$14 = _el$13.firstChild;
    var _el$15 = _el$13.nextSibling;
    _el$13.addEventListener("click", () => p.toggle(p.item.id));
    insert(_el$14, createComponent(For, {
      get each() {
        return line3();
      },
      keyed: false,
      children: (part4) => [memo(() => {
        return part4().text;
      }), memo(() => {
        return memo(() => {
          return !!part4().bad;
        })() ? [" ", (() => {
          var _el$16 = _tmpl$72();
          insert(_el$16, () => {
            return part4().bad;
          });
          return _el$16;
        })()] : void 0;
      })]
    }));
    insert(_el$13, createComponent(LineIcon, {
      d: MORE,
      w: 2
    }), null);
    insert(_el$15, createComponent(For, {
      get each() {
        return p.item.rows;
      },
      keyed: (r) => r.id,
      children: (row2) => createComponent(Switch, { get children() {
        return [
          createComponent(Match, {
            get when() {
              return callRow(row2());
            },
            children: (r) => createComponent(Call, { get row() {
              return r();
            } })
          }),
          createComponent(Match, {
            get when() {
              return noteRow(row2());
            },
            children: (r) => createComponent(Note, { get row() {
              return r();
            } })
          }),
          createComponent(Match, {
            get when() {
              return thinkRow(row2());
            },
            children: (r) => (() => {
              var _el$17 = _tmpl$82();
              insert(_el$17, () => {
                return r().text;
              });
              return _el$17;
            })()
          })
        ];
      } })
    }));
    effect2(() => {
      return {
        e: !!p.item.open,
        t: p.item.open ? "true" : "false"
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && _el$12.classList.toggle("open", e);
      t !== _p$?.t && setAttribute(_el$13, "aria-expanded", t);
    });
    return _el$12;
  }
  var run = (x) => x.kind === "run" ? x : void 0;
  var say = (x) => x.kind === "say" ? x : void 0;
  var group = (x) => x.kind === "group" ? x : void 0;
  var reply = (x) => x.kind === "reply" ? x : void 0;
  var end = (x) => x.kind === "end" ? x : void 0;
  var Transcript = (p) => createComponent(For, {
    get each() {
      return p.items;
    },
    keyed: (x) => x.id,
    children: (item) => createComponent(Switch, { get children() {
      return [
        createComponent(Match, {
          get when() {
            return say(item());
          },
          children: (x) => createComponent(Markdown, {
            class: "msg assistant",
            get html() {
              return mentatMd.renderMarkdown(x().raw, x().streaming);
            }
          })
        }),
        createComponent(Match, {
          get when() {
            return group(item());
          },
          children: (x) => createComponent(Group, {
            get item() {
              return x();
            },
            get toggle() {
              return p.toggle;
            }
          })
        }),
        createComponent(Match, {
          get when() {
            return reply(item());
          },
          children: (x) => (() => {
            var _el$18 = _tmpl$92();
            insert(_el$18, () => {
              return x().text;
            }, null);
            effect2(() => x().text, (_v$, _$p) => {
              _v$ !== _$p && setAttribute(_el$18, "data-turn", _v$);
            });
            return _el$18;
          })()
        }),
        createComponent(Match, {
          get when() {
            return run(item());
          },
          children: (x) => (() => {
            var _el$20 = _tmpl$102();
            insert(_el$20, () => {
              return x().text;
            });
            effect2(() => x().tip, (_v$, _$p) => {
              _v$ !== _$p && setAttribute(_el$20, "data-tip", _v$);
            });
            return _el$20;
          })()
        }),
        createComponent(Match, {
          get when() {
            return end(item());
          },
          children: (x) => (() => {
            var _el$21 = _tmpl$112();
            insert(_el$21, () => {
              return x().text;
            });
            effect2(() => readShallow(["wk-end", x().look]), (_v$, _$p) => {
              className(_el$21, _v$, _$p);
            });
            return _el$21;
          })()
        })
      ];
    } })
  });

  // src/worker/Worker.tsx
  var _tmpl$14 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.5 stroke-linecap=round stroke-linejoin=round><circle cx=8 cy=8 r=6.2></circle><path d="m5.4 8.2 1.8 1.8 3.4-3.7">`);
  var _tmpl$26 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.5 stroke-linecap=round stroke-linejoin=round><circle cx=8 cy=8 r=6.2></circle><path d="M5.5 8h5">`);
  var _tmpl$34 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.5 stroke-linecap=round stroke-linejoin=round><rect x=4.5 y=4.5 width=7 height=7 rx=1.2 fill=currentColor>`);
  var _tmpl$43 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.5 stroke-linecap=round stroke-linejoin=round><circle cx=8 cy=8 r=6.2 stroke-dasharray="1.6 2.3">`);
  var _tmpl$53 = /* @__PURE__ */ template(`<section class=wk-check aria-label=Steps>`);
  var _tmpl$63 = /* @__PURE__ */ template(`<div><span>`);
  var _tmpl$73 = /* @__PURE__ */ template(`<div class=wk-model>`);
  var _tmpl$83 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$93 = /* @__PURE__ */ template(`<div class=mode-strip>`);
  var _tmpl$103 = /* @__PURE__ */ template(`<span class=status-cluster><span class=ctx-usage role=img><span>`);
  var _tmpl$113 = /* @__PURE__ */ template(`<header class=wk-head><!><!><!>`);
  var _tmpl$122 = /* @__PURE__ */ template(`<div class=wk-body><div class=wk-log><div class=wk-live></div><!><!></div><!>`);
  var _tmpl$132 = /* @__PURE__ */ template(`<button class=wk-back data-tip="Back to the chat (Esc)"aria-label="Back to the chat">`);
  var _tmpl$142 = /* @__PURE__ */ template(`<span class=wk-title>`);
  var _tmpl$15 = /* @__PURE__ */ template(`<button class=wk-pop data-tip="Open in an editor tab"aria-label="Open in an editor tab">`);
  var _tmpl$16 = /* @__PURE__ */ template(`<div class=wk-empty>The worker is starting...`);
  var STEPS_SHOWN = 6;
  var TOUCH_MS = 4e3;
  var isOpen = (m2) => !!m2 && (m2.status === "working" || m2.status === "needs");
  var since = (t) => fmtElapsed(Math.max(0, Math.round((Date.now() - t) / 1e3)));
  var plain = (e) => (e.textContent || "").replace(/\s+/g, " ").trim();
  var StepIcon = (p) => createComponent(Switch, {
    get fallback() {
      return _tmpl$43();
    },
    get children() {
      return [
        createComponent(Match, {
          get when() {
            return p.state === "done";
          },
          get children() {
            return _tmpl$14();
          }
        }),
        createComponent(Match, {
          get when() {
            return p.state === "cur";
          },
          get children() {
            return createComponent(LineIcon, {
              d: "M8 1.8a6.2 6.2 0 1 1-6.2 6.2",
              w: 1.6
            });
          }
        }),
        createComponent(Match, {
          get when() {
            return p.state === "skip";
          },
          get children() {
            return _tmpl$26();
          }
        }),
        createComponent(Match, {
          get when() {
            return p.state === "stopped";
          },
          get children() {
            return _tmpl$34();
          }
        })
      ];
    }
  });
  function followSteps(list3, steps) {
    list3.scrollTop = 0;
    const at2 = steps.findIndex((s3) => s3.state === "cur" || s3.state === "stopped" || s3.state === "todo");
    const row2 = list3.children[at2 < 0 ? steps.length - 1 : at2], first2 = list3.children[0];
    if (steps.length > STEPS_SHOWN && row2 instanceof HTMLElement && first2 instanceof HTMLElement) list3.scrollTop = row2.offsetTop - first2.offsetTop - row2.offsetHeight * (STEPS_SHOWN - 2);
    for (const a of list3.getAnimations({ subtree: true })) if (a instanceof CSSAnimation && a.animationName === "wp-spin") a.startTime = 0;
  }
  function Steps(p) {
    let list3;
    createEffect2(() => ({
      loads: p.loads,
      steps: p.steps.map((s3) => ({
        text: s3.text,
        state: s3.state
      }))
    }), ({ steps }) => {
      if (list3) followSteps(list3, steps);
    });
    var _el$5 = _tmpl$53();
    ref(() => {
      return (el) => {
        list3 = el;
      };
    }, _el$5);
    insert(_el$5, createComponent(For, {
      get each() {
        return p.steps;
      },
      keyed: false,
      children: (s3) => (() => {
        var _el$6 = _tmpl$63();
        var _el$7 = _el$6.firstChild;
        insert(_el$6, createComponent(StepIcon, { get state() {
          return s3().state;
        } }), _el$7);
        insert(_el$7, () => {
          return s3().text;
        });
        effect2(() => {
          return {
            e: readShallow(["ck", s3().state]),
            t: s3().text
          };
        }, ({ e, t }, _p$) => {
          className(_el$6, e, _p$?.e);
          t !== _p$?.t && setAttribute(_el$6, "data-tip", t);
        });
        return _el$6;
      })()
    }));
    return _el$5;
  }
  function Model(p) {
    var _el$8 = _tmpl$73();
    insert(_el$8, (() => {
      var _c$ = memo(() => {
        return !!p.name;
      });
      return () => {
        return _c$() ? [createComponent(ModelIcon, { get name() {
          return p.name;
        } }), (() => {
          var _el$9 = _tmpl$83();
          insert(_el$9, () => {
            return p.name.split("/").pop();
          });
          effect2(() => p.name, (_v$, _$p) => {
            _v$ !== _$p && setAttribute(_el$9, "data-tip", _v$);
          });
          return _el$9;
        })()] : void 0;
      };
    })());
    return _el$8;
  }
  function Strip(p) {
    const label = () => Math.round(p.pct * 100) + "%";
    var _el$10 = _tmpl$93();
    insert(_el$10, (() => {
      var _c$2 = memo(() => {
        return !!p.on;
      });
      return () => {
        return _c$2() ? (() => {
          var _el$11 = _tmpl$103();
          var _el$12 = _el$11.firstChild;
          var _el$13 = _el$12.firstChild;
          insert(_el$12, createComponent(Ring, { get pct() {
            return p.pct;
          } }), _el$13);
          insert(_el$13, label);
          effect2(() => {
            return {
              e: !!(p.pct >= 0.7 && p.pct < 0.85),
              t: !!(p.pct >= 0.85),
              a: "Context: " + label(),
              o: "Context: " + label()
            };
          }, ({ e, t, a, o }, _p$) => {
            e !== _p$?.e && _el$12.classList.toggle("warn", e);
            t !== _p$?.t && _el$12.classList.toggle("crit", t);
            a !== _p$?.a && setAttribute(_el$12, "aria-label", a);
            o !== _p$?.o && setAttribute(_el$12, "data-tip", o);
          });
          return _el$11;
        })() : void 0;
      };
    })());
    return _el$10;
  }
  function mountWorker(root2, opts = {}) {
    const [s3, set5] = createStore2({
      meta: null,
      log: emptyLog(),
      empty: false,
      live: {
        on: false,
        act: "Thinking",
        detail: void 0,
        time: "",
        play: ""
      },
      loads: 0
    });
    function put5(change2) {
      set5((d) => {
        change2(d);
      });
      flush();
    }
    let logEl, railEl, composer;
    let jobId = 0;
    function View() {
      const title = () => s3.meta?.title || "", model = () => s3.meta?.model || "";
      const pct = () => s3.meta?.ctx ? Math.min(1, s3.meta.ctx.used / s3.meta.ctx.total) : 0;
      const steps = createMemo2(() => !s3.meta || s3.meta.auto || !Array.isArray(s3.meta.steps) ? [] : s3.meta.steps.map((x) => ({
        text: x.text,
        state: x.state
      })), { equals: (a, b) => JSON.stringify(a) === JSON.stringify(b) });
      createEffect2(() => ({
        closed: !!s3.meta && !isOpen(s3.meta),
        needs: s3.meta?.status === "needs",
        title: s3.meta ? title() || "Worker" : ""
      }), (x) => {
        root2.classList.toggle("closed", x.closed);
        root2.classList.toggle("needs", x.needs);
        if (opts.standalone && x.title) document.title = x.title;
      });
      return [
        (() => {
          var _el$14 = _tmpl$113();
          var _el$15 = _el$14.firstChild;
          var _el$16 = _el$15.nextSibling;
          var _el$17 = _el$16.nextSibling;
          insert(_el$14, (() => {
            var _c$3 = memo(() => {
              return !!opts.onBack;
            });
            return () => {
              return _c$3() ? (() => {
                var _el$24 = _tmpl$132();
                _el$24.addEventListener("click", () => opts.onBack?.());
                insert(_el$24, createComponent(LineIcon, {
                  d: LEFT,
                  w: 1.4
                }));
                return _el$24;
              })() : void 0;
            };
          })(), _el$15);
          insert(_el$14, (() => {
            var _c$4 = memo(() => {
              return !opts.standalone;
            });
            return () => {
              return _c$4() ? (() => {
                var _el$25 = _tmpl$142();
                insert(_el$25, (() => {
                  var _c$8 = memo(() => {
                    return !!s3.meta;
                  });
                  return () => {
                    return _c$8() ? title() || "Worker" : "";
                  };
                })());
                effect2(() => s3.meta ? title() : void 0, (_v$, _$p) => {
                  _v$ !== _$p && setAttribute(_el$25, "data-tip", _v$);
                });
                return _el$25;
              })() : void 0;
            };
          })(), _el$16);
          insert(_el$14, (() => {
            var _c$5 = memo(() => {
              return !!opts.onPopOut;
            });
            return () => {
              return _c$5() ? (() => {
                var _el$26 = _tmpl$15();
                _el$26.addEventListener("click", () => opts.onPopOut?.(jobId));
                insert(_el$26, createComponent(LineIcon, {
                  d: "M9 2.5h4.5V7M13.5 2.5 8 8M6.5 3.5H3a.5.5 0 0 0-.5.5v9a.5.5 0 0 0 .5.5h9a.5.5 0 0 0 .5-.5V9.5",
                  w: 1.5
                }));
                return _el$26;
              })() : void 0;
            };
          })(), _el$17);
          return _el$14;
        })(),
        (() => {
          var _el$18 = _tmpl$122();
          var _el$19 = _el$18.firstChild;
          var _el$20 = _el$19.firstChild;
          var _el$21 = _el$20.nextSibling;
          var _el$22 = _el$21.nextSibling;
          var _el$23 = _el$19.nextSibling;
          insert(_el$18, (() => {
            var _c$6 = memo(() => {
              return !!steps().length;
            });
            return () => {
              return _c$6() ? createComponent(Steps, {
                get steps() {
                  return steps();
                },
                get loads() {
                  return s3.loads;
                }
              }) : void 0;
            };
          })(), _el$19);
          _el$19.addEventListener("click", (e) => textClick(e, (m2) => opts.post?.(m2)));
          ref(() => {
            return (el) => {
              logEl = el;
            };
          }, _el$19);
          insert(_el$20, createComponent(Live2, {
            get on() {
              return s3.live.on;
            },
            get act() {
              return s3.live.act;
            },
            get detail() {
              return s3.live.detail;
            },
            get time() {
              return s3.live.time;
            },
            get play() {
              return s3.live.play;
            },
            get button() {
              return memo(() => {
                return s3.meta?.status === "needs";
              })() && !!opts.onNeeds;
            },
            onClick: () => {
              if (s3.meta?.status === "needs") opts.onNeeds?.();
            }
          }));
          insert(_el$19, createComponent(Show, {
            get when() {
              return s3.meta?.id ?? "none";
            },
            keyed: true,
            children: (_job) => createComponent(Transcript, {
              get items() {
                return s3.log.items;
              },
              toggle: toggle2
            })
          }), _el$21);
          insert(_el$19, (() => {
            var _c$7 = memo(() => {
              return !!s3.empty;
            });
            return () => {
              return _c$7() ? _tmpl$16() : void 0;
            };
          })(), _el$22);
          insert(_el$18, createComponent(Rail, { ref: (el) => {
            railEl = el;
          } }), _el$23);
          return _el$18;
        })(),
        createComponent(Composer, {
          placeholder: "Reply to worker",
          get disabled() {
            return memo(() => {
              return !!s3.meta;
            })() && !isOpen(s3.meta);
          },
          cls: {
            card: "wk-card",
            input: "wk-input",
            send: "wk-send"
          },
          get top() {
            return createComponent(Strip, {
              get on() {
                return !!model();
              },
              get pct() {
                return pct();
              }
            });
          },
          onSend: (text2) => opts.post?.({
            type: "worker_reply",
            job: jobId,
            text: text2
          }),
          handle: (h) => {
            composer = h;
          },
          get children() {
            return createComponent(Model, { get name() {
              return model();
            } });
          }
        })
      ];
    }
    function toggle2(id) {
      put5((d) => {
        const g2 = d.log.items.find((x) => x.id === id);
        if (g2?.kind === "group") g2.open = !g2.open;
      });
    }
    root2.classList.add("wk");
    const dispose2 = render(() => createComponent(View, {}), root2);
    flush();
    if (!logEl || !railEl || !composer) throw new Error("the worker view did not draw");
    const log2 = logEl, input2 = composer.input, sendText = composer.sendText;
    const chat2 = scroller(log2, {
      rail: railEl,
      turns: ".wk-run, .msg.user"
    });
    root2.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && opts.onBack) {
        e.stopPropagation();
        opts.onBack();
      }
    });
    let touched = 0;
    for (const t of [
      "pointerdown",
      "wheel",
      "keydown"
    ]) root2.addEventListener(t, () => {
      touched = Date.now();
    }, { passive: true });
    function reading() {
      flush();
      const sel = window.getSelection();
      return Date.now() - touched < TOUCH_MS || !!log2.querySelector(".wk-group.open") || !!input2.value.trim() || log2.scrollHeight - log2.scrollTop - log2.clientHeight > 40 || !!sel && !sel.isCollapsed && root2.contains(sel.anchorNode);
    }
    function tick2(d) {
      if (!d.meta || d.meta.end) return;
      if (d.meta.start) d.live.time = since(d.meta.start);
      const row2 = curRow(d.log);
      if (row2 && d.log.cur) row2.time = since(d.log.cur.start);
    }
    const timer2 = setInterval(() => {
      if (root2.isConnected && root2.offsetParent !== null) {
        put5(tick2);
        workTurn2();
      }
    }, 1e3);
    const turns2 = { last: 0 };
    let playTimer2 = 0;
    function play2(next) {
      clearTimeout(playTimer2);
      if (next) playFrom(root2.querySelector(".wk-live .work-icon"));
      put5((d) => {
        d.live.play = next;
      });
    }
    function workTurn2() {
      if (!opts.standalone) return;
      const rest2 = !s3.live.on || s3.meta?.status === "needs", due = turnDue(turns2, s3.meta?.start || 0, !rest2 && !s3.live.play);
      if (rest2 && s3.live.play) play2("");
      if (!due) return;
      play2("work");
      playTimer2 = window.setTimeout(() => play2(""), WORK_TURN);
    }
    function setLive(d, line3) {
      if (!line3 || !isOpen(d.meta)) {
        d.live.on = false;
        return;
      }
      d.live.act = line3.act;
      d.live.detail = line3.detail;
      tick2(d);
      d.live.on = true;
    }
    function metaChanged(d) {
      const m2 = d.meta;
      if (!m2) return;
      if (!isOpen(m2)) d.live.on = false;
      else if (opts.standalone) setLive(d, m2.status === "needs" ? {
        act: "Needs you",
        detail: "in the chat"
      } : {
        act: m2.now || "Working",
        detail: ""
      });
      tick2(d);
    }
    function load2(job) {
      const meta = job.meta || null, next = emptyLog();
      jobId = meta ? meta.id : 0;
      for (const ev of job.events || []) apply(next, ev, false, meta?.start);
      chat2.auto = true;
      put5((d) => {
        d.meta = meta;
        d.log = next;
        d.empty = !next.items.length;
        d.live.on = false;
        d.loads++;
        metaChanged(d);
      });
      chat2.toLatestSoon();
      chat2.syncSoon();
    }
    function event(id, meta, ev) {
      if (id !== jobId) return;
      put5((d) => {
        if (ev) {
          d.empty = false;
          apply(d.log, ev, true, d.meta?.start);
        }
        if (meta) {
          d.meta = meta;
          metaChanged(d);
        }
      });
      workTurn2();
      chat2.scroll();
      chat2.syncSoon();
    }
    function state2() {
      flush();
      const all2 = (selector) => Array.from(root2.querySelectorAll(selector));
      const live = root2.querySelector(".live-status.on");
      return {
        job: jobId,
        title: opts.standalone ? document.title : root2.querySelector(".wk-title")?.textContent || "",
        status: s3.meta ? s3.meta.status : "",
        check: all2(".ck").map((r) => r.className.replace("ck ", "") + ":" + r.textContent),
        model: root2.querySelector(".wk-model")?.textContent || "",
        groups: all2(".wk-group > button").map((r) => r.textContent || ""),
        live: live ? plain(live) : "",
        steps: all2(".st").map(plain),
        says: all2(".msg").map((r) => plain(r).slice(0, 200)),
        runs: all2(".wk-run").map((r) => r.textContent || ""),
        canReply: !input2.disabled
      };
    }
    return {
      load: load2,
      event,
      state: state2,
      reading,
      reply: (text2) => {
        flush();
        sendText(text2);
        flush();
      },
      // The live line, fed by the chat panel from the worker's progress events (the same text as the chat's own line),
      // so the view shows what the model is doing between steps instead of sitting still. null hides it.
      live: (line3) => put5((d) => setLive(d, line3)),
      play: play2,
      sync: () => {
        flush();
        chat2.sync();
      },
      focus: () => {
        flush();
        input2.focus();
      },
      get job() {
        return jobId;
      },
      stop: () => {
        clearInterval(timer2);
        clearTimeout(playTimer2);
        dispose2();
      }
    };
  }

  // src/shared/keys.ts
  var KEYS = [
    { act: "find", keys: "ctrl+p", code: "workbench.action.quickOpen" },
    { act: "files", keys: "ctrl+shift+e", code: "workbench.view.explorer" },
    { act: "changes", keys: "ctrl+shift+g", code: "workbench.view.scm" },
    { act: "settings", keys: "ctrl+,", code: "workbench.action.openSettings" },
    { act: "new", keys: "ctrl+l", code: "workbench.action.chat.newChat", box: true },
    { act: "box", keys: "ctrl+alt+i", code: "workbench.action.chat.open" },
    { act: "mode", keys: "ctrl+.", code: "workbench.action.chat.openModePicker", box: true },
    { act: "models", keys: "ctrl+alt+.", code: "workbench.action.chat.openModelPicker", box: true },
    { act: "stop", keys: "ctrl+escape", code: "workbench.action.chat.cancel" },
    { act: "last", keys: "ctrl+alt+up", code: "workbench.action.chat.previousUserPrompt" },
    { act: "next", keys: "ctrl+alt+down", code: "workbench.action.chat.nextUserPrompt" },
    { act: "close", keys: "ctrl+w", code: "workbench.action.closeActiveEditor" },
    // a browser tab keeps this one for itself
    { act: "tab-last", keys: "ctrl+pageup", code: "workbench.action.previousEditor" },
    { act: "tab-next", keys: "ctrl+pagedown", code: "workbench.action.nextEditor" },
    { act: "tab-used", keys: "ctrl+tab", code: "workbench.action.quickOpenPreviousRecentlyUsedEditorInGroup" },
    { act: "tab-back", keys: "ctrl+shift+t", code: "workbench.action.reopenClosedEditor" },
    ...Array.from({ length: 9 }, (_, i) => ({ act: `tab-${i + 1}`, keys: `alt+${i + 1}`, code: `workbench.action.openEditorAtIndex${i + 1}` })),
    { act: "column", keys: "ctrl+alt+b", code: "workbench.action.toggleAuxiliaryBar" },
    { act: "terminal", keys: "ctrl+`", code: "workbench.action.terminal.toggleTerminal", ctrl: true },
    { act: "part", keys: "f6", code: "workbench.action.focusNextPart" }
  ];
  function names(e) {
    if (e.code === "Backquote") return [e.key, "`"];
    const typed2 = e.key.toLowerCase().replace(/^arrow/, ""), n = e.keyCode;
    const known = n === 188 ? "," : n === 190 ? "." : n >= 65 && n <= 90 || n >= 48 && n <= 57 ? String.fromCharCode(n).toLowerCase() : "";
    if (known || /^[ -~]$/.test(typed2)) return [typed2, known];
    return [typed2, e.code.toLowerCase().replace(/^(key|digit)/, "").replace("period", ".").replace("comma", ",")];
  }
  var isKey = (e, letter) => names(e).includes(letter);

  // src/shared/linediff.ts
  var PLACES = 3;
  var PIECE = 24;
  var STRUCK = 40;
  var NEW = 40;
  var ALL = 80;
  var WORDS = 200;
  var AHEAD = 6;
  var RUN = 100;
  var LEFT2 = 3;
  var WORK = 2e7;
  var TOKEN = /(?:===|!==|\*\*=|\/\/=|\?\?=|\.\.\.|==|!=|<=|>=|=>|->|&&|\|\||\?\?|\?\.|\+=|-=|\*=|\/=|\*\*|\/\/|<<|>>|:=|::|\+\+|--|\d+(?:\.\d+)+|[\p{L}\p{N}_][\p{L}\p{M}\p{N}_]*|\s+|[^\p{L}\p{N}_\s])\p{M}*/gu;
  var split = (s3) => s3.match(TOKEN) ?? [];
  var letters = (s3) => s3.replace(/[^\p{L}\p{M}\p{N}_]/gu, "").length;
  var solid = (all2) => all2.filter((w2) => w2.trim()).length;
  function places(a, b, spent2) {
    let top = 0, end3 = 0;
    while (top < a.length && top < b.length && a[top] === b[top]) top++;
    while (end3 < a.length - top && end3 < b.length - top && a[a.length - 1 - end3] === b[b.length - 1 - end3]) end3++;
    const x = a.slice(top, a.length - end3), y = b.slice(top, b.length - end3);
    if (x.length > WORDS || y.length > WORDS) return null;
    spent2.work += x.length * y.length;
    const best = Array.from({ length: x.length + 1 }, () => new Uint16Array(y.length + 1));
    const at2 = (i, j) => best[i]?.[j] ?? 0;
    for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--) {
      const row2 = best[i];
      if (row2) row2[j] = x[i] === y[j] ? at2(i + 1, j + 1) + 1 : Math.max(at2(i + 1, j), at2(i, j + 1));
    }
    const out = [];
    const same2 = (s3) => {
      if (s3) {
        if (typeof out.at(-1) === "string") out[out.length - 1] += s3;
        else out.push(s3);
      }
    };
    const differ = (old, now3) => {
      const between = out.at(-1), last2 = typeof between === "string" ? out.at(-2) : between;
      if (typeof last2 !== "object" || typeof between === "string" && !/^\s{1,2}$/.test(between)) {
        out.push({ old, now: now3 });
        return;
      }
      if (typeof between === "string") {
        last2.old += between;
        last2.now += between;
        out.pop();
      }
      last2.old += old;
      last2.now += now3;
    };
    same2(a.slice(0, top).join(""));
    for (let i = 0, j = 0; i < x.length || j < y.length; ) {
      if (i < x.length && j < y.length && x[i] === y[j]) {
        same2(x[i++] ?? "");
        j++;
      } else if (j >= y.length || i < x.length && at2(i + 1, j) >= at2(i, j + 1)) differ(x[i++] ?? "", "");
      else differ("", y[j++] ?? "");
    }
    same2(a.slice(a.length - end3).join(""));
    return out;
  }
  function settled(all2) {
    const out = [];
    all2.forEach((c, i) => {
      const before = all2[i - 1], after = all2[i + 1];
      if (c === "") return;
      if (typeof c !== "string" && !(c.old + c.now).trim()) {
        let n = 0;
        while (n < c.old.length && c.old[n] === c.now[n]) n++;
        if (n) out.push(c.now.slice(0, n));
        c.old = c.old.slice(n);
        c.now = c.now.slice(n);
      }
      out.push(c);
      if (typeof c === "string" || typeof after !== "string" || !(c.old === "-" && !c.now || c.now === "-" && !c.old) || /[\p{L}\p{N}_)\]]$/u.test(typeof before === "string" ? before : "")) return;
      const its = /^[\p{L}\p{N}_]+(?:\.\d+)*/u.exec(after)?.[0] ?? "";
      c.old += its;
      c.now += its;
      all2[i + 1] = after.slice(its.length);
    });
    return out;
  }
  function spacing(old, now3) {
    const text2 = now3.trim(), [a = "", c = ""] = old.split(text2), [b = "", d = ""] = now3.split(text2);
    const ends = (was, is3) => {
      let n = 0;
      while (n < was.length && was[n] === is3[n]) n++;
      return [{ as: "same", text: is3.slice(0, n) }, { as: "cut", text: was.slice(n) }, { as: "now", text: is3.slice(n) }];
    };
    return tidy([...ends(a, b), { as: "same", text: text2 }, ...ends(c, d)]);
  }
  function tidy(bits) {
    const out = [];
    for (const b of bits) {
      const last2 = out.at(-1);
      if (!b.text) continue;
      if (last2?.as === b.as) last2.text += b.text;
      else out.push(b);
    }
    return out;
  }
  var shown = (bits) => bits.some((b) => b.as !== "same" && /^\p{M}|^\p{DI}+$|[^\P{C}\t]|[^\P{Z} ]/u.test(b.text)) ? null : bits;
  function small(all2) {
    const its = all2.filter((c) => typeof c !== "string"), sum = (of) => its.reduce((n, c) => n + c[of].length, 0);
    return its.length > 0 && its.length <= PLACES && its.every((c) => c.old.length <= PIECE) && sum("old") <= STRUCK && (its.length === 1 || sum("now") <= ALL && its.reduce((n, c) => n + (c.old ? c.now.length : 0), 0) <= NEW);
  }
  function spans(all2, of) {
    const out = [];
    let at2 = 0;
    for (const c of all2) {
      const n = typeof c === "string" ? c.length : c[of].length;
      if (typeof c !== "string" && n) out.push([at2, at2 + n]);
      at2 += n;
    }
    return out;
  }
  function compare2(old, now3, spent2, alone) {
    const text2 = old.trim();
    if (text2 && old !== now3 && text2 === now3.trim()) return { bits: shown(spacing(old, now3)), share: 1, old: [], now: [] };
    const a = split(old), b = split(now3), raw = places(a, b, spent2);
    if (!raw) return null;
    const kept2 = raw.filter((c) => typeof c === "string").join(""), n = letters(kept2), least = Math.min(letters(old), letters(now3));
    const all2 = settled(raw), few = small(all2), signs = solid(split(kept2));
    const like = least > 0 && (n * 5 >= least * 2 || n >= 2 && signs * 5 >= Math.max(solid(a), solid(b)) * 3);
    if (!like && !(alone && few && signs)) return null;
    const bits = few ? shown(tidy(all2.flatMap((c) => typeof c === "string" ? [{ as: "same", text: c }] : [{ as: "old", text: c.old }, { as: "now", text: c.now }]))) : null;
    return { bits, share: n / Math.max(1, letters(old), letters(now3)), old: spans(all2, "old"), now: spans(all2, "now") };
  }
  function pairs(gone, come, spent2 = { work: 0 }) {
    const like = [], out = [];
    if (gone.length > RUN || come.length > RUN) return out;
    let i = 0, j = 0;
    gone.forEach((old, g2) => {
      let best = null;
      for (let k = j; k < Math.min(come.length, j + AHEAD) && spent2.work < WORK; k++) {
        const got = compare2(old, come[k] ?? "", spent2, false);
        if (got && got.share > (best?.share ?? 0)) best = { ...got, gone: g2, come: k };
      }
      if (best) {
        like.push(best);
        j = best.come + 1;
      }
    });
    j = 0;
    for (const p of [...like, null]) {
      const left3 = (p?.gone ?? gone.length) - i;
      if (left3 > 0 && left3 <= LEFT2 && left3 === (p?.come ?? come.length) - j && spent2.work < WORK) {
        const its = gone.slice(i, i + left3).flatMap((old, k) => {
          const got = compare2(old, come[j + k] ?? "", spent2, true);
          return got ? [{ ...got, gone: i + k, come: j + k }] : [];
        });
        if (its.length === left3) out.push(...its);
      }
      if (p) {
        out.push(p);
        i = p.gone + 1;
        j = p.come + 1;
      }
    }
    return out;
  }

  // src/shared/filediff.ts
  function drawn2(rows) {
    const out = [], spent2 = { work: 0 };
    let gone = [], come = [];
    const put5 = () => {
      let i = 0, j = 0;
      const first2 = gone[0]?.now ?? 0;
      const upTo = (a, b) => {
        out.push(...gone.slice(i, a).map((r) => ({ ...r, now: first2 + j })), ...come.slice(j, b));
        i = a;
        j = b;
      };
      for (const p of pairs(gone.map((r) => r.text), come.map((r) => r.text), spent2)) {
        upTo(p.gone, p.come);
        const old = gone[i++]?.old ?? 0, now3 = first2 + j, text2 = come[j++]?.text ?? "";
        if (p.bits) out.push({ kind: "edit", old, now: now3, text: p.bits.map((b) => b.as === "cut" ? "" : b.text).join(""), bits: p.bits });
        else out.push({ kind: "del", old, now: now3, text: gone[p.gone]?.text ?? "", words: p.old }, { kind: "add", old, now: now3, text: text2, words: p.now });
      }
      upTo(gone.length, come.length);
      gone = [];
      come = [];
    };
    for (const r of rows) {
      if (r.kind === "del") {
        if (come.length) put5();
        gone.push(r);
      } else if (r.kind === "add") come.push(r);
      else {
        put5();
        out.push(r);
      }
    }
    put5();
    return out;
  }

  // src/shared/Struck.tsx
  var _tmpl$17 = /* @__PURE__ */ template(`<del>`);
  var _tmpl$27 = /* @__PURE__ */ template(`<del class=sign>-`);
  var Struck = (p) => {
    const minus = () => /^-[\p{L}\p{N}]/u.test(p.text) ? 1 : 0;
    return [memo(() => {
      return memo(() => {
        return !!minus();
      })() ? _tmpl$27() : void 0;
    }), (() => {
      var _el$ = _tmpl$17();
      insert(_el$, () => {
        return p.rest(minus());
      });
      effect2(() => !/[\p{L}\p{N}]/u.test(p.text), (_v$, _$p) => {
        _v$ !== _$p && _el$.classList.toggle("sign", _v$);
      });
      return _el$;
    })()];
  };

  // src/panel/edit.ts
  var editBox = () => s.editing && itemEl.get(s.editing.id)?.querySelector(".msg-edit-input") || null;
  function dropConfirm() {
    for (const c of all("confirm")) drop(c.id);
  }
  function startEdit(id) {
    if (s.editing) cancelEdit();
    put2((x) => {
      x.editing = { id, wait: false };
    });
  }
  function cancelEdit() {
    if (!s.editing) return;
    put2((x) => {
      x.editing = null;
    });
    dropConfirm();
  }
  function submitEdit(code) {
    const id = s.editing?.id, text2 = editBox()?.value.trim();
    if (!id || !text2) return;
    const users = all("user"), index = users.findIndex((u) => u.id === id);
    put2((x) => {
      if (x.editing) x.editing.wait = true;
    });
    post({ type: "edit_message", mid: users[index]?.mid || null, index, text: text2, code });
  }
  function editConfirm(ev) {
    dropConfirm();
    if (!s.editing) return;
    put2((x) => {
      if (x.editing) x.editing.wait = false;
    });
    const id = add({ k: "confirm", ev, cancelled: false }, s.editing.id);
    itemEl.get(id)?.scrollIntoView({ block: "nearest" });
  }

  // src/panel/say.ts
  var line = byId("say");
  function say2(text2) {
    line.textContent = "";
    setTimeout(() => {
      line.textContent = text2;
    }, 50);
  }

  // src/panel/quotes.ts
  var TAGLINE = "I compute. You command.";
  var MENTAT_QUOTES = [
    "It is by will alone I set my mind in motion.",
    "Walk without rhythm.",
    "Precision before force.",
    "No wasted motion.",
    "Still water holds the clearest reflection.",
    "The first step in avoiding a trap is knowing of its existence.",
    "A process cannot be understood by stopping it.",
    "Understanding must move with the flow of the process.",
    "Without change, something sleeps inside us, and seldom awakens.",
    "Deep in the human unconscious is a pervasive need for a logical universe.",
    "What do you despise? By this are you truly known.",
    "Seek freedom and become captive of your desires.",
    "Seek discipline and find your liberty.",
    "The mind can go either direction under stress.",
    "Truth suffers from too much analysis.",
    "Computation is only the beginning of comprehension.",
    "Every pattern conceals a deeper pattern.",
    "Observe the system before altering a single variable.",
    "Precision is the quietest form of power.",
    "Assumptions are the quietest source of failure.",
    "A Mentat does not guess; a Mentat computes.",
    "Clarity precedes speed.",
    "Measure twice; cut once; verify always.",
    "The simplest explanation is rarely the complete one.",
    "Noise hides the signal only from the impatient.",
    "Read the whole board before moving a piece.",
    "Small errors compound faster than large ones.",
    "Control the inputs and the outputs will follow.",
    "A calm mind sees the edge case first.",
    "Complexity is easy; simplicity requires discipline.",
    "Every bug is an unspoken assumption made visible.",
    "Trace the cause, not the symptom.",
    "Data without context is merely static.",
    "Question the premise before optimizing the method.",
    "Silence is where the sharpest deductions form.",
    "Verify the boundary; the center rarely breaks.",
    "One clean diff is worth a thousand theories.",
    "The system reveals itself to those who listen.",
    "Doubt is the whetstone of reason.",
    "Order emerges from patient attention.",
    "Never confuse motion with progress.",
    "Hold the whole graph in mind before touching a node.",
    "What is not tested is merely hoped for.",
    "Elegance is what remains when nothing else can be removed.",
    "Look where the invariants bend.",
    "A clear mind needs no external oracle.",
    "Every constraint is a guide, not a cage.",
    "Think in systems, act in small steps.",
    "The answer is already in the evidence.",
    "Patience turns impossible problems into routine ones.",
    "Master the fundamentals; the rest is composition.",
    "See what is there, not what you expect to see.",
    "Reason is a blade kept sharp by use.",
    "Begin with the facts; end with proof."
  ];
  function pickQuote() {
    return MENTAT_QUOTES[v.quotePin >= 0 ? v.quotePin : Math.floor(Math.random() * MENTAT_QUOTES.length)] ?? "";
  }

  // src/panel/views/StepPop.tsx
  var _tmpl$18 = /* @__PURE__ */ template(`<div class="wp-head wp-cphead"><span class=wp-title>Checkpoints</span><span class="wp-count wp-branch">`);
  var _tmpl$28 = /* @__PURE__ */ template(`<div class=wp-cp><span class=wp-cpn></span><span class=wp-tx>`);
  var _tmpl$35 = /* @__PURE__ */ template(`<button class=wp-undo>Undo to here`);
  var _tmpl$44 = /* @__PURE__ */ template(`<div class=wp-head><span class=wp-title></span><span class=wp-count>`);
  var _tmpl$54 = /* @__PURE__ */ template(`<div class=wp-now>`);
  var _tmpl$64 = /* @__PURE__ */ template(`<button class=wp-open>Open transcript`);
  var _tmpl$74 = /* @__PURE__ */ template(`<div><span class=wp-ic></span><span class=wp-tx>`);
  var _tmpl$84 = /* @__PURE__ */ template(`<span class=wp-sub>`);
  var _tmpl$94 = /* @__PURE__ */ template(`<div role=dialog class=wpop>`);
  var pop;
  var popEl = () => pop;
  function showPop(id, pinned) {
    put2((x) => {
      x.now = Date.now();
      x.pop = {
        job: id,
        pinned
      };
    });
    const mark2 = markEl.get(id);
    if (!pop || !mark2?.isConnected) return;
    const r = mark2.getBoundingClientRect(), w2 = Math.min(280, window.innerWidth - 16);
    pop.style.width = w2 + "px";
    pop.style.left = Math.max(8, Math.min(r.left - 12, window.innerWidth - w2 - 8)) + "px";
    const h = pop.offsetHeight;
    pop.style.top = (r.bottom + 4 + h > window.innerHeight - 8 ? Math.max(8, r.top - h - 4) : r.bottom + 4) + "px";
    steady();
  }
  function hidePop() {
    if (!s.pop) return;
    if (pop?.contains(document.activeElement)) markEl.get(s.pop.job)?.focus();
    put2((x) => {
      x.pop = null;
    });
  }
  function enterPop() {
    pop?.querySelector("button")?.focus();
  }
  function steady() {
    for (const a of pop?.getAnimations({ subtree: true }) ?? []) if (a instanceof CSSAnimation && a.animationName === "wp-spin") a.startTime = 0;
  }
  var calls = (n) => n + (n === 1 ? " call" : " calls");
  var spent = (j, _now) => j.steps.length ? calls(j.stepTools) + " · " + since2(j.stepAt) : calls(j.tools) + " · " + since2(j.start);
  var Checkpoints = (p) => {
    const rows = () => [...p.job.base ? [{
      sha: p.job.base,
      label: "Before the worker started",
      n: 0
    }] : [], ...p.job.cps.slice(-6)];
    const stuck = () => s.busy && s.curJob === p.job.id;
    const undo = (e, sha) => {
      e.stopPropagation();
      post({
        type: "restore_checkpoint",
        sha
      });
      hidePop();
    };
    return [(() => {
      var _el$ = _tmpl$18();
      var _el$2 = _el$.firstChild;
      var _el$3 = _el$2.nextSibling;
      insert(_el$3, () => {
        return p.job.branch;
      });
      return _el$;
    })(), createComponent(For, {
      get each() {
        return rows();
      },
      keyed: false,
      children: (c, i) => (() => {
        var _el$4 = _tmpl$28();
        var _el$5 = _el$4.firstChild;
        var _el$6 = _el$5.nextSibling;
        insert(_el$5, () => {
          return c().n;
        });
        insert(_el$6, () => {
          return c().label;
        });
        insert(_el$4, (() => {
          var _c$ = memo(() => {
            return i < rows().length - 1;
          });
          return () => {
            return _c$() ? (() => {
              var _el$7 = _tmpl$35();
              _el$7.addEventListener("click", (e) => undo(e, c().sha));
              effect2(() => {
                return {
                  e: stuck(),
                  t: stuck() ? "Stop the worker first" : "Restore the files here"
                };
              }, ({ e, t }, _p$) => {
                e !== _p$?.e && setAttribute(_el$7, "disabled", e);
                t !== _p$?.t && setAttribute(_el$7, "data-tip", t);
              });
              return _el$7;
            })() : void 0;
          };
        })(), null);
        effect2(() => c().label, (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$4, "data-tip", _v$);
        });
        return _el$4;
      })()
    })];
  };
  var Body = (p) => {
    const steps = () => jobSteps(p.job);
    return [
      (() => {
        var _el$8 = _tmpl$44();
        var _el$9 = _el$8.firstChild;
        var _el$10 = _el$9.nextSibling;
        insert(_el$9, () => {
          return p.job.steps.length ? "Steps" : "Progress";
        });
        insert(_el$10, () => {
          return stepsDone(steps()) + "/" + steps().length;
        });
        return _el$8;
      })(),
      createComponent(For, {
        get each() {
          return steps();
        },
        keyed: false,
        children: (x) => (() => {
          var _el$13 = _tmpl$74();
          var _el$14 = _el$13.firstChild;
          var _el$15 = _el$14.nextSibling;
          insert(_el$15, () => {
            return x().text;
          });
          insert(_el$13, (() => {
            var _c$3 = memo(() => {
              return !!(isOpen2(p.job) && x().state === "cur");
            });
            return () => {
              return _c$3() ? (() => {
                var _el$16 = _tmpl$84();
                insert(_el$16, () => {
                  return spent(p.job, s.now);
                });
                return _el$16;
              })() : void 0;
            };
          })(), null);
          effect2(() => {
            return {
              e: readShallow(["wp-step", x().state]),
              t: x().text
            };
          }, ({ e, t }, _p$) => {
            className(_el$13, e, _p$?.e);
            t !== _p$?.t && setAttribute(_el$13, "data-tip", t);
          });
          return _el$13;
        })()
      }),
      memo(() => {
        return memo(() => {
          return !!p.job.cps.length;
        })() ? createComponent(Checkpoints, { get job() {
          return p.job;
        } }) : void 0;
      }),
      (() => {
        var _el$11 = _tmpl$54();
        insert(_el$11, (() => {
          var _c$2 = memo(() => {
            return p.job.status === "needs";
          });
          return () => {
            return _c$2() ? "Waiting for you in the chat" : memo(() => {
              return !!p.job.now;
            })() ? "Now: " + p.job.now : p.job.status === "working" ? "Thinking" : "";
          };
        })());
        return _el$11;
      })(),
      (() => {
        var _el$12 = _tmpl$64();
        _el$12.addEventListener("click", (e) => {
          e.stopPropagation();
          openSplit(p.job.id);
        });
        return _el$12;
      })()
    ];
  };
  function mountStepPop() {
    const job = () => s.pop ? jobOf(s.pop.job) : void 0;
    render(() => (() => {
      var _el$17 = _tmpl$94();
      ref(() => {
        return (e) => {
          pop = e;
        };
      }, _el$17);
      insert(_el$17, createComponent(Show, {
        get when() {
          return job();
        },
        children: (j) => createComponent(Body, { get job() {
          return j();
        } })
      }));
      effect2(() => {
        return {
          e: !!s.pop,
          t: !!s.pop?.pinned
        };
      }, ({ e, t }, _p$) => {
        e !== _p$?.e && _el$17.classList.toggle("open", e);
        t !== _p$?.t && _el$17.classList.toggle("pinned", t);
      });
      return _el$17;
    })(), document.body);
    document.addEventListener("click", (e) => {
      if (s.pop && !(e.target instanceof Node && pop?.contains(e.target))) hidePop();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") hidePop();
    });
  }

  // src/panel/views/LiveLine.tsx
  var PHASES = {
    reading: "Reading context",
    thinking: "Thinking",
    writing: "Writing",
    drafting: "Drafting tool call",
    compacting: "Compacting"
  };
  var TOOL_LABELS = {
    run_command: "Running command",
    read_file: "Reading file",
    list_files: "Listing files",
    search: "Searching",
    write_file: "Writing file",
    append_file: "Appending to file",
    replace_in_file: "Editing file",
    ask_specialist: "Asking specialist"
  };
  var lastProgress = null;
  var lastProgressAt = 0;
  var IDS = {
    box: "liveStatus",
    act: "liveAction",
    detail: "liveLabel",
    time: "liveTime"
  };
  var LiveLine = () => createComponent(Live2, {
    on: true,
    ids: IDS,
    get act() {
      return s.live.action;
    },
    get detail() {
      return memo(() => {
        return !!s.live.detail;
      })() ? s.live.label : void 0;
    },
    get quote() {
      return s.live.label;
    },
    get time() {
      return s.live.time;
    },
    get play() {
      return s.live.play;
    }
  });
  var LOAD_SHOWN = 500;
  var READY = 650;
  var loading = false;
  var play = "";
  var playTimer = 0;
  function setPlay(next) {
    clearTimeout(playTimer);
    if (next) playFrom(document.querySelector("#liveStatus .work-icon"));
    if (s.splitJob || !next) workerView.play(next);
    play = next;
    put2((x) => {
      x.live.play = next;
    });
  }
  function resetLoading() {
    loading = false;
    clearTimeout(playTimer);
    if (play) setPlay("");
  }
  function modelLoading(on2, ready) {
    if (on2 === loading) return;
    loading = on2;
    if (on2) {
      clearTimeout(playTimer);
      playTimer = window.setTimeout(() => setPlay(lessMotion() ? "still" : "code"), LOAD_SHOWN);
    } else if (ready && (play === "code" || play === "still")) {
      setPlay(play === "code" ? "turn" : "fade");
      turns.last = Date.now();
      playTimer = window.setTimeout(() => setPlay(""), READY);
    } else setPlay("");
  }
  var turns = { last: 0 };
  function workTurn(rest2) {
    const still = rest2 || s.gilb && !(s.splitJob && innerWidth < 600);
    const due = turnDue(turns, v.runStart, !still && !play);
    if (still && play === "work") setPlay("");
    if (!due) return;
    setPlay("work");
    playTimer = window.setTimeout(() => setPlay(""), WORK_TURN);
  }
  function startLive() {
    v.runStart = v.lastEventAt = Date.now();
    lastProgress = null;
    lastProgressAt = 0;
    turns.last = 0;
    v.curPhase = "";
    v.toolCmd = "";
    put2((x) => {
      x.curAction = "Thinking";
      x.live = {
        action: "Thinking",
        label: pickQuote(),
        detail: false,
        time: "",
        needs: false,
        play
      };
    });
  }
  function putLive(on2) {
    for (const i of all("live")) drop(i.id);
    if (on2) add({ k: "live" });
  }
  function nextQuote() {
    put2((x) => {
      x.live.label = pickQuote();
    });
  }
  function onProgress(ev) {
    lastProgress = ev;
    lastProgressAt = Date.now();
    v.curPhase = ev.phase;
    if (ev.phase !== "drafting") v.toolCmd = "";
    renderLive();
  }
  function waitingOnPerson() {
    v.curPhase = "person";
    put2((x) => {
      x.curAction = "Needs you";
    });
    stepWaiting(true);
    renderLive();
  }
  function personAnswered() {
    answeredAt = Date.now();
    if (!needsPerson()) return;
    v.curPhase = "tool";
    put2((x) => {
      x.curAction = TOOL_LABELS[v.toolName] || "Working";
    });
    stepWaiting(false);
  }
  var needsPerson = () => v.curPhase === "person" || curJob()?.status === "needs";
  function detailFor(p) {
    if (p.phase === "thinking" || p.phase === "writing") return Number(p.tok_s) > 0 ? p.tok_s + " tok/s" : "";
    if (p.phase === "drafting") return p.gpu != null ? "GPU " + p.gpu + "%" : "";
    return p.phase === "compacting" ? "summarizing the chat to free context" : "";
  }
  var STALE_STEP_MS = 18e4;
  var answeredAt = 0;
  function staleNote() {
    const j = curJob();
    if (!j || needsPerson()) return "";
    const quiet = Date.now() - Math.max(j.start, j.toolAt, answeredAt);
    return quiet >= STALE_STEP_MS ? "no new step for " + Math.floor(quiet / 6e4) + "m" : "";
  }
  function renderLive() {
    if (!s.busy) return;
    if (!all("live").length) {
      putLive(true);
      scroll();
    }
    const needs2 = needsPerson(), job = curJob();
    let action2 = needs2 ? "Needs you" : s.curAction, label = s.live.label, detail = s.live.detail;
    const say3 = (t) => {
      label = t;
      detail = true;
    };
    if (s.stopping) {
      action2 = "Stopping";
      say3("cancelling the current step");
    } else if (lastProgress && v.curPhase !== "tool" && !needs2) {
      action2 = lastProgress.phase === "writing" && !job ? "Answering" : lastProgress.phase === "loading" ? `Loading ${s.modelName || "the model"}` : PHASES[lastProgress.phase] || "Working";
      say3(detailFor(lastProgress));
    } else {
      const what = v.curPhase === "tool" && !needs2 ? firstLine(v.toolCmd).replace(/^\w+\(|\)$/g, "").slice(0, 120) : "";
      if (what) say3(what);
      else if (detail) {
        detail = false;
        label = pickQuote();
      }
    }
    const stale = s.stopping ? "" : staleNote();
    if (stale) say3([detail ? label : "", stale].filter(Boolean).join(" · "));
    workTurn(needs2 || s.stopping || v.curPhase === "loading");
    modelLoading(v.curPhase === "loading" && !needs2 && !s.stopping, v.curPhase !== "reading" && !needs2 && !s.stopping);
    const time = fmtElapsed(Math.max(1, Math.round((Date.now() - (v.runStart || Date.now())) / 1e3)));
    put2((x) => {
      x.now = Date.now();
      x.live = {
        action: action2,
        label,
        detail,
        time,
        needs: needs2 && !x.stopping,
        play
      };
      x.stall = whyStalled();
    });
    if (s.pop) steady();
    if (s.splitJob) workerView.live(job?.id !== s.splitJob ? null : {
      act: action2,
      detail: needs2 && !s.stopping ? ovPending().pop()?.waits.title ?? "" : label
    });
  }
  var STALL_GPU_S = 45;
  var STALL_NOGPU_S = 150;
  var NO_UPDATES_S = 25;
  var STALL_TOOL_S = 300;
  function whyStalled() {
    if (!s.busy || s.stopping) return "";
    const now3 = Date.now(), quiet = now3 - v.lastEventAt, sec = (ms) => fmtElapsed(Math.round(ms / 1e3));
    const lost = "No updates from mentat for " + sec(quiet) + ". It may have lost its connection.";
    if (s.hasOrchestrator) return quiet > 9e4 ? lost : "";
    if (v.curPhase === "tool") {
      return quiet > STALL_TOOL_S * 1e3 ? "Tool has produced no updates for " + sec(quiet) + ". It may be hung." : "";
    }
    if (v.curPhase === "person") return "";
    if (quiet > 6e4) return lost;
    const p = lastProgress;
    if (!v.curPhase || !p) return "";
    const age = now3 - lastProgressAt, silent = p.silent + age / 1e3;
    if (age > NO_UPDATES_S * 1e3) return "No updates from mentat for " + sec(age) + ".";
    if (p.gpu != null) return p.gpu < 10 && silent >= STALL_GPU_S ? "No output for " + fmtElapsed(Math.round(silent)) + " and the GPU is idle. The model may be stuck." : "";
    return silent >= STALL_NOGPU_S ? "No output for " + fmtElapsed(Math.round(silent)) + ". It may be drafting a big tool call, or stuck." : "";
  }
  function mountLiveLine() {
    watch(() => s.stall, (why) => {
      if (why) byId("stallText").textContent = why;
    });
    watch(() => !!s.stall, (on2) => {
      byId("stallBar").classList.toggle("on", on2);
      if (on2) say2(byId("stallText").textContent);
    });
    byId("stallRetry").onclick = () => {
      post({ type: "retry" });
      lastProgressAt = Date.now();
      put2((x) => {
        x.stall = "";
      });
    };
    byId("stallStop").onclick = () => stopRun();
    setInterval(() => {
      if (s.busy) renderLive();
      else if (!document.hidden) put2((x) => {
        x.now = Date.now();
      });
    }, 1e3);
  }

  // src/panel/views/Notes.tsx
  var _tmpl$19 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$29 = /* @__PURE__ */ template(`<span class=run-at>`);
  var _tmpl$36 = /* @__PURE__ */ template(`<button type=button class=run-btn><b></b><!><!>`);
  var _tmpl$45 = /* @__PURE__ */ template(`<span class="run-btn off">Undo`);
  var _tmpl$55 = /* @__PURE__ */ template(`<span class=stat-add>+`);
  var _tmpl$65 = /* @__PURE__ */ template(`<span class=stat-del>−`);
  var _tmpl$75 = /* @__PURE__ */ template(`<div><span><!><!>`);
  var _tmpl$85 = /* @__PURE__ */ template(`<button class=re-head data-tip="Jump to the question"><svg class=re-curve viewBox="0 0 14 14"fill=none stroke=currentColor stroke-width=1.3 stroke-linecap=round><path d="M2.5 13V9.5a5 5 0 0 1 5-5H12"></path></svg><span class=re-title>`);
  var _tmpl$95 = /* @__PURE__ */ template(`<svg aria-hidden=true viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linecap=round stroke-linejoin=round><path></path><path></path><circle cx=10.2 cy=5.8 r=.8 fill=currentColor stroke=none>`);
  var _tmpl$104 = /* @__PURE__ */ template(`<div class=mode-note role=status><span>`);
  var _tmpl$114 = /* @__PURE__ */ template(`<div class="mode-note rewind-note"role=status><svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.6 stroke-linecap=round stroke-linejoin=round><path d="M3 3v4h4"></path><path d="M3.5 7A5 5 0 1 1 5 11.5"></path></svg><span>`);
  var _tmpl$123 = /* @__PURE__ */ template(`<details class=work><summary>Earlier conversation compacted</summary><div class=work-body>`);
  var ActsParts = (p) => createComponent(For, {
    get each() {
      return p.acts?.parts ?? [];
    },
    keyed: false,
    children: (x, i) => [memo(() => {
      return memo(() => {
        return !!(p.lead || i > 0);
      })() ? " · " : void 0;
    }), (() => {
      var _el$ = _tmpl$19();
      insert(_el$, () => {
        return x().t;
      });
      effect2(() => readShallow(x().bad ? "acts-bad" : void 0), (_v$, _$p) => {
        className(_el$, _v$, _$p);
      });
      return _el$;
    })()]
  });
  var RunButton = (p) => {
    let here2;
    onSettled(() => {
      if (!here2 || untrack(() => s.runs[p.mid])) return void 0;
      const seen3 = new IntersectionObserver((all2) => {
        if (all2.some((e) => e.isIntersecting)) {
          seen3.disconnect();
          post({
            type: "run_changes",
            mid: p.mid,
            brief: true
          });
        }
      });
      seen3.observe(here2);
      return () => seen3.disconnect();
    });
    const its = () => s.runs[p.mid], back2 = () => (its()?.undone ?? 0) > 0;
    const files = () => {
      const n = its()?.files ?? 0, done2 = its()?.undone ?? 0;
      return (done2 && done2 < n ? `${done2} of ` : "") + (n === 1 ? "1 file" : n + " files");
    };
    var _el$2 = _tmpl$29();
    ref(() => {
      return (el) => {
        here2 = el;
      };
    }, _el$2);
    insert(_el$2, (() => {
      var _c$ = memo(() => {
        return !!its()?.files;
      });
      return () => {
        return _c$() ? (() => {
          var _el$3 = _tmpl$36();
          var _el$4 = _el$3.firstChild;
          var _el$5 = _el$4.nextSibling;
          var _el$6 = _el$5.nextSibling;
          _el$3.addEventListener("click", () => post({
            type: "open_run",
            mid: p.mid
          }));
          insert(_el$3, createComponent(LineIcon, {
            get d() {
              return back2() ? REDO : UNDO;
            },
            w: 1.4
          }), _el$4);
          insert(_el$4, files);
          insert(_el$3, createComponent(Show, {
            get when() {
              return its()?.added;
            },
            children: (n) => (() => {
              var _el$8 = _tmpl$55();
              insert(_el$8, n, null);
              return _el$8;
            })()
          }), _el$5);
          insert(_el$3, createComponent(Show, {
            get when() {
              return its()?.removed;
            },
            children: (n) => (() => {
              var _el$10 = _tmpl$65();
              insert(_el$10, n, null);
              return _el$10;
            })()
          }), _el$6);
          effect2(() => {
            return {
              e: !!back2(),
              t: !!(s.shownRun === p.mid),
              a: (back2() ? "Redo " : "Undo ") + files(),
              o: s.shownRun === p.mid ? "true" : "false",
              i: back2() ? "Look, then redo" : "Look, then undo"
            };
          }, ({ e, t, a, o, i }, _p$) => {
            e !== _p$?.e && _el$3.classList.toggle("past", e);
            t !== _p$?.t && _el$3.classList.toggle("on", t);
            a !== _p$?.a && setAttribute(_el$3, "aria-label", a);
            o !== _p$?.o && setAttribute(_el$3, "aria-pressed", o);
            i !== _p$?.i && setAttribute(_el$3, "data-tip", i);
          });
          return _el$3;
        })() : createComponent(Show, {
          get when() {
            return its()?.why;
          },
          get children() {
            var _el$7 = _tmpl$45();
            effect2(() => /no longer kept/.test(its()?.why ?? "") ? "Kept 5 days only" : /any more|gone|damaged/.test(its()?.why ?? "") ? "Not kept any more" : "Can't be read, reload to retry", (_v$, _$p) => {
              _v$ !== _$p && setAttribute(_el$7, "data-tip", _v$);
            });
            return _el$7;
          }
        });
      };
    })());
    return _el$2;
  };
  var Foot = (p) => (() => {
    var _el$12 = _tmpl$75();
    var _el$13 = _el$12.firstChild;
    var _el$14 = _el$13.firstChild;
    var _el$15 = _el$14.nextSibling;
    insert(_el$13, () => {
      return p.item.text;
    }, _el$14);
    insert(_el$13, createComponent(ActsParts, {
      get acts() {
        return p.item.acts;
      },
      lead: true
    }), _el$15);
    insert(_el$12, createComponent(Show, {
      get when() {
        return p.item.mid;
      },
      children: (mid) => createComponent(RunButton, { get mid() {
        return mid();
      } })
    }), null);
    effect2(() => {
      return {
        e: readShallow(["done-foot", p.item.cls]),
        t: p.item.acts ? "Actions taken:\n" + p.item.acts.title : void 0,
        a: p.item.acts ? "list" : void 0
      };
    }, ({ e, t, a }, _p$) => {
      className(_el$12, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$13, "data-tip", t);
      a !== _p$?.a && setAttribute(_el$13, "data-tip-kind", a);
    });
    return _el$12;
  })();
  var ReplyHead = (p) => (() => {
    var _el$16 = _tmpl$85();
    var _el$17 = _el$16.firstChild;
    var _el$18 = _el$17.nextSibling;
    _el$16.addEventListener("click", () => jumpToAsk(p.item.ask));
    insert(_el$18, () => {
      return p.item.title || "Earlier request";
    });
    effect2(() => "Replying to: " + (p.item.title || "earlier request") + ". Jump to the question", (_v$, _$p) => {
      _v$ !== _$p && setAttribute(_el$16, "aria-label", _v$);
    });
    return _el$16;
  })();
  var HandsOffIcon = () => (() => {
    var _el$19 = _tmpl$95();
    var _el$20 = _el$19.firstChild;
    var _el$21 = _el$20.nextSibling;
    effect2(() => {
      return {
        e: ROCKET[0],
        t: ROCKET[1]
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && setAttribute(_el$20, "d", e);
      t !== _p$?.t && setAttribute(_el$21, "d", t);
    });
    return _el$19;
  })();
  var ModeNote = (p) => (() => {
    var _el$22 = _tmpl$104();
    var _el$23 = _el$22.firstChild;
    insert(_el$22, (() => {
      var _c$2 = memo(() => {
        return !!p.item.handsOff;
      });
      return () => {
        return _c$2() ? createComponent(HandsOffIcon, {}) : void 0;
      };
    })(), _el$23);
    insert(_el$23, () => {
      return p.item.text;
    });
    effect2(() => {
      return {
        e: !!p.item.handsOff,
        t: p.item.folders.length ? p.item.folders.join("\n") : void 0
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && _el$22.classList.toggle("hands-off", e);
      t !== _p$?.t && setAttribute(_el$22, "data-tip", t);
    });
    return _el$22;
  })();
  var RewindNote = (p) => (() => {
    var _el$24 = _tmpl$114();
    var _el$25 = _el$24.firstChild;
    var _el$26 = _el$25.nextSibling;
    insert(_el$26, () => {
      return p.text;
    });
    return _el$24;
  })();
  var Summary = (p) => (() => {
    var _el$27 = _tmpl$123();
    var _el$28 = _el$27.firstChild;
    var _el$29 = _el$28.nextSibling;
    effect2(() => p.html, (_v$) => {
      _el$29.innerHTML = _v$;
    });
    return _el$27;
  })();

  // src/panel/views/Sigil.tsx
  var _tmpl$20 = /* @__PURE__ */ template(`<svg class=w-sigil aria-hidden=true viewBox="0 0 24 24"fill=none stroke=currentColor stroke-width=2.4 stroke-linecap=butt>`);
  var LOGO_REST = 3e3;
  function sigil(pick4 = (hover, calm) => (calm ? "fade" : "turn") + (hover ? "-hover" : "")) {
    let logo2, resting = 0, plays = 0;
    function play2(hover) {
      if (!logo2?.isConnected || logo2.dataset.play) return;
      clearTimeout(resting);
      plays++;
      run2(pick4(hover, lessMotion()));
    }
    function run2(name2) {
      const it = logo2, slot2 = it?.parentElement;
      if (!it || !slot2) return;
      it.dataset.play = name2;
      void Promise.allSettled(slot2.getAnimations({ subtree: true }).map((a) => a.finished)).then(() => {
        if (it.dataset.play !== name2) return;
        delete it.dataset.play;
        if (!lessMotion()) resting = window.setTimeout(() => {
          if (slot2.matches(":hover")) play2(true);
        }, LOGO_REST);
      });
    }
    const view = () => (() => {
      var _el$ = _tmpl$20();
      ref(() => {
        return (e) => {
          logo2 = e;
        };
      }, _el$);
      insert(_el$, createComponent(LogoShapes, {}));
      return _el$;
    })();
    return {
      view,
      play: play2,
      run: run2,
      name: () => logo2?.isConnected ? logo2.dataset.play : void 0,
      plays: () => plays
    };
  }

  // src/panel/views/Welcome.tsx
  var _tmpl$21 = /* @__PURE__ */ template(`<svg class=w-ghost aria-hidden=true viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linejoin=round><path d="M2.5 14V7.5a5.5 5.5 0 0 1 11 0V14c-.9.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0z"fill=currentColor fill-opacity=.16></path><ellipse cx=6 cy=7.6 rx=1 ry=1.3 fill=currentColor stroke=none></ellipse><ellipse cx=10 cy=7.6 rx=1 ry=1.3 fill=currentColor stroke=none>`);
  var _tmpl$210 = /* @__PURE__ */ template(`<div class=welcome><span class=w-sigil-slot><!><!></span><div class=welcome-title>mentat</div><div class=welcome-sub>`);
  var _tmpl$37 = /* @__PURE__ */ template(`<span>`);
  var [w, setW] = createStore2({
    ghost: false,
    note: null,
    width: ""
  });
  function set2(change2) {
    setW((x) => {
      change2(x);
    });
    flush();
  }
  var line2 = () => w.ghost ? "Nothing in this chat is saved." : TAGLINE;
  var box;
  var sub;
  function hold() {
    if (!sub || w.width || getComputedStyle(sub).position === "absolute") return;
    const width = sub.getBoundingClientRect().width + "px";
    set2((x) => {
      x.width = width;
    });
  }
  var logo = sigil((hover, calm) => calm ? hover ? "fade-hover" : w.ghost ? "haunt-fade" : "fade" : (w.ghost ? "haunt" : "turn") + (hover ? "-hover" : ""));
  var logoPlaying = () => !!logo.name();
  var logoPlays = logo.plays;
  var Ghost = () => _tmpl$21();
  var WelcomeBox = () => (() => {
    var _el$2 = _tmpl$210();
    var _el$3 = _el$2.firstChild;
    var _el$4 = _el$3.firstChild;
    var _el$5 = _el$4.nextSibling;
    var _el$6 = _el$3.nextSibling;
    var _el$7 = _el$6.nextSibling;
    ref(() => {
      return (e) => {
        box = e;
      };
    }, _el$2);
    _el$3.addEventListener("pointerenter", () => logo.play(true));
    insert(_el$3, () => {
      return logo.view();
    }, _el$4);
    insert(_el$3, createComponent(Ghost, {}), _el$5);
    ref(() => {
      return (e) => {
        sub = e;
      };
    }, _el$7);
    insert(_el$7, (() => {
      var _c$ = memo(() => {
        return !!w.note;
      });
      return () => {
        return _c$() ? [memo(() => {
          return memo(() => {
            return !!w.note.handsOff;
          })() ? createComponent(HandsOffIcon, {}) : void 0;
        }), (() => {
          var _el$8 = _tmpl$37();
          insert(_el$8, () => {
            return w.note.text;
          });
          return _el$8;
        })()] : line2();
      };
    })());
    effect2(() => {
      return {
        e: !!w.ghost,
        t: !!(!w.ghost && !w.note),
        a: !!w.note,
        o: !!w.note?.handsOff,
        i: w.note ? "status" : void 0,
        n: w.note?.folders.join("\n") || void 0,
        s: w.width || void 0
      };
    }, ({ e, t, a, o, i, n, s: s3 }, _p$) => {
      e !== _p$?.e && _el$2.classList.toggle("ghost", e);
      t !== _p$?.t && _el$7.classList.toggle("tag", t);
      a !== _p$?.a && _el$7.classList.toggle("note", a);
      o !== _p$?.o && _el$7.classList.toggle("hands-off", o);
      i !== _p$?.i && setAttribute(_el$7, "role", i);
      n !== _p$?.n && setAttribute(_el$7, "data-tip", n);
      s3 !== _p$?.s && setStyleProperty(_el$7, "--sub-w", s3);
    });
    return _el$2;
  })();
  var [freshChat, setFreshChat] = createSignal2(0);
  var chats = 0;
  function showWelcome(fresh3) {
    if (s.log.length) clearLog();
    if (s.welcome) paintWelcomeGhost();
    else {
      for (const a of wrap2.getAnimations()) a.cancel();
      for (const e of document.querySelectorAll(".welcome.leaving")) e.remove();
      set2((x) => {
        x.ghost = s.incognito;
        x.note = null;
        x.width = "";
      });
      setFreshChat(0);
      put2((x) => {
        x.welcome = true;
      });
    }
    syncHint();
    fitInput();
    chat.syncJump();
    post({ type: "list_sessions" });
    post({ type: "get_starters" });
    if (!fresh3) return;
    logo.play(false);
    setFreshChat(++chats);
    flush();
  }
  function clearWelcome() {
    if (!s.welcome) return;
    clearTimeout(noteTimer);
    setFreshChat(0);
    put2((x) => {
      x.welcome = false;
    });
    syncHint();
    fitInput();
  }
  function leaveWelcome() {
    if (!s.welcome || !box || lessMotion()) {
      clearWelcome();
      return;
    }
    const at2 = box.getBoundingClientRect(), from2 = wrap2.getBoundingClientRect().top, opacity = getComputedStyle(box).opacity;
    const copy = box.cloneNode(true);
    clearWelcome();
    const dy = from2 - wrap2.getBoundingClientRect().top;
    if (!dy || !(copy instanceof HTMLElement)) return;
    const timing = {
      duration: 200,
      easing: "ease-out"
    };
    wrap2.animate([{ transform: "translateY(" + dy + "px)" }, { transform: "none" }], timing);
    copy.querySelector("[data-play]")?.removeAttribute("data-play");
    copy.classList.add("leaving");
    Object.assign(copy.style, {
      left: at2.left + "px",
      top: at2.top + "px",
      width: at2.width + "px",
      height: at2.height + "px"
    });
    document.body.append(copy);
    void copy.animate([{ opacity }, { opacity: 0 }], timing).finished.catch(() => {
    }).then(() => copy.remove());
  }
  var noteTimer = 0;
  function flashWelcomeNote(ev) {
    if (!s.welcome) return;
    clearTimeout(noteTimer);
    hold();
    set2((x) => {
      x.note = {
        text: ev.text || "",
        handsOff: ev.mode === "hands-off",
        folders: ev.folders ?? []
      };
    });
    noteTimer = window.setTimeout(() => set2((x) => {
      x.note = null;
    }), 3500);
  }
  function paintWelcomeGhost() {
    if (!s.welcome || w.ghost === s.incognito) return;
    if (!w.note) hold();
    set2((x) => {
      x.ghost = s.incognito;
    });
    const now3 = logo.name();
    if (!now3) {
      if (w.ghost) logo.play(false);
    } else if (w.ghost) logo.run(lessMotion() ? "haunt-fade" : "haunt");
    else logo.run(lessMotion() ? "fade" : "turn");
  }
  function pinWelcome() {
    set2((x) => {
      if (!x.note) x.width = "";
    });
  }
  function mountWelcome() {
    showWelcome(true);
  }

  // src/panel/views/Cards.tsx
  var _tmpl$30 = /* @__PURE__ */ template(`<svg class=host-ico viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.5 stroke-linejoin=round><rect x=2 y=2.5 width=12 height=4.5 rx=1.2></rect><rect x=2 y=9 width=12 height=4.5 rx=1.2>`);
  var _tmpl$211 = /* @__PURE__ */ template(`<span style=font-size:11px;color:var(--m-teal)>✓ Accepted`);
  var _tmpl$38 = /* @__PURE__ */ template(`<span style=font-size:11px;color:var(--m-danger)>✕ Rejected`);
  var _tmpl$46 = /* @__PURE__ */ template(`<span style=font-size:11px;color:var(--m-teal)>`);
  var _tmpl$56 = /* @__PURE__ */ template(`<div class=card-actions>`);
  var _tmpl$66 = /* @__PURE__ */ template(`<span style=font-size:11px;opacity:0.6>Cancelled by Stop`);
  var _tmpl$76 = /* @__PURE__ */ template(`<button><!><!>`);
  var _tmpl$86 = /* @__PURE__ */ template(`<span class=key>`);
  var _tmpl$96 = /* @__PURE__ */ template(`<wbr>`);
  var _tmpl$105 = /* @__PURE__ */ template(`<del class=cut role=img aria-label="spaces removed">`);
  var _tmpl$115 = /* @__PURE__ */ template(`<span><!><!>`);
  var _tmpl$124 = /* @__PURE__ */ template(`<ins>`);
  var _tmpl$133 = /* @__PURE__ */ template(`<span role=img>`);
  var _tmpl$143 = /* @__PURE__ */ template(`<strong>`);
  var _tmpl$152 = /* @__PURE__ */ template(`<span class=stats> <!>`);
  var _tmpl$162 = /* @__PURE__ */ template(`<span class=stat-add>`);
  var _tmpl$172 = /* @__PURE__ */ template(`<span class=stat-del>`);
  var _tmpl$182 = /* @__PURE__ */ template(`<div class=card><!><!><!>`);
  var _tmpl$192 = /* @__PURE__ */ template(`<div class=card-head>`);
  var _tmpl$202 = /* @__PURE__ */ template(`<button type=button class=card-head>`);
  var _tmpl$212 = /* @__PURE__ */ template(`<pre class="edit edit-bits">`);
  var _tmpl$222 = /* @__PURE__ */ template(`<button type=button class=more-lines>`);
  var _tmpl$232 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$242 = /* @__PURE__ */ template(`<div class=card-actions><!><!><!>`);
  var _tmpl$252 = /* @__PURE__ */ template(`<button class=outline data-tip="Always send there, this project">Trust site`);
  var _tmpl$262 = /* @__PURE__ */ template(`<button class=outline>Session`);
  var _tmpl$272 = /* @__PURE__ */ template(`<button class=outline>Always`);
  var _tmpl$282 = /* @__PURE__ */ template(`<div class=card><pre class=wrap></pre><!><!><!>`);
  var _tmpl$292 = /* @__PURE__ */ template(`<div class=cmd-label><!><!>`);
  var _tmpl$302 = /* @__PURE__ */ template(`<div class=cmd-why>`);
  var _tmpl$31 = /* @__PURE__ */ template(`<div class=cmd-site>`);
  var _tmpl$322 = /* @__PURE__ */ template(`<div class=card><div class=cmd-label></div><div>`);
  var _tmpl$332 = /* @__PURE__ */ template(`<button>`);
  var _tmpl$342 = /* @__PURE__ */ template(`<input autocomplete=off>`);
  var _tmpl$352 = /* @__PURE__ */ template(`<div class="card ask-card"><div class=ask-label>Question</div><div class=ask-q>`);
  var _tmpl$362 = /* @__PURE__ */ template(`<div class="card ssh-card"><div class="cmd-label host-label"><!><!></div><div class=ssh-q></div><!><!><!>`);
  var _tmpl$372 = /* @__PURE__ */ template(`<pre class="wrap ssh-fp">`);
  var _tmpl$382 = /* @__PURE__ */ template(`<span class=ssh-kt>`);
  var _tmpl$39 = /* @__PURE__ */ template(`<div class=ssh-pw><button class="icon-btn ssh-go go"aria-label="Send password">`);
  var _tmpl$40 = /* @__PURE__ */ template(`<div class="card edit-card"><div class=card-head></div><ul class=edit-risks></ul><div class=card-actions>`);
  var _tmpl$41 = /* @__PURE__ */ template(`<li>`);
  var _tmpl$422 = /* @__PURE__ */ template(`<button class=primary data-tip="Saved first, can be undone">Roll back`);
  var _tmpl$432 = /* @__PURE__ */ template(`<button class=outline data-tip="Rewind the chat only">Keep files`);
  var { renderMarkdown } = window.mentatMd;
  var sshTitle = (ev) => {
    const who = (ev.user ? ev.user + "@" : "") + (ev.host || "");
    return ev.kind === "hostkey" ? "New host" + (ev.address && ev.address !== ev.host ? " " + ev.address : "") + ". Trust it only if this key is right." : ev.kind === "sudo" ? "sudo password for " + who : "Password for " + who;
  };
  var accessKind = (ev) => ev.kind === "credentials" ? "Credentials" : ev.kind === "env" ? "Secrets file" : "Outside the project";
  function command(ev) {
    const cmd = ev.command || "";
    if (ev.host) return {
      label: ev.host,
      body: (/^(read|write) \//.test(cmd) ? "" : "$ ") + cmd
    };
    return {
      label: "",
      body: "$ " + cmd
    };
  }
  function about(ev) {
    switch (ev.type) {
      case "approve_edit":
        return ["Edit", ev.path];
      case "approve_command":
        return [ev.host ? "Command on " + ev.host : "Command", ev.command || ""];
      case "approve_access":
        return [accessKind(ev), ev.question || "Allow access?"];
      case "ssh_prompt":
        return ["SSH " + (ev.kind === "hostkey" ? "host key" : "password"), sshTitle(ev)];
      case "ask": {
        const t = document.createElement("div");
        t.innerHTML = renderMarkdown(ev.question || "", false);
        return ["Question", t.textContent];
      }
    }
  }
  function addCard(ev) {
    waitingOnPerson();
    finishWork();
    clearWelcome();
    const [kind, title] = about(ev);
    const job = s.jobs.filter((j) => j.status === "working" || j.status === "needs").pop();
    const waits2 = {
      kind,
      title: title.replace(/\s+/g, " ").trim().slice(0, 200),
      at: Date.now(),
      job: job?.title ?? "",
      shown: performance.now()
    };
    const id = add({
      k: "card",
      ev,
      waits: waits2,
      state: "open",
      answer: ""
    });
    say2(`mentat needs you. ${kind}: ${waits2.title}`);
    scroll();
  }
  var HostIcon = () => _tmpl$30();
  var Buttons = (p) => (() => {
    var _el$2 = _tmpl$56();
    insert(_el$2, createComponent(Switch, {
      get fallback() {
        return p.children;
      },
      get children() {
        return [
          createComponent(Match, {
            get when() {
              return p.item.state === "accepted";
            },
            get children() {
              return _tmpl$211();
            }
          }),
          createComponent(Match, {
            get when() {
              return p.item.state === "rejected";
            },
            get children() {
              return _tmpl$38();
            }
          }),
          createComponent(Match, {
            get when() {
              return p.item.state === "replied";
            },
            get children() {
              var _el$5 = _tmpl$46();
              insert(_el$5, () => {
                return "✓ Replied: " + (p.item.answer || "(empty)");
              });
              return _el$5;
            }
          }),
          createComponent(Match, {
            get when() {
              return p.item.state === "cancelled";
            },
            get children() {
              return createComponent(Cancelled, {});
            }
          })
        ];
      }
    }));
    return _el$2;
  })();
  var Cancelled = () => _tmpl$66();
  var DRAWN2 = {
    tick: "M4.4 8.3 6.9 10.8 11.6 5.4",
    close: "M4 4l8 8M12 4l-8 8",
    stopped: "M3.5 8h9",
    diff: "M3.5 2.5h2a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1h-2a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1zM10.5 2.5h2a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1h-2a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1zM2.5 6h4M9.5 9.5h4"
  };
  var keyCounts = () => ovPending().length === 1 && !s.drafting;
  var IconButton = (p) => {
    const keys2 = () => p.enter ? p.off ? "" : "Enter" : p.accept && keyCounts() ? CHORD : "";
    var _el$7 = _tmpl$76();
    var _el$8 = _el$7.firstChild;
    var _el$9 = _el$8.nextSibling;
    _el$7.addEventListener("click", () => p.onPress());
    insert(_el$7, createComponent(LineIcon, {
      get d() {
        return DRAWN2[p.icon];
      },
      w: 1.4
    }), _el$8);
    insert(_el$7, (() => {
      var _c$ = memo(() => {
        return !!(p.accept || p.enter);
      });
      return () => {
        return _c$() ? (() => {
          var _el$10 = _tmpl$86();
          insert(_el$10, createComponent(Keycap, { get keys() {
            return p.enter ? "Enter" : CHORD;
          } }));
          effect2(() => !keys2(), (_v$, _$p) => {
            _v$ !== _$p && _el$10.classList.toggle("off", _v$);
          });
          return _el$10;
        })() : void 0;
      };
    })(), _el$9);
    effect2(() => {
      return {
        e: readShallow([
          p.kind,
          "ic",
          {
            accept: p.accept === true,
            go: p.enter === true
          }
        ]),
        t: p.name,
        a: (p.tip ?? p.name) + (keys2() ? ` (${keys2().replace(" ", "+")})` : ""),
        o: keys2() === CHORD ? CHORD_NAME : keys2() || void 0
      };
    }, ({ e, t, a, o }, _p$) => {
      className(_el$7, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$7, "aria-label", t);
      a !== _p$?.a && setAttribute(_el$7, "data-tip", a);
      o !== _p$?.o && setAttribute(_el$7, "aria-keyshortcuts", o);
    });
    return _el$7;
  };
  var PAUSE = 600;
  var pressed = 0;
  var brought = {
    id: 0,
    at: 0
  };
  function acceptKey(e) {
    if ([
      "Control",
      "Meta",
      "Shift",
      "Alt"
    ].includes(e.key)) return;
    const rest2 = e.timeStamp - pressed;
    pressed = e.timeStamp;
    if (!isChord(e) || e.defaultPrevented || !keyCounts()) return;
    const on2 = document.activeElement;
    if (on2?.id !== "input" && on2?.closest("button, a, input, textarea, select, [contenteditable]")) return;
    const card2 = ovPending()[0], field = card2 && itemEl.get(card2.id)?.querySelector("input");
    const yes = card2 && itemEl.get(card2.id)?.querySelector("button.accept");
    const to = field ?? yes;
    if (!card2 || !to || to.closest("[inert]")) return;
    e.preventDefault();
    if (e.repeat || rest2 < PAUSE) return;
    if (field || !yes) {
      to.focus();
      return;
    }
    if (!inSight(yes)) {
      yes.scrollIntoView({ block: "nearest" });
      brought = {
        id: card2.id,
        at: e.timeStamp
      };
    } else if (e.timeStamp - Math.max(card2.waits.shown, brought.id === card2.id ? brought.at : 0) > READ_MS) yes.click();
  }
  function diffLines(diff) {
    let inside = false;
    return diff.split("\n").map((text2) => {
      const hunk = text2.startsWith("@@");
      inside = !text2.startsWith("diff --git") && (inside || hunk || /^(-(?!--)|\+(?!\+\+))/.test(text2));
      return {
        text: text2,
        cls: hunk ? "diff-hunk" : inside && text2.startsWith("+") ? "diff-add" : inside && text2.startsWith("-") ? "diff-del" : "diff-ctx"
      };
    });
  }
  function handOn(id) {
    if (byKeys() && itemEl.get(id)?.contains(document.activeElement)) takeKeys();
  }
  function answerEdit(id, req, approved) {
    handOn(id);
    chat.still(() => {
      putItem(id, "card", (c) => {
        c.state = approved ? "accepted" : "rejected";
      });
      flush();
    });
    personAnswered();
    post({
      type: "approval",
      id: req,
      approved
    });
  }
  var ROWS = 24;
  var COLS = 40;
  var LONGEST = COLS * 8;
  var KINDS = {
    "diff-add": "add",
    "diff-del": "del",
    "diff-hunk": "gap"
  };
  var together = (all2) => drawn2(all2.map((l) => ({
    kind: KINDS[l.cls] ?? "same",
    old: 0,
    now: 0,
    text: l.text.replace(/^[-+ ]/, "")
  }))).flatMap((r) => {
    if (r.kind !== "edit") return [{
      text: r.kind === "gap" ? r.text : (r.kind === "add" ? "+" : r.kind === "del" ? "-" : " ") + r.text,
      cls: r.kind === "gap" ? "diff-hunk" : r.kind === "same" ? "diff-ctx" : "diff-" + r.kind,
      second: r.kind === "add" && !!r.words
    }];
    if (r.text.length < LONGEST) return [{
      text: " " + r.text,
      cls: "diff-edit",
      bits: r.bits
    }];
    const side = (not) => r.bits.filter((b) => b.as !== not && (not === "now" || b.as !== "cut")).map((b) => b.text).join("");
    return [{
      text: "-" + side("now"),
      cls: "diff-del"
    }, {
      text: "+" + side("old"),
      cls: "diff-add",
      second: true
    }];
  });
  function cardDiff(all2) {
    const rows = (t) => Math.ceil(Math.min(t.length || 1, LONGEST) / COLS);
    let body3 = all2.slice(all2.findIndex((l) => l.cls !== "diff-ctx" || !/^(---|\+\+\+) /.test(l.text))).filter((l, i) => !(i === 0 && l.cls === "diff-hunk") && !l.text.startsWith("\\")).map((l) => l.cls === "diff-hunk" ? {
      ...l,
      text: "⋯"
    } : {
      ...l,
      text: l.text.replace(/\t/g, "    ")
    });
    const blank = (l) => !!l && !l.text.trim();
    const last2 = body3.findLastIndex((l) => /diff-(add|del)/.test(l.cls)), tail = last2 < 0 ? -1 : body3.findIndex((l, i) => i > last2 && blank(l));
    if (tail > 0) body3.length = tail;
    while (blank(body3.at(-1))) body3.pop();
    while (blank(body3[0])) body3.shift();
    body3 = together(body3);
    let used = 0, end3 = body3.findIndex((l) => (used += rows(l.text)) > ROWS);
    if (end3 < 0) end3 = body3.length;
    if (body3.length - end3 <= 3 && body3.slice(end3).every((l) => rows(l.text) === 1)) end3 = body3.length;
    end3 = Math.min(body3.length, Math.max(end3, 1));
    if (body3[end3]?.second) end3 += end3 > 1 ? -1 : 1;
    const gap = body3.slice(0, end3).findLastIndex((l) => l.cls === "diff-hunk");
    if (end3 < body3.length && gap > 0 && body3.slice(gap + 1, end3).every((l) => l.cls === "diff-ctx")) end3 = gap;
    const lines = body3.slice(0, end3), rest2 = body3.length - end3, long = lines.some((l) => l.text.length > LONGEST);
    return {
      lines: lines.map((l) => l.text.length > LONGEST ? {
        ...l,
        text: l.text.slice(0, LONGEST) + "…"
      } : l),
      more: rest2 ? rest2 + (rest2 === 1 ? " more line" : " more lines") : long ? "Whole change" : ""
    };
  }
  var wrapAt = (text2) => {
    const n = Math.min(text2.search(/[^-+\s]|$/) + 2, 16) + "ch";
    return {
      "padding-left": n,
      "text-indent": "-" + n
    };
  };
  var pieces = (text2) => text2.split(/(?<=[([{,])(?![)\]}])|(?=\.[a-z_])/i);
  var Text2 = (p) => createComponent(For, {
    get each() {
      return pieces(p.of);
    },
    keyed: false,
    children: (part4, i) => [i ? _tmpl$96() : void 0, memo(part4)]
  });
  var Edited = (p) => [" ", createComponent(For, {
    get each() {
      return p.bits.map((b, i) => ({
        b,
        next: b.as === "old" && p.bits[i + 1]?.as === "now" ? p.bits[i + 1] : void 0,
        done: b.as === "now" && p.bits[i - 1]?.as === "old"
      }));
    },
    children: ({ b, next, done: done2 }) => done2 ? null : b.as === "same" ? createComponent(Text2, { get of() {
      return b.text;
    } }) : b.as === "cut" ? _tmpl$105() : (() => {
      var _el$13 = _tmpl$115();
      var _el$14 = _el$13.firstChild;
      var _el$15 = _el$14.nextSibling;
      insert(_el$13, (() => {
        var _c$2 = memo(() => {
          return b.as === "old";
        });
        return () => {
          return _c$2() ? createComponent(Struck, {
            get text() {
              return b.text;
            },
            rest: (n) => b.text.slice(n)
          }) : (() => {
            var _el$16 = _tmpl$124();
            insert(_el$16, () => {
              return b.text;
            });
            return _el$16;
          })();
        };
      })(), _el$14);
      insert(_el$13, next ? (() => {
        var _el$17 = _tmpl$124();
        insert(_el$17, () => {
          return next.text;
        });
        return _el$17;
      })() : void 0, _el$15);
      effect2(() => !!(b.text.length + (next?.text.length ?? 0) <= COLS / 2), (_v$, _$p) => {
        _v$ !== _$p && _el$13.classList.toggle("swap", _v$);
      });
      return _el$13;
    })()
  })];
  var Verdict = (p) => {
    const word = () => p.state === "accepted" ? "Accepted" : p.state === "rejected" ? "Rejected" : "Cancelled by Stop";
    var _el$18 = _tmpl$133();
    insert(_el$18, createComponent(LineIcon, {
      get d() {
        return memo(() => {
          return p.state === "accepted";
        })() ? DRAWN2.tick : memo(() => {
          return p.state === "rejected";
        })() ? DRAWN2.close : DRAWN2.stopped;
      },
      w: 1.8
    }));
    effect2(() => {
      return {
        e: readShallow(["verdict", p.state]),
        t: word(),
        a: word()
      };
    }, ({ e, t, a }, _p$) => {
      className(_el$18, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$18, "aria-label", t);
      a !== _p$?.a && setAttribute(_el$18, "data-tip", a);
    });
    return _el$18;
  };
  var EditCard = (p) => {
    const lines = createMemo2(() => diffLines(p.ev.diff || ""));
    const shown7 = createMemo2(() => cardDiff(lines()));
    const count2 = (cls) => lines().filter((l) => l.cls === cls).length;
    const showDiff = () => post({
      type: "show_diff",
      id: p.ev.id
    });
    const resolve2 = (approved) => answerEdit(p.item.id, p.ev.id, approved);
    const [open3, setOpen4] = createSignal2(false);
    const waits2 = () => p.item.state === "open";
    const head = () => [
      (() => {
        var _el$19 = _tmpl$143();
        insert(_el$19, () => {
          return p.ev.path;
        });
        return _el$19;
      })(),
      memo(() => {
        return memo(() => {
          return !waits2();
        })() ? createComponent(Verdict, { get state() {
          return p.item.state;
        } }) : void 0;
      }),
      (() => {
        var _el$20 = _tmpl$152();
        var _el$21 = _el$20.firstChild;
        var _el$22 = _el$21.nextSibling;
        insert(_el$20, (() => {
          var _c$3 = memo(() => {
            return !!count2("diff-add");
          });
          return () => {
            return _c$3() ? (() => {
              var _el$23 = _tmpl$162();
              insert(_el$23, () => {
                return "+" + count2("diff-add");
              });
              return _el$23;
            })() : void 0;
          };
        })(), _el$21);
        insert(_el$20, (() => {
          var _c$4 = memo(() => {
            return !!count2("diff-del");
          });
          return () => {
            return _c$4() ? (() => {
              var _el$24 = _tmpl$172();
              insert(_el$24, () => {
                return "-" + count2("diff-del");
              });
              return _el$24;
            })() : void 0;
          };
        })(), _el$22);
        return _el$20;
      })()
    ];
    var _el$25 = _tmpl$182();
    var _el$26 = _el$25.firstChild;
    var _el$27 = _el$26.nextSibling;
    var _el$28 = _el$27.nextSibling;
    ref(() => {
      return (e) => {
        itemEl.set(p.item.id, e);
      };
    }, _el$25);
    insert(_el$25, (() => {
      var _c$5 = memo(() => {
        return !!waits2();
      });
      return () => {
        return _c$5() ? (() => {
          var _el$29 = _tmpl$192();
          insert(_el$29, head);
          return _el$29;
        })() : (() => {
          var _el$30 = _tmpl$202();
          _el$30.addEventListener("click", () => chat.still(() => {
            setOpen4(!open3());
            flush();
          }));
          insert(_el$30, head);
          effect2(() => open3() ? "true" : "false", (_v$, _$p) => {
            _v$ !== _$p && setAttribute(_el$30, "aria-expanded", _v$);
          });
          return _el$30;
        })();
      };
    })(), _el$26);
    insert(_el$25, (() => {
      var _c$6 = memo(() => {
        return !!(waits2() || open3());
      });
      return () => {
        return _c$6() ? [(() => {
          var _el$31 = _tmpl$212();
          insert(_el$31, createComponent(For, {
            get each() {
              return shown7().lines;
            },
            keyed: false,
            children: (l) => (() => {
              var _el$33 = _tmpl$232();
              insert(_el$33, createComponent(Show, {
                get when() {
                  return l().bits;
                },
                get fallback() {
                  return createComponent(Text2, { get of() {
                    return l().text || " ";
                  } });
                },
                children: (bits) => createComponent(Edited, { get bits() {
                  return bits();
                } })
              }));
              effect2(() => {
                return {
                  e: readShallow(l().cls),
                  t: readShallow(wrapAt(l().text))
                };
              }, ({ e, t }, _p$) => {
                className(_el$33, e, _p$?.e);
                style(_el$33, t, _p$?.t);
              });
              return _el$33;
            })()
          }));
          return _el$31;
        })(), createComponent(Show, {
          get when() {
            return shown7().more;
          },
          get children() {
            var _el$32 = _tmpl$222();
            _el$32.addEventListener("click", showDiff);
            insert(_el$32, () => {
              return shown7().more;
            });
            effect2(() => !waits2(), (_v$, _$p) => {
              _v$ !== _$p && setAttribute(_el$32, "disabled", _v$);
            });
            return _el$32;
          }
        })] : void 0;
      };
    })(), _el$27);
    insert(_el$25, (() => {
      var _c$7 = memo(() => {
        return !!waits2();
      });
      return () => {
        return _c$7() ? (() => {
          var _el$34 = _tmpl$242();
          var _el$35 = _el$34.firstChild;
          var _el$36 = _el$35.nextSibling;
          var _el$37 = _el$36.nextSibling;
          insert(_el$34, createComponent(IconButton, {
            kind: "primary",
            name: "Accept",
            icon: "tick",
            accept: true,
            onPress: () => resolve2(true)
          }), _el$35);
          insert(_el$34, createComponent(IconButton, {
            kind: "outline",
            name: "Reject",
            icon: "close",
            onPress: () => resolve2(false)
          }), _el$36);
          insert(_el$34, (() => {
            var _c$8 = memo(() => {
              return s.shownDiff !== p.ev.id;
            });
            return () => {
              return _c$8() ? createComponent(IconButton, {
                kind: "outline",
                name: "Open diff",
                icon: "diff",
                onPress: showDiff
              }) : void 0;
            };
          })(), _el$37);
          return _el$34;
        })() : void 0;
      };
    })(), _el$28);
    return _el$25;
  };
  function answered2(id, m2) {
    handOn(id);
    drop(id);
    personAnswered();
    post({
      type: "approval",
      ...m2
    });
  }
  var hereAt = 0;
  var here = () => {
    if (Date.now() - hereAt < 2e3 || !s.log.some((i) => i.k === "card" && i.state === "open")) return;
    hereAt = Date.now();
    post({ type: "here" });
  };
  for (const what of [
    "pointerdown",
    "keydown",
    "wheel"
  ]) window.addEventListener(what, here, { passive: true });
  window.addEventListener("keydown", acceptKey);
  window.addEventListener("pointermove", (e) => {
    if (Math.abs(e.movementX) + Math.abs(e.movementY) > 2) here();
  });
  function skipCard(req) {
    const card2 = s.log.find((i) => i.k === "card" && i.ev.id === req);
    if (card2) drop(card2.id);
    personAnswered();
  }
  function typedAnswer(ev) {
    const card2 = s.log.find((i) => i.k === "card" && i.ev.id === ev.id && i.state === "open");
    if (card2?.k !== "card") return;
    const type = card2.ev.type;
    if (type === "approve_edit" || type === "ask") chat.still(() => {
      putItem(card2.id, "card", (c) => {
        c.state = ev.state;
        c.answer = ev.text ?? "";
      });
      flush();
    });
    else drop(card2.id);
    if (type === "ask") resetAssistant();
    personAnswered();
  }
  function dropOpen() {
    for (const c of ovPending()) drop(c.id);
  }
  var CommandCard = (p) => {
    const rule = () => p.ev.remember?.project, prefix = () => rule()?.kind === "prefix" ? rule()?.rule : void 0;
    const resolve2 = (approved, remember2) => answered2(p.item.id, {
      id: p.ev.id,
      approved,
      ...remember2 ? { remember: remember2 } : {}
    });
    const chatTip = () => p.ev.host ? "Allow on " + p.ev.host + " this chat" : prefix() !== void 0 ? "Allow in this chat:\n" + prefix() : "Allow this command in this chat";
    const alwaysTip = () => p.ev.host ? "Always allow on " + p.ev.host + ":\n" + rule()?.rule + (prefix() !== void 0 ? " ..." : "") : prefix() !== void 0 ? "Always allow in this project:\n" + prefix() : "Always allow this command here";
    var _el$38 = _tmpl$282();
    var _el$39 = _el$38.firstChild;
    var _el$40 = _el$39.nextSibling;
    var _el$41 = _el$40.nextSibling;
    var _el$45 = _el$41.nextSibling;
    ref(() => {
      return (e) => {
        itemEl.set(p.item.id, e);
      };
    }, _el$38);
    insert(_el$38, (() => {
      var _c$9 = memo(() => {
        return !!command(p.ev).label;
      });
      return () => {
        return _c$9() ? (() => {
          var _el$46 = _tmpl$292();
          var _el$47 = _el$46.firstChild;
          var _el$48 = _el$47.nextSibling;
          insert(_el$46, (() => {
            var _c$12 = memo(() => {
              return !!p.ev.host;
            });
            return () => {
              return _c$12() ? createComponent(HostIcon, {}) : void 0;
            };
          })(), _el$47);
          insert(_el$46, () => {
            return command(p.ev).label;
          }, _el$48);
          effect2(() => !!p.ev.host, (_v$, _$p) => {
            _v$ !== _$p && _el$46.classList.toggle("host-label", _v$);
          });
          return _el$46;
        })() : void 0;
      };
    })(), _el$39);
    insert(_el$39, () => {
      return command(p.ev).body;
    });
    insert(_el$38, (() => {
      var _c$10 = memo(() => {
        return !!p.ev.remember?.why;
      });
      return () => {
        return _c$10() ? (() => {
          var _el$49 = _tmpl$302();
          insert(_el$49, () => {
            return p.ev.remember?.why;
          });
          return _el$49;
        })() : void 0;
      };
    })(), _el$40);
    insert(_el$38, (() => {
      var _c$11 = memo(() => {
        return !!p.ev.remember?.site;
      });
      return () => {
        return _c$11() ? (() => {
          var _el$50 = _tmpl$31();
          insert(_el$50, () => {
            return p.ev.remember?.site;
          });
          return _el$50;
        })() : void 0;
      };
    })(), _el$41);
    insert(_el$38, createComponent(Buttons, {
      get item() {
        return p.item;
      },
      get children() {
        return [
          createComponent(IconButton, {
            kind: "primary",
            name: "Once",
            icon: "tick",
            accept: true,
            onPress: () => resolve2(true)
          }),
          createComponent(Show, {
            get when() {
              return p.ev.remember?.site;
            },
            get children() {
              var _el$42 = _tmpl$252();
              _el$42.addEventListener("click", () => resolve2(true, "site"));
              return _el$42;
            }
          }),
          createComponent(Show, {
            get when() {
              return p.ev.remember?.chat;
            },
            get children() {
              var _el$43 = _tmpl$262();
              _el$43.addEventListener("click", () => resolve2(true, "chat"));
              effect2(() => chatTip(), (_v$, _$p) => {
                _v$ !== _$p && setAttribute(_el$43, "data-tip", _v$);
              });
              return _el$43;
            }
          }),
          createComponent(Show, {
            get when() {
              return rule();
            },
            get children() {
              var _el$44 = _tmpl$272();
              _el$44.addEventListener("click", () => resolve2(true, "project"));
              effect2(() => alwaysTip(), (_v$, _$p) => {
                _v$ !== _$p && setAttribute(_el$44, "data-tip", _v$);
              });
              return _el$44;
            }
          }),
          createComponent(IconButton, {
            kind: "outline",
            name: "Decline",
            icon: "close",
            onPress: () => resolve2(false)
          })
        ];
      }
    }), _el$45);
    return _el$38;
  };
  var ACCESS_NAME = { always: "Always" };
  var AccessCard = (p) => {
    const resolve2 = (choice) => answered2(p.item.id, {
      id: p.ev.id,
      approved: choice !== "no",
      choice
    });
    const tip = (c) => c === "once" ? "Allow this access once" : c !== "always" ? void 0 : p.ev.kind === "env" ? "Always allow .env files here" : "Always allow this folder";
    var _el$51 = _tmpl$322();
    var _el$52 = _el$51.firstChild;
    var _el$53 = _el$52.nextSibling;
    ref(() => {
      return (e) => {
        itemEl.set(p.item.id, e);
      };
    }, _el$51);
    insert(_el$52, () => {
      return accessKind(p.ev);
    });
    insert(_el$53, () => {
      return p.ev.question || "Allow access?";
    });
    insert(_el$51, createComponent(Buttons, {
      get item() {
        return p.item;
      },
      get children() {
        return [createComponent(For, {
          get each() {
            return p.ev.choices ?? ["once"];
          },
          keyed: false,
          children: (c, i) => memo(() => {
            return memo(() => {
              return c() === "once";
            })() ? createComponent(IconButton, {
              kind: "primary",
              name: "Once",
              icon: "tick",
              get tip() {
                return tip("once");
              },
              get accept() {
                return p.ev.kind !== "credentials";
              },
              onPress: () => resolve2("once")
            }) : (() => {
              var _el$54 = _tmpl$332();
              _el$54.addEventListener("click", () => resolve2(c()));
              insert(_el$54, () => {
                return ACCESS_NAME[c()] || c();
              });
              effect2(() => {
                return {
                  e: readShallow(i === 0 ? "primary" : "outline"),
                  t: tip(c())
                };
              }, ({ e, t }, _p$) => {
                className(_el$54, e, _p$?.e);
                t !== _p$?.t && setAttribute(_el$54, "data-tip", t);
              });
              return _el$54;
            })();
          })
        }), createComponent(IconButton, {
          kind: "outline",
          name: "Decline",
          icon: "close",
          onPress: () => resolve2("no")
        })];
      }
    }), null);
    return _el$51;
  };
  var Field = (p) => {
    let el, began2 = 0, spent2 = 0;
    const came = performance.now(), early = () => !spent2 && began2 > 0 && began2 < came + READ_MS;
    const key = (e) => {
      if (e.key !== "Enter" || e.isComposing) return;
      e.preventDefault();
      if (e.repeat) return;
      if (early()) {
        spent2 = e.timeStamp;
        p.lit(true);
        say2("Not sent yet. Press Enter again to send it.");
        return;
      }
      if (spent2 && e.timeStamp - spent2 < PAUSE) return;
      const go = el?.closest(".card")?.querySelector("button.go");
      if (go && !inSight(go)) {
        go.scrollIntoView({ block: "nearest" });
        return;
      }
      p.send();
    };
    onSettled(() => {
      const on2 = document.activeElement, free2 = on2?.id === "input" || !on2?.closest("input, textarea, [contenteditable], #term, #dialogs");
      if (free2 && !s.drafting && performance.now() - typedAt() > READ_MS) {
        el?.focus();
        p.lit(document.activeElement === el);
      }
    });
    var _el$55 = _tmpl$342();
    _el$55.addEventListener("input", (e) => {
      if (!e.currentTarget.value) began2 = spent2 = 0;
      else began2 ||= performance.now();
      p.lit(!early());
    });
    _el$55.addEventListener("keydown", key);
    _el$55.addEventListener("blur", () => p.lit(false));
    _el$55.addEventListener("focus", () => p.lit(!early()));
    ref(() => {
      return (e) => {
        el = e;
        p.box(e);
      };
    }, _el$55);
    effect2(() => {
      return {
        e: readShallow(p.class),
        t: p.secret ? "password" : "text",
        a: p.secret ? "false" : void 0,
        o: p.secret ?? "Your reply",
        i: p.secret ? void 0 : "Your reply"
      };
    }, ({ e, t, a, o, i }, _p$) => {
      className(_el$55, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$55, "type", t);
      a !== _p$?.a && setAttribute(_el$55, "spellcheck", a);
      o !== _p$?.o && setAttribute(_el$55, "aria-label", o);
      i !== _p$?.i && setAttribute(_el$55, "placeholder", i);
    });
    return _el$55;
  };
  var AskCard = (p) => {
    let ans;
    const submit = () => {
      const text2 = ans?.value.trim() ?? "";
      if (!text2) {
        ans?.focus();
        return;
      }
      handOn(p.item.id);
      putItem(p.item.id, "card", (c) => {
        c.state = "replied";
        c.answer = text2;
      });
      resetAssistant();
      personAnswered();
      post({
        type: "answer",
        id: p.ev.id,
        text: text2
      });
    };
    const [lit, setLit] = createSignal2(false);
    var _el$56 = _tmpl$352();
    var _el$57 = _el$56.firstChild;
    var _el$58 = _el$57.nextSibling;
    ref(() => {
      return (e) => {
        itemEl.set(p.item.id, e);
      };
    }, _el$56);
    insert(_el$58, () => {
      return nodes(renderMarkdown(p.ev.question || "", false));
    });
    insert(_el$56, createComponent(Buttons, {
      get item() {
        return p.item;
      },
      get children() {
        return [createComponent(Field, {
          get item() {
            return p.item;
          },
          class: "ask-input",
          lit: setLit,
          send: submit,
          box: (e) => {
            ans = e;
          }
        }), createComponent(IconButton, {
          kind: "primary",
          name: "Reply",
          icon: "tick",
          enter: true,
          get off() {
            return !lit();
          },
          onPress: submit
        })];
      }
    }), null);
    return _el$56;
  };
  var SshCard = (p) => {
    let pw;
    const isKey2 = () => p.ev.kind === "hostkey";
    const prints = () => (isKey2() ? p.ev.fingerprints ?? [] : []).map((f) => {
      const m2 = /(SHA256:\S+).*\((\w+)\)\s*$/.exec(f);
      return {
        kind: m2?.[2] ?? "",
        hash: m2?.[1] ?? f
      };
    });
    const resolve2 = (approved) => {
      const secret = pw?.value;
      if (pw) pw.value = "";
      answered2(p.item.id, {
        id: p.ev.id,
        approved,
        ...approved && secret !== void 0 ? { secret } : {}
      });
    };
    const send2 = () => {
      if (pw?.value) resolve2(true);
    };
    const [lit, setLit] = createSignal2(false);
    var _el$59 = _tmpl$362();
    var _el$60 = _el$59.firstChild;
    var _el$61 = _el$60.firstChild;
    var _el$62 = _el$61.nextSibling;
    var _el$63 = _el$60.nextSibling;
    var _el$64 = _el$63.nextSibling;
    var _el$65 = _el$64.nextSibling;
    var _el$66 = _el$65.nextSibling;
    ref(() => {
      return (e) => {
        itemEl.set(p.item.id, e);
      };
    }, _el$59);
    insert(_el$60, createComponent(HostIcon, {}), _el$61);
    insert(_el$60, () => {
      return p.ev.host || "";
    }, _el$62);
    insert(_el$63, () => {
      return sshTitle(p.ev);
    });
    insert(_el$59, (() => {
      var _c$13 = memo(() => {
        return !!(isKey2() || p.ev.kind === "sudo" && p.ev.command);
      });
      return () => {
        return _c$13() ? (() => {
          var _el$67 = _tmpl$372();
          insert(_el$67, createComponent(Show, {
            get when() {
              return prints()[0];
            },
            get fallback() {
              return memo(() => {
                return !!isKey2();
              })() ? "(no key)" : "$ " + p.ev.command;
            },
            children: (x) => [(() => {
              var _el$68 = _tmpl$382();
              insert(_el$68, () => {
                return x().kind;
              });
              return _el$68;
            })(), memo(() => {
              return x().hash;
            })]
          }));
          effect2(() => prints().length > 1 ? prints().slice(1).map((x) => x.kind + " " + x.hash).join("\n") : void 0, (_v$, _$p) => {
            _v$ !== _$p && setAttribute(_el$67, "data-tip", _v$);
          });
          return _el$67;
        })() : void 0;
      };
    })(), _el$64);
    insert(_el$59, (() => {
      var _c$14 = memo(() => {
        return !isKey2();
      });
      return () => {
        return _c$14() ? (() => {
          var _el$69 = _tmpl$39();
          var _el$70 = _el$69.firstChild;
          insert(_el$69, createComponent(Field, {
            get item() {
              return p.item;
            },
            get secret() {
              return sshTitle(p.ev);
            },
            lit: setLit,
            send: send2,
            box: (e) => {
              pw = e;
            }
          }), _el$70);
          _el$70.addEventListener("click", send2);
          insert(_el$70, createComponent(LineIcon, {
            d: ENTER,
            w: 1.4
          }));
          effect2(() => {
            return {
              e: !lit(),
              t: "Send once, never saved" + (lit() ? " (Enter)" : "")
            };
          }, ({ e, t }, _p$) => {
            e !== _p$?.e && _el$70.classList.toggle("off", e);
            t !== _p$?.t && setAttribute(_el$70, "data-tip", t);
          });
          return _el$69;
        })() : void 0;
      };
    })(), _el$65);
    insert(_el$59, createComponent(Buttons, {
      get item() {
        return p.item;
      },
      get children() {
        return [createComponent(Show, {
          get when() {
            return isKey2();
          },
          get children() {
            return createComponent(IconButton, {
              kind: "primary",
              name: "Trust",
              icon: "tick",
              get tip() {
                return "Save this key for " + (p.ev.host || "host");
              },
              onPress: () => resolve2(true)
            });
          }
        }), createComponent(IconButton, {
          kind: "outline",
          name: "Decline",
          icon: "close",
          onPress: () => resolve2(false)
        })];
      }
    }), _el$66);
    return _el$59;
  };
  function pick(ev, t) {
    return is2(ev, t) ? ev : void 0;
  }
  function is2(ev, t) {
    return ev.type === t;
  }
  var ApprovalCard = (p) => createComponent(Switch, { get children() {
    return [
      createComponent(Match, {
        get when() {
          return pick(p.item.ev, "approve_edit");
        },
        children: (ev) => createComponent(EditCard, {
          get item() {
            return p.item;
          },
          get ev() {
            return ev();
          }
        })
      }),
      createComponent(Match, {
        get when() {
          return pick(p.item.ev, "approve_command");
        },
        children: (ev) => createComponent(CommandCard, {
          get item() {
            return p.item;
          },
          get ev() {
            return ev();
          }
        })
      }),
      createComponent(Match, {
        get when() {
          return pick(p.item.ev, "approve_access");
        },
        children: (ev) => createComponent(AccessCard, {
          get item() {
            return p.item;
          },
          get ev() {
            return ev();
          }
        })
      }),
      createComponent(Match, {
        get when() {
          return pick(p.item.ev, "ask");
        },
        children: (ev) => createComponent(AskCard, {
          get item() {
            return p.item;
          },
          get ev() {
            return ev();
          }
        })
      }),
      createComponent(Match, {
        get when() {
          return pick(p.item.ev, "ssh_prompt");
        },
        children: (ev) => createComponent(SshCard, {
          get item() {
            return p.item;
          },
          get ev() {
            return ev();
          }
        })
      })
    ];
  } });
  var EditConfirm = (p) => {
    const choose2 = (code) => {
      handOn(p.item.id);
      drop(p.item.id);
      submitEdit(code);
    };
    var _el$71 = _tmpl$40();
    var _el$72 = _el$71.firstChild;
    var _el$73 = _el$72.nextSibling;
    var _el$74 = _el$73.nextSibling;
    ref(() => {
      return (e) => {
        itemEl.set(p.item.id, e);
      };
    }, _el$71);
    insert(_el$72, () => {
      return p.item.ev.keep_only ? "Files can't be rolled back" : "Roll back files too?";
    });
    insert(_el$73, createComponent(For, {
      get each() {
        return p.item.ev.risks ?? [];
      },
      keyed: false,
      children: (r) => (() => {
        var _el$75 = _tmpl$41();
        insert(_el$75, r);
        return _el$75;
      })()
    }));
    insert(_el$74, (() => {
      var _c$15 = memo(() => {
        return !p.item.cancelled;
      });
      return () => {
        return _c$15() ? [
          createComponent(Show, {
            get when() {
              return !p.item.ev.keep_only;
            },
            get children() {
              var _el$76 = _tmpl$422();
              _el$76.addEventListener("click", () => choose2("rollback"));
              return _el$76;
            }
          }),
          (() => {
            var _el$77 = _tmpl$432();
            _el$77.addEventListener("click", () => choose2("keep"));
            return _el$77;
          })(),
          createComponent(IconButton, {
            kind: "outline",
            name: "Cancel",
            icon: "close",
            onPress: () => {
              handOn(p.item.id);
              cancelEdit();
            }
          })
        ] : createComponent(Cancelled, {});
      };
    })());
    return _el$71;
  };

  // src/panel/views/JobLine.tsx
  var _tmpl$47 = /* @__PURE__ */ template(`<div><svg class=wc-hook viewBox="0 0 14 14"fill=none stroke=currentColor stroke-width=1.3 stroke-linecap=round><path d="M3 1.5v4.5a4 4 0 0 0 4 4h5"></path></svg><button class=wc-title data-tip="Open the worker's transcript"></button><button class=wc-ind><span class=wc-dots><i></i><i></i><i></i></span><span class=wc-mark></span></button><span class=wc-more>`);
  var _tmpl$213 = /* @__PURE__ */ template(`<span class=wc-meta data-tip-kind=list><!><!><!>`);
  var _tmpl$310 = /* @__PURE__ */ template(`<span class=wc-meta>`);
  var _tmpl$48 = /* @__PURE__ */ template(`<span class=wc-took>`);
  var MARK2 = {
    working: "",
    needs: "needs you",
    done: "✓",
    stopped: "■",
    failed: "!",
    unfinished: "!"
  };
  var HOW = {
    working: "",
    needs: "",
    done: "",
    stopped: "Stopped",
    failed: "Failed",
    unfinished: "Not finished"
  };
  var running = (j, _now) => {
    const steps = j.steps.length ? jobSteps(j) : [];
    return (steps.length ? stepsDone(steps) + "/" + steps.length + " · " : "") + since2(j.start);
  };
  var ended2 = (j) => [HOW[j.status], j.steps.length && j.status !== "done" ? Math.min(j.done, j.steps.length) + "/" + j.steps.length : ""].filter(Boolean).join(" · ");
  var JobLine = (p) => {
    const mark2 = (e) => {
      e.stopPropagation();
      if (s.pop?.job === p.job.id && s.pop.pinned) hidePop();
      else {
        showPop(p.job.id, true);
        if (!e.detail) enterPop();
      }
    };
    var _el$ = _tmpl$47();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.nextSibling;
    var _el$4 = _el$3.nextSibling;
    var _el$5 = _el$4.firstChild;
    var _el$6 = _el$5.nextSibling;
    var _el$7 = _el$4.nextSibling;
    _el$.addEventListener("click", () => openSplit(p.job.id));
    insert(_el$3, () => {
      return p.job.title;
    });
    _el$4.addEventListener("click", mark2);
    _el$4.addEventListener("mouseleave", () => {
      if (!s.pop?.pinned) hidePop();
    });
    _el$4.addEventListener("mouseenter", () => showPop(p.job.id, false));
    ref(() => {
      return (e) => {
        markEl.set(p.job.id, e);
      };
    }, _el$4);
    insert(_el$6, () => {
      return MARK2[p.job.status];
    });
    insert(_el$, (() => {
      var _c$ = memo(() => {
        return !isOpen2(p.job);
      });
      return () => {
        return _c$() ? (() => {
          var _el$8 = _tmpl$213();
          var _el$9 = _el$8.firstChild;
          var _el$10 = _el$9.nextSibling;
          var _el$11 = _el$10.nextSibling;
          insert(_el$8, () => {
            return ended2(p.job);
          }, _el$9);
          insert(_el$8, createComponent(ActsParts, {
            get acts() {
              return p.job.acts;
            },
            get lead() {
              return !!ended2(p.job);
            }
          }), _el$10);
          insert(_el$8, (() => {
            var _c$2 = memo(() => {
              return !!(p.job.status === "failed" || p.job.old);
            });
            return () => {
              return _c$2() ? (() => {
                var _el$13 = _tmpl$48();
                insert(_el$13, () => {
                  return " · " + since2(p.job.start + p.job.waited, p.job.end);
                });
                return _el$13;
              })() : void 0;
            };
          })(), _el$11);
          effect2(() => p.job.acts?.title || "", (_v$, _$p) => {
            _v$ !== _$p && setAttribute(_el$8, "data-tip", _v$);
          });
          return _el$8;
        })() : (() => {
          var _el$12 = _tmpl$310();
          insert(_el$12, () => {
            return running(p.job, s.now);
          });
          return _el$12;
        })();
      };
    })(), _el$7);
    insert(_el$7, createComponent(LineIcon, {
      d: RIGHT,
      w: 1.2
    }));
    effect2(() => {
      return {
        e: readShallow([
          "wchip",
          p.job.status,
          { viewing: s.splitJob === p.job.id }
        ]),
        t: p.job.id,
        a: "Worker " + p.job.status + " · steps"
      };
    }, ({ e, t, a }, _p$) => {
      className(_el$, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$, "data-job", t);
      a !== _p$?.a && setAttribute(_el$4, "aria-label", a);
    });
    return _el$;
  };

  // src/shared/charts.ts
  var CHART = "M2 2v12h12M5 6h3v5H5zM6.5 3.5V6M6.5 11v1.5M12 3v2M12 10v2M10.5 5h3v5h-3z";
  var CHART_ICON = CHART;
  function nameOf(c) {
    const { split: split2, by: step } = c.what, { long } = c;
    if (long) {
      const of = (v3) => v3 === long.value ? long.name || "parameters" : v3;
      return nameOf({ ...c, long: void 0, what: { ...c.what, y: of(c.what.y), x: of(c.what.x), ...!long.name && { split: void 0 } } });
    }
    return typeof split2 === "string" ? `${nameOfOne(c)}, each ${typeof step === "string" && step ? step : split2}` : nameOfOne(c);
  }
  function nameOfOne(c) {
    const { chart, x, y, group: group2, within } = c.what, by = typeof group2 === "string" ? ` by ${group2}` : "";
    if (!chart) return "New chart";
    if (chart === "control") return `${String(y)}, ${within === "range" ? "XBar/R" : within === "sd" ? "XBar/S" : "control"}`;
    if (chart === "histogram") return String(y) + (by && `, histogram${by}`);
    if (chart === "scatter") return `${String(y)}, ${String(x)}${by}`;
    if (chart === "bar") return `${typeof y === "string" && c.what.stat !== "count" ? y : "rows"} by ${String(x)}${typeof group2 === "string" ? `, ${group2}` : ""}`;
    return `${String(y)}${chart === "line" ? " over time" : ""}${by}`;
  }

  // src/panel/views/ModeStrip.tsx
  var _tmpl$49 = /* @__PURE__ */ template(`<span class=preset>`);
  var _tmpl$214 = /* @__PURE__ */ template(`<button class="st-btn on eye"><svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linecap=round stroke-linejoin=round><path d="M1.6 8S4 3.6 8 3.6 14.4 8 14.4 8 12 12.4 8 12.4 1.6 8 1.6 8z"></path><circle cx=8 cy=8 r=2>`);
  var modeBtn = {
    ask: byId("askModeBtn"),
    edit: byId("editModeBtn"),
    auto: byId("autoModeBtn"),
    "hands-off": byId("handsOffModeBtn")
  };
  var LOOK = {
    ask: {
      accent: "m-ask",
      card: "plan-mode",
      btn: "plan"
    },
    edit: {
      accent: "m-edit",
      card: "edit-mode",
      btn: "edit"
    },
    auto: {
      accent: "m-auto",
      card: "auto-mode",
      btn: "auto"
    },
    "hands-off": {
      accent: "m-hands-off",
      card: "hands-off-mode",
      btn: ""
    }
  };
  var MODES = [
    "ask",
    "edit",
    "auto",
    "hands-off"
  ];
  var HANDS_OFF_TIP = modeBtn["hands-off"].dataset.tip ?? "";
  var AUTO_TIP = modeBtn.auto.dataset.tip ?? "";
  var ghost = byId("ghostSwitch");
  function updatePlanBtn() {
    const cards = document.querySelectorAll(".composer-card");
    for (const m2 of MODES) {
      const on2 = m2 === s.curMode, look2 = LOOK[m2];
      modeBtn[m2].className = (m2 === "hands-off" ? "hands-off " : "") + (on2 ? "active " + look2.btn : "");
      document.body.classList.toggle(look2.accent, on2);
      for (const c of cards) c.classList.toggle(look2.card, on2);
    }
  }
  function setMode(m2) {
    if (m2 === "hands-off") {
      toggleModePop("hands-off");
      return;
    }
    v.pickedMode = m2;
    v.isPlan = m2 === "ask";
    put2((x) => {
      x.curMode = m2;
    });
    updatePlanBtn();
    post({
      type: "set_mode",
      mode: m2
    });
  }
  function setIncognito(on2) {
    put2((x) => {
      x.incognito = on2;
    });
    syncHint();
    paintWelcomeGhost();
  }
  var own = () => s.autoPreset && s.autoPreset.name !== "default" ? s.autoPreset : null;
  var AutoLabel = () => ["Auto", createComponent(Show, {
    get when() {
      return own();
    },
    children: (p) => [" ", (() => {
      var _el$ = _tmpl$49();
      insert(_el$, (() => {
        var _c$ = memo(() => {
          return p().label.length > 12;
        });
        return () => {
          return _c$() ? p().label.slice(0, 11) + "…" : p().label;
        };
      })());
      effect2(() => !!(p().name === "aggressive"), (_v$, _$p) => {
        _v$ !== _$p && _el$.classList.toggle("hot", _v$);
      });
      return _el$;
    })()]
  })];
  var [following, setFollowing] = createSignal2(null);
  var Eye = () => createComponent(Show, {
    get when() {
      return following();
    },
    children: (f) => {
      const tip = () => f().dot ? "Show the new edit" : f().on ? "Stop showing edits" : "Show edits as they happen";
      var _el$2 = _tmpl$214();
      _el$2.addEventListener("click", () => post({ type: "follow" }));
      effect2(() => {
        return {
          e: !!f().on,
          t: !!f().dot,
          a: tip(),
          o: tip(),
          i: f().on ? "true" : "false"
        };
      }, ({ e, t, a, o, i }, _p$) => {
        e !== _p$?.e && _el$2.classList.toggle("open", e);
        t !== _p$?.t && _el$2.classList.toggle("late", t);
        a !== _p$?.a && setAttribute(_el$2, "data-tip", a);
        o !== _p$?.o && setAttribute(_el$2, "aria-label", o);
        i !== _p$?.i && setAttribute(_el$2, "aria-pressed", i);
      });
      return _el$2;
    }
  });
  function mountModeStrip() {
    document.body.classList.add("m-edit");
    modeBtn.auto.textContent = "";
    render(() => createComponent(AutoLabel, {}), modeBtn.auto);
    render(() => createComponent(Eye, {}), byId("followEye"));
    watch(() => own() ? "Auto: " + own()?.label + " preset" : s.curMode === "auto" ? "Click to pick a preset" : AUTO_TIP, (tip) => {
      modeBtn.auto.dataset.tip = tip;
    });
    watch(() => s.handsOffFolders ? "Hands-off in:\n" + s.handsOffFolders.join("\n") : HANDS_OFF_TIP, (tip) => {
      modeBtn["hands-off"].dataset.tip = tip;
    });
    watch(() => s.incognito, (on2) => {
      ghost.classList.toggle("on", on2);
      ghost.setAttribute("aria-checked", String(on2));
      card.classList.toggle("ghost", on2);
    });
    modeBtn.ask.onclick = () => setMode("ask");
    modeBtn.edit.onclick = () => setMode("edit");
    modeBtn.auto.onclick = (e) => {
      if (s.curMode === "auto") {
        e.stopPropagation();
        toggleModePop("auto");
      } else setMode("auto");
    };
    modeBtn["hands-off"].onclick = (e) => {
      e.stopPropagation();
      toggleModePop("hands-off");
    };
    ghost.onclick = (e) => {
      e.stopPropagation();
      if (s.welcome) post({
        type: "set_incognito",
        on: !s.incognito
      });
    };
  }

  // src/panel/views/ModePop.tsx
  var _tmpl$50 = /* @__PURE__ */ template(`<svg aria-hidden=true viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linecap=round stroke-linejoin=round>`);
  var _tmpl$215 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$311 = /* @__PURE__ */ template(`<button class=mp-add>`);
  var _tmpl$410 = /* @__PURE__ */ template(`<div class=mp-row role=checkbox tabindex=0><!><span class=mp-path><span></span><b>`);
  var _tmpl$57 = /* @__PURE__ */ template(`<div class=mp-title><span class=mp-title-t>Hands-off</span><span class="mp-ico mp-info"role=img data-tip="Works without asking in ticked folders"aria-label="Works without asking in ticked folders">`);
  var _tmpl$67 = /* @__PURE__ */ template(`<div class=mp-list role=group>`);
  var _tmpl$77 = /* @__PURE__ */ template(`<div class=mp-warn id=mpWarn>`);
  var _tmpl$87 = /* @__PURE__ */ template(`<div class=mp-foot><!><button class=mp-go data-tip="Start Hands-off"aria-label="Start Hands-off">`);
  var _tmpl$97 = /* @__PURE__ */ template(`<button class=mp-page data-tip="More folders"> / <!>`);
  var _tmpl$106 = /* @__PURE__ */ template(`<button class="mp-row mp-chip"><!><!>`);
  var _tmpl$116 = /* @__PURE__ */ template(`<span class=mp-name>`);
  var _tmpl$125 = /* @__PURE__ */ template(`<div class=mp-strip><span class=mp-sep></span><!>`);
  var pop2 = byId("modePop");
  var asked = "";
  var opener = null;
  var home = "";
  var [m, setM] = createStore2({
    kind: "",
    folders: [],
    refused: [],
    page: 0,
    per: 8,
    presets: [],
    current: ""
  });
  function put3(change2) {
    setM((x) => {
      change2(x);
    });
    flush();
  }
  function close() {
    if (byKeys() && pop2.contains(document.activeElement)) modeBtn[asked || "auto"].focus();
    pop2.classList.remove("open", "hands-off", "auto");
    asked = "";
    opener = null;
  }
  function enter2() {
    if (opener && opener === document.activeElement) (pop2.querySelector(".cur") ?? pop2.querySelector(".mp-row, .mp-add"))?.focus();
    opener = null;
  }
  function toggleModePop(kind) {
    if (asked === kind && pop2.classList.contains("open")) {
      close();
      return;
    }
    asked = kind;
    opener = byKeys() ? modeBtn[kind] : null;
    post({ type: kind === "hands-off" ? "hands_off_menu" : "auto_menu" });
  }
  function place(btn) {
    const wr = (pop2.offsetParent ?? pop2.parentElement ?? pop2).getBoundingClientRect(), br = btn.getBoundingClientRect();
    const mid = br.left - wr.left + br.width / 2;
    const left3 = Math.max(8, Math.min(mid - 24, wr.width - pop2.offsetWidth - 8));
    pop2.style.left = left3 + "px";
    pop2.style.maxHeight = Math.max(90, wr.top - 12) + "px";
    pop2.style.setProperty("--mp-arrow", Math.max(10, mid - left3 - 4) + "px");
  }
  function fitPop(p) {
    p.classList.remove("down");
    let room = p.getBoundingClientRect().bottom - 8;
    if (p === ctxMenu && s.welcome) {
      p.classList.add("down");
      const below = window.innerHeight - 8 - p.getBoundingClientRect().top;
      if (below >= p.scrollHeight || below >= room) room = below;
      else p.classList.remove("down");
    }
    p.style.setProperty("--room", Math.max(90, room) + "px");
  }
  function onHandsOffMenu(ev) {
    if (ev.home) home = ev.home;
    if (asked !== "hands-off") return;
    const room = (pop2.parentElement ?? pop2).getBoundingClientRect().top - 12;
    put3((x) => {
      x.kind = "hands-off";
      x.folders = ev.items ?? [];
      x.refused = [];
      x.page = 0;
      x.per = Math.max(1, Math.min(8, Math.floor((room - 110) / 24)));
    });
    pop2.className = "mode-pop hands-off open";
    place(modeBtn["hands-off"]);
    enter2();
  }
  function onHandsOffAdded(ev) {
    if (asked !== "hands-off") return;
    put3((x) => {
      for (const it of ev.items ?? []) {
        const old = x.folders.find((f) => f.path === it.path);
        if (old) old.on = true;
        else x.folders.push(it);
        x.page = Math.floor(x.folders.findIndex((f) => f.path === it.path) / x.per);
      }
      x.refused = ev.refused ?? [];
    });
  }
  function onAutoMenu(ev) {
    if (asked !== "auto") return;
    put3((x) => {
      x.kind = "auto";
      x.presets = ev.items ?? [];
      x.current = ev.current || "default";
    });
    pop2.className = "mode-pop auto strip open";
    place(modeBtn.auto);
    enter2();
  }
  var FOLDER = '<path d="M1.5 4.5v8a1 1 0 0 0 1 1h11a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1H7.5L6 3.5H2.5a1 1 0 0 0-1 1z"/>';
  var ICONS = {
    folder: FOLDER,
    git: '<circle cx="4.5" cy="3.5" r="1.5"/><circle cx="4.5" cy="12.5" r="1.5"/><circle cx="11.5" cy="4.5" r="1.5"/><path d="M4.5 5v6M11.5 6c0 3-7 2.5-7 5"/>',
    download: '<path d="M8 2v8M4.5 6.5 8 10l3.5-3.5M2.5 13.5h11"/>',
    add: '<path d="M1.5 4.5v8a1 1 0 0 0 1 1h6M14.5 8V6a1 1 0 0 0-1-1H7.5L6 3.5H2.5a1 1 0 0 0-1 1M12.5 10v4.5M10.25 12.25h4.5"/>',
    check: '<path d="M3.5 8.5 6.5 11.5 12.5 4.5"/>',
    info: '<circle cx="8" cy="8" r="6.2"/><path d="M8 7.3v4M8 4.9v.1"/>',
    shield: '<path d="M8 1.5 13 3.5v4c0 3.2-2.2 5.5-5 7-2.8-1.5-5-3.8-5-7v-4z"/>',
    flame: '<path d="M8 14.5c-2.5 0-4.5-1.8-4.5-4.3 0-2.8 2.5-4 2.5-7.7 2 1.2 3 3 3 4.5.6-.5 1-1.4 1-2.2 1.6 1.4 2.5 3.2 2.5 5.4 0 2.5-2 4.3-4.5 4.3z"/>',
    person: '<circle cx="8" cy="5.5" r="2.5"/><path d="M3 14c0-2.8 2.2-4.5 5-4.5s5 1.7 5 4.5"/>',
    edit: '<path d="M10.5 2.5l3 3L6 13H3v-3z"/>'
  };
  var Svg = (p) => (() => {
    var _el$ = _tmpl$50();
    effect2(() => ICONS[p.name] ?? FOLDER, (_v$) => {
      _el$.innerHTML = _v$;
    });
    return _el$;
  })();
  var Ico = (p) => (() => {
    var _el$2 = _tmpl$215();
    insert(_el$2, createComponent(Svg, { get name() {
      return p.name;
    } }));
    effect2(() => readShallow(p.cls ?? "mp-ico"), (_v$, _$p) => {
      className(_el$2, _v$, _$p);
    });
    return _el$2;
  })();
  var IconBtn = (p) => (() => {
    var _el$3 = _tmpl$311();
    _el$3.addEventListener("click", () => p.onGo());
    insert(_el$3, createComponent(Ico, {
      get name() {
        return p.icon;
      },
      cls: "mp-bico"
    }));
    effect2(() => {
      return {
        e: p.label,
        t: p.label
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && setAttribute(_el$3, "data-tip", e);
      t !== _p$?.t && setAttribute(_el$3, "aria-label", t);
    });
    return _el$3;
  })();
  function parts(p) {
    const t = home && p.startsWith(home + "/") ? "~" + p.slice(home.length) : p, cut2 = t.lastIndexOf("/");
    return [t.slice(0, cut2), t.slice(cut2)];
  }
  var flip = (path) => put3((x) => {
    for (const f of x.folders) if (f.path === path) f.on = !f.on;
  });
  var Folder = (p) => (() => {
    var _el$4 = _tmpl$410();
    var _el$5 = _el$4.firstChild;
    var _el$6 = _el$5.nextSibling;
    var _el$7 = _el$6.firstChild;
    var _el$8 = _el$7.nextSibling;
    _el$4.addEventListener("keydown", (e) => {
      if (e.key === " " || e.key === "Enter") {
        e.preventDefault();
        if (!e.repeat) flip(p.it.path);
      }
    });
    _el$4.addEventListener("click", () => flip(p.it.path));
    insert(_el$4, createComponent(Ico, {
      name: "check",
      cls: "mp-check"
    }), _el$5);
    insert(_el$4, createComponent(Ico, { get name() {
      return p.it.kind || "folder";
    } }), _el$6);
    insert(_el$7, () => {
      return parts(p.it.path)[0];
    });
    insert(_el$8, () => {
      return parts(p.it.path)[1];
    });
    effect2(() => {
      return {
        e: p.it.path,
        t: p.it.on ? "true" : "false",
        a: p.it.path + (p.it.why ? "\n" + p.it.why : "")
      };
    }, ({ e, t, a }, _p$) => {
      e !== _p$?.e && setAttribute(_el$4, "data-path", e);
      t !== _p$?.t && setAttribute(_el$4, "aria-checked", t);
      a !== _p$?.a && setAttribute(_el$4, "data-tip", a);
    });
    return _el$4;
  })();
  var Folders = () => {
    const picked2 = () => m.folders.filter((f) => f.on).map((f) => f.path);
    const pages = () => Math.ceil(m.folders.length / m.per);
    const start = () => {
      const folders = picked2();
      if (!folders.length) return;
      close();
      post({
        type: "set_mode",
        mode: "hands-off",
        folders
      });
    };
    return [
      (() => {
        var _el$9 = _tmpl$57();
        var _el$10 = _el$9.firstChild;
        var _el$11 = _el$10.nextSibling;
        insert(_el$11, createComponent(Svg, { name: "info" }));
        return _el$9;
      })(),
      (() => {
        var _el$12 = _tmpl$67();
        insert(_el$12, createComponent(For, {
          get each() {
            return m.folders.slice(m.page * m.per, (m.page + 1) * m.per);
          },
          keyed: (f) => f.path,
          children: (f) => createComponent(Folder, { get it() {
            return f();
          } })
        }));
        effect2(() => pages() > 1 ? m.per * 24 - 1 + "px" : "", (_v$) => {
          setStyleProperty(_el$12, "min-height", _v$);
        });
        return _el$12;
      })(),
      (() => {
        var _el$13 = _tmpl$77();
        insert(_el$13, () => {
          return m.refused.map((r) => "Not allowed: " + r.split(": ").at(-1)).join(" · ");
        });
        effect2(() => m.refused.map((r) => r.split(": ")[0]).join("\n") || void 0, (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$13, "data-tip", _v$);
        });
        return _el$13;
      })(),
      (() => {
        var _el$14 = _tmpl$87();
        var _el$15 = _el$14.firstChild;
        var _el$16 = _el$15.nextSibling;
        insert(_el$14, createComponent(IconBtn, {
          icon: "add",
          label: "Add folder",
          onGo: () => post({ type: "hands_off_add_folder" })
        }), _el$15);
        insert(_el$14, (() => {
          var _c$ = memo(() => {
            return pages() > 1;
          });
          return () => {
            return _c$() ? (() => {
              var _el$17 = _tmpl$97();
              var _el$18 = _el$17.firstChild;
              var _el$19 = _el$18.nextSibling;
              _el$17.addEventListener("click", () => put3((x) => {
                x.page = (x.page + 1) % pages();
              }));
              insert(_el$17, () => {
                return m.page + 1;
              }, _el$18);
              insert(_el$17, pages, _el$19);
              effect2(() => `More folders, page ${m.page + 1} of ${pages()}`, (_v$, _$p) => {
                _v$ !== _$p && setAttribute(_el$17, "aria-label", _v$);
              });
              return _el$17;
            })() : void 0;
          };
        })(), _el$16);
        _el$16.addEventListener("click", start);
        insert(_el$16, createComponent(HandsOffIcon, {}));
        effect2(() => !picked2().length, (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$16, "disabled", _v$);
        });
        return _el$14;
      })()
    ];
  };
  var choose = (id) => {
    close();
    post({
      type: "set_auto_preset",
      id
    });
  };
  var PresetBtn = (p) => {
    const own2 = () => p.it.id !== "default" && !p.it.hot, cur = () => p.it.id === m.current;
    var _el$20 = _tmpl$106();
    var _el$21 = _el$20.firstChild;
    var _el$22 = _el$21.nextSibling;
    _el$20.addEventListener("click", () => choose(p.it.id));
    insert(_el$20, createComponent(Ico, { get name() {
      return memo(() => {
        return p.it.id === "default";
      })() ? "shield" : p.it.hot ? "flame" : "person";
    } }), _el$21);
    insert(_el$20, (() => {
      var _c$2 = memo(() => {
        return !!own2();
      });
      return () => {
        return _c$2() ? (() => {
          var _el$23 = _tmpl$116();
          insert(_el$23, () => {
            return p.it.label;
          });
          return _el$23;
        })() : void 0;
      };
    })(), _el$22);
    effect2(() => {
      return {
        e: !!cur(),
        t: !!p.it.hot,
        a: !!own2(),
        o: p.it.detail || p.it.label,
        i: p.it.label,
        n: cur() ? "true" : void 0
      };
    }, ({ e, t, a, o, i, n }, _p$) => {
      e !== _p$?.e && _el$20.classList.toggle("cur", e);
      t !== _p$?.t && _el$20.classList.toggle("hot", t);
      a !== _p$?.a && _el$20.classList.toggle("own", a);
      o !== _p$?.o && setAttribute(_el$20, "data-tip", o);
      i !== _p$?.i && setAttribute(_el$20, "aria-label", i);
      n !== _p$?.n && setAttribute(_el$20, "aria-current", n);
    });
    return _el$20;
  };
  var Presets = () => (() => {
    var _el$24 = _tmpl$125();
    var _el$25 = _el$24.firstChild;
    var _el$26 = _el$25.nextSibling;
    insert(_el$24, createComponent(For, {
      get each() {
        return m.presets;
      },
      keyed: (x) => x.id,
      children: (x) => createComponent(PresetBtn, { get it() {
        return x();
      } })
    }), _el$25);
    insert(_el$24, createComponent(IconBtn, {
      icon: "edit",
      label: "Add or edit presets",
      onGo: () => choose("__edit")
    }), _el$26);
    return _el$24;
  })();
  function mountModePop() {
    render(() => createComponent(Switch, { get children() {
      return [createComponent(Match, {
        get when() {
          return m.kind === "hands-off";
        },
        get children() {
          return createComponent(Folders, {});
        }
      }), createComponent(Match, {
        get when() {
          return m.kind === "auto";
        },
        get children() {
          return createComponent(Presets, {});
        }
      })];
    } }), pop2);
    pop2.addEventListener("click", (e) => e.stopPropagation());
    for (const el of [
      pop2,
      modeBtn.auto,
      modeBtn["hands-off"]
    ]) el.addEventListener("keydown", (e) => {
      if (e.repeat && e.key === "Enter") e.preventDefault();
    });
    document.addEventListener("click", () => {
      if (asked) close();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && asked) {
        close();
        input.focus();
      }
    });
  }

  // src/panel/views/Attach.tsx
  var _tmpl$51 = /* @__PURE__ */ template(`<button class=starter><svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linecap=round stroke-linejoin=round></svg><span class=s-label>`);
  var _tmpl$216 = /* @__PURE__ */ template(`<span class=img-chip><img alt="pasted image"role=button tabindex=0><button data-tip="Remove image"aria-label="Remove image">×`);
  var SPARK = `<path d="${BURST}"/>`;
  var ICONS2 = {
    folder: '<path d="M2 3.5h4.5l1.5 1.5H14v7.5H2z"/>',
    file: '<path d="M4 2h5l3 3v9H4zM9 2v3h3"/>',
    flask: '<path d="M6 2v4L2.8 12.2A1.2 1.2 0 0 0 3.9 14h8.2a1.2 1.2 0 0 0 1.1-1.8L10 6V2M5 2h6"/>',
    branch: '<circle cx="4.5" cy="4" r="1.6"/><circle cx="4.5" cy="12" r="1.6"/><circle cx="11.5" cy="8" r="1.6"/><path d="M4.5 5.6v4.8M6 4.3c3 .3 4 1.5 4.3 2.4"/>',
    doc: '<path d="M3 2.5h7.5L13 5v8.5H3zM5.5 7h5M5.5 9.5h5"/>',
    search: '<circle cx="7" cy="7" r="4.2"/><path d="M10.2 10.2 14 14"/>',
    wrench: '<path d="M10.5 2.5a3 3 0 0 0-2.8 4L2.5 11.7l1.8 1.8 5.2-5.2a3 3 0 0 0 4-2.8l-1.7 1.2-1.6-.4-.4-1.6z"/>',
    check: '<path d="M3 8.5 6.2 11.5 13 4.5"/>',
    commit: '<circle cx="8" cy="8" r="2.6"/><path d="M1.5 8h3.9M10.6 8h3.9"/>',
    spark: SPARK,
    ghost: '<path d="M2.5 14V7.5a5.5 5.5 0 0 1 11 0V14c-.9.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0z" fill="currentColor" fill-opacity=".16"/><ellipse cx="6" cy="7.6" rx="1" ry="1.3" fill="currentColor" stroke="none"/><ellipse cx="10" cy="7.6" rx="1" ry="1.3" fill="currentColor" stroke="none"/>'
  };
  var DEFAULTS = Object.entries({
    explain: {
      label: "Explain project",
      hint: "Map the codebase",
      icon: "folder",
      prompt: "Summarize this project's structure and how the main pieces fit together."
    },
    "explain-file": {
      label: "Explain file",
      hint: "The file open in the editor",
      icon: "file",
      ctx: "file",
      prompt: "Explain what the active file does, its main parts, and how it fits into the project."
    },
    "fix-problems": {
      label: "Fix problems",
      hint: "Errors and warnings from VS Code",
      icon: "wrench",
      ctx: "problems",
      prompt: "Fix these problems reported by VS Code. Change as little as possible."
    },
    "fix-tests": {
      label: "Fix tests",
      hint: "Run the tests, fix failures",
      icon: "flask",
      prompt: "Run the tests and fix any failures."
    },
    "write-tests": {
      label: "Write tests",
      hint: "Tests for the open file",
      icon: "check",
      ctx: "file",
      prompt: "Write focused tests for the active file, using the project's existing test style, and run them."
    },
    review: {
      label: "Review changes",
      icon: "branch",
      prompt: "Review my uncommitted changes (git diff) for bugs and risks."
    },
    "commit-message": {
      label: "Draft commit",
      hint: "Commit message only; doesn't commit",
      icon: "commit",
      prompt: "Write a commit message for my uncommitted changes (git diff): a short summary line, then a few bullet points. Don't commit."
    },
    rules: {
      label: "Project rules",
      hint: "Write .mentat/rules.md",
      icon: "doc",
      prompt: "/init"
    }
  }).map(([id, c]) => ({
    id,
    ...c
  }));
  var MAX_STARTERS = 8;
  var [st, setSt] = createStore2({
    custom: [],
    hidden: [],
    pinned: [],
    dirty: 0
  });
  function allStarters() {
    const pin = (c) => {
      const k = st.pinned.indexOf(c.id);
      return k >= 0 ? k : c.pin ? 999 : -1;
    };
    const rank = (c) => pin(c) >= 0 ? pin(c) : c.source === "repo" ? 1001 : c.source === "user" ? 1002 : 1003;
    const seen3 = /* @__PURE__ */ new Set();
    return [...st.custom, ...DEFAULTS].sort((a, b) => rank(a) - rank(b)).filter((c) => !seen3.has(c.id) && seen3.add(c.id));
  }
  var findStarter = (id) => allStarters().find((c) => c.id === id);
  function runStarter(c, extra, typed2 = false) {
    if (c.prompt === "/init") {
      setInput("/init");
      sendTask();
      return;
    }
    setInput(c.prompt + (extra ? "\n\n" + extra : ""));
    sendTask(c.ctx || "", typed2);
  }
  function onStarters(ev) {
    setSt((x) => {
      x.custom = ev.items ?? [];
      x.hidden = ev.hidden ?? [];
      x.pinned = ev.pinned ?? [];
    });
    flush();
  }
  function onStartersMenuRequest() {
    post({
      type: "starters_menu",
      items: allStarters().map((c) => ({
        id: c.id,
        label: c.label,
        source: c.source || "default",
        hint: c.hint || "",
        pin: !!c.pin,
        file: c.file || ""
      }))
    });
  }
  function onRepoHints(ev) {
    setSt((x) => {
      x.dirty = Number(ev.dirtyCount) || 0;
    });
    flush();
  }
  function pick2(c) {
    const typed2 = isFirst() ? "" : input.value;
    runStarter(c, typed2.trim());
    if (c.prompt === "/init" && typed2) setInput(typed2);
  }
  var StarterBtn = (p) => {
    const hint = () => p.c.hint || (p.c.id !== "review" || p.c.source ? "" : st.dirty ? st.dirty + " uncommitted file" + (st.dirty === 1 ? "" : "s") : "Check the git diff");
    var _el$ = _tmpl$51();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.nextSibling;
    _el$.addEventListener("contextmenu", (e) => {
      e.preventDefault();
      post({
        type: "hide_starter",
        id: p.c.id
      });
    });
    _el$.addEventListener("click", () => pick2(p.c));
    insert(_el$3, () => {
      return p.c.label;
    });
    effect2(() => {
      return {
        e: p.c.id,
        t: (hint() ? hint() + " · " : "") + "/" + p.c.id,
        a: ICONS2[p.c.icon || ""] ?? SPARK
      };
    }, ({ e, t, a }, _p$) => {
      e !== _p$?.e && setAttribute(_el$, "data-starter", e);
      t !== _p$?.t && setAttribute(_el$, "data-tip", t);
      a !== _p$?.a && (_el$2.innerHTML = a);
    });
    return _el$;
  };
  var Starters = () => createComponent(For, {
    get each() {
      return allStarters().filter((c) => !st.hidden.includes(c.id)).slice(0, MAX_STARTERS);
    },
    keyed: (c) => c.id,
    children: (c) => createComponent(StarterBtn, { get c() {
      return c();
    } })
  });
  function imgSrc(b64) {
    return (b64.startsWith("/9j/") ? "data:image/jpeg;base64," : "data:image/png;base64,") + b64;
  }
  var lightbox = byId("lightbox");
  function openLightbox(src) {
    const im = lightbox.querySelector("img");
    if (im) im.src = src;
    lightbox.classList.add("open");
  }
  var MAX_SIDE = 1568;
  var MAX_B64 = 25e5;
  async function fitImage(b64) {
    const im = new Image();
    const loaded = new Promise((done2) => {
      im.onload = () => done2(true);
      im.onerror = () => done2(false);
    });
    im.src = imgSrc(b64);
    if (!await loaded) return b64;
    const w2 = im.naturalWidth, h = im.naturalHeight, k = Math.min(1, MAX_SIDE / Math.max(w2, h));
    if (k >= 1 && b64.length < MAX_B64) return b64;
    const c = document.createElement("canvas");
    c.width = Math.max(1, Math.round(w2 * k));
    c.height = Math.max(1, Math.round(h * k));
    c.getContext("2d")?.drawImage(im, 0, 0, c.width, c.height);
    let out = c.toDataURL("image/png");
    if (out.length > MAX_B64) out = c.toDataURL("image/jpeg", 0.88);
    return out.split(",")[1] || b64;
  }
  async function addPendingImage(b64) {
    const img = await fitImage(b64);
    put2((x) => {
      x.pendingImages.push(img);
    });
    syncSendState();
  }
  function dropImage(at2) {
    put2((x) => {
      x.pendingImages.splice(at2, 1);
    });
    syncSendState();
  }
  var Images = () => createComponent(For, {
    get each() {
      return s.pendingImages;
    },
    keyed: false,
    children: (b, i) => (() => {
      var _el$4 = _tmpl$216();
      var _el$5 = _el$4.firstChild;
      var _el$6 = _el$5.nextSibling;
      _el$5.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          openLightbox(imgSrc(b()));
        }
      });
      _el$5.addEventListener("click", () => openLightbox(imgSrc(b())));
      _el$6.addEventListener("click", () => dropImage(i));
      effect2(() => imgSrc(b()), (_v$, _$p) => {
        _v$ !== _$p && setAttribute(_el$5, "src", _v$);
      });
      return _el$4;
    })()
  });
  var ctxMenu = byId("ctxMenu");
  var plus = byId("addCtxBtn");
  function closeMenu(e) {
    if (!e.detail && ctxMenu.contains(document.activeElement)) plus.focus();
    ctxMenu.classList.remove("open");
  }
  function mountAttach() {
    render(() => createComponent(Starters, {}), byId("startersMenu"));
    const bar = byId("imgBar");
    render(() => createComponent(Images, {}), bar);
    watch(() => s.pendingImages.length > 0, (on2) => {
      bar.classList.toggle("has", on2);
    });
    lightbox.onclick = () => lightbox.classList.remove("open");
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") lightbox.classList.remove("open");
    });
    plus.onclick = (e) => {
      e.stopPropagation();
      if (!ctxMenu.classList.toggle("open")) return;
      fitPop(ctxMenu);
      if (!e.detail) [...ctxMenu.querySelectorAll("button")].find((b) => b.offsetWidth)?.focus();
    };
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeMenu(e);
    });
    document.addEventListener("click", closeMenu);
    byId("addFileBtn").onclick = () => post({
      type: "attach_context",
      selectionOnly: false
    });
    byId("addSelBtn").onclick = () => post({
      type: "attach_context",
      selectionOnly: true
    });
    byId("pickFileBtn").onclick = () => post({ type: "pick_file" });
    byId("addDiffBtn").onclick = () => post({ type: "attach_diff" });
    byId("pickImgBtn").onclick = () => post({ type: "pick_image" });
  }

  // src/panel/views/EditMessage.tsx
  var _tmpl$58 = /* @__PURE__ */ template(`<textarea class=msg-edit-input rows=1 aria-label="Edit message">`);
  var _tmpl$217 = /* @__PURE__ */ template(`<div class=msg-edit-bar><button class=msg-edit-btn data-tip=Cancel aria-label=Cancel><svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.7 stroke-linecap=round><path d="M4 4l8 8M12 4l-8 8"></path></svg></button><button class="msg-edit-btn go"data-tip="Rerun from here"aria-label="Rerun from here"><svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.7 stroke-linecap=round stroke-linejoin=round><path d="M3 8.5 6.2 11.5 13 4.5">`);
  var EditBox = (p) => {
    let ta, go;
    const fit = () => {
      if (!ta || !go) return;
      ta.style.height = "auto";
      ta.style.height = Math.min(ta.scrollHeight, 220) + "px";
      go.disabled = !ta.value.trim();
    };
    onSettled(() => {
      if (!ta) return;
      ta.value = p.item.text;
      fit();
      ta.focus();
      ta.setSelectionRange(ta.value.length, ta.value.length);
    });
    const onKey3 = (e) => {
      if (e.key === "Escape") {
        e.preventDefault();
        cancelEdit();
      } else if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        submitEdit("ask");
      }
    };
    return [(() => {
      var _el$ = _tmpl$58();
      _el$.addEventListener("keydown", onKey3);
      _el$.addEventListener("input", fit);
      ref(() => {
        return (e) => {
          ta = e;
        };
      }, _el$);
      effect2(() => !!s.editing?.wait, (_v$, _$p) => {
        _v$ !== _$p && setAttribute(_el$, "readonly", _v$);
      });
      return _el$;
    })(), (() => {
      var _el$2 = _tmpl$217();
      var _el$3 = _el$2.firstChild;
      var _el$4 = _el$3.nextSibling;
      _el$3.addEventListener("click", (e) => {
        e.stopPropagation();
        cancelEdit();
      });
      _el$4.addEventListener("click", (e) => {
        e.stopPropagation();
        submitEdit("ask");
      });
      ref(() => {
        return (e) => {
          go = e;
        };
      }, _el$4);
      return _el$2;
    })()];
  };

  // src/panel/views/PickQuote.tsx
  var _tmpl$59 = /* @__PURE__ */ template(`<button class=pick-quote tabindex=-1>`);
  var QUOTE = {
    tip: "Quote in your message",
    svg: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M6.5 3.5 2.8 7.2l3.7 3.7M3 7.2h6.2a4 4 0 0 1 4 4v1"/></svg>'
  };
  var W = 28;
  var H = 28;
  function endsIn(range, box2) {
    if (box2.contains(range.endContainer)) return true;
    const rest2 = range.cloneRange();
    rest2.setStartAfter(box2);
    const more2 = rest2.toString().trim(), next = box2.nextElementSibling;
    return !more2 || !!next?.matches(".new-line") && more2 === next.textContent;
  }
  var elementOf = (n) => n instanceof Element ? n : n.parentElement;
  var messageOf = (n) => elementOf(n)?.closest("#log > .msg:not(.editing, .error)");
  function picked() {
    const sel = window.getSelection();
    if (!sel?.rangeCount || sel.isCollapsed) return null;
    const range = sel.getRangeAt(0).cloneRange(), last2 = messageOf(range.endContainer);
    if (last2 && !last2.contains(range.startContainer)) {
      const head = range.cloneRange();
      head.setEndBefore(last2);
      if (!head.toString().trim()) range.setStart(last2, 0);
    }
    const el = messageOf(range.startContainer);
    if (!el || !endsIn(range, el)) return null;
    const text2 = sel.toString().replace(/^\s*\n|\s+$/g, "");
    if (!text2) return null;
    const pre = elementOf(range.startContainer)?.closest("pre"), after = el.querySelector(":scope > .msg-bar, :scope > .pick-quote");
    const code = !!pre && endsIn(range, pre);
    if (after && range.comparePoint(after, 0) === 0) range.setEndBefore(after);
    return {
      el,
      range,
      text: text2,
      code
    };
  }
  function quotePicked(el) {
    const p = picked();
    if (!p || p.el !== el) return false;
    setReplyQuote(p.text, p.code);
    return true;
  }
  var [spot, setSpot] = createSignal2(null);
  var now = null;
  var down = false;
  function place2({ el, range }) {
    const lines = Array.from(range.getClientRects()).filter((r) => r.width > 0), first2 = lines[0], last2 = lines.at(-1);
    if (!first2 || !last2) return null;
    const box2 = el.getBoundingClientRect(), view = log.getBoundingClientRect();
    const taken = Array.from(el.querySelectorAll(".copy-btn, .msg-bar"), (e) => e.getBoundingClientRect());
    const left3 = (r) => Math.max(box2.left, Math.min(r.left, view.right - W - 4));
    const spots = [
      {
        x: left3(first2),
        y: first2.top - H - 1
      },
      {
        x: left3(last2),
        y: last2.bottom + 1
      },
      {
        x: last2.right + 1,
        y: last2.top - 2
      }
    ];
    const free2 = spots.find(({ x: x2, y: y2 }) => y2 >= view.top && y2 + H <= view.bottom && x2 + W <= view.right && !taken.some((r) => x2 < r.right && x2 + W > r.left && y2 < r.bottom && y2 + H > r.top));
    const { x, y } = free2 ?? {
      x: left3(first2),
      y: Math.max(view.top + 4, first2.top - H - 1)
    };
    return {
      el,
      x: Math.round(x - box2.left - el.clientLeft),
      y: Math.round(y - box2.top - el.clientTop)
    };
  }
  var sizes = new ResizeObserver(() => {
    if (now) show();
  });
  function put4(to) {
    if (now?.el !== to?.el) {
      if (now) sizes.unobserve(now.el);
      if (to) sizes.observe(to.el);
    }
    now = to;
    setSpot(to);
  }
  function show() {
    const p = down ? null : picked();
    put4(p && place2(p));
  }
  var PickQuote = (p) => createComponent(Show, {
    get when() {
      return memo(() => {
        return spot()?.el === itemEl.get(p.id);
      })() && spot();
    },
    children: (at2) => (() => {
      var _el$ = _tmpl$59();
      _el$.addEventListener("click", () => {
        quotePicked(at2().el);
        put4(null);
      });
      _el$.addEventListener("mousedown", (e) => e.preventDefault());
      effect2(() => {
        return {
          e: QUOTE.tip,
          t: QUOTE.tip,
          a: at2().x + "px",
          o: at2().y + "px",
          i: QUOTE.svg
        };
      }, ({ e, t, a, o, i }, _p$) => {
        e !== _p$?.e && setAttribute(_el$, "data-tip", e);
        t !== _p$?.t && setAttribute(_el$, "aria-label", t);
        a !== _p$?.a && setStyleProperty(_el$, "left", a);
        o !== _p$?.o && setStyleProperty(_el$, "top", o);
        i !== _p$?.i && (_el$.innerHTML = i);
      });
      return _el$;
    })()
  });
  function mountPickQuote() {
    const own2 = (e) => !!closest(e, ".pick-quote");
    addEventListener("pointerdown", (e) => {
      if (e.button === 0 && !own2(e)) {
        down = true;
        put4(null);
      }
    }, true);
    addEventListener("pointerup", (e) => {
      if (!(e.buttons & 1) && !own2(e)) {
        down = false;
        setTimeout(show);
      }
    }, true);
    for (const end3 of ["pointercancel", "contextmenu"]) addEventListener(end3, () => {
      down = false;
    }, true);
    addEventListener("scroll", (e) => {
      if (now && e.target !== log) show();
    }, true);
    addEventListener("keyup", (e) => {
      if (e.key === "Shift") show();
    }, true);
    document.addEventListener("selectionchange", () => {
      if (now) show();
    });
  }

  // src/panel/views/MessageBar.tsx
  var _tmpl$60 = /* @__PURE__ */ template(`<div class=msg-bar>`);
  var _tmpl$218 = /* @__PURE__ */ template(`<button>`);
  var ACTS = {
    quote: QUOTE,
    copy: {
      tip: "Copy message",
      svg: window.mentatMd.COPY_SVG
    },
    edit: {
      tip: "Edit and rerun",
      svg: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M10.5 2.5l3 3L6 13H3v-3z"/></svg>'
    }
  };
  var SENT = [
    "quote",
    "copy",
    "edit"
  ];
  var GOT = ["quote", "copy"];
  var MessageBar = (p) => {
    const [copied, setCopied] = createSignal2(false);
    const act2 = (k) => {
      if (k === "edit") startEdit(p.id);
      else if (k === "quote") {
        if (!quotePicked(itemEl.get(p.id))) setReplyQuote(p.text);
      } else navigator.clipboard?.writeText(p.text).then(() => {
        setCopied(true);
        setTimeout(() => setCopied(false), 1200);
      });
    };
    var _el$ = _tmpl$60();
    insert(_el$, createComponent(For, {
      get each() {
        return p.sent ? SENT : GOT;
      },
      children: (k) => (() => {
        var _el$2 = _tmpl$218();
        _el$2.addEventListener("click", () => act2(k));
        setAttribute(_el$2, "data-act", k);
        effect2(() => {
          return {
            e: "msg-" + k,
            t: ACTS[k].tip,
            a: ACTS[k].tip,
            o: k === "copy" && copied() ? window.mentatMd.CHECK_SVG : ACTS[k].svg
          };
        }, ({ e, t, a, o }, _p$) => {
          className(_el$2, e, _p$?.e);
          t !== _p$?.t && setAttribute(_el$2, "data-tip", t);
          a !== _p$?.a && setAttribute(_el$2, "aria-label", a);
          o !== _p$?.o && (_el$2.innerHTML = o);
        });
        return _el$2;
      })()
    }));
    return _el$;
  };
  function sentAt(i) {
    const t = i.k === "user" && i.mid ? parseInt(i.mid.slice(1, 9), 36) : i.at;
    return t > 16e11 && t <= Date.now() + 6e4 ? t : 0;
  }
  function ago(t) {
    const m2 = Math.max(0, Math.floor((Date.now() - t) / 6e4));
    return m2 < 1 ? "now" : m2 < 60 ? m2 + "m" : m2 < 1440 ? Math.floor(m2 / 60) + "h" : Math.floor(m2 / 1440) + "d";
  }
  function stamp(el, item) {
    const bar = el.querySelector(":scope > .msg-bar"), t = bar ? sentAt(item) : 0;
    if (bar && t && bar.dataset.ago !== ago(t)) bar.dataset.ago = ago(t);
  }

  // src/panel/views/Message.tsx
  var _tmpl$61 = /* @__PURE__ */ template(`<div class=msg-imgs>`);
  var _tmpl$219 = /* @__PURE__ */ template(`<img class=msg-img alt="pasted image">`);
  var _tmpl$312 = /* @__PURE__ */ template(`<div class="msg user"><!><!>`);
  var _tmpl$411 = /* @__PURE__ */ template(`<span class=msg-react role=img>`);
  var _tmpl$510 = /* @__PURE__ */ template(`<div class="ack step">`);
  var _tmpl$68 = /* @__PURE__ */ template(`<div class=new-line role=separator aria-label=New>New`);
  var _tmpl$78 = /* @__PURE__ */ template(`<div class="msg assistant"><!><!><!><!><!><!><!><!>`);
  var _tmpl$88 = /* @__PURE__ */ template(`<div class=ack>`);
  var _tmpl$98 = /* @__PURE__ */ template(`<div class=wchips>`);
  var _tmpl$107 = /* @__PURE__ */ template(`<div class=ch-chips>`);
  var _tmpl$117 = /* @__PURE__ */ template(`<button type=button class=ch-chip><span>`);
  var { renderMarkdown: renderMarkdown2 } = window.mentatMd;
  var Images2 = (p) => memo(() => {
    return memo(() => {
      return !!p.images.length;
    })() ? (() => {
      var _el$ = _tmpl$61();
      insert(_el$, createComponent(For, {
        get each() {
          return p.images;
        },
        keyed: false,
        children: (b) => (() => {
          var _el$2 = _tmpl$219();
          _el$2.addEventListener("click", () => openLightbox(imgSrc(b())));
          effect2(() => imgSrc(b()), (_v$, _$p) => {
            _v$ !== _$p && setAttribute(_el$2, "src", _v$);
          });
          return _el$2;
        })()
      }));
      return _el$;
    })() : void 0;
  });
  var REACTION_MEANINGS = {
    "👀": "Seen it, looking into it",
    "👍": "Got it, working on it",
    "✅": "Done, nothing more needed",
    "✋": "Stopped, as you asked"
  };
  var meaning = (emoji) => REACTION_MEANINGS[emoji.replace(/\uFE0F/g, "")];
  var User = (p) => {
    const editing = () => s.editing?.id === p.item.id;
    var _el$3 = _tmpl$312();
    var _el$4 = _el$3.firstChild;
    var _el$5 = _el$4.nextSibling;
    _el$3.addEventListener("focusin", (e) => stamp(e.currentTarget, p.item));
    _el$3.addEventListener("pointerover", (e) => stamp(e.currentTarget, p.item));
    ref(() => {
      return (e) => {
        itemEl.set(p.item.id, e);
      };
    }, _el$3);
    insert(_el$3, createComponent(Images2, { get images() {
      return p.item.images;
    } }), _el$4);
    insert(_el$3, (() => {
      var _c$ = memo(() => {
        return !editing();
      });
      return () => {
        return _c$() ? [
          memo(() => {
            return nodes(p.item.html);
          }),
          createComponent(Show, {
            get when() {
              return p.item.text.trim();
            },
            get children() {
              return [createComponent(MessageBar, {
                get id() {
                  return p.item.id;
                },
                get text() {
                  return p.item.text.trim();
                },
                sent: true
              }), createComponent(PickQuote, { get id() {
                return p.item.id;
              } })];
            }
          }),
          createComponent(Show, {
            get when() {
              return p.item.reaction;
            },
            get children() {
              var _el$6 = _tmpl$411();
              insert(_el$6, () => {
                return p.item.reaction;
              });
              effect2(() => {
                return {
                  e: meaning(p.item.reaction),
                  t: meaning(p.item.reaction) ? 0 : void 0,
                  a: meaning(p.item.reaction) || "Reaction " + p.item.reaction
                };
              }, ({ e, t, a }, _p$) => {
                e !== _p$?.e && setAttribute(_el$6, "data-tip", e);
                t !== _p$?.t && setAttribute(_el$6, "tabindex", t);
                a !== _p$?.a && setAttribute(_el$6, "aria-label", a);
              });
              return _el$6;
            }
          })
        ] : createComponent(EditBox, { get item() {
          return p.item;
        } });
      };
    })(), _el$5);
    effect2(() => {
      return {
        e: p.item.mid || void 0,
        t: p.item.quotes ? p.item.said : void 0,
        a: !!(!p.item.text && p.item.images.length > 0),
        o: !!editing(),
        i: !!(editing() && !!s.editing?.wait)
      };
    }, ({ e, t, a, o, i }, _p$) => {
      e !== _p$?.e && setAttribute(_el$3, "data-mid", e);
      t !== _p$?.t && setAttribute(_el$3, "data-turn", t);
      a !== _p$?.a && _el$3.classList.toggle("img-only", a);
      o !== _p$?.o && _el$3.classList.toggle("editing", o);
      i !== _p$?.i && _el$3.classList.toggle("edit-wait", i);
    });
    return _el$3;
  };
  var StepLine = (p) => {
    const ack = createMemo2(() => plain2(renderMarkdown2(p.ack, false)).trim());
    const line3 = createMemo2(() => stepLine(p.job, ack()));
    const cut2 = (e) => {
      const el = e.currentTarget;
      if (el.scrollWidth > el.clientWidth) el.dataset.tip = line3();
      else delete el.dataset.tip;
    };
    var _el$7 = _tmpl$510();
    _el$7.addEventListener("pointerover", cut2);
    insert(_el$7, line3);
    return _el$7;
  };
  var NewLine = (p) => (() => {
    var _el$8 = _tmpl$68();
    effect2(() => !!(p.is === "seen"), (_v$, _$p) => {
      _v$ !== _$p && _el$8.classList.toggle("seen", _v$);
    });
    return _el$8;
  })();
  var Reply = (p) => (() => {
    var _el$9 = _tmpl$78();
    var _el$10 = _el$9.firstChild;
    var _el$11 = _el$10.nextSibling;
    var _el$12 = _el$11.nextSibling;
    var _el$13 = _el$12.nextSibling;
    var _el$14 = _el$13.nextSibling;
    var _el$15 = _el$14.nextSibling;
    var _el$16 = _el$15.nextSibling;
    var _el$17 = _el$16.nextSibling;
    _el$9.addEventListener("focusin", (e) => stamp(e.currentTarget, p.item));
    _el$9.addEventListener("pointerover", (e) => stamp(e.currentTarget, p.item));
    ref(() => {
      return (e) => {
        itemEl.set(p.item.id, e);
      };
    }, _el$9);
    insert(_el$9, (() => {
      var _c$2 = memo(() => {
        return !!p.item.ack;
      });
      return () => {
        return _c$2() ? createComponent(Show, {
          get when() {
            return s.jobs.findLast((j) => j.home === p.item.id);
          },
          get fallback() {
            var _el$18 = _tmpl$88();
            effect2(() => renderMarkdown2(p.item.ack, false), (_v$) => {
              _el$18.innerHTML = _v$;
            });
            return _el$18;
          },
          children: (j) => createComponent(StepLine, {
            get job() {
              return j();
            },
            get ack() {
              return p.item.ack;
            }
          })
        }) : void 0;
      };
    })(), _el$10);
    insert(_el$9, (() => {
      var _c$3 = memo(() => {
        return !!p.item.chips;
      });
      return () => {
        return _c$3() ? (() => {
          var _el$19 = _tmpl$98();
          insert(_el$19, createComponent(For, {
            get each() {
              return s.jobs.filter((j) => j.home === p.item.id && !j.live);
            },
            keyed: (j) => j.id,
            children: (j) => createComponent(JobLine, { get job() {
              return j();
            } })
          }));
          return _el$19;
        })() : void 0;
      };
    })(), _el$11);
    insert(_el$9, createComponent(Show, {
      get when() {
        return memo(() => {
          return !!(p.item.chips || !!p.item.ack);
        })() ? p.item.fresh : p.item.chips || !!p.item.ack;
      },
      children: (f) => createComponent(NewLine, { get is() {
        return f();
      } })
    }), _el$12);
    insert(_el$9, () => {
      return nodes(p.item.html);
    }, _el$13);
    insert(_el$9, (() => {
      var _c$4 = memo(() => {
        return p.item.body !== null;
      });
      return () => {
        return _c$4() ? createComponent(Markdown, { get html() {
          return p.item.body ?? "";
        } }) : void 0;
      };
    })(), _el$14);
    insert(_el$9, (() => {
      var _c$5 = memo(() => {
        return !!p.item.charts?.length;
      });
      return () => {
        return _c$5() ? (() => {
          var _el$20 = _tmpl$107();
          insert(_el$20, createComponent(For, {
            get each() {
              return p.item.charts ?? [];
            },
            children: (c) => (() => {
              var _el$21 = _tmpl$117();
              var _el$22 = _el$21.firstChild;
              _el$21.addEventListener("click", () => post({
                type: "chart_show",
                chart: c
              }));
              insert(_el$21, createComponent(LineIcon, {
                d: CHART_ICON,
                w: 1.4
              }), _el$22);
              insert(_el$22, () => {
                return nameOf(c);
              });
              return _el$21;
            })()
          }));
          return _el$20;
        })() : void 0;
      };
    })(), _el$15);
    insert(_el$9, createComponent(Show, {
      get when() {
        return memo(() => {
          return !!p.item.settled;
        })() ? ownText(p.item) : p.item.settled;
      },
      children: (text2) => createComponent(MessageBar, {
        get id() {
          return p.item.id;
        },
        get text() {
          return text2();
        },
        sent: false
      })
    }), _el$16);
    insert(_el$9, createComponent(PickQuote, { get id() {
      return p.item.id;
    } }), _el$17);
    return _el$9;
  })();

  // src/panel/views/Secret.tsx
  var _tmpl$69 = /* @__PURE__ */ template(`<div class=secret-row><a class=file-link role=link tabindex=0><span class=secret-name></span><span class=secret-line></span></a><span class=secret-rule>`);
  var _tmpl$220 = /* @__PURE__ */ template(`<span class=secret-dir>`);
  var _tmpl$313 = /* @__PURE__ */ template(`<div class="card secret-card"><div class=secret-title><svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linecap=round stroke-linejoin=round aria-hidden=true><circle cx=5 cy=11 r=2.8></circle><path d="M7 9 13.2 2.8M9.4 6.6l1.8 1.8M11.6 4.4l1.6 1.6"></path></svg></div><!><!>`);
  var _tmpl$412 = /* @__PURE__ */ template(`<div class=secret-rule>`);
  function onSecret(ev) {
    const turn2 = s.log.slice(s.log.findLastIndex((i) => i.k === "user") + 1);
    const last2 = turn2.findLast((i) => i.k === "secret");
    if (last2 && JSON.stringify(last2.found) === JSON.stringify(ev.found)) return;
    add({
      k: "secret",
      found: ev.found,
      more: ev.more
    });
    scroll();
  }
  var Row = (p) => {
    const cut2 = () => p.at.file.lastIndexOf("/") + 1;
    var _el$ = _tmpl$69();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.firstChild;
    var _el$4 = _el$3.nextSibling;
    var _el$5 = _el$2.nextSibling;
    insert(_el$2, (() => {
      var _c$ = memo(() => {
        return !!cut2();
      });
      return () => {
        return _c$() ? (() => {
          var _el$6 = _tmpl$220();
          insert(_el$6, () => {
            return p.at.file.slice(0, cut2());
          });
          return _el$6;
        })() : void 0;
      };
    })(), _el$3);
    insert(_el$3, () => {
      return p.at.file.slice(cut2());
    });
    insert(_el$4, () => {
      return ":" + p.at.line;
    });
    insert(_el$5, () => {
      return p.at.rule.replace(/-/g, " ");
    });
    effect2(() => {
      return {
        e: p.at.file,
        t: p.at.line,
        a: p.at.commit ? "commit " + p.at.commit : void 0,
        o: p.at.rule
      };
    }, ({ e, t, a, o }, _p$) => {
      e !== _p$?.e && setAttribute(_el$2, "data-path", e);
      t !== _p$?.t && setAttribute(_el$2, "data-line", t);
      a !== _p$?.a && setAttribute(_el$2, "data-tip", a);
      o !== _p$?.o && setAttribute(_el$5, "data-tip", o);
    });
    return _el$;
  };
  var SecretCard = (p) => (() => {
    var _el$7 = _tmpl$313();
    var _el$8 = _el$7.firstChild;
    var _el$10 = _el$8.nextSibling;
    var _el$11 = _el$10.nextSibling;
    insert(_el$8, () => {
      return p.item.found.some((f) => f.commit) ? "Secret in a commit, not pushed" : "Secret found, not committed";
    }, null);
    insert(_el$7, createComponent(For, {
      get each() {
        return p.item.found;
      },
      keyed: false,
      children: (f) => createComponent(Row, { get at() {
        return f();
      } })
    }), _el$10);
    insert(_el$7, (() => {
      var _c$2 = memo(() => {
        return !!p.item.more;
      });
      return () => {
        return _c$2() ? (() => {
          var _el$12 = _tmpl$412();
          insert(_el$12, () => {
            return "+" + p.item.more + " more";
          });
          return _el$12;
        })() : void 0;
      };
    })(), _el$11);
    return _el$7;
  })();

  // src/panel/fresh.ts
  var looking = true;
  var caughtUp = true;
  var replaying = false;
  var inked = () => s.log.some((i) => i.fresh === "new");
  var isLooking = () => v.pinnedLook ?? looking;
  var firstNew = () => caughtUp ? null : byId("log").querySelector(".new-line:not(.seen)");
  function fade() {
    if (inked()) put2((x) => {
      for (const i of x.log) if (i.fresh === "new") i.fresh = "seen";
    });
  }
  function newLine() {
    if (replaying || isLooking() && chat.auto) return void 0;
    if (!caughtUp && inked()) return void 0;
    fade();
    caughtUp = false;
    return "new";
  }
  function replay(run2) {
    replaying = true;
    try {
      run2();
    } finally {
      replaying = false;
    }
  }
  function sentByHand() {
    fade();
    caughtUp = true;
  }
  function check() {
    const { log: log2 } = chat;
    if (isLooking() && log2.clientHeight && log2.scrollHeight - log2.scrollTop - log2.clientHeight < 40) caughtUp = chat.auto = true;
  }
  function look(on2) {
    looking = on2;
    check();
  }
  function pinLook(on2) {
    v.pinnedLook = on2;
    check();
  }
  function mountFresh() {
    chat.log.addEventListener("scroll", check, { passive: true });
    new ResizeObserver(check).observe(chat.log);
  }

  // src/panel/views/Log.tsx
  var _tmpl$70 = /* @__PURE__ */ template(`<div class="msg error">`);
  var _tmpl$221 = /* @__PURE__ */ template(`<div id=turnLive class=turn-live><!><!>`);
  var log = byId("log");
  var chat = scroller(log, {
    rail: byId("turnRail"),
    keep: () => firstNew()
  });
  var scroll = chat.scroll;
  var hasSteps = (i) => is(i, "reply") && (i.chips || !!i.ack);
  function pick3(i, k) {
    return is(i, k) ? i : void 0;
  }
  var Entry = (p) => createComponent(Switch, { get children() {
    return [
      createComponent(Match, {
        get when() {
          return pick3(p.item, "user");
        },
        children: (i) => createComponent(User, { get item() {
          return i();
        } })
      }),
      createComponent(Match, {
        get when() {
          return pick3(p.item, "reply");
        },
        children: (i) => createComponent(Reply, { get item() {
          return i();
        } })
      }),
      createComponent(Match, {
        get when() {
          return p.item.k === "live";
        },
        get children() {
          return createComponent(TurnLive, {});
        }
      }),
      createComponent(Match, {
        get when() {
          return pick3(p.item, "error");
        },
        children: (i) => (() => {
          var _el$ = _tmpl$70();
          insert(_el$, () => {
            return i().text;
          });
          return _el$;
        })()
      }),
      createComponent(Match, {
        get when() {
          return pick3(p.item, "card");
        },
        children: (i) => createComponent(ApprovalCard, { get item() {
          return i();
        } })
      }),
      createComponent(Match, {
        get when() {
          return pick3(p.item, "confirm");
        },
        children: (i) => createComponent(EditConfirm, { get item() {
          return i();
        } })
      }),
      createComponent(Match, {
        get when() {
          return pick3(p.item, "head");
        },
        children: (i) => createComponent(ReplyHead, { get item() {
          return i();
        } })
      }),
      createComponent(Match, {
        get when() {
          return pick3(p.item, "foot");
        },
        children: (i) => createComponent(Foot, { get item() {
          return i();
        } })
      }),
      createComponent(Match, {
        get when() {
          return pick3(p.item, "mode");
        },
        children: (i) => createComponent(ModeNote, { get item() {
          return i();
        } })
      }),
      createComponent(Match, {
        get when() {
          return pick3(p.item, "secret");
        },
        children: (i) => createComponent(SecretCard, { get item() {
          return i();
        } })
      }),
      createComponent(Match, {
        get when() {
          return pick3(p.item, "rewound");
        },
        children: (i) => createComponent(RewindNote, { get text() {
          return i().text;
        } })
      }),
      createComponent(Match, {
        get when() {
          return pick3(p.item, "summary");
        },
        children: (i) => createComponent(Summary, { get html() {
          return i().html;
        } })
      })
    ];
  } });
  var TurnLive = () => (() => {
    var _el$2 = _tmpl$221();
    var _el$3 = _el$2.firstChild;
    var _el$4 = _el$3.nextSibling;
    insert(_el$2, createComponent(For, {
      get each() {
        return s.jobs.filter((j) => j.live);
      },
      keyed: (j) => j.id,
      children: (j) => createComponent(JobLine, { get job() {
        return j();
      } })
    }), _el$3);
    insert(_el$2, createComponent(LiveLine, {}), _el$4);
    effect2(() => !!s.live.needs, (_v$, _$p) => {
      _v$ !== _$p && _el$2.classList.toggle("needs", _v$);
    });
    return _el$2;
  })();
  function onClick(e) {
    const full2 = closest(e, ".full-report"), job = full2 && jobOf(Number(full2.dataset.job));
    if (job) openSplit(job.id);
    else textClick(e, post);
  }
  function mountLog() {
    render(() => [memo(() => {
      return memo(() => {
        return !!s.welcome;
      })() ? createComponent(WelcomeBox, {}) : void 0;
    }), createComponent(For, {
      get each() {
        return s.log;
      },
      keyed: (i) => i.id,
      children: (i) => [createComponent(Show, {
        get when() {
          return memo(() => {
            return !hasSteps(i());
          })() && i().fresh;
        },
        children: (f) => createComponent(NewLine, { get is() {
          return f();
        } })
      }), createComponent(Entry, { get item() {
        return i();
      } })]
    })], log);
    log.addEventListener("click", onClick);
    mountFresh();
    log.addEventListener("scroll", () => {
      if (s.pop) hidePop();
    });
  }

  // src/panel/views/OvParts.tsx
  var _tmpl$71 = /* @__PURE__ */ template(`<svg><path d="M4 1.8h5.5L12 4.3v9.9H4z"></svg>`, 2);
  var _tmpl$223 = /* @__PURE__ */ template(`<svg><path d="M9.5 1.8v2.5H12"></svg>`, 2);
  var _tmpl$314 = /* @__PURE__ */ template(`<svg><path></svg>`, 2);
  var _tmpl$413 = /* @__PURE__ */ template(`<svg><circle cx=8 cy=8 r=5.6></svg>`, 2);
  var _tmpl$511 = /* @__PURE__ */ template(`<svg><path d="M8 2.4a5.6 5.6 0 0 1 0 11.2z"fill=currentColor></svg>`, 2);
  var _tmpl$610 = /* @__PURE__ */ template(`<svg><path d="M8 2.4a5.6 5.6 0 1 1-5.6 5.6"></svg>`, 2);
  var _tmpl$79 = /* @__PURE__ */ template(`<svg><path d="M8 5v3.2l2 1.3"></svg>`, 2);
  var _tmpl$89 = /* @__PURE__ */ template(`<svg><path d="m5.6 8.2 1.7 1.7 3.2-3.4"></svg>`, 2);
  var _tmpl$99 = /* @__PURE__ */ template(`<svg><rect x=4.5 y=4.5 width=7 height=7 rx=1.2 fill=currentColor></svg>`, 2);
  var _tmpl$108 = /* @__PURE__ */ template(`<svg><path d="m6 6 4 4M10 6l-4 4"></svg>`, 2);
  var _tmpl$118 = /* @__PURE__ */ template(`<svg><circle cx=8 cy=8 r=5.4 stroke-dasharray="1.6 2.2"></svg>`, 2);
  var _tmpl$126 = /* @__PURE__ */ template(`<svg><circle cx=4.5 cy=3.8 r=1.5></svg>`, 2);
  var _tmpl$134 = /* @__PURE__ */ template(`<svg><circle cx=4.5 cy=12.2 r=1.5></svg>`, 2);
  var _tmpl$144 = /* @__PURE__ */ template(`<svg><circle cx=11.5 cy=5.4 r=1.5></svg>`, 2);
  var _tmpl$153 = /* @__PURE__ */ template(`<svg><path d="M4.5 5.3v5.4M11.5 6.9c0 2.4-3 2.6-6 3.6"></svg>`, 2);
  var _tmpl$163 = /* @__PURE__ */ template(`<svg><circle cx=4 cy=3.8 r=1.5></svg>`, 2);
  var _tmpl$173 = /* @__PURE__ */ template(`<svg><circle cx=4 cy=12.2 r=1.5></svg>`, 2);
  var _tmpl$183 = /* @__PURE__ */ template(`<svg><circle cx=12 cy=12.2 r=1.5></svg>`, 2);
  var _tmpl$193 = /* @__PURE__ */ template(`<svg><path d="M4 5.3v5.4M12 10.7V6a2 2 0 0 0-2-2H7.8M9.5 2.2 7.7 4l1.8 1.8"></svg>`, 2);
  var _tmpl$203 = /* @__PURE__ */ template(`<svg><path d="M8 2.2 2.2 5.2 8 8.2l5.8-3z"></svg>`, 2);
  var _tmpl$2110 = /* @__PURE__ */ template(`<svg><path d="m2.2 8 5.8 3 5.8-3"></svg>`, 2);
  var _tmpl$224 = /* @__PURE__ */ template(`<svg><path d="m2.2 10.8 5.8 3 5.8-3"></svg>`, 2);
  var _tmpl$233 = /* @__PURE__ */ template(`<svg><path d="M2.5 9.5 4.2 3.5h7.6l1.7 6"></svg>`, 2);
  var _tmpl$243 = /* @__PURE__ */ template(`<svg><path d="M2.5 9.5h3.2l.9 1.6h2.8l.9-1.6h3.2v3.5h-11z"></svg>`, 2);
  var _tmpl$253 = /* @__PURE__ */ template(`<svg><path d="M6.2 7h3.6M6.2 9.4h3.6M6.2 11.8h2.2"></svg>`, 2);
  var _tmpl$263 = /* @__PURE__ */ template(`<svg><path d="M6 8h4M6 10.5h2.5"stroke-width=1.8></svg>`, 2);
  var _tmpl$273 = /* @__PURE__ */ template(`<svg><path d="M1.8 4.2h4.3l1.5 1.5h6.6v7.5H1.8z"></svg>`, 2);
  var _tmpl$283 = /* @__PURE__ */ template(`<svg><path d="M3 2.5h10v7.2L9.7 13H3z"></svg>`, 2);
  var _tmpl$293 = /* @__PURE__ */ template(`<svg><path d="M9.7 13V9.7H13"></svg>`, 2);
  var _tmpl$303 = /* @__PURE__ */ template(`<svg><rect x=1.8 y=3 width=12.4 height=10 rx=1.5></svg>`, 2);
  var _tmpl$315 = /* @__PURE__ */ template(`<svg><circle cx=5.6 cy=6.6 r=1.2></svg>`, 2);
  var _tmpl$323 = /* @__PURE__ */ template(`<svg><path d="m2.4 12 3.8-3.6 2.6 2.4 2-1.8 3 2.6"></svg>`, 2);
  var _tmpl$333 = /* @__PURE__ */ template(`<svg><path d="M2.5 13.5h11"></svg>`, 2);
  var _tmpl$343 = /* @__PURE__ */ template(`<svg><path d="M4.5 11V8M8 11V4.5M11.5 11V6.5"stroke-width=1.8></svg>`, 2);
  var _tmpl$353 = /* @__PURE__ */ template(`<svg><path d="M6.5 4h7M6.5 8h7M6.5 12h7"></svg>`, 2);
  var _tmpl$363 = /* @__PURE__ */ template(`<svg><path d="m2 4 1 1 1.6-1.8M2 8l1 1 1.6-1.8"></svg>`, 2);
  var _tmpl$373 = /* @__PURE__ */ template(`<svg><circle cx=3 cy=12 r=.9></svg>`, 2);
  var _tmpl$383 = /* @__PURE__ */ template(`<svg><path d="M4.5 2v12M11.5 2v12"></svg>`, 2);
  var _tmpl$392 = /* @__PURE__ */ template(`<svg><path d="M2.5 6h4M9.5 6h4M11.5 4v4"stroke-width=1.5></svg>`, 2);
  var _tmpl$402 = /* @__PURE__ */ template(`<svg><path d="M2.5 11h4"stroke-width=1.5></svg>`, 2);
  var _tmpl$414 = /* @__PURE__ */ template(`<svg><path d="M8 3.5v9M3.5 8h9"></svg>`, 2);
  var _tmpl$423 = /* @__PURE__ */ template(`<svg><path d="M4.5 4.5l7 7M11.5 4.5l-7 7"></svg>`, 2);
  var _tmpl$433 = /* @__PURE__ */ template(`<svg><circle cx=8 cy=8 r=6.3></svg>`, 2);
  var _tmpl$442 = /* @__PURE__ */ template(`<svg><path d="M5.3 8.2 7.2 10l3.5-3.8"></svg>`, 2);
  var _tmpl$452 = /* @__PURE__ */ template(`<svg><path d="M1.5 8s2.4-4.5 6.5-4.5S14.5 8 14.5 8s-2.4 4.5-6.5 4.5S1.5 8 1.5 8z"></svg>`, 2);
  var _tmpl$462 = /* @__PURE__ */ template(`<svg><circle cx=8 cy=8 r=1.8></svg>`, 2);
  var _tmpl$472 = /* @__PURE__ */ template(`<svg><path d="M6 6.2a2 2 0 1 1 2.6 1.9c-.4.2-.6.6-.6 1V10M8 12.4h.01"></svg>`, 2);
  var _tmpl$482 = /* @__PURE__ */ template(`<svg><rect x=2 y=2.5 width=12 height=11 rx=1.5></svg>`, 2);
  var _tmpl$492 = /* @__PURE__ */ template(`<svg><path d="M8 2.5v11M8 8h6"></svg>`, 2);
  var _tmpl$502 = /* @__PURE__ */ template(`<svg><rect x=1.5 y=2.5 width=13 height=11 rx=1.6></svg>`, 2);
  var _tmpl$512 = /* @__PURE__ */ template(`<svg><path d="M4.3 6.2 6.4 8l-2.1 1.8M8 10.2h3.6"></svg>`, 2);
  var _tmpl$522 = /* @__PURE__ */ template(`<svg><rect x=4.5 y=4.5 width=7 height=7 rx=1.2 fill=currentColor stroke=none></svg>`, 2);
  var _tmpl$532 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-linecap=round stroke-linejoin=round>`);
  var File = () => [_tmpl$71(), _tmpl$223()];
  var ICON = {
    more: () => (() => {
      var _el$3 = _tmpl$314();
      setAttribute(_el$3, "d", MORE);
      return _el$3;
    })(),
    wait: () => [_tmpl$413(), _tmpl$511()],
    work: () => _tmpl$610(),
    queue: () => [_tmpl$413(), _tmpl$79()],
    done: () => [_tmpl$413(), _tmpl$89()],
    stop: () => _tmpl$99(),
    fail: () => [_tmpl$413(), _tmpl$108()],
    idle: () => _tmpl$118(),
    branch: () => [
      _tmpl$126(),
      _tmpl$134(),
      _tmpl$144(),
      _tmpl$153()
    ],
    pr: () => [
      _tmpl$163(),
      _tmpl$173(),
      _tmpl$183(),
      _tmpl$193()
    ],
    cx: () => [
      _tmpl$203(),
      _tmpl$2110(),
      _tmpl$224()
    ],
    inbox: () => [_tmpl$233(), _tmpl$243()],
    rules: () => [_tmpl$71(), _tmpl$253()],
    file: File,
    file_saved: File,
    lines: () => [_tmpl$71(), _tmpl$263()],
    folder: () => _tmpl$273(),
    note: () => [_tmpl$283(), _tmpl$293()],
    screenshot: () => [
      _tmpl$303(),
      _tmpl$315(),
      _tmpl$323()
    ],
    report: () => [_tmpl$333(), _tmpl$343()],
    plan: () => [
      _tmpl$353(),
      _tmpl$363(),
      _tmpl$373()
    ],
    diff: () => [
      _tmpl$383(),
      _tmpl$392(),
      _tmpl$402()
    ],
    plus: () => _tmpl$414(),
    x: () => _tmpl$423(),
    on: () => [_tmpl$433(), _tmpl$442()],
    look: () => [_tmpl$452(), _tmpl$462()],
    ask: () => [_tmpl$472(), _tmpl$433()],
    job: () => [_tmpl$482(), _tmpl$492()],
    terminal: () => [_tmpl$502(), _tmpl$512()],
    halt: () => _tmpl$522()
  };
  var isIcon = (name2) => Object.hasOwn(ICON, name2);
  var Icon = (p) => (() => {
    var _el$59 = _tmpl$532();
    insert(_el$59, () => {
      return ICON[p.name]();
    });
    effect2(() => p.w || 1.5, (_v$, _$p) => {
      _v$ !== _$p && setAttribute(_el$59, "stroke-width", _v$);
    });
    return _el$59;
  })();
  function named(rows) {
    const seen3 = /* @__PURE__ */ new Map();
    return rows.map((r) => {
      const n = seen3.get(r.key) || 0;
      seen3.set(r.key, n + 1);
      return n ? {
        ...r,
        key: r.key + "#" + n
      } : r;
    });
  }

  // src/panel/views/Hosts.tsx
  var _tmpl$80 = /* @__PURE__ */ template(`<li><span class=hd></span><span class=n></span><button class=ht data-tip="Copy ssh command"></button><span class=hm role=radiogroup></span><!>`);
  var _tmpl$225 = /* @__PURE__ */ template(`<span class=w>`);
  var _tmpl$316 = /* @__PURE__ */ template(`<span class="w run"><span class=wt>`);
  var _tmpl$415 = /* @__PURE__ */ template(`<button role=radio>`);
  var _tmpl$513 = /* @__PURE__ */ template(`<button class=hx data-tip=Disconnect aria-label=Disconnect>`);
  var _tmpl$611 = /* @__PURE__ */ template(`<button class="hx hs"data-tip="Stop it"aria-label=Stop>`);
  var _tmpl$710 = /* @__PURE__ */ template(`<div class=hosts><ul>`);
  var _tmpl$810 = /* @__PURE__ */ template(`<div class=err>`);
  var HOST_MODES = [
    {
      mode: "normal",
      tip: "Looks run, changes ask",
      ico: "on"
    },
    {
      mode: "read-only",
      tip: "Read-only: changes refused",
      ico: "look"
    },
    {
      mode: "ask",
      tip: "Asks for everything",
      ico: "ask"
    }
  ];
  var LOGIN_ASK_MS = 3e3;
  var LOGIN_ASKS = 20;
  var [hosts, setHosts] = createSignal2([]);
  var [runs, setRuns] = createSignal2([]);
  var [hostError, setError] = createSignal2("");
  var sshSeq = -1;
  var busyHosts = () => [...new Set(runs().map((a) => a.host))];
  var hasHosts = () => hosts().length > 0 || !!hostError();
  var hostRows = () => hosts().map((h) => ({
    ...h,
    runs: runs().filter((a) => a.host === h.alias)
  }));
  var askHosts = () => post({ type: "hosts" });
  function onHosts(ev) {
    const list3 = ev.hosts ?? [], seq = ev.activitySeq;
    setHosts(list3);
    setError(ev.error || "");
    if (ev.hosts && (seq === void 0 || seq >= sshSeq)) {
      setRuns(list3.flatMap((h) => (h.active ?? []).map((a) => ({
        ...a,
        host: h.alias
      }))));
      sshSeq = seq ?? sshSeq;
    }
    flush();
  }
  function onSshActivity(ev) {
    if (ev.seq !== void 0) {
      if (ev.seq < sshSeq) return;
      sshSeq = ev.seq;
    }
    setRuns(ev.active ?? []);
    flush();
  }
  var loginTimer = 0;
  function awaitLogin(alias) {
    let left3 = LOGIN_ASKS;
    clearInterval(loginTimer);
    loginTimer = window.setInterval(() => {
      const h = hosts().find((x) => x.alias === alias);
      if (!left3-- || !h || h.connected || !ovIsOpen()) clearInterval(loginTimer);
      else askHosts();
    }, LOGIN_ASK_MS);
  }
  function setRule(alias, mode) {
    setHosts((list3) => list3.map((h) => h.alias === alias ? {
      ...h,
      mode
    } : h));
    flush();
    post({
      type: "host_rule",
      alias,
      mode
    });
  }
  var port = (h) => h.port && h.port !== 22 ? ":" + h.port : "";
  function HostLine(p) {
    const run2 = () => p.host.runs[0];
    var _el$ = _tmpl$80();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.nextSibling;
    var _el$4 = _el$3.nextSibling;
    var _el$5 = _el$4.nextSibling;
    var _el$6 = _el$5.nextSibling;
    insert(_el$3, () => {
      return p.host.alias;
    });
    insert(_el$, createComponent(Show, {
      get when() {
        return run2();
      },
      get fallback() {
        var _el$7 = _tmpl$225();
        insert(_el$7, () => {
          return p.host.hostname + port(p.host);
        });
        effect2(() => (p.host.user ? p.host.user + "@" : "") + p.host.hostname + port(p.host), (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$7, "data-tip", _v$);
        });
        return _el$7;
      },
      children: (r) => (() => {
        var _el$8 = _tmpl$316();
        var _el$9 = _el$8.firstChild;
        insert(_el$8, (() => {
          var _c$ = memo(() => {
            return r().kind === "job";
          });
          return () => {
            return _c$() ? createComponent(Icon, { name: "job" }) : void 0;
          };
        })(), _el$9);
        insert(_el$9, () => {
          return "$ " + r().what + (p.host.runs.length > 1 ? " +" + (p.host.runs.length - 1) : "");
        });
        effect2(() => (r().kind === "job" ? "tmux job: " : "Running: ") + r().what, (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$8, "data-tip", _v$);
        });
        return _el$8;
      })()
    }), _el$4);
    _el$4.addEventListener("click", () => {
      const alias = p.host.alias;
      post({
        type: "host_terminal",
        alias
      });
      awaitLogin(alias);
    });
    insert(_el$4, createComponent(Icon, { name: "terminal" }));
    insert(_el$5, createComponent(For, {
      each: HOST_MODES,
      children: (m2) => (() => {
        var _el$10 = _tmpl$415();
        _el$10.addEventListener("click", () => setRule(p.host.alias, m2.mode));
        insert(_el$10, createComponent(Icon, { get name() {
          return m2.ico;
        } }));
        effect2(() => {
          return {
            e: p.host.mode === m2.mode ? "true" : "false",
            t: !!(p.host.mode === m2.mode),
            a: !!(m2.mode === "ask"),
            o: m2.mode,
            i: m2.tip,
            n: m2.tip
          };
        }, ({ e, t, a, o, i, n }, _p$) => {
          e !== _p$?.e && setAttribute(_el$10, "aria-checked", e);
          t !== _p$?.t && _el$10.classList.toggle("on", t);
          a !== _p$?.a && _el$10.classList.toggle("ask", a);
          o !== _p$?.o && setAttribute(_el$10, "data-mode", o);
          i !== _p$?.i && setAttribute(_el$10, "data-tip", i);
          n !== _p$?.n && setAttribute(_el$10, "aria-label", n);
        });
        return _el$10;
      })()
    }));
    insert(_el$, createComponent(Show, {
      get when() {
        return run2();
      },
      get fallback() {
        var _el$11 = _tmpl$513();
        _el$11.addEventListener("click", () => post({
          type: "host_disconnect",
          alias: p.host.alias
        }));
        insert(_el$11, createComponent(Icon, { name: "x" }));
        return _el$11;
      },
      children: (r) => (() => {
        var _el$12 = _tmpl$611();
        _el$12.addEventListener("click", () => post({
          type: "host_stop",
          id: r().id
        }));
        insert(_el$12, createComponent(Icon, { name: "halt" }));
        return _el$12;
      })()
    }), _el$6);
    effect2(() => {
      return {
        e: !!p.host.connected,
        t: !!run2(),
        a: p.host.alias,
        o: run2()?.id,
        i: run2() ? "Running now" : p.host.connected ? "Connected" : "Not connected",
        n: "Copy the ssh command for " + p.host.alias,
        s: "Rule for " + p.host.alias
      };
    }, ({ e, t, a, o, i, n, s: s3 }, _p$) => {
      e !== _p$?.e && _el$.classList.toggle("live", e);
      t !== _p$?.t && _el$.classList.toggle("busy", t);
      a !== _p$?.a && setAttribute(_el$, "data-alias", a);
      o !== _p$?.o && setAttribute(_el$, "data-run", o);
      i !== _p$?.i && setAttribute(_el$2, "data-tip", i);
      n !== _p$?.n && setAttribute(_el$4, "aria-label", n);
      s3 !== _p$?.s && setAttribute(_el$5, "aria-label", s3);
    });
    return _el$;
  }
  var Hosts = (p) => (() => {
    var _el$13 = _tmpl$710();
    var _el$14 = _el$13.firstChild;
    insert(_el$14, createComponent(For, {
      get each() {
        return p.hosts;
      },
      keyed: (h) => h.alias,
      children: (h) => createComponent(HostLine, { get host() {
        return h();
      } })
    }));
    insert(_el$13, (() => {
      var _c$2 = memo(() => {
        return !!p.error;
      });
      return () => {
        return _c$2() ? (() => {
          var _el$15 = _tmpl$810();
          insert(_el$15, () => {
            return p.error;
          });
          return _el$15;
        })() : void 0;
      };
    })(), null);
    return _el$13;
  })();
  function mountHosts() {
    askHosts();
  }

  // src/panel/views/Tabs.tsx
  var _tmpl$81 = /* @__PURE__ */ template(`<button class=tb role=tab><span class=ti><!><!></span><span class=w>`);
  var _tmpl$226 = /* @__PURE__ */ template(`<span class=n>`);
  var TABS = [
    {
      tab: "ov",
      ico: "inbox",
      name: "Overview",
      open: () => ovOpen()
    },
    {
      tab: "cx",
      ico: "cx",
      name: "Context",
      open: () => cxOpen()
    },
    {
      tab: "hosts",
      ico: "terminal",
      name: "Hosts",
      open: () => ovOpen("hosts")
    }
  ];
  function tabKey(e) {
    const by = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!by) return;
    const all2 = [...e.currentTarget.parentElement?.querySelectorAll(".tb") ?? []];
    e.preventDefault();
    all2[(all2.indexOf(e.currentTarget) + by + all2.length) % all2.length]?.click();
  }
  var Tabs = (p) => createComponent(For, {
    get each() {
      return TABS.filter((t) => t.tab !== "hosts" || hasHosts());
    },
    children: (t) => (() => {
      var _el$ = _tmpl$81();
      var _el$2 = _el$.firstChild;
      var _el$3 = _el$2.firstChild;
      var _el$4 = _el$3.nextSibling;
      var _el$5 = _el$2.nextSibling;
      _el$.addEventListener("keydown", tabKey);
      _el$.addEventListener("click", () => {
        if (p.on !== t.tab) t.open();
      });
      insert(_el$2, createComponent(Icon, {
        get name() {
          return t.ico;
        },
        w: 1.4
      }), _el$3);
      insert(_el$2, createComponent(Show, {
        get when() {
          return memo(() => {
            return t.tab === "ov";
          })() && waiting();
        },
        children: (n) => (() => {
          var _el$6 = _tmpl$226();
          insert(_el$6, () => {
            return badgeCount(n());
          });
          return _el$6;
        })()
      }), _el$4);
      insert(_el$5, () => {
        return t.name;
      });
      effect2(() => {
        return {
          e: !!(p.on === t.tab),
          t: p.on === t.tab ? "true" : "false",
          a: p.on === t.tab ? 0 : -1,
          o: t.tab,
          i: t.tab === "ov" && waiting() ? `${t.name}, ${waiting()} waiting on you` : t.name,
          n: t.name
        };
      }, ({ e, t: t2, a, o, i, n }, _p$) => {
        e !== _p$?.e && _el$.classList.toggle("on", e);
        t2 !== _p$?.t && setAttribute(_el$, "aria-selected", t2);
        a !== _p$?.a && setAttribute(_el$, "tabindex", a);
        o !== _p$?.o && setAttribute(_el$, "data-tab", o);
        i !== _p$?.i && setAttribute(_el$, "aria-label", i);
        n !== _p$?.n && setAttribute(_el$, "data-tip", n);
      });
      return _el$;
    })()
  });
  var focusTab = (page2) => {
    byId(page2).querySelector(".tb.on")?.focus({ preventScroll: true });
  };

  // src/panel/views/Usage.tsx
  var _tmpl$90 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$227 = /* @__PURE__ */ template(`<div><span class=k></span><span class=v>`);
  var _tmpl$317 = /* @__PURE__ */ template(`<div class=up-row><span class=k>Context<button class=up-ico id=upCompact data-tip="Summarize older messages"aria-label="Compact now"><svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linecap=round stroke-linejoin=round><path d="M5 2.5 8 5.5 11 2.5M5 13.5 8 10.5 11 13.5M2.5 8h11"></path></svg></button></span><span class=v>`);
  var _tmpl$416 = /* @__PURE__ */ template(`<div class=up-bar><div></div><div class=tick>`);
  var _tmpl$514 = /* @__PURE__ */ template(`<div class=up-row><span class=k>VRAM</span><span class=v>`);
  var _tmpl$612 = /* @__PURE__ */ template(`<div class=up-bar><div>`);
  var _tmpl$711 = /* @__PURE__ */ template(`<span class=sub>`);
  var _tmpl$811 = /* @__PURE__ */ template(`<div class=up-sep>`);
  var _tmpl$910 = /* @__PURE__ */ template(`<div class="up-row up-sec"><span>Chats using the most</span><span>`);
  var _tmpl$109 = /* @__PURE__ */ template(`<div class=up-chat><span class=dot></span><span class=t></span><span class=v>`);
  var _tmpl$119 = /* @__PURE__ */ template(`<div class=up-head><strong>Usage</strong><span class=up-acts><button id=upDetails data-tip="Stats for Nerds"aria-label="Stats for Nerds"><svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linecap=round stroke-linejoin=round><path d="M1.5 8.5h3l2-5 3 9 2-4h3">`);
  var _tmpl$127 = /* @__PURE__ */ template(`<span class=stats-k>`);
  var _tmpl$135 = /* @__PURE__ */ template(`<span class=stats-v>`);
  var _tmpl$145 = /* @__PURE__ */ template(`<div class=up-head><strong>Stats for Nerds</strong><span class=up-acts style=margin-left:auto><button id=closeStatsPop data-tip=Close>✕`);
  var _tmpl$154 = /* @__PURE__ */ template(`<div class=stats-grid><div class=stats-sec>Session</div><!><!><!><!><div class=stat-bar-wrap><div class=stat-bar-track><div></div></div></div><!><!><div class=stats-sec>All-Time (local)</div><!><!><!><!><!>`);
  var _tmpl$164 = /* @__PURE__ */ template(`<div class=stat-bar-wrap><svg class=spark-svg viewBox="0 0 100 26"preserveAspectRatio=none><polyline fill=none stroke=var(--m-teal) stroke-width=1.8 stroke-linecap=round stroke-linejoin=round>`);
  var _tmpl$174 = /* @__PURE__ */ template(`<div class=stats-sec>Models Used`);
  var _tmpl$184 = /* @__PURE__ */ template(`<div class=mb-row><div class=mb-head><span></span><span></span></div><div class=stat-bar-track><div class=stat-bar-fill>`);
  var ring = byId("ctxUsage");
  var pop3 = byId("usagePop");
  var COMPACT_AT = 85;
  function setRing(used, _estimated) {
    put2((x) => {
      x.ctxUsed = used;
    });
  }
  var estimated = () => s.ctxEstimate > 0;
  var full = () => Math.min(1, Math.max(0, s.ctxUsed / s.ctxTotal));
  var RingLabel = () => [createComponent(Ring, { get pct() {
    return full();
  } }), (() => {
    var _el$ = _tmpl$90();
    insert(_el$, () => {
      return (estimated() ? "~" : "") + Math.round(full() * 100) + "%";
    });
    return _el$;
  })()];
  function ringTip() {
    const used = s.ctxUsed >= 1e3 ? (s.ctxUsed / 1e3).toFixed(1) + "k" : String(s.ctxUsed);
    return (estimated() ? "Context (estimated): ~" : "Context: ") + used + " / " + Math.round(s.ctxTotal / 1024) + "k (" + Math.round(full() * 100) + "%)";
  }
  var [shown2, setShown] = createSignal2(null);
  var usage = () => {
    const x = shown2();
    return x?.kind === "usage" ? x.d : void 0;
  };
  var nerd = () => {
    const x = shown2();
    return x?.kind === "stats" ? x.d : void 0;
  };
  var wanted = false;
  function setOpen(on2) {
    if (!on2 && pop3.contains(document.activeElement)) ring.focus();
    pop3.classList.toggle("open", on2);
    ring.classList.toggle("open", on2);
    ring.ariaExpanded = String(on2);
  }
  function closeUsage() {
    setOpen(false);
  }
  function onStats(x) {
    const real = Number(x.prompt_tokens) || 0, rough = !(real > 0) && estimated();
    setShown(wanted ? {
      kind: "usage",
      d: {
        stats: x,
        used: rough ? s.ctxEstimate : real,
        total: Number(x.context) || s.ctxTotal,
        rough
      }
    } : {
      kind: "stats",
      d: x
    });
    flush();
    wanted = false;
    setOpen(true);
    fitPop(pop3);
  }
  function tok(n) {
    return n >= 1e3 ? (n / 1e3).toFixed(n >= 1e4 ? 0 : 1) + "k" : String(n);
  }
  var part2 = (n, of) => of ? Math.min(100, Math.round(100 * n / of)) : 0;
  var level = (pct, warn, crit) => ({
    warn: pct >= warn && pct < crit,
    crit: pct >= crit
  });
  function left(until2) {
    const t = (until2 || "").replace(/ from now$/, "").replace(/^about an? /i, "1 ").replace(/ (second|minute|hour)s?$/, (_, x) => x.charAt(0));
    return /forever/i.test(t) ? " · kept" : t && !/stopping/i.test(t) ? " · " + t : "";
  }
  var Row2 = (p) => (() => {
    var _el$2 = _tmpl$227();
    var _el$3 = _el$2.firstChild;
    var _el$4 = _el$3.nextSibling;
    insert(_el$3, () => {
      return p.k;
    });
    insert(_el$4, () => {
      return p.v;
    });
    effect2(() => readShallow(["up-row", p.cls]), (_v$, _$p) => {
      className(_el$2, _v$, _$p);
    });
    return _el$2;
  })();
  function Context(p) {
    const pct = () => part2(p.d.used, p.d.total), at2 = () => Number(p.d.stats.compact_at_pct) || COMPACT_AT;
    return [(() => {
      var _el$5 = _tmpl$317();
      var _el$6 = _el$5.firstChild;
      var _el$7 = _el$6.firstChild;
      var _el$8 = _el$7.nextSibling;
      var _el$9 = _el$6.nextSibling;
      _el$8.addEventListener("click", (e) => {
        e.stopPropagation();
        closeUsage();
        post({ type: "compact" });
      });
      insert(_el$9, () => {
        return (p.d.rough ? "~" : "") + tok(p.d.used) + " / " + tok(p.d.total) + " · " + pct() + "%";
      });
      return _el$5;
    })(), (() => {
      var _el$10 = _tmpl$416();
      var _el$11 = _el$10.firstChild;
      var _el$12 = _el$11.nextSibling;
      effect2(() => {
        return {
          e: readShallow(["fill", level(pct(), 70, at2())]),
          t: pct() + "%",
          a: `calc(${at2()}% - 1px)`,
          o: "Auto-compacts at " + at2() + "% (" + tok(p.d.total * at2() / 100) + " tokens)"
        };
      }, ({ e, t, a, o }, _p$) => {
        className(_el$11, e, _p$?.e);
        t !== _p$?.t && setStyleProperty(_el$11, "width", t);
        a !== _p$?.a && setStyleProperty(_el$12, "left", a);
        o !== _p$?.o && setAttribute(_el$12, "data-tip", o);
      });
      return _el$10;
    })()];
  }
  function Vram(p) {
    const pct = () => part2(p.v.used_mb, p.v.total_mb), gpu = () => (p.v.name || "").replace(/^NVIDIA (GeForce )?/, "");
    return [(() => {
      var _el$13 = _tmpl$514();
      var _el$14 = _el$13.firstChild;
      var _el$16 = _el$14.nextSibling;
      insert(_el$14, (() => {
        var _c$ = memo(() => {
          return !!gpu();
        });
        return () => {
          return _c$() ? [" ", (() => {
            var _el$19 = _tmpl$711();
            insert(_el$19, () => {
              return "· " + gpu();
            });
            return _el$19;
          })()] : void 0;
        };
      })(), null);
      insert(_el$16, () => {
        return (p.v.used_mb / 1024).toFixed(1) + " / " + (p.v.total_mb / 1024).toFixed(1) + " GB · " + pct() + "%";
      });
      return _el$13;
    })(), (() => {
      var _el$17 = _tmpl$612();
      var _el$18 = _el$17.firstChild;
      effect2(() => {
        return {
          e: readShallow(["fill", level(pct(), 75, 90)]),
          t: pct() + "%"
        };
      }, ({ e, t }, _p$) => {
        className(_el$18, e, _p$?.e);
        t !== _p$?.t && setStyleProperty(_el$18, "width", t);
      });
      return _el$17;
    })()];
  }
  function Loaded(p) {
    const mine = () => p.loaded.find((m2) => m2.name === p.model);
    return [createComponent(Row2, {
      get k() {
        return p.model;
      },
      get v() {
        return memo(() => {
          return !!mine();
        })() ? mine()?.size + left(mine()?.until) : "loads on next message";
      },
      cls: "up-model"
    }), createComponent(For, {
      get each() {
        return p.loaded.filter((m2) => m2.name !== p.model);
      },
      children: (m2) => createComponent(Row2, {
        get k() {
          return m2.name;
        },
        get v() {
          return m2.size + left(m2.until);
        },
        cls: "up-model other"
      })
    })];
  }
  var TopChats = (p) => [
    _tmpl$811(),
    (() => {
      var _el$21 = _tmpl$910();
      var _el$22 = _el$21.firstChild;
      var _el$23 = _el$22.nextSibling;
      insert(_el$23, () => {
        return "share of ~" + tok(p.total) + " tokens";
      });
      return _el$21;
    })(),
    createComponent(For, {
      get each() {
        return p.chats;
      },
      children: (c) => (() => {
        var _el$24 = _tmpl$109();
        var _el$25 = _el$24.firstChild;
        var _el$26 = _el$25.nextSibling;
        var _el$27 = _el$26.nextSibling;
        insert(_el$26, () => {
          return c.title;
        });
        insert(_el$27, () => {
          return tok(c.tokens) + " · " + Math.round(100 * c.tokens / p.total) + "%";
        });
        effect2(() => {
          return {
            e: !!c.current,
            t: c.title + (c.current ? " (open now)" : "")
          };
        }, ({ e, t }, _p$) => {
          e !== _p$?.e && _el$24.classList.toggle("cur", e);
          t !== _p$?.t && setAttribute(_el$24, "data-tip", t);
        });
        return _el$24;
      })()
    })
  ];
  var Usage = (p) => [
    (() => {
      var _el$28 = _tmpl$119();
      var _el$29 = _el$28.firstChild;
      var _el$30 = _el$29.nextSibling;
      var _el$31 = _el$30.firstChild;
      _el$31.addEventListener("click", (e) => {
        e.stopPropagation();
        post({ type: "stats" });
      });
      return _el$28;
    })(),
    memo(() => {
      return memo(() => {
        return !!p.d.total;
      })() ? createComponent(Context, { get d() {
        return p.d;
      } }) : void 0;
    }),
    createComponent(Show, {
      get when() {
        return memo(() => {
          return !!p.d.stats.vram?.total_mb;
        })() ? p.d.stats.vram : void 0;
      },
      children: (x) => createComponent(Vram, { get v() {
        return x();
      } })
    }),
    createComponent(Show, {
      get when() {
        return memo(() => {
          return !!p.d.stats.model;
        })() ? p.d.stats.loaded : void 0;
      },
      children: (x) => createComponent(Loaded, {
        get model() {
          return p.d.stats.model;
        },
        get loaded() {
          return x();
        }
      })
    }),
    memo(() => {
      return memo(() => {
        return !!(p.d.stats.top_chats?.total && p.d.stats.top_chats.chats?.length);
      })() ? createComponent(TopChats, {
        get total() {
          return p.d.stats.top_chats?.total ?? 1;
        },
        get chats() {
          return p.d.stats.top_chats?.chats ?? [];
        }
      }) : void 0;
    })
  ];
  var Cell = (p) => [(() => {
    var _el$32 = _tmpl$127();
    insert(_el$32, () => {
      return p.k;
    });
    return _el$32;
  })(), (() => {
    var _el$33 = _tmpl$135();
    insert(_el$33, () => {
      return p.v;
    });
    return _el$33;
  })()];
  function spark(history) {
    const pts = (history ?? []).filter((x) => x > 0);
    if (pts.length < 2) return "";
    const low3 = Math.min(...pts), span = Math.max(1, Math.max(...pts) - low3);
    return pts.map((y, i) => (i / (pts.length - 1) * 100).toFixed(1) + "," + (22 - (y - low3) / span * 18).toFixed(1)).join(" ");
  }
  function Nerds(p) {
    const all2 = () => p.d.historic ?? {}, pct = () => Math.min(100, Math.max(0, Number(p.d.context_pct) || 0));
    const models = () => Object.entries(all2().models ?? {}).filter(([n]) => !n.startsWith("fake:")).sort((a, b) => (b[1].turns || 0) - (a[1].turns || 0)).slice(0, 5);
    const most = () => Math.max(1, ...models().map(([, x]) => x.turns || 0));
    const saved2 = () => (all2().total_eval_tokens || 0) * 15 / 1e6 + (all2().turns || 0) * 4e3 * 3 / 1e6;
    return [(() => {
      var _el$34 = _tmpl$145();
      var _el$35 = _el$34.firstChild;
      var _el$36 = _el$35.nextSibling;
      var _el$37 = _el$36.firstChild;
      _el$37.addEventListener("click", closeUsage);
      return _el$34;
    })(), (() => {
      var _el$38 = _tmpl$154();
      var _el$39 = _el$38.firstChild;
      var _el$40 = _el$39.nextSibling;
      var _el$41 = _el$40.nextSibling;
      var _el$42 = _el$41.nextSibling;
      var _el$43 = _el$42.nextSibling;
      var _el$44 = _el$43.nextSibling;
      var _el$45 = _el$44.firstChild;
      var _el$46 = _el$45.firstChild;
      var _el$47 = _el$44.nextSibling;
      var _el$48 = _el$47.nextSibling;
      var _el$49 = _el$48.nextSibling;
      var _el$50 = _el$49.nextSibling;
      var _el$51 = _el$50.nextSibling;
      var _el$52 = _el$51.nextSibling;
      var _el$53 = _el$52.nextSibling;
      var _el$54 = _el$53.nextSibling;
      insert(_el$38, createComponent(Cell, {
        k: "mentat",
        get v() {
          return "v" + (p.d.ext_version || "0.1");
        }
      }), _el$40);
      insert(_el$38, createComponent(Cell, {
        k: "Model",
        get v() {
          return p.d.model + " (" + p.d.profile + " · " + p.d.mode + ")";
        }
      }), _el$41);
      insert(_el$38, createComponent(Cell, {
        k: "Speed",
        get v() {
          return (p.d.last_tok_s ? p.d.last_tok_s + " tok/s" : "—") + (p.d.last_prefill_s ? " · prefill " + p.d.last_prefill_s + "s" : "");
        }
      }), _el$42);
      insert(_el$38, createComponent(Show, {
        get when() {
          return spark(p.d.tok_s_history);
        },
        children: (points) => (() => {
          var _el$55 = _tmpl$164();
          var _el$56 = _el$55.firstChild;
          var _el$57 = _el$56.firstChild;
          effect2(() => points(), (_v$, _$p) => {
            _v$ !== _$p && setAttribute(_el$57, "points", _v$);
          });
          return _el$55;
        })()
      }), _el$43);
      insert(_el$38, createComponent(Cell, {
        k: "Context",
        get v() {
          return (p.d.prompt_tokens / 1e3).toFixed(1) + "k / " + Math.round(p.d.context / 1e3) + "k (" + pct() + "%)";
        }
      }), _el$44);
      insert(_el$38, createComponent(Cell, {
        k: "Activity",
        get v() {
          return p.d.turns + " turns · " + p.d.tool_calls + " tools · " + p.d.files_edited + " edits";
        }
      }), _el$47);
      insert(_el$38, createComponent(Cell, {
        k: "Output",
        get v() {
          return p.d.total_eval_tokens + " tok";
        }
      }), _el$48);
      insert(_el$38, createComponent(Cell, {
        k: "GPU",
        get v() {
          return p.d.gpu || "idle";
        }
      }), _el$49);
      insert(_el$38, createComponent(Cell, {
        k: "Totals",
        get v() {
          return (all2().turns || 0) + " turns · " + (all2().tool_calls || 0) + " tools";
        }
      }), _el$50);
      insert(_el$38, createComponent(Cell, {
        k: "Output",
        get v() {
          return (all2().total_eval_tokens || 0) + " tok";
        }
      }), _el$51);
      insert(_el$38, createComponent(Cell, {
        k: "API saved",
        get v() {
          return "$" + saved2().toFixed(2) + " est. vs cloud API";
        }
      }), _el$52);
      insert(_el$38, createComponent(Cell, {
        k: "Peak",
        get v() {
          return memo(() => {
            return !!all2().peak_tok_s;
          })() ? all2().peak_tok_s + " tok/s" : "—";
        }
      }), _el$53);
      insert(_el$38, (() => {
        var _c$2 = memo(() => {
          return !!models().length;
        });
        return () => {
          return _c$2() ? [_tmpl$174(), createComponent(For, {
            get each() {
              return models();
            },
            keyed: ([name2]) => name2,
            children: (x) => (() => {
              var _el$59 = _tmpl$184();
              var _el$60 = _el$59.firstChild;
              var _el$61 = _el$60.firstChild;
              var _el$62 = _el$61.nextSibling;
              var _el$63 = _el$60.nextSibling;
              var _el$64 = _el$63.firstChild;
              insert(_el$61, () => {
                return x()[0];
              });
              insert(_el$62, () => {
                return (x()[1].turns || 0) + " turns" + (x()[1].peak_tok_s ? " · " + x()[1].peak_tok_s + " tok/s" : "");
              });
              effect2(() => Math.max(6, Math.round(100 * (x()[1].turns || 0) / most())) + "%", (_v$) => {
                setStyleProperty(_el$64, "width", _v$);
              });
              return _el$59;
            })()
          })] : void 0;
        };
      })(), _el$54);
      effect2(() => {
        return {
          e: readShallow(["stat-bar-fill", level(pct(), 70, 85)]),
          t: pct() + "%"
        };
      }, ({ e, t }, _p$) => {
        className(_el$46, e, _p$?.e);
        t !== _p$?.t && setStyleProperty(_el$46, "width", t);
      });
      return _el$38;
    })()];
  }
  function mountUsage() {
    render(() => createComponent(RingLabel, {}), ring);
    watch(ringTip, (tip) => {
      ring.dataset.tip = tip + " — click for usage";
      ring.ariaLabel = tip;
    });
    watch(full, (pct) => {
      ring.classList.toggle("warn", pct >= 0.7 && pct < 0.85);
      ring.classList.toggle("crit", pct >= 0.85);
    });
    render(() => createComponent(Switch, { get children() {
      return [createComponent(Match, {
        get when() {
          return usage();
        },
        children: (d) => createComponent(Usage, { get d() {
          return d();
        } })
      }), createComponent(Match, {
        get when() {
          return nerd();
        },
        children: (d) => createComponent(Nerds, { get d() {
          return d();
        } })
      })];
    } }), pop3);
    const press = (e) => {
      e.stopPropagation();
      if (pop3.classList.contains("open")) {
        closeUsage();
        return;
      }
      wanted = true;
      post({ type: "stats" });
    };
    ring.onclick = press;
    ring.onkeydown = (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        press(e);
      }
    };
    document.addEventListener("click", (e) => {
      if (!(e.target instanceof Node && pop3.contains(e.target))) closeUsage();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeUsage();
    });
  }

  // src/panel/views/Context.tsx
  var _tmpl$91 = /* @__PURE__ */ template(`<li tabindex=0><span class=ov-ico></span><span class=ov-txt><div class=ov-t></div><div class=ov-s></div></span><span class=ov-tm>`);
  var _tmpl$228 = /* @__PURE__ */ template(`<button class=cx-rm>`);
  var _tmpl$318 = /* @__PURE__ */ template(`<section class=ov-sec><div class="ov-sh cx-sh"><button class=cx-shb><span></span><span class=ov-n></span></button></div><ul class=ov-rows><!><!>`);
  var _tmpl$417 = /* @__PURE__ */ template(`<button class=cx-add>`);
  var _tmpl$515 = /* @__PURE__ */ template(`<div class=cx-empty>`);
  var _tmpl$613 = /* @__PURE__ */ template(`<li class="ov-row cx-row cx-new"id=cxNewNote><span class=ov-ico></span><input class=cx-in id=cxNoteIn type=text spellcheck=false maxlength=300 placeholder="Note for mentat"aria-label="Note for mentat"><span class="ov-tm cx-enter">↵`);
  var _tmpl$712 = /* @__PURE__ */ template(`<div class=cx-folder id=cxFolder><span><b></b> · every chat in this folder`);
  var WINDOW = 32768;
  var BUDGET = 3e3;
  var HOW2 = {
    whole: "",
    outline: "outline",
    lines: "",
    list: "file list",
    missing: "missing"
  };
  var [data, setData] = createSignal2(null);
  var [open, setOpen2] = createSignal2(false);
  var [noteOpen, setNoteOpen] = createSignal2(false);
  var [shut, setShut] = createSignal2([]);
  function cxSend(m2) {
    post({
      ...m2,
      type: "context"
    });
  }
  var cxIsOpen = () => document.body.classList.contains("cx-open");
  var cxK = (n) => n >= 1e3 ? (n / 1e3).toFixed(1).replace(/\.0$/, "") + "k" : String(n || 0);
  function cxAgo(at2, now3) {
    const sec = Math.max(0, now3 / 1e3 - (at2 || 0));
    return sec < 60 ? "now" : sec < 3600 ? Math.floor(sec / 60) + " m" : sec < 86400 ? Math.floor(sec / 3600) + " h" : Math.floor(sec / 86400) + " d";
  }
  var parts2 = (path) => path.replace(/\/+$/, "").split("/");
  var cxBase = (path) => parts2(path).pop() || path;
  var cxDir = (path) => parts2(path).slice(0, -1).join("/");
  var capital = (t) => t.charAt(0).toUpperCase() + t.slice(1);
  var ruleRows = (d) => d.rules.map((r, i) => ({
    key: "rules:" + i,
    ico: "rules",
    t: r.label,
    s: r.sub + (r.rules ? " · " + r.rules + (r.rules === 1 ? " rule" : " rules") : ""),
    tm: cxK(r.tokens),
    act: "rules:" + i,
    open: () => cxSend({
      op: "open",
      what: "rules",
      index: i
    })
  }));
  var pinRows = (d) => named(d.pins.map((p, i) => ({
    key: [
      p.kind,
      p.path,
      p.start,
      p.end
    ].join(":"),
    ico: p.kind === "folder" ? "folder" : p.kind === "lines" ? "lines" : "file",
    t: p.kind === "folder" ? cxBase(p.path) + "/" : cxBase(p.path) + (p.start ? " " + p.start + "–" + (p.end || p.start) : ""),
    s: [cxDir(p.path), HOW2[p.how]].filter(Boolean).join(" · ") || "Project folder",
    tm: p.how === "missing" ? "" : cxK(p.tokens),
    tip: p.how === "outline" ? "Big file: names and lines only" : "",
    cls: p.how === "missing" ? "missing" : "",
    act: "pin:" + i,
    open: () => cxSend({
      op: "open",
      what: "pin",
      index: i
    }),
    rm: {
      id: "pin:" + i,
      tip: "Unpin",
      go: () => cxSend({
        op: "unpin",
        index: i
      })
    }
  })));
  var noteRows = (d, now3) => named(d.notes.map((n, i) => ({
    key: "note:" + n.at + ":" + n.text,
    ico: "note",
    t: n.text,
    s: (n.by === "mentat" ? "mentat" : "You") + " · " + cxAgo(n.at, now3),
    tm: "",
    cls: n.by === "mentat" ? "by-mentat" : "",
    act: "note:" + i,
    rm: {
      id: "note:" + i,
      tip: "Delete",
      go: () => cxSend({
        op: "unnote",
        index: i
      })
    }
  })));
  var savedRows = (d, now3) => named(d.saved.map((x) => ({
    key: "saved:" + x.name,
    ico: isIcon(x.kind) ? x.kind : "file",
    t: x.title || x.name,
    s: capital(x.kind) + " · " + (x.by === "mentat" ? "mentat" : "you"),
    tm: cxAgo(x.at, now3),
    act: "saved:" + x.name,
    open: () => cxSend({
      op: "open",
      what: "saved",
      name: x.name
    }),
    rm: {
      id: "saved:" + x.name,
      tip: "Delete",
      go: () => cxSend({
        op: "unsave",
        name: x.name
      })
    }
  })));
  var Row3 = (p) => (() => {
    var _el$ = _tmpl$91();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.nextSibling;
    var _el$4 = _el$3.firstChild;
    var _el$5 = _el$4.nextSibling;
    var _el$6 = _el$3.nextSibling;
    _el$.addEventListener("keydown", (e) => {
      if ((e.key === "Enter" || e.key === " ") && e.target === e.currentTarget) {
        e.preventDefault();
        e.currentTarget.click();
      }
    });
    _el$.addEventListener("click", (e) => {
      if (!closest(e, ".cx-rm")) p.row.open?.();
    });
    insert(_el$2, createComponent(Icon, {
      get name() {
        return p.row.ico;
      },
      w: 1.4
    }));
    insert(_el$4, () => {
      return p.row.t;
    });
    insert(_el$5, () => {
      return p.row.s;
    });
    insert(_el$6, () => {
      return p.row.tm;
    });
    insert(_el$, createComponent(Show, {
      get when() {
        return p.row.rm;
      },
      children: (rm) => (() => {
        var _el$7 = _tmpl$228();
        _el$7.addEventListener("click", () => rm().go());
        insert(_el$7, createComponent(Icon, {
          name: "x",
          w: 1.6
        }));
        effect2(() => {
          return {
            e: rm().id,
            t: rm().tip,
            a: rm().tip
          };
        }, ({ e, t, a }, _p$) => {
          e !== _p$?.e && setAttribute(_el$7, "data-rm", e);
          t !== _p$?.t && setAttribute(_el$7, "data-tip", t);
          a !== _p$?.a && setAttribute(_el$7, "aria-label", a);
        });
        return _el$7;
      })()
    }), null);
    effect2(() => {
      return {
        e: readShallow([
          "ov-row",
          "cx-row",
          p.row.cls
        ]),
        t: p.row.act,
        a: p.row.tip || void 0
      };
    }, ({ e, t, a }, _p$) => {
      className(_el$, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$, "data-act", t);
      a !== _p$?.a && setAttribute(_el$, "data-tip", a);
    });
    return _el$;
  })();
  function Section(p) {
    const isShut = () => shut().includes(p.id);
    var _el$8 = _tmpl$318();
    var _el$9 = _el$8.firstChild;
    var _el$10 = _el$9.firstChild;
    var _el$11 = _el$10.firstChild;
    var _el$12 = _el$11.nextSibling;
    var _el$13 = _el$9.nextSibling;
    var _el$14 = _el$13.firstChild;
    var _el$15 = _el$14.nextSibling;
    _el$10.addEventListener("click", () => setShut((x) => x.includes(p.id) ? x.filter((y) => y !== p.id) : [...x, p.id]));
    insert(_el$11, () => {
      return p.name;
    });
    insert(_el$12, () => {
      return "· " + p.rows.length;
    });
    insert(_el$10, createComponent(Icon, {
      name: "more",
      w: 2
    }), null);
    insert(_el$9, createComponent(Show, {
      get when() {
        return p.add;
      },
      children: (add3) => (() => {
        var _el$16 = _tmpl$417();
        _el$16.addEventListener("click", () => add3().go());
        insert(_el$16, createComponent(Icon, {
          name: "plus",
          w: 1.6
        }));
        effect2(() => {
          return {
            e: p.id,
            t: add3().tip,
            a: add3().tip
          };
        }, ({ e, t, a }, _p$) => {
          e !== _p$?.e && setAttribute(_el$16, "data-add", e);
          t !== _p$?.t && setAttribute(_el$16, "data-tip", t);
          a !== _p$?.a && setAttribute(_el$16, "aria-label", a);
        });
        return _el$16;
      })()
    }), null);
    insert(_el$13, () => {
      return p.first;
    }, _el$14);
    insert(_el$13, createComponent(For, {
      get each() {
        return p.rows;
      },
      keyed: (r) => r.key,
      children: (r) => createComponent(Row3, { get row() {
        return r();
      } })
    }), _el$15);
    insert(_el$8, (() => {
      var _c$ = memo(() => {
        return !!(!p.rows.length && !p.hasFirst);
      });
      return () => {
        return _c$() ? (() => {
          var _el$17 = _tmpl$515();
          insert(_el$17, () => {
            return p.empty;
          });
          return _el$17;
        })() : void 0;
      };
    })(), null);
    effect2(() => {
      return {
        e: !!isShut(),
        t: p.id,
        a: p.id,
        o: isShut() ? "false" : "true"
      };
    }, ({ e, t, a, o }, _p$) => {
      e !== _p$?.e && _el$8.classList.toggle("shut", e);
      t !== _p$?.t && setAttribute(_el$8, "id", t);
      a !== _p$?.a && setAttribute(_el$10, "data-sec", a);
      o !== _p$?.o && setAttribute(_el$10, "aria-expanded", o);
    });
    return _el$8;
  }
  function noteKey(e) {
    const text2 = e.currentTarget.value.trim();
    if (e.key === "Enter" && text2) {
      e.preventDefault();
      cxSend({
        op: "note",
        text: text2
      });
    } else if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      setNoteOpen(false);
    }
  }
  var NewNote = () => (() => {
    var _el$18 = _tmpl$613();
    var _el$19 = _el$18.firstChild;
    var _el$20 = _el$19.nextSibling;
    insert(_el$19, createComponent(Icon, {
      name: "note",
      w: 1.4
    }));
    _el$20.addEventListener("keydown", noteKey);
    return _el$18;
  })();
  function addNote() {
    setNoteOpen(true);
    setShut((x) => x.filter((y) => y !== "cxNotes"));
    flush();
    byId("cxNoteIn").focus();
  }
  function Page(p) {
    return [
      createComponent(Show, {
        get when() {
          return p.data.root;
        },
        children: (root2) => (() => {
          var _el$21 = _tmpl$712();
          var _el$22 = _el$21.firstChild;
          var _el$23 = _el$22.firstChild;
          insert(_el$21, createComponent(Icon, {
            name: "folder",
            w: 1.4
          }), _el$22);
          insert(_el$23, () => {
            return cxBase(root2());
          });
          return _el$21;
        })()
      }),
      createComponent(Section, {
        id: "cxRules",
        name: "Instructions",
        get rows() {
          return ruleRows(p.data);
        },
        empty: "",
        hasFirst: true
      }),
      createComponent(Section, {
        id: "cxPins",
        name: "Pinned",
        get rows() {
          return pinRows(p.data);
        },
        empty: "Pin files mentat should always see",
        add: {
          tip: "Pin file or folder",
          go: () => cxSend({ op: "pin_pick" })
        }
      }),
      createComponent(Section, {
        id: "cxNotes",
        name: "Notes",
        get rows() {
          return noteRows(p.data, p.now);
        },
        empty: "Facts mentat should remember",
        get hasFirst() {
          return noteOpen();
        },
        add: {
          tip: "Add note",
          go: addNote
        },
        get first() {
          return createComponent(Show, {
            get when() {
              return noteOpen();
            },
            get children() {
              return createComponent(NewNote, {});
            }
          });
        }
      }),
      createComponent(Section, {
        id: "cxSaved",
        name: "Saved",
        get rows() {
          return savedRows(p.data, p.now);
        },
        empty: "Reports and plans mentat saves"
      })
    ];
  }
  function meter(d) {
    if (!d) return;
    const win = d.window || WINDOW;
    byId("cxTok").textContent = cxK(d.tokens) + " / " + Math.round(win / 1024) + "k";
    byId("cxBarFill").style.width = Math.min(100, d.tokens / win * 100).toFixed(1) + "%";
    byId("cxMeter").classList.toggle("over", d.tokens > (d.budget || BUDGET) + d.rules.reduce((a, r) => a + r.tokens, 0));
  }
  function cxOpen() {
    if (inTab) {
      post({
        type: "details_show",
        tab: "cx"
      });
      return;
    }
    hidePop();
    closeUsage();
    ovClose();
    showRight("cx-open");
    sideSync();
    setOpen2(true);
    put2((x) => {
      x.now = Date.now();
    });
    cxSend({ op: "get" });
    focusTab("cxPage");
  }
  function cxClose() {
    document.body.classList.remove("cx-open");
    sideSync();
    setOpen2(false);
    setNoteOpen(false);
    flush();
  }
  function onContext(ev) {
    if (ev.type === "context_changed") {
      if (cxIsOpen()) cxSend({ op: "get" });
      return;
    }
    if (ev.context) setData(ev.context);
    if (ev.op === "note" && !ev.error) setNoteOpen(false);
    flush();
  }
  function mountContext() {
    createRoot2(() => {
      const shown7 = createMemo2((last2) => open() ? {
        data: data(),
        now: s.now
      } : last2);
      render(() => createComponent(Show, {
        get when() {
          return shown7()?.data;
        },
        children: (d) => createComponent(Page, {
          get data() {
            return d();
          },
          get now() {
            return shown7()?.now ?? 0;
          }
        })
      }), byId("cxBody"));
      watch(() => shown7()?.data, meter);
      render(() => createComponent(Tabs, { on: "cx" }), byId("cxTabs"));
    });
    byId("cxBack").onclick = () => {
      cxClose();
      input.focus();
    };
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !isDetails && cxIsOpen() && escFor("cxPage", e)) {
        cxClose();
        input.focus();
      }
    });
  }

  // src/panel/views/Overview.tsx
  var _tmpl$100 = /* @__PURE__ */ template(`<span><!><!>`);
  var _tmpl$229 = /* @__PURE__ */ template(`<b>`);
  var _tmpl$319 = /* @__PURE__ */ template(`<a class=ov-hang>`);
  var _tmpl$418 = /* @__PURE__ */ template(`<div class=ov-hang>`);
  var _tmpl$516 = /* @__PURE__ */ template(`<li><span class=ov-ico></span><span class=ov-txt><div class=ov-t></div></span><span class=ov-tm>`);
  var _tmpl$614 = /* @__PURE__ */ template(`<div class=ov-s>`);
  var _tmpl$713 = /* @__PURE__ */ template(`<ul class=ov-rows>`);
  var _tmpl$812 = /* @__PURE__ */ template(`<section class=ov-sec><button class=ov-sh><span></span><span class=ov-n></span></button><!><!>`);
  var _tmpl$911 = /* @__PURE__ */ template(`<button class=ov-more>Show more <span>`);
  var _tmpl$1010 = /* @__PURE__ */ template(`<div class=ov-empty><span class=w-sigil-slot></span><span>No worker yet`);
  var _tmpl$1110 = /* @__PURE__ */ template(`<div class="ov-sec ov-rest"><span class=ov-ico role=img aria-label="Nothing running"data-tip="Nothing running">`);
  var _tmpl$128 = /* @__PURE__ */ template(`<div id=ovHosts>`);
  var HOW3 = {
    done: "Done",
    stopped: "Stopped",
    failed: "Failed",
    unfinished: "Not finished"
  };
  var HOW_ICO = {
    done: "done",
    stopped: "stop"
  };
  var ovBtn = byId("ovBtn");
  var [open2, setOpen3] = createSignal2(false);
  var [onHosts2, setOnHosts] = createSignal2(false);
  var tab = () => onHosts2() && hasHosts() ? "hosts" : "ov";
  var [sent, setSent] = createSignal2({
    now: [],
    queue: [],
    done: []
  });
  var [told, setTold] = createSignal2(!isDetails);
  var [sentFresh, setSentFresh] = createSignal2(0);
  var [shut2, setShut2] = createSignal2([]);
  var ovAgo = (t) => t ? shortDur((s.now - t) / 1e3) : "";
  function openCard(id) {
    ovClose();
    jumpToAsk(id);
    itemEl.get(id)?.querySelector(".card-actions input, .card-actions button.primary")?.focus({ preventScroll: true });
  }
  function openJob(id) {
    ovClose();
    if (jobOf(id)) {
      openSplit(id);
      v.ovFrom = true;
    }
  }
  function chatJobs() {
    const items2 = ofLog((log2) => new Set(log2.map((i) => i.id)));
    return s.jobs.filter((j) => isOpen2(j) || items2.has(j.home) || items2.has(j.ask));
  }
  function hang(branch, files, pr) {
    const n = /\/pull\/(\d+)/.exec(pr)?.[1];
    if (n) return {
      ico: "pr",
      t: "#" + n,
      s: "",
      url: pr
    };
    return branch ? {
      ico: "branch",
      t: "",
      s: branch + (files ? " · " + files + (files === 1 ? " file" : " files") : ""),
      url: ""
    } : void 0;
  }
  function nowRows(jobs, hosts2) {
    const cards = ovPending();
    const rows = jobs.filter(isOpen2).map((j) => {
      const at2 = cards.findIndex((c) => c.waits.job === j.title), card2 = at2 < 0 ? void 0 : cards.splice(at2, 1)[0];
      const steps = j.steps.length ? " · " + Math.min(j.done, j.steps.length) + "/" + j.steps.length : "", needs2 = !!card2 || j.status === "needs";
      return {
        key: "job:" + j.id,
        k: needs2 ? "wait" : "work",
        ico: needs2 ? "wait" : "work",
        t: j.title,
        s: card2 ? card2.waits.kind + " · " + card2.waits.title : (needs2 ? "Needs you" : j.now || "Starting") + steps,
        at: j.start,
        act: "job:" + j.id,
        hang: hang(j.branch, j.files.length, j.pr),
        open: () => {
          if (card2) openCard(card2.id);
          else openJob(j.id);
        }
      };
    });
    for (const { id, waits: w2 } of cards) rows.push({
      key: "card:" + id,
      k: "wait",
      ico: "wait",
      t: w2.title,
      s: w2.kind,
      at: w2.at,
      act: "card:" + id,
      open: () => openCard(id)
    });
    if (s.busy && !s.curJob) rows.push({
      key: "reply",
      k: "work",
      ico: "work",
      t: shortTitle(lastUserText()) || "Reply",
      s: s.curAction || "Thinking",
      at: v.workStart,
      act: ""
    });
    for (const r of hosts2.flatMap((h) => h.runs).filter((x) => x.kind === "job" || !s.busy)) rows.push({
      key: "host:" + r.id,
      k: "work",
      ico: "work",
      t: r.what,
      s: "On " + r.host,
      at: 0,
      act: "host:" + r.id,
      open: () => ovOpen("hosts")
    });
    return rows;
  }
  function doneRows(jobs) {
    const row2 = (key, how, title, steps, end3, under2, go) => ({
      end: end3,
      row: {
        key,
        k: how === "done" ? "done" : how === "stopped" ? "stop" : "fail",
        ico: HOW_ICO[how] ?? "fail",
        t: title,
        s: HOW3[how] + (steps ? " · " + steps + (steps === 1 ? " step" : " steps") : ""),
        at: end3,
        act: go ? key : "",
        hang: under2,
        open: go
      }
    });
    const rows = jobs.filter((j) => HOW3[j.status]).map((j) => row2("job:" + j.id, j.status, j.title, j.tools, j.end, hang(j.branch, j.files.length, j.pr), () => openJob(j.id)));
    const asks = ofLog(() => new Map(all("user").map((u) => [u.mid, u.id])));
    for (const j of s.pastJobs) {
      if (!HOW3[j.state] || jobs.some((x) => x.n === j.n)) continue;
      const ask = j.mid ? asks.get(j.mid) : 0;
      rows.push(row2("past:" + j.n, j.state, j.title, 0, j.ended * 1e3, hang(j.branch, 0, j.pr), ask ? () => {
        ovClose();
        jumpToAsk(ask);
      } : void 0));
    }
    return rows.sort((a, b) => b.end - a.end).map((x) => x.row);
  }
  var waits = (now3) => now3.filter((r) => r.k === "wait").length;
  function ovModel() {
    const hosts2 = hostRows(), rows = isDetails ? sent() : ovRows(hosts2);
    return {
      ...rows,
      waits: waits(rows.now),
      hosts: hosts2,
      hostError: hostError()
    };
  }
  function ovRows(hosts2 = hostRows()) {
    const jobs = chatJobs();
    const queue = s.queuedTasks.map((t) => ({
      key: "queue:" + t.id,
      k: "queue",
      ico: "queue",
      t: t.text || "Image",
      s: t.mode === "steer" ? "Steers this run" : s.queuePaused ? "Paused" : "After this run",
      at: 0,
      act: "queue",
      open: () => {
        ovClose();
        input.focus();
      }
    }));
    return {
      now: nowRows(jobs, hosts2),
      queue,
      done: doneRows(jobs)
    };
  }
  function onDetails(ev) {
    const mine = (rows) => rows.map((r) => ({
      ...r,
      open: r.act ? () => post({
        type: "details_act",
        key: r.key
      }) : void 0
    }));
    setSent({
      now: mine(ev.rows.now),
      queue: mine(ev.rows.queue),
      done: mine(ev.rows.done)
    });
    setSentFresh(ev.fresh);
    setTold(true);
  }
  function onDetailsAct(key) {
    Object.values(ovRows()).flat().find((r) => r.key === key)?.open?.();
  }
  var HangLine = (p) => {
    const inner2 = () => [createComponent(Icon, {
      get name() {
        return p.h.ico;
      },
      w: 1.4
    }), (() => {
      var _el$ = _tmpl$100();
      var _el$2 = _el$.firstChild;
      var _el$3 = _el$2.nextSibling;
      insert(_el$, (() => {
        var _c$ = memo(() => {
          return !!p.h.t;
        });
        return () => {
          return _c$() ? (() => {
            var _el$4 = _tmpl$229();
            insert(_el$4, () => {
              return p.h.t;
            });
            return _el$4;
          })() : void 0;
        };
      })(), _el$2);
      insert(_el$, () => {
        return p.h.s;
      }, _el$3);
      return _el$;
    })()];
    return memo(() => {
      return memo(() => {
        return !!p.h.url;
      })() ? (() => {
        var _el$5 = _tmpl$319();
        var _o$ = getOwner();
        insert(_el$5, inner2);
        effect2(() => {
          return {
            e: p.h.url,
            t: "Pull request " + p.h.t
          };
        }, ({ e, t }, _p$) => {
          e !== _p$?.e && setAttribute(_el$5, "href", e);
          t !== _p$?.t && setAttribute(_el$5, "aria-label", t);
          claimElement(_el$5, _o$);
        });
        return _el$5;
      })() : (() => {
        var _el$6 = _tmpl$418();
        insert(_el$6, inner2);
        return _el$6;
      })();
    });
  };
  var Row4 = (p) => (() => {
    var _el$7 = _tmpl$516();
    var _el$8 = _el$7.firstChild;
    var _el$9 = _el$8.nextSibling;
    var _el$10 = _el$9.firstChild;
    var _el$11 = _el$9.nextSibling;
    _el$7.addEventListener("keydown", (e) => {
      if ((e.key === "Enter" || e.key === " ") && p.row.act && e.target === e.currentTarget) {
        e.preventDefault();
        e.currentTarget.click();
      }
    });
    _el$7.addEventListener("click", (e) => {
      if (!closest(e, "a")) p.row.open?.();
    });
    insert(_el$8, createComponent(Icon, { get name() {
      return p.row.ico;
    } }));
    insert(_el$10, () => {
      return p.row.t;
    });
    insert(_el$9, (() => {
      var _c$2 = memo(() => {
        return !!p.row.s;
      });
      return () => {
        return _c$2() ? (() => {
          var _el$12 = _tmpl$614();
          insert(_el$12, () => {
            return p.row.s;
          });
          return _el$12;
        })() : void 0;
      };
    })(), null);
    insert(_el$11, () => {
      return ovAgo(p.row.at);
    });
    insert(_el$7, createComponent(Show, {
      get when() {
        return p.row.hang;
      },
      children: (h) => createComponent(HangLine, { get h() {
        return h();
      } })
    }), null);
    effect2(() => {
      return {
        e: readShallow([
          "ov-row",
          "k-" + p.row.k,
          { inert: !p.row.act }
        ]),
        t: p.row.act ? 0 : void 0,
        a: p.row.act || void 0
      };
    }, ({ e, t, a }, _p$) => {
      className(_el$7, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$7, "tabindex", t);
      a !== _p$?.a && setAttribute(_el$7, "data-act", a);
    });
    return _el$7;
  })();
  var Rows = (p) => (() => {
    var _el$13 = _tmpl$713();
    insert(_el$13, createComponent(For, {
      get each() {
        return p.rows;
      },
      keyed: (r) => r.key,
      children: (r) => createComponent(Row4, { get row() {
        return r();
      } })
    }));
    return _el$13;
  })();
  var toggle = (id) => {
    setShut2((x) => x.includes(id) ? x.filter((y) => y !== id) : [...x, id]);
  };
  function List(p) {
    const isShut = () => shut2().includes(p.id);
    return memo(() => {
      return memo(() => {
        return !!p.rows.length;
      })() ? (() => {
        var _el$14 = _tmpl$812();
        var _el$15 = _el$14.firstChild;
        var _el$16 = _el$15.firstChild;
        var _el$17 = _el$16.nextSibling;
        var _el$18 = _el$15.nextSibling;
        var _el$19 = _el$18.nextSibling;
        _el$15.addEventListener("click", () => toggle(p.id));
        insert(_el$16, () => {
          return p.name;
        });
        insert(_el$17, () => {
          return "· " + (p.count || p.rows.length);
        });
        insert(_el$15, createComponent(Icon, {
          name: "more",
          w: 2
        }), null);
        insert(_el$14, createComponent(Rows, { get rows() {
          return p.rows;
        } }), _el$18);
        insert(_el$14, () => {
          return p.more;
        }, _el$19);
        effect2(() => {
          return {
            e: !!isShut(),
            t: p.id,
            a: p.id,
            o: isShut() ? "false" : "true"
          };
        }, ({ e, t, a, o }, _p$) => {
          e !== _p$?.e && _el$14.classList.toggle("shut", e);
          t !== _p$?.t && setAttribute(_el$14, "id", t);
          a !== _p$?.a && setAttribute(_el$15, "data-sec", a);
          o !== _p$?.o && setAttribute(_el$15, "aria-expanded", o);
        });
        return _el$14;
      })() : void 0;
    });
  }
  var [showAll, setShowAll] = createSignal2(false);
  var [left2, setLeft] = createSignal2(0);
  function fitDone() {
    const body3 = byId("ovBody"), rows = [...body3.querySelectorAll("#ovDone .ov-row")];
    for (const r of rows) r.hidden = false;
    const end3 = body3.getBoundingClientRect().top + body3.clientHeight - body3.scrollTop - PAD, last2 = rows.at(-1);
    let n = rows.length;
    if (last2 && !untrack(showAll) && last2.getBoundingClientRect().bottom > end3) n = rows.filter((r) => r.getBoundingClientRect().bottom + MORE_H <= end3).length;
    rows.forEach((r, i) => {
      r.hidden = i >= n;
    });
    setLeft(rows.length - n);
  }
  var MORE_H = 26;
  var PAD = 14;
  function more() {
    const next = document.querySelector("#ovDone .ov-row[hidden][tabindex]") ?? document.querySelector("#ovDone .ov-sh");
    setShowAll(true);
    flush();
    next?.focus({ preventScroll: true });
  }
  function ovNewChat() {
    setShowAll(false);
  }
  var More = () => memo(() => {
    return memo(() => {
      return !!(left2() && !shut2().includes("ovDone"));
    })() ? (() => {
      var _el$20 = _tmpl$911();
      var _el$21 = _el$20.firstChild;
      var _el$22 = _el$21.nextSibling;
      _el$20.addEventListener("click", more);
      insert(_el$22, () => {
        return "· " + left2();
      });
      return _el$20;
    })() : void 0;
  });
  var rest = sigil();
  var restPlaying = () => !!rest.name();
  var restPlays = rest.plays;
  var isEmpty = (m2) => !m2.now.length && !m2.queue.length && !m2.done.length;
  var Empty = () => (() => {
    var _el$23 = _tmpl$1010();
    var _el$24 = _el$23.firstChild;
    _el$24.addEventListener("pointerenter", () => rest.play(true));
    insert(_el$24, () => {
      return rest.view();
    });
    return _el$23;
  })();
  var Lists = (p) => [
    memo(() => {
      return memo(() => {
        return !!p.m.now.length;
      })() ? createComponent(List, {
        id: "ovWork",
        get name() {
          return p.m.waits ? "Waiting on you" : "Working";
        },
        get count() {
          return p.m.waits;
        },
        get rows() {
          return p.m.now;
        }
      }) : (() => {
        var _el$25 = _tmpl$1110();
        var _el$26 = _el$25.firstChild;
        insert(_el$26, createComponent(Icon, { name: "idle" }));
        return _el$25;
      })();
    }),
    createComponent(List, {
      id: "ovQueue",
      name: "Queued",
      get rows() {
        return p.m.queue;
      }
    }),
    createComponent(List, {
      id: "ovDone",
      name: "Done",
      get rows() {
        return p.m.done;
      },
      get more() {
        return createComponent(More, {});
      }
    })
  ];
  var Top = (p) => memo(() => {
    return memo(() => {
      return !!isEmpty(p.m);
    })() ? memo(() => {
      return memo(() => {
        return !!told();
      })() ? createComponent(Empty, {}) : void 0;
    }) : createComponent(Lists, { get m() {
      return p.m;
    } });
  });
  var Page2 = (p) => memo(() => {
    return memo(() => {
      return tab() === "hosts";
    })() ? (() => {
      var _el$27 = _tmpl$128();
      insert(_el$27, createComponent(Hosts, {
        get hosts() {
          return p.m.hosts;
        },
        get error() {
          return p.m.hostError;
        }
      }));
      return _el$27;
    })() : createComponent(Top, { get m() {
      return p.m;
    } });
  });
  var ovIsOpen = () => document.body.classList.contains("ov-open");
  var tabsOpen = () => (ovIsOpen() || cxIsOpen()) && !document.body.classList.contains("fv-open");
  function ovBadge() {
    flush();
  }
  var badgeCount = (n) => n > 9 ? "9+" : n > 0 ? String(n) : "";
  var waiting = () => isDetails ? waits(sent().now) : ovPending().length || s.jobs.filter((j) => j.status === "needs").length;
  function ovTip() {
    const n = waiting(), on2 = busyHosts();
    if (n) return n + " waiting on you";
    return on2.length ? "Running on " + (on2.length === 1 ? on2[0] : on2.length + " hosts") : "Overview";
  }
  function ovOpen(at2 = "ov", focus = true) {
    if (inTab) {
      post({
        type: "details_show",
        tab: at2
      });
      return;
    }
    hidePop();
    closeUsage();
    cxClose();
    showRight("ov-open");
    sideSync();
    setOnHosts(at2 === "hosts");
    setShowAll(false);
    setOpen3(true);
    put2((x) => {
      x.now = Date.now();
    });
    askHosts();
    if (focus) focusTab("overview");
  }
  function ovClose() {
    document.body.classList.remove("ov-open");
    sideSync();
    setOpen3(false);
    flush();
  }
  function ovPress() {
    if (tabsOpen()) {
      ovClose();
      cxClose();
    } else ovOpen();
  }
  function mountOverview() {
    createRoot2(() => {
      const model = createMemo2((last2) => open2() ? ovModel() : last2);
      render(() => memo(() => {
        return memo(() => {
          return !!model();
        })() ? createComponent(Page2, { get m() {
          return model();
        } }) : void 0;
      }), byId("ovBody"));
      render(() => createComponent(Tabs, { get on() {
        return tab();
      } }), byId("ovTabs"));
      watch(() => [
        model(),
        shut2(),
        showAll(),
        tab()
      ], fitDone);
      const shown7 = createMemo2(() => {
        const m2 = model();
        return open2() && told() && tab() === "ov" && !!m2 && isEmpty(m2) ? isDetails ? sentFresh() : freshChat() : 0;
      });
      watch(shown7, (n) => {
        if (n) rest.play(false);
      });
    });
    flush();
    new ResizeObserver(() => {
      if (ovIsOpen()) fitDone();
    }).observe(byId("ovBody"));
    watch(waiting, (n) => {
      ovBtn.classList.toggle("needs", n > 0);
      byId("ovBtnN").textContent = badgeCount(n);
    });
    watch(() => !!s.curJob || busyHosts().length > 0, (on2) => ovBtn.classList.toggle("running", on2));
    watch(() => onHosts2() && !hasHosts(), (gone) => {
      if (!gone) return;
      setOnHosts(false);
      queueMicrotask(() => {
        if (ovIsOpen() && document.activeElement === document.body) focusTab("overview");
      });
    });
    watch(ovTip, (tip) => {
      ovBtn.dataset.tip = tip;
    });
    if (inTab) watch(() => JSON.stringify({
      rows: ovRows(),
      fresh: freshChat()
    }), (text2) => {
      const sent2 = JSON.parse(text2);
      post({
        type: "details",
        ...sent2
      });
    });
    if (isDetails) {
      ovOpen("ov", false);
      return;
    }
    ovBtn.onclick = (e) => {
      e.stopPropagation();
      ovPress();
    };
    ovBtn.onkeydown = (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        e.stopPropagation();
        ovPress();
      }
    };
    byId("ovBack").onclick = () => {
      ovClose();
      input.focus();
    };
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && ovIsOpen() && escFor("overview", e)) {
        ovClose();
        input.focus();
      }
    });
  }

  // src/settings/messages.ts
  var isSites = (v3) => typeof v3 === "object" && v3 !== null && "sandbox" in v3;
  var sitesOf = (spec) => isSites(spec?.value) ? spec.value : void 0;
  var host = { post() {
  }, savedTab: () => void 0, saveTab() {
  } };
  var connect = (h) => {
    host = h;
  };
  var send = (m2) => host.post(m2);

  // src/settings/icons.tsx
  var _tmpl$101 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linecap=round stroke-linejoin=round aria-hidden=true>`);
  var _tmpl$230 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.8 stroke-linecap=round><path d="M4 4l8 8M12 4l-8 8">`);
  var _tmpl$320 = /* @__PURE__ */ template(`<svg viewBox="0 0 12 12"fill=currentColor stroke=currentColor stroke-width=1.8 stroke-linejoin=round><path d="M4.2 5h3.6L6 7.2z">`);
  var _tmpl$419 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.8 stroke-linecap=round stroke-linejoin=round aria-hidden=true><path d="M3.5 8.5 6.5 11.5 12.5 4.5">`);
  var FOLDER2 = '<path d="M2 4.5V12.5a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1H8L6.5 3H3a1 1 0 0 0-1 1.5z"/>';
  var SPARKLES = ["M6.5 3.7c.5 3.2 1.6 4.3 4.8 4.8-3.2.5-4.3 1.6-4.8 4.8-.5-3.2-1.6-4.3-4.8-4.8 3.2-.5 4.3-1.6 4.8-4.8z", "M12.5 1.8v3.4M10.8 3.5h3.4"];
  var P = {
    agent: '<path d="M8 1.5v2M8 12.5v2M1.5 8h2M12.5 8h2"/><rect x="4" y="4" width="8" height="8" rx="2"/>',
    project: FOLDER2,
    security: '<path d="M8 1.8 13 3.8v4c0 3-2.2 5.2-5 6.4-2.8-1.2-5-3.4-5-6.4v-4z"/>',
    models: '<path d="M8 1.9 13.2 4.9v6.2L8 14.1 2.8 11.1V4.9z"/><path d="M8 5.2 10.4 8 8 10.8 5.6 8z" fill="currentColor" stroke="none"/>',
    build: '<rect x="2" y="3" width="12" height="10" rx="1.5"/><path d="M2 6h12"/>',
    list: '<path d="M5.5 4h8M5.5 8h8M5.5 12h8"/><path d="M2.5 4h.5M2.5 8h.5M2.5 12h.5"/>',
    folder: FOLDER2 + '<path d="M8 7.5v4M6 9.5h4"/>',
    key: '<circle cx="5.5" cy="10.5" r="3"/><path d="M7.7 8.3 13.5 2.5M11.5 4.5l1.5 1.5"/>',
    edit: '<path d="M10.5 2.5l3 3-8 8H2.5v-3z"/>',
    out: '<path d="M9.5 2.8h3.7v3.7M13.2 2.8 7.8 8.2M11.5 9.8v3.4H2.8V4.5h3.4"/>',
    person: '<circle cx="8" cy="5.5" r="2.8"/><path d="M2.8 14c.6-2.8 2.7-4.3 5.2-4.3s4.6 1.5 5.2 4.3"/>',
    bolt: '<path d="M9 1.8 3.6 9h4L7 14.2 12.4 7h-4z"/>',
    eject: '<path d="M8 3 13 9H3z"/><path d="M3 12.5h10"/>',
    trash: '<path d="M2.5 4.5h11M6 4.5V3h4v1.5M4 4.5l.7 9h6.6l.7-9"/>',
    download: '<path d="M8 2.5v8M4.5 7 8 10.5 11.5 7M3 13.5h10"/>',
    news: SPARKLES.map((d) => `<path d="${d}"/>`).join(""),
    tag: '<path d="M2.4 2.8h5.2l6 6-4.9 4.9-6.3-6.2zM5.4 5.8v.01"/>',
    home: '<path d="M2.5 7.5 8 2.5l5.5 5"/><path d="M4 6.5v7h8v-7"/>',
    plus: '<path d="M8 3v10M3 8h10"/>',
    forever: '<path d="M8 8C6.7 6 5.6 5.2 4.4 5.2a2.8 2.8 0 0 0 0 5.6C5.6 10.8 6.7 10 8 8s2.4-2.8 3.6-2.8a2.8 2.8 0 0 1 0 5.6C10.4 10.8 9.3 10 8 8z"/>',
    // the turn rail's five styles, as beside the chat
    "rail-line": '<path d="M8 1.8v12.4" opacity=".45"/><path d="M8 6.2v3.6" stroke-width="3"/>',
    "rail-dots": '<g fill="currentColor" stroke="none"><circle cx="8" cy="2.4" r="1.2"/><circle cx="8" cy="8" r="3"/><circle cx="8" cy="13.6" r="1.2"/></g>',
    "rail-stars": '<path d="M8 0.6 8.38 1.82 9.6 2.2 8.38 2.58 8 3.8 7.62 2.58 6.4 2.2 7.62 1.82zM8 3.9 8.55 5.65 10.3 6.2 8.55 6.75 8 8.5 7.45 6.75 5.7 6.2 7.45 5.65zM8 8.2 8.91 11.09 11.8 12 8.91 12.91 8 15.8 7.09 12.91 4.2 12 7.09 11.09z" fill="currentColor" stroke="none"/>',
    "rail-resonance": '<path d="M5 4h6M5 12h6" stroke-width="1" opacity=".6"/><path d="M2 8h12" stroke-width="2.6"/>',
    "rail-stitch": '<path d="M5.6 5 10.4 1.8M4 9.8 12 4.6M5.6 14.2 10.4 11"/>',
    play: '<path d="M5 3.2v9.6L12.5 8z"/>',
    stop: '<rect x="4" y="4" width="8" height="8" rx="1"/>',
    reset: '<path d="M3 8a5 5 0 1 0 1.5-3.6"/><path d="M3 2.5V5h2.5"/>',
    undo: '<path d="M6.6 3C5.9 4.7 4.8 5.8 3.2 6.3c1.6.5 2.7 1.6 3.4 3.3"/><path d="M3.4 6.3h5.4a3.5 3.5 0 0 1 0 7H6"/>',
    workspace: FOLDER2,
    // the positions of a sliding switch
    reject: '<circle cx="8" cy="8" r="5.6"/><path d="M4.2 11.8 11.8 4.2"/>',
    ask: '<path d="M5.3 6a2.75 2.75 0 1 1 4.3 2.25c-1 .7-1.6 1.15-1.6 2.15M8 13v.01"/>',
    allow: '<path d="M3.2 8.6 6.4 11.7 12.8 4.8"/>',
    dark: '<path d="M13.4 9.6A5.7 5.7 0 1 1 6.4 2.6a4.6 4.6 0 0 0 7 7z"/>',
    light: '<circle cx="8" cy="8" r="2.7"/><path d="M8 1.8v1.4M8 12.8v1.4M1.8 8h1.4M12.8 8h1.4M3.6 3.6l1 1M11.4 11.4l1 1M3.6 12.4l1-1M11.4 4.6l1-1"/>',
    computer: '<rect x="2" y="3" width="12" height="8" rx="1"/><path d="M6 13.6h4M8 11v2.6"/>'
  };
  var Icon2 = (p) => (() => {
    var _el$ = _tmpl$101();
    effect2(() => P[p.name] || "", (_v$) => {
      _el$.innerHTML = _v$;
    });
    return _el$;
  })();
  var XIcon = () => _tmpl$230();
  var Turn = (p) => createComponent(LineIcon, {
    get d() {
      return p.back ? LEFT : RIGHT;
    },
    w: 1.2
  });
  var ComboArrow = () => _tmpl$320();
  var Check = () => _tmpl$419();

  // src/settings/store.ts
  var [s2, set3] = createStore2(
    { rows: {}, models: [], tab: "", changed: {}, needsReload: {} }
  );
  var [layout, setLayout] = createSignal2([]);
  var [rev, setRev] = createSignal2(0);
  var [visits, setVisits] = createSignal2(0);
  function applyState(m2) {
    const first2 = !layout().length;
    if (first2) {
      setLayout(m2.sections.map((sec) => {
        const cards = [];
        for (const r of sec.rows) {
          const name2 = r.card || sec.title;
          let c = cards.find((x) => x.name === name2);
          if (!c) cards.push(c = { name: name2, keys: [], graph: false });
          c.keys.push(r.key);
          if (r.control === "prs") c.graph = true;
        }
        return { id: "sec-" + sec.id, title: sec.title, cards };
      }));
    }
    set3((d) => {
      d.models = m2.models || d.models;
      for (const sec of m2.sections) for (const r of sec.rows) {
        const old = d.rows[r.key];
        if (old) Object.assign(old, r);
        else if (first2) d.rows[r.key] = r;
        d.changed[r.key] = Boolean(r.userSet) && !same(r.value, r.defaultValue);
      }
    });
    setRev((n) => n + 1);
    flush();
    return first2;
  }
  function setValue(spec, value) {
    const { key, reload } = spec;
    set3((d) => {
      const r = d.rows[key];
      if (r) r.value = value;
      if (reload) d.needsReload[key] = true;
    });
    flush();
    send({ type: "set", key, value, reload: Boolean(reload) });
  }
  var same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  var text = (v3) => String(v3 || "");
  var list2 = (v3) => Array.isArray(v3) ? v3.map(String) : [];
  var tf = (on2) => on2 ? "true" : "false";

  // src/settings/prs.tsx
  var _tmpl$110 = /* @__PURE__ */ template(`<button class="bar-btn mini pr-stop"data-tip="Stop the tried one"aria-label="Stop the tried one">`);
  var _tmpl$231 = /* @__PURE__ */ template(`<button class="bar-btn mini pr-refresh"data-tip="Refresh PRs"aria-label="Refresh PRs">`);
  var _tmpl$321 = /* @__PURE__ */ template(`<span class=pr-note role=status>`);
  var _tmpl$420 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$517 = /* @__PURE__ */ template(`<span class=pr-prog>`);
  var _tmpl$615 = /* @__PURE__ */ template(`<button class=pr-opt role=option><span class=pr-title></span><!><!><!>`);
  var _tmpl$714 = /* @__PURE__ */ template(`<span class="pr-num pr-ico">`);
  var _tmpl$813 = /* @__PURE__ */ template(`<span class=pr-num>`);
  var _tmpl$912 = /* @__PURE__ */ template(`<span class=pr-ci data-tip="CI green">`);
  var _tmpl$1011 = /* @__PURE__ */ template(`<span class=pr-age>`);
  var _tmpl$1111 = /* @__PURE__ */ template(`<svg><path></svg>`, 2);
  var _tmpl$129 = /* @__PURE__ */ template(`<svg><circle class=trunk-node cx=14 r=3.5></svg>`, 2);
  var _tmpl$136 = /* @__PURE__ */ template(`<svg><circle class=node r=4.5></svg>`, 2);
  var _tmpl$146 = /* @__PURE__ */ template(`<svg><circle class=halo r=7.5></svg>`, 2);
  var _tmpl$155 = /* @__PURE__ */ template(`<svg><circle class="node installing"r=5.5></svg>`, 2);
  var _tmpl$165 = /* @__PURE__ */ template(`<svg class=graph aria-hidden=true><path class=trunk></path><path class=trunk d="M10 10 L14 3 L18 10"></path><circle class="node base"cx=14 r=5>`);
  var _tmpl$175 = /* @__PURE__ */ template(`<p class=pr-about>`);
  var _tmpl$185 = /* @__PURE__ */ template(`<div class=pr-graph><div class=pr-list id=prList role=listbox aria-label="Pull requests"><!><!><!>`);
  var _tmpl$194 = /* @__PURE__ */ template(`<button class=pr-retry aria-label="Try again"data-tip="Try again">`);
  var low = matchMedia("(max-height: 599px)");
  var max = () => low.matches ? 3 : 6;
  var [g, set4] = createStore2({
    runs: false,
    view: "",
    items: [],
    total: 0,
    shown: 0,
    error: "",
    spin: false,
    busy: "",
    clock: "0:00",
    hot: "",
    failed: {}
  });
  var last = null;
  var loadedAt = 0;
  var timer;
  var ago2 = (iso) => {
    const sec = (Date.now() - Date.parse(iso)) / 1e3;
    if (!(sec >= 0)) return "";
    return sec < 3600 ? Math.max(1, Math.round(sec / 60)) + "m" : sec < 86400 ? Math.round(sec / 3600) + "h" : Math.round(sec / 86400) + "d";
  };
  var lastLine = (e) => (e.split("\n").pop() || "").slice(0, 60);
  function load() {
    if (g.busy || g.spin) return;
    loadedAt = Date.now();
    set4((d) => {
      d.spin = true;
      d.waiting = true;
      if (!last) d.view = "loading";
    });
    flush();
    send({ type: "pr_list" });
  }
  function shown3() {
    if (!g.busy && Date.now() - loadedAt > 6e4) load();
  }
  function follow(m2) {
    if ((m2.busy || "") !== g.busy) {
      clearInterval(timer);
      if (m2.busy) begin(m2.busy);
      else set4((d) => {
        d.busy = "";
      });
    }
    set4((d) => {
      d.runs = Boolean(m2.current?.sha);
      d.waiting = Boolean(m2.busy);
    });
    flush();
  }
  function fill(m2) {
    follow(m2);
    if (m2.error) {
      last = null;
      const { error } = m2;
      set4((d) => {
        d.spin = false;
        d.view = "error";
        d.error = String(error);
      });
      flush();
      return;
    }
    last = m2;
    const cur = m2.current || {}, all2 = m2.prs || [];
    const gone = Boolean(cur.pr) && !all2.some((p) => p.number === cur.pr);
    const shown7 = all2.slice(0, gone ? max() - 1 : max());
    const items2 = shown7.map((p) => ({
      ref: String(p.number),
      num: "#" + p.number,
      label: p.title,
      age: p.updated ? ago2(p.updated) : "",
      draft: Boolean(p.draft),
      on: cur.pr === p.number,
      update: Boolean(cur.pr === p.number && cur.head && cur.sha && cur.head !== cur.sha)
    }));
    if (gone) items2.push({
      ref: String(cur.pr),
      num: "#" + cur.pr,
      label: cur.title || cur.label || "",
      age: "",
      on: true,
      stale: cur.status || "open"
    });
    items2.push({
      ref: "main",
      main: true,
      label: "main",
      on: cur.label === "main"
    });
    set4((d) => {
      d.spin = false;
      d.view = "list";
      d.items = items2;
      d.total = all2.length;
      d.shown = shown7.length;
      d.failed = {};
      d.hot = d.busy;
    });
    flush();
  }
  function begin(ref2) {
    const t0 = Date.now();
    set4((d) => {
      d.busy = d.hot = ref2;
      d.clock = "0:00";
      d.waiting = true;
      delete d.failed[ref2];
    });
    flush();
    timer = window.setInterval(() => {
      const sec = Math.round((Date.now() - t0) / 1e3);
      set4((d) => {
        d.clock = Math.floor(sec / 60) + ":" + String(sec % 60).padStart(2, "0");
      });
    }, 1e3);
  }
  function install(it) {
    if (g.busy || it.stale) return;
    begin(it.ref);
    send({
      type: "pr_try",
      ref: it.ref
    });
  }
  function done(m2) {
    const { ref: ref2, error } = m2;
    if (last) fill({
      ...last,
      busy: m2.busy,
      current: m2.current
    });
    else follow(m2);
    if (error && ref2) set4((d) => {
      d.failed[ref2] = lastLine(String(error));
      d.hot = ref2;
    });
    flush();
  }
  var Stop = () => memo(() => {
    return memo(() => {
      return !!(g.busy || g.runs);
    })() ? (() => {
      var _el$ = _tmpl$110();
      _el$.addEventListener("click", () => send({ type: "pr_stop" }));
      insert(_el$, createComponent(Icon2, { name: "stop" }));
      return _el$;
    })() : void 0;
  });
  var Refresh = () => (() => {
    var _el$2 = _tmpl$231();
    _el$2.addEventListener("click", () => load());
    insert(_el$2, createComponent(Icon2, { name: "reset" }));
    effect2(() => {
      return {
        e: !!g.spin,
        t: Boolean(g.busy) || g.spin
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && _el$2.classList.toggle("spin", e);
      t !== _p$?.t && setAttribute(_el$2, "disabled", t);
    });
    return _el$2;
  })();
  var Note2 = (p) => (() => {
    var _el$3 = _tmpl$321();
    insert(_el$3, () => {
      return p.text;
    });
    effect2(() => {
      return {
        e: !!Boolean(p.danger),
        t: p.tip
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && _el$3.classList.toggle("danger", e);
      t !== _p$?.t && setAttribute(_el$3, "data-tip", t);
    });
    return _el$3;
  })();
  var Tag = (p) => (() => {
    var _el$4 = _tmpl$420();
    insert(_el$4, () => {
      return p.text;
    });
    effect2(() => {
      return {
        e: readShallow(["pr-tag", p.cls]),
        t: p.tip
      };
    }, ({ e, t }, _p$) => {
      className(_el$4, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$4, "data-tip", t);
    });
    return _el$4;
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
                  tip: "Runs in its own window"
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
        }), _tmpl$517()];
      }) : createComponent(Tag, {
        get text() {
          return memo(() => {
            return p.it.stale === "open";
          })() ? "CI not green" : p.it.stale || "";
        },
        tip: "No longer on the list",
        cls: "warn"
      });
    });
  }
  var Opt = (p) => (() => {
    var _el$6 = _tmpl$615();
    var _el$7 = _el$6.firstChild;
    var _el$8 = _el$7.nextSibling;
    var _el$9 = _el$8.nextSibling;
    var _el$10 = _el$9.nextSibling;
    _el$6.addEventListener("click", () => install(p.it));
    insert(_el$6, (() => {
      var _c$ = memo(() => {
        return !!p.it.main;
      });
      return () => {
        return _c$() ? (() => {
          var _el$11 = _tmpl$714();
          insert(_el$11, createComponent(Icon2, { name: "home" }));
          return _el$11;
        })() : (() => {
          var _el$12 = _tmpl$813();
          insert(_el$12, () => {
            return p.it.num;
          });
          return _el$12;
        })();
      };
    })(), _el$7);
    insert(_el$7, () => {
      return p.it.label;
    });
    insert(_el$6, createComponent(Tags, { get it() {
      return p.it;
    } }), _el$8);
    insert(_el$6, (() => {
      var _c$2 = memo(() => {
        return !!(!p.it.main && !p.it.stale);
      });
      return () => {
        return _c$2() ? (() => {
          var _el$13 = _tmpl$912();
          insert(_el$13, createComponent(Check, {}));
          return _el$13;
        })() : void 0;
      };
    })(), _el$9);
    insert(_el$6, (() => {
      var _c$3 = memo(() => {
        return !!p.it.age;
      });
      return () => {
        return _c$3() ? (() => {
          var _el$14 = _tmpl$1011();
          insert(_el$14, () => {
            return p.it.age;
          });
          return _el$14;
        })() : void 0;
      };
    })(), _el$10);
    effect2(() => {
      return {
        e: !!p.it.on,
        t: !!Boolean(p.it.main),
        a: !!Boolean(p.it.stale),
        o: !!(g.busy === p.it.ref),
        i: tf(p.it.on),
        n: p.it.stale || g.busy && g.busy !== p.it.ref ? "true" : void 0,
        s: p.it.ref,
        h: p.it.main ? void 0 : p.it.label
      };
    }, ({ e, t, a, o, i, n, s: s3, h }, _p$) => {
      e !== _p$?.e && _el$6.classList.toggle("on", e);
      t !== _p$?.t && _el$6.classList.toggle("main", t);
      a !== _p$?.a && _el$6.classList.toggle("stale", a);
      o !== _p$?.o && _el$6.classList.toggle("installing", o);
      i !== _p$?.i && setAttribute(_el$6, "aria-selected", i);
      n !== _p$?.n && setAttribute(_el$6, "aria-disabled", n);
      s3 !== _p$?.s && setAttribute(_el$6, "data-ref", s3);
      h !== _p$?.h && setAttribute(_el$7, "data-tip", h);
    });
    return _el$6;
  })();
  var H2 = 40;
  var X0 = 14;
  var lane = (n) => Math.min(24, 72 / Math.max(1, n - 1));
  function Lane(p) {
    const at2 = createMemo2(() => {
      const x = X0 + lane(p.n) * (p.n - 1 - p.i), y = p.i * H2 + H2 / 2, my = y - 12, mainY = (p.n - 1) * H2 + H2 / 2, busy = g.hot === p.it.ref;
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
        var _el$15 = _tmpl$1111();
        effect2(() => {
          return {
            e: readShallow(at2().cls),
            t: `M${X0} ${at2().mainY}H${at2().x - 8}Q${at2().x} ${at2().mainY} ${at2().x} ${at2().mainY - 8}V${at2().y}`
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
            var _el$16 = _tmpl$1111();
            effect2(() => {
              return {
                e: at2().cls + " merge",
                t: `M${at2().x} ${at2().y - 5}V${at2().my + 6}Q${at2().x} ${at2().my} ${at2().x - Math.min(6, at2().x - X0 - 9)} ${at2().my}H${X0 + 9}`
              };
            }, ({ e, t }, _p$) => {
              className(_el$16, e, _p$?.e);
              t !== _p$?.t && setAttribute(_el$16, "d", t);
            });
            return _el$16;
          })(),
          (() => {
            var _el$17 = _tmpl$1111();
            effect2(() => {
              return {
                e: at2().cls + " head-arrow",
                t: `M${X0 + 13} ${at2().my - 3.5}L${X0 + 8} ${at2().my}L${X0 + 13} ${at2().my + 3.5}`
              };
            }, ({ e, t }, _p$) => {
              className(_el$17, e, _p$?.e);
              t !== _p$?.t && setAttribute(_el$17, "d", t);
            });
            return _el$17;
          })(),
          (() => {
            var _el$18 = _tmpl$129();
            effect2(() => at2().my, (_v$, _$p) => {
              _v$ !== _$p && setAttribute(_el$18, "cy", _v$);
            });
            return _el$18;
          })()
        ] : void 0;
      }),
      memo(() => {
        return memo(() => {
          return !at2().busy;
        })() ? [(() => {
          var _el$19 = _tmpl$136();
          effect2(() => {
            return {
              e: !!p.it.on,
              t: !!at2().hot,
              a: at2().x,
              o: at2().y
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
            var _el$20 = _tmpl$146();
            effect2(() => {
              return {
                e: at2().x,
                t: at2().y
              };
            }, ({ e, t }, _p$) => {
              e !== _p$?.e && setAttribute(_el$20, "cx", e);
              t !== _p$?.t && setAttribute(_el$20, "cy", t);
            });
            return _el$20;
          }
        })] : (() => {
          var _el$21 = _tmpl$155();
          effect2(() => {
            return {
              e: at2().x,
              t: at2().y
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
    const n = () => g.items.length, mainY = () => (n() - 1) * H2 + H2 / 2;
    var _el$22 = _tmpl$165();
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
        e: X0 + lane(n()) * (n() - 1) + 12,
        t: n() * H2,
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
    const items2 = Array.from(e.currentTarget.querySelectorAll(".pr-opt"));
    const at2 = items2.findIndex((o) => o === document.activeElement);
    const to = e.key === "ArrowDown" ? items2[at2 + 1] : e.key === "ArrowUp" && at2 > 0 ? items2[at2 - 1] : void 0;
    if (to) {
      e.preventDefault();
      to.focus();
    }
  }
  low.addEventListener("change", () => {
    if (last && !g.busy) fill(last);
  });
  var Prs = (p) => [(() => {
    var _el$26 = _tmpl$175();
    insert(_el$26, () => {
      return p.spec.description;
    });
    return _el$26;
  })(), (() => {
    var _el$27 = _tmpl$185();
    var _el$28 = _el$27.firstChild;
    var _el$29 = _el$28.firstChild;
    var _el$30 = _el$29.nextSibling;
    var _el$31 = _el$30.nextSibling;
    insert(_el$27, (() => {
      var _c$4 = memo(() => {
        return g.view === "list";
      });
      return () => {
        return _c$4() ? createComponent(Graph, {}) : void 0;
      };
    })(), _el$28);
    _el$28.addEventListener("keydown", onKey);
    insert(_el$28, (() => {
      var _c$5 = memo(() => {
        return g.view === "loading";
      });
      return () => {
        return _c$5() ? createComponent(Note2, { text: "Loading PRs" }) : void 0;
      };
    })(), _el$29);
    insert(_el$28, (() => {
      var _c$6 = memo(() => {
        return g.view === "error";
      });
      return () => {
        return _c$6() ? [createComponent(Note2, {
          text: "Couldn't list PRs",
          get tip() {
            return lastLine(g.error);
          },
          danger: true
        }), (() => {
          var _el$32 = _tmpl$194();
          _el$32.addEventListener("click", () => load());
          insert(_el$32, createComponent(Icon2, { name: "reset" }));
          return _el$32;
        })()] : void 0;
      };
    })(), _el$30);
    insert(_el$28, (() => {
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
              return g.total > g.shown;
            },
            get children() {
              return createComponent(Note2, {
                get text() {
                  return "+" + (g.total - g.shown) + " more";
                },
                get tip() {
                  return "Newest " + g.shown + " shown";
                }
              });
            }
          }),
          createComponent(Show, {
            get when() {
              return !g.total;
            },
            get children() {
              return createComponent(Note2, { text: "No open PRs with green CI" });
            }
          })
        ] : void 0;
      };
    })(), _el$31);
    effect2(() => {
      return {
        e: !!Boolean(g.busy),
        t: g.waiting === void 0 ? void 0 : tf(g.waiting),
        a: g.view === "list" ? X0 + lane(g.items.length) * (g.items.length - 1) + 18 + "px" : void 0
      };
    }, ({ e, t, a }, _p$) => {
      e !== _p$?.e && _el$28.classList.toggle("busy", e);
      t !== _p$?.t && setAttribute(_el$28, "aria-busy", t);
      a !== _p$?.a && setStyleProperty(_el$28, "padding-left", a);
    });
    return _el$27;
  })()];

  // src/settings/controls.tsx
  var _tmpl$111 = /* @__PURE__ */ template(`<button class=toggle role=switch>`);
  var _tmpl$234 = /* @__PURE__ */ template(`<input class=text type=text spellcheck=false>`);
  var _tmpl$324 = /* @__PURE__ */ template(`<div class=combo><button class=combo-btn tabindex=-1></button><div class=combo-list role=listbox>`);
  var _tmpl$421 = /* @__PURE__ */ template(`<span class=combo-empty>No models found`);
  var _tmpl$518 = /* @__PURE__ */ template(`<button class=combo-opt role=option>`);
  var _tmpl$616 = /* @__PURE__ */ template(`<div class=seg role=group>`);
  var _tmpl$715 = /* @__PURE__ */ template(`<button>`);
  var _tmpl$814 = /* @__PURE__ */ template(`<div class=seg-wrap><div></div><div class=preview>`);
  var _tmpl$913 = /* @__PURE__ */ template(`<div>`);
  var _tmpl$1012 = /* @__PURE__ */ template(`<div class=slide role=radiogroup>`);
  var _tmpl$1112 = /* @__PURE__ */ template(`<button role=radio>`);
  var _tmpl$1210 = /* @__PURE__ */ template(`<div><div class="turn-rail on"><div class=turn-dots></div><button class="jump-latest on"></button></div><div class=pv-bars>`);
  var _tmpl$137 = /* @__PURE__ */ template(`<button class=turn-dot>`);
  var _tmpl$147 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$156 = /* @__PURE__ */ template(`<div><div class=chips-add><input type=text spellcheck=false autocomplete=off><button aria-label=Add data-tip=Add></button></div><div class=chips aria-live=polite>`);
  var _tmpl$166 = /* @__PURE__ */ template(`<span class=chips-turn><span></span><!>`);
  var _tmpl$176 = /* @__PURE__ */ template(`<span class=chip><span></span><button>`);
  var _tmpl$186 = /* @__PURE__ */ template(`<i class=mark>`);
  var _tmpl$195 = /* @__PURE__ */ template(`<span class=state>`);
  var _tmpl$204 = /* @__PURE__ */ template(`<p class=why>`);
  var _tmpl$2111 = /* @__PURE__ */ template(`<span class=trust><button class=toggle role=switch>`);
  var _tmpl$2210 = /* @__PURE__ */ template(`<span class=left> min`);
  var _tmpl$235 = /* @__PURE__ */ template(`<div class=sites><div class=seg role=group aria-label="Which projects"></div><!><!>`);
  var _tmpl$244 = /* @__PURE__ */ template(`<p class=sites-no role=alert>`);
  var _tmpl$254 = /* @__PURE__ */ template(`<button class=act>`);
  var _tmpl$264 = /* @__PURE__ */ template(`<div class=acts>`);
  var _tmpl$274 = /* @__PURE__ */ template(`<div class=acts><span class=ver></span><!><!>`);
  var Toggle = (p) => (() => {
    var _el$ = _tmpl$111();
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
    let input2;
    const saved2 = () => p.spec.value == null ? "" : String(p.spec.value);
    const commit = () => {
      const v3 = input2.value.trim();
      if (v3 !== text(p.spec.value)) setValue(p.spec, v3);
    };
    createEffect2(() => [rev(), saved2()], ([, v3]) => {
      if (document.activeElement !== input2) input2.value = v3;
    });
    var _el$2 = _tmpl$234();
    _el$2.addEventListener("keydown", (e) => {
      p.onKey?.(e);
      if (e.defaultPrevented) return;
      if (e.key === "Enter") {
        e.preventDefault();
        commit();
        input2.blur();
      } else if (e.key === "Escape" && input2.value !== saved2()) {
        e.preventDefault();
        input2.value = saved2();
      }
    });
    _el$2.addEventListener("change", commit);
    ref(() => {
      return (el) => {
        input2 = el;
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
    let wrap3, input2, box2;
    const [open3, setOpen4] = createSignal2(false);
    const opts = () => {
      const fixed = p.spec.fixed || [];
      return [...fixed, ...s2.models.filter((m2) => !fixed.includes(m2))];
    };
    const show3 = (on2) => {
      setOpen4(on2);
      flush();
    };
    const items2 = () => Array.from(box2.querySelectorAll(".combo-opt"));
    onSettled(() => {
      const away = (e) => {
        if (!(e.target instanceof Node && wrap3.contains(e.target))) show3(false);
      };
      document.addEventListener("click", away);
      return () => document.removeEventListener("click", away);
    });
    const pick4 = (e, v3) => {
      e.stopPropagation();
      input2.value = v3;
      show3(false);
      if (v3 !== text(p.spec.value)) setValue(p.spec, v3);
    };
    const onListKey = (e) => {
      const all2 = items2(), at2 = all2.findIndex((o) => o === document.activeElement);
      if (e.key === "ArrowDown" && at2 < all2.length - 1) {
        e.preventDefault();
        all2[at2 + 1]?.focus();
      }
      if (e.key === "ArrowUp") {
        e.preventDefault();
        (at2 > 0 ? all2[at2 - 1] : input2)?.focus();
      }
    };
    const esc = (e) => {
      if (e.key === "Escape" && open3()) {
        e.preventDefault();
        show3(false);
        input2.focus();
      }
    };
    var _el$3 = _tmpl$324();
    var _el$4 = _el$3.firstChild;
    var _el$5 = _el$4.nextSibling;
    _el$3.addEventListener("keydown", esc);
    ref(() => {
      return (el) => {
        wrap3 = el;
      };
    }, _el$3);
    insert(_el$3, createComponent(Input, {
      get spec() {
        return p.spec;
      },
      ref: (el) => {
        input2 = el;
      },
      onKey: (e) => {
        if (e.key === "ArrowDown") {
          e.preventDefault();
          show3(true);
          items2()[0]?.focus();
        }
        esc(e);
      }
    }), _el$4);
    _el$4.addEventListener("click", (e) => {
      e.stopPropagation();
      show3(!open3());
    });
    insert(_el$4, createComponent(ComboArrow, {}));
    _el$5.addEventListener("keydown", onListKey);
    ref(() => {
      return (el) => {
        box2 = el;
      };
    }, _el$5);
    insert(_el$5, (() => {
      var _c$ = memo(() => {
        return !!open3();
      });
      return () => {
        return _c$() ? createComponent(For, {
          get each() {
            return opts();
          },
          get fallback() {
            return _tmpl$421();
          },
          children: (v3) => (() => {
            var _el$7 = _tmpl$518();
            _el$7.addEventListener("click", (e) => pick4(e, v3));
            insert(_el$7, v3 || "default");
            effect2(() => !!(v3 === text(p.spec.value)), (_v$, _$p) => {
              _v$ !== _$p && _el$7.classList.toggle("on", _v$);
            });
            return _el$7;
          })()
        }) : void 0;
      };
    })());
    effect2(() => {
      return {
        e: !!open3(),
        t: "Choose " + p.spec.label
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && _el$3.classList.toggle("open", e);
      t !== _p$?.t && setAttribute(_el$4, "aria-label", t);
    });
    return _el$3;
  };
  var Text3 = (p) => memo(() => {
    return memo(() => {
      return p.spec.suggest === "models";
    })() ? createComponent(Combo, { get spec() {
      return p.spec;
    } }) : createComponent(Input, { get spec() {
      return p.spec;
    } });
  });
  var SHORT = {
    "90 days": "90d",
    "30 days": "30d",
    "7 days": "7d"
  };
  var drawn3 = (spec, v3) => spec.preview === "rail" ? "rail-" + v3 : v3 === "forever" ? v3 : "";
  var Segmented = (p) => {
    const tip = (o) => drawn3(p.spec, o.value) || SHORT[o.value] ? [o.value[0]?.toUpperCase() + o.value.slice(1), o.about].filter(Boolean).join(" · ") : o.about || void 0;
    const [hover, setHover] = createSignal2(() => {
      rev();
      return null;
    });
    const look2 = (v3) => {
      setHover(v3);
      flush();
    };
    const now3 = () => hover() ?? text(p.spec.value);
    const Choices = () => (() => {
      var _el$8 = _tmpl$616();
      insert(_el$8, createComponent(For, {
        get each() {
          return p.spec.options;
        },
        keyed: (o) => o.value,
        children: (o) => (() => {
          var _el$9 = _tmpl$715();
          _el$9.addEventListener("click", () => {
            if (p.spec.value !== o().value) {
              setValue(p.spec, o().value);
              look2(null);
            }
          });
          _el$9.addEventListener("mouseleave", () => look2(null));
          _el$9.addEventListener("focus", () => look2(o().value));
          _el$9.addEventListener("mouseenter", () => look2(o().value));
          insert(_el$9, createComponent(Show, {
            get when() {
              return drawn3(p.spec, o().value);
            },
            get fallback() {
              return SHORT[o().value] || o().value;
            },
            children: (name2) => createComponent(Icon2, { get name() {
              return name2();
            } })
          }));
          effect2(() => {
            return {
              e: tf(o().value === p.spec.value),
              t: o().value,
              a: tip(o())
            };
          }, ({ e, t, a }, _p$) => {
            e !== _p$?.e && setAttribute(_el$9, "aria-pressed", e);
            t !== _p$?.t && setAttribute(_el$9, "aria-label", t);
            a !== _p$?.a && setAttribute(_el$9, "data-tip", a);
          });
          return _el$9;
        })()
      }));
      effect2(() => p.spec.label, (_v$, _$p) => {
        _v$ !== _$p && setAttribute(_el$8, "aria-label", _v$);
      });
      return _el$8;
    })();
    return memo(() => {
      return memo(() => {
        return p.spec.preview === "rail";
      })() ? (() => {
        var _el$10 = _tmpl$814();
        var _el$11 = _el$10.firstChild;
        var _el$12 = _el$11.nextSibling;
        insert(_el$11, createComponent(Choices, {}));
        insert(_el$12, createComponent(RailPreview, { get value() {
          return now3();
        } }));
        return _el$10;
      })() : (() => {
        var _el$13 = _tmpl$913();
        insert(_el$13, createComponent(Choices, {}));
        return _el$13;
      })();
    });
  };
  var Slide = (p) => {
    const at2 = () => Math.max(0, (p.spec.options || []).findIndex((o) => o.value === p.spec.value));
    const onKey3 = (e) => {
      const step = {
        ArrowLeft: -1,
        ArrowUp: -1,
        ArrowRight: 1,
        ArrowDown: 1
      }[e.key], next = p.spec.options?.[at2() + (step || 0)];
      if (!step) return;
      e.preventDefault();
      if (!next) return;
      e.currentTarget.querySelectorAll("button")[at2() + step]?.focus();
      setValue(p.spec, next.value);
    };
    var _el$14 = _tmpl$1012();
    _el$14.addEventListener("keydown", onKey3);
    insert(_el$14, createComponent(For, {
      get each() {
        return p.spec.options;
      },
      keyed: (o) => o.value,
      children: (o, i) => (() => {
        var _el$15 = _tmpl$1112();
        _el$15.addEventListener("click", () => {
          if (p.spec.value !== o().value) setValue(p.spec, o().value);
        });
        insert(_el$15, createComponent(Icon2, { get name() {
          return o().value;
        } }));
        effect2(() => {
          return {
            e: tf(i() === at2()),
            t: i() === at2() ? "0" : "-1",
            a: o().about || o().value,
            o: o().about || o().value
          };
        }, ({ e, t, a, o: o2 }, _p$) => {
          e !== _p$?.e && setAttribute(_el$15, "aria-checked", e);
          t !== _p$?.t && setAttribute(_el$15, "tabindex", t);
          a !== _p$?.a && setAttribute(_el$15, "aria-label", a);
          o2 !== _p$?.o && setAttribute(_el$15, "data-tip", o2);
        });
        return _el$15;
      })()
    }));
    effect2(() => {
      return {
        e: p.spec.label,
        t: at2()
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && setAttribute(_el$14, "aria-label", e);
      t !== _p$?.t && setStyleProperty(_el$14, "--at", t);
    });
    return _el$14;
  };
  function RailPreview(p) {
    return createComponent(Show, {
      get when() {
        return p.value || "line";
      },
      keyed: true,
      children: (v3) => {
        const n = v3 === "dots" ? 8 : 7;
        let dots;
        onSettled(() => {
          shapeMarks(dots.children);
        });
        var _el$16 = _tmpl$1210();
        var _el$17 = _el$16.firstChild;
        var _el$18 = _el$17.firstChild;
        var _el$19 = _el$18.nextSibling;
        var _el$20 = _el$17.nextSibling;
        ref(() => {
          return (el) => {
            dots = el;
          };
        }, _el$18);
        insert(_el$18, createComponent(For, {
          get each() {
            return [...Array(n).keys()];
          },
          children: (i) => (() => {
            var _el$21 = _tmpl$137();
            _el$21.classList.toggle("active", !!(i === n - 3));
            return _el$21;
          })()
        }));
        insert(_el$19, createComponent(LineIcon, {
          d: DOWN,
          w: 1.4
        }));
        insert(_el$20, createComponent(For, {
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
            var _el$22 = _tmpl$147();
            effect2(() => {
              return {
                e: b.w + "%",
                t: b.right ? "auto" : void 0
              };
            }, ({ e, t }, _p$) => {
              e !== _p$?.e && setStyleProperty(_el$22, "width", e);
              t !== _p$?.t && setStyleProperty(_el$22, "margin-left", t);
            });
            return _el$22;
          })()
        }));
        effect2(() => "pv rail-" + v3, (_v$, _$p) => {
          className(_el$16, _v$, _$p);
        });
        return _el$16;
      }
    });
  }
  var low2 = matchMedia("(max-height: 519px)");
  var LINES = () => low2.matches ? 2 : 4;
  var LINE = 28;
  var ChipBox = (p) => {
    let input2, box2;
    const items2 = () => p.items.map((x) => x.text);
    const [pages, setPages] = createSignal2([]);
    const [turned, setTurned] = createSignal2(() => {
      visits();
      p.turned;
      return 0;
    });
    const last2 = () => Math.max(0, ...pages()), page2 = () => Math.min(turned(), last2());
    const measure = () => {
      const tops = Array.from(box2.querySelectorAll(".chip"), (c) => c.offsetTop), lines = [...new Set(tops)];
      setPages(tops.map((y) => Math.floor(lines.indexOf(y) / LINES())));
    };
    const turnTo = (at2) => {
      measure();
      flush();
      setTurned(pages()[at2] ?? 0);
      flush();
    };
    createEffect2(() => items2().join("\n"), measure);
    onSettled(() => {
      const size = new ResizeObserver(measure);
      size.observe(box2);
      return () => size.disconnect();
    });
    const range = () => `${pages().indexOf(page2()) + 1}–${pages().lastIndexOf(page2()) + 1} of ${pages().length}`;
    const Arrow = (q) => (() => {
      var _el$23 = _tmpl$715();
      _el$23.addEventListener("click", () => {
        setTurned(Math.min(last2(), Math.max(0, page2() + q.by)));
        flush();
      });
      insert(_el$23, createComponent(Turn, { get back() {
        return q.by < 0;
      } }));
      effect2(() => {
        return {
          e: q.label,
          t: tf(page2() + q.by < 0 || page2() + q.by > last2())
        };
      }, ({ e, t }, _p$) => {
        e !== _p$?.e && setAttribute(_el$23, "aria-label", e);
        t !== _p$?.t && setAttribute(_el$23, "aria-disabled", t);
      });
      return _el$23;
    })();
    const add3 = () => {
      const have = items2(), fresh3 = [];
      for (const raw of input2.value.split(/[\n,]/)) {
        const c = raw.trim().replace(/\s+/g, " ");
        if (!c) continue;
        const el = box2.children[have.indexOf(c)];
        if (el) turnTo(have.indexOf(c));
        if (el) {
          el.classList.add("flash");
          el.scrollIntoView({ block: "nearest" });
          setTimeout(() => el.classList.remove("flash"), 700);
        } else if (!fresh3.includes(c)) fresh3.push(c);
      }
      input2.focus();
      if (!fresh3.length || p.add(fresh3)) input2.value = "";
      if (fresh3.length && items2().length > have.length) turnTo(items2().length - 1);
    };
    const remove = (at2) => {
      const gone = box2.children[at2];
      p.remove(at2);
      const left3 = [...box2.querySelectorAll(".chip:not(.away) button")].filter((b) => b.parentElement !== gone);
      (left3[Math.max(0, at2 - pages().indexOf(page2()) - 1)] || input2).focus();
    };
    var _el$24 = _tmpl$156();
    var _el$25 = _el$24.firstChild;
    var _el$26 = _el$25.firstChild;
    var _el$27 = _el$26.nextSibling;
    var _el$28 = _el$25.nextSibling;
    insert(_el$24, (() => {
      var _c$2 = memo(() => {
        return last2() > 0;
      });
      return () => {
        return _c$2() ? (() => {
          var _el$29 = _tmpl$166();
          var _el$30 = _el$29.firstChild;
          var _el$31 = _el$30.nextSibling;
          insert(_el$29, createComponent(Arrow, {
            by: -1,
            get label() {
              return p.what + " before";
            }
          }), _el$30);
          insert(_el$30, range);
          insert(_el$29, createComponent(Arrow, {
            by: 1,
            get label() {
              return "More " + p.what.toLowerCase();
            }
          }), _el$31);
          return _el$29;
        })() : void 0;
      };
    })(), _el$25);
    _el$26.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        add3();
      } else if (e.key === "Escape" && input2.value) {
        e.preventDefault();
        input2.value = "";
      }
    });
    ref(() => {
      return (el) => {
        input2 = el;
        p.ref?.(el);
      };
    }, _el$26);
    _el$27.addEventListener("click", add3);
    insert(_el$27, createComponent(Icon2, { name: "plus" }));
    ref(() => {
      return (el) => {
        box2 = el;
      };
    }, _el$28);
    insert(_el$28, createComponent(For, {
      get each() {
        return items2();
      },
      children: (name2, i) => (() => {
        var _el$32 = _tmpl$176();
        var _el$33 = _el$32.firstChild;
        var _el$34 = _el$33.nextSibling;
        insert(_el$32, createComponent(Show, {
          get when() {
            return p.items[i()]?.mark;
          },
          children: (m2) => (() => {
            var _el$35 = _tmpl$186();
            insert(_el$35, createComponent(Icon2, { get name() {
              return m2();
            } }));
            return _el$35;
          })()
        }), _el$33);
        insert(_el$33, name2);
        _el$34.addEventListener("click", () => remove(i()));
        setAttribute(_el$34, "data-tip", "Remove " + name2);
        setAttribute(_el$34, "aria-label", "Remove " + name2);
        insert(_el$34, createComponent(XIcon, {}));
        effect2(() => {
          return {
            e: !!(pages()[i()] !== page2()),
            t: p.items[i()]?.tip || name2
          };
        }, ({ e, t }, _p$) => {
          e !== _p$?.e && _el$32.classList.toggle("away", e);
          t !== _p$?.t && setAttribute(_el$32, "data-tip", t);
        });
        return _el$32;
      })()
    }));
    effect2(() => {
      return {
        e: !!Boolean(p.off),
        t: p.off || void 0,
        a: Boolean(p.off),
        o: p.placeholder || "",
        i: "Add to " + p.label,
        n: Boolean(p.off),
        s: page2() * -LINES() * LINE + "px"
      };
    }, ({ e, t, a, o, i, n, s: s3 }, _p$) => {
      e !== _p$?.e && _el$25.classList.toggle("off", e);
      t !== _p$?.t && setAttribute(_el$25, "data-tip", t);
      a !== _p$?.a && setAttribute(_el$26, "disabled", a);
      o !== _p$?.o && setAttribute(_el$26, "placeholder", o);
      i !== _p$?.i && setAttribute(_el$26, "aria-label", i);
      n !== _p$?.n && setAttribute(_el$27, "disabled", n);
      s3 !== _p$?.s && setStyleProperty(_el$28, "--up", s3);
    });
    return _el$24;
  };
  var Chips = (p) => createComponent(ChipBox, {
    get items() {
      return list2(p.spec.value).map((text2) => ({ text: text2 }));
    },
    what: "Commands",
    get label() {
      return p.spec.label;
    },
    get placeholder() {
      return p.spec.placeholder;
    },
    add: (names3) => {
      setValue(p.spec, [...list2(p.spec.value), ...names3]);
      return true;
    },
    remove: (at2) => setValue(p.spec, list2(p.spec.value).filter((_, i) => i !== at2))
  });
  var State = (p) => {
    const why = () => sitesOf(p.spec)?.sandbox;
    return [(() => {
      var _el$36 = _tmpl$195();
      insert(_el$36, (() => {
        var _c$3 = memo(() => {
          return why() === void 0;
        });
        return () => {
          return _c$3() ? "…" : why() ? "Off" : "On";
        };
      })());
      effect2(() => !!Boolean(why()), (_v$, _$p) => {
        _v$ !== _$p && _el$36.classList.toggle("off", _v$);
      });
      return _el$36;
    })(), (() => {
      var _el$37 = _tmpl$204();
      insert(_el$37, why);
      return _el$37;
    })()];
  };
  var [minutes, setMinutes] = createSignal2(0);
  var end2 = 0;
  var seen = "";
  var tick;
  var count = () => {
    clearTimeout(tick);
    const left3 = Math.max(0, end2 - Date.now());
    setMinutes(Math.ceil(left3 / 6e4));
    if (left3) tick = window.setTimeout(() => {
      count();
      flush();
    }, left3 % 6e4 + 50);
  };
  var Trust = (p) => {
    let asked2 = 0;
    createEffect2(() => {
      const now3 = sitesOf(p.spec);
      return [now3?.open || 0, now3?.id];
    }, ([open3, id]) => {
      const news = `${id} ${open3}`;
      if (news !== seen) {
        seen = news;
        end2 = Date.now() + open3 * 1e3;
      }
      count();
    });
    var _el$38 = _tmpl$2111();
    var _el$39 = _el$38.firstChild;
    insert(_el$38, (() => {
      var _c$4 = memo(() => {
        return !!minutes();
      });
      return () => {
        return _c$4() ? (() => {
          var _el$40 = _tmpl$2210();
          var _el$41 = _el$40.firstChild;
          insert(_el$40, minutes, _el$41);
          return _el$40;
        })() : void 0;
      };
    })(), _el$39);
    _el$39.addEventListener("click", () => send({
      type: "sites",
      act: "allow",
      on: !minutes(),
      id: "allow" + ++asked2
    }));
    effect2(() => {
      return {
        e: p.spec.label,
        t: tf(minutes() > 0)
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && setAttribute(_el$39, "aria-label", e);
      t !== _p$?.t && setAttribute(_el$39, "aria-checked", t);
    });
    return _el$38;
  };
  var TrustedSites = (p) => {
    let input2;
    const all2 = () => sitesOf(p.spec);
    const [where, setWhere] = createSignal2("project");
    const [error, setError2] = createSignal2("");
    let asked2 = 0, typed2;
    createEffect2(all2, (now3) => {
      if (typed2 === void 0 || now3?.id !== String(asked2)) return;
      const [first2, ...more2] = now3.refused;
      setError2(first2 ? `${first2.site}: ${first2.why}${more2.length ? `, and ${more2.length} more` : ""}` : "");
      if (typed2 && input2?.value === typed2) input2.value = now3.refused.map((x) => x.site).join(", ");
      typed2 = void 0;
    });
    const change2 = (act2, names3) => {
      typed2 = act2 === "add" ? input2?.value || "" : "";
      send({
        type: "sites",
        act: act2,
        names: names3,
        every: where() === "every",
        id: String(++asked2)
      });
    };
    var _el$42 = _tmpl$235();
    var _el$43 = _el$42.firstChild;
    var _el$44 = _el$43.nextSibling;
    var _el$45 = _el$44.nextSibling;
    insert(_el$43, createComponent(For, {
      each: ["project", "every"],
      children: (w2) => (() => {
        var _el$46 = _tmpl$715();
        _el$46.addEventListener("click", () => {
          setWhere(w2);
          setError2("");
          flush();
        });
        insert(_el$46, () => {
          return (w2 === "project" ? "This project " : "Every project ") + (all2()?.[w2].length ?? "");
        });
        effect2(() => tf(where() === w2), (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$46, "aria-pressed", _v$);
        });
        return _el$46;
      })()
    }));
    insert(_el$42, createComponent(ChipBox, {
      get items() {
        return (all2()?.[where()] || []).map((x) => ({
          text: x.site,
          ...x.remote ? {
            tip: "This project's git remote",
            mark: "build"
          } : {}
        }));
      },
      what: "Sites",
      get label() {
        return p.spec.label;
      },
      get placeholder() {
        return p.spec.placeholder;
      },
      get off() {
        return minutes() ? "" : "Allow trusting new sites first";
      },
      get turned() {
        return where();
      },
      ref: (el) => {
        input2 = el;
        el.addEventListener("input", () => {
          setError2("");
          flush();
        });
      },
      add: (names3) => {
        change2("add", names3);
        return false;
      },
      remove: (at2) => change2("remove", [all2()?.[where()][at2]?.site || ""])
    }), _el$44);
    insert(_el$42, (() => {
      var _c$5 = memo(() => {
        return !!error();
      });
      return () => {
        return _c$5() ? (() => {
          var _el$47 = _tmpl$244();
          insert(_el$47, error);
          return _el$47;
        })() : void 0;
      };
    })(), _el$45);
    return _el$42;
  };
  function ActBtn(p) {
    const [asks, setAsks] = createSignal2(false);
    let timer2, since3 = 0;
    const arm = (on2) => {
      clearTimeout(timer2);
      setAsks(on2);
      flush();
    }, careful = () => p.danger || p.twice;
    var _el$48 = _tmpl$254();
    _el$48.addEventListener("click", () => {
      if (careful() && !asks()) {
        arm(true);
        since3 = performance.now();
        timer2 = window.setTimeout(() => arm(false), 3e3);
        return;
      }
      if (asks() && performance.now() - since3 < 300) return;
      if (asks()) arm(false);
      p.onGo();
    });
    _el$48.addEventListener("keydown", (e) => {
      if (e.repeat && careful()) e.preventDefault();
    });
    insert(_el$48, createComponent(Icon2, { get name() {
      return p.icon;
    } }));
    effect2(() => {
      return {
        e: !!Boolean(p.danger),
        t: !!asks(),
        a: p.disabled,
        o: p.hidden,
        i: asks() ? "Press again: " + p.tip : p.tip,
        n: asks() ? "Press again" : p.tip
      };
    }, ({ e, t, a, o, i, n }, _p$) => {
      e !== _p$?.e && _el$48.classList.toggle("danger", e);
      t !== _p$?.t && _el$48.classList.toggle("armed", t);
      a !== _p$?.a && setAttribute(_el$48, "disabled", a);
      o !== _p$?.o && setAttribute(_el$48, "hidden", o);
      i !== _p$?.i && setAttribute(_el$48, "aria-label", i);
      n !== _p$?.n && setAttribute(_el$48, "data-tip", n);
    });
    return _el$48;
  }
  var act = (action2) => () => send({
    type: "action",
    action: action2
  });
  var verb = ({ button = "Open", label }) => label.startsWith(button) ? label : `${button} ${label[0]?.toLowerCase()}${label.slice(1)}`;
  var Action = (p) => (() => {
    var _el$49 = _tmpl$264();
    insert(_el$49, createComponent(ActBtn, {
      get tip() {
        return verb(p.spec);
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
    return _el$49;
  })();
  var Service = (p) => (() => {
    var _el$50 = _tmpl$264();
    insert(_el$50, (() => {
      var _c$6 = memo(() => {
        return !!p.spec.ollama?.running;
      });
      return () => {
        return _c$6() ? createComponent(ActBtn, {
          tip: "Stop",
          icon: "stop",
          danger: true,
          get onGo() {
            return act("stop");
          }
        }) : createComponent(ActBtn, {
          tip: "Start",
          icon: "play",
          get onGo() {
            return act("start");
          }
        });
      };
    })());
    return _el$50;
  })();
  var Unload = (p) => {
    const loaded = () => p.spec.ollama?.loaded || [];
    const off = () => Boolean(p.spec.ollama?.known) && !loaded().length;
    var _el$51 = _tmpl$264();
    insert(_el$51, createComponent(ActBtn, {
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
        })() ? "The GPU is free" : "Unload " + (loaded().join(", ") || "the model");
      }
    }));
    return _el$51;
  };
  var Version = (p) => {
    const differs = () => Boolean(p.spec.agentVersion && p.spec.agentVersion !== p.spec.value);
    var _el$52 = _tmpl$274();
    var _el$53 = _el$52.firstChild;
    var _el$54 = _el$53.nextSibling;
    var _el$55 = _el$54.nextSibling;
    insert(_el$53, (() => {
      var _c$7 = memo(() => {
        return !!differs();
      });
      return () => {
        return _c$7() ? `ext ${text(p.spec.value)} · agent ${p.spec.agentVersion}` : text(p.spec.value);
      };
    })());
    insert(_el$52, createComponent(ActBtn, {
      get tip() {
        return "Go back to " + text(p.spec.back);
      },
      icon: "undo",
      twice: true,
      get hidden() {
        return !p.spec.back;
      },
      get onGo() {
        return act("update_back");
      }
    }), _el$54);
    insert(_el$52, createComponent(ActBtn, {
      tip: "Update",
      icon: "download",
      get hidden() {
        return !differs();
      },
      get onGo() {
        return act("update");
      }
    }), _el$55);
    effect2(() => !!differs(), (_v$, _$p) => {
      _v$ !== _$p && _el$53.classList.toggle("off", _v$);
    });
    return _el$52;
  };
  var CONTROLS = {
    toggle: Toggle,
    text: Text3,
    segmented: Segmented,
    slide: Slide,
    chips: Chips,
    state: State,
    trust: Trust,
    sites: TrustedSites,
    action: Action,
    version: Version,
    service: Service,
    unload: Unload,
    prs: Prs
  };

  // src/settings/page.tsx
  var _tmpl$120 = /* @__PURE__ */ template(`<div class=meta><!><!>`);
  var _tmpl$236 = /* @__PURE__ */ template(`<button class="mini-ico ws"data-tip="Set for this workspace · clear"aria-label="Set for this workspace. Clear the workspace value">`);
  var _tmpl$325 = /* @__PURE__ */ template(`<button class=mini-ico data-tip="Changed · reset to default"aria-label="Reset to default">`);
  var _tmpl$424 = /* @__PURE__ */ template(`<span class=reload-note>Applies after a reload<button class=mini>Reload window`);
  var _tmpl$519 = /* @__PURE__ */ template(`<div class=row><div><div class=label><span></span></div><!><!>`);
  var _tmpl$617 = /* @__PURE__ */ template(`<div class="row graph-row">`);
  var _tmpl$716 = /* @__PURE__ */ template(`<p class=desc>`);
  var _tmpl$815 = /* @__PURE__ */ template(`<div class=card><h2><!><!></h2><!><!>`);
  var _tmpl$914 = /* @__PURE__ */ template(`<span class=pr-btns><!><!>`);
  var _tmpl$1013 = /* @__PURE__ */ template(`<p class=about>In Hands-off, curl and wget ask before sending to a new site.`);
  var _tmpl$1113 = /* @__PURE__ */ template(`<div class="seg parts"role=group>`);
  var _tmpl$1211 = /* @__PURE__ */ template(`<button>`);
  var _tmpl$138 = /* @__PURE__ */ template(`<section class=section role=tabpanel><!><!>`);
  var _tmpl$148 = /* @__PURE__ */ template(`<button class=tab role=tab><span>`);
  var _tmpl$157 = /* @__PURE__ */ template(`<button class=bar-btn><span>`);
  var PR_ROW = "action:try_pr";
  var root;
  var piece = (id) => {
    const el = root.querySelector("#" + id);
    if (!el) throw new Error("no #" + id);
    return el;
  };
  var Meta = (p) => (() => {
    var _el$ = _tmpl$120();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.nextSibling;
    insert(_el$, (() => {
      var _c$ = memo(() => {
        return !!p.spec.workspaceSet;
      });
      return () => {
        return _c$() ? (() => {
          var _el$4 = _tmpl$236();
          _el$4.addEventListener("click", () => send({
            type: "reset",
            key: p.spec.key,
            scope: "workspace"
          }));
          insert(_el$4, createComponent(Icon2, { name: "workspace" }));
          return _el$4;
        })() : createComponent(Show, {
          get when() {
            return s2.changed[p.spec.key];
          },
          get children() {
            var _el$5 = _tmpl$325();
            _el$5.addEventListener("click", () => send({
              type: "reset",
              key: p.spec.key,
              scope: "user"
            }));
            insert(_el$5, createComponent(Icon2, { name: "reset" }));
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
          var _el$6 = _tmpl$424();
          var _el$7 = _el$6.firstChild;
          var _el$8 = _el$7.nextSibling;
          _el$8.addEventListener("click", () => send({ type: "reload_window" }));
          effect2(() => !!Boolean(s2.needsReload[p.spec.key]), (_v$, _$p) => {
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
  function Row5(p) {
    const is3 = (...kinds) => kinds.includes(p.spec.control);
    const wide = () => is3("chips", "segmented", "sites");
    const live = () => is3("service", "version");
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
        return !is3("prs");
      })() ? (() => {
        var _el$9 = _tmpl$519();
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
            return !!(is3("service") || live() && status(p.spec));
          });
          return () => {
            return _c$3() ? (() => {
              var _el$16 = _tmpl$716();
              insert(_el$16, () => {
                return status(p.spec);
              });
              effect2(() => status(p.spec) || void 0, (_v$, _$p) => {
                _v$ !== _$p && setAttribute(_el$16, "data-tip", _v$);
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
        var _el$15 = _tmpl$617();
        insert(_el$15, createComponent(Control, {}));
        effect2(() => "set-" + p.spec.key, (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$15, "id", _v$);
        });
        return _el$15;
      })();
    });
  }
  var grows = (key) => [
    "chips",
    "sites",
    "prs"
  ].includes(s2.rows[key]?.control || "");
  var keysOf2 = (c) => [...c.keys.filter((k) => !grows(k)), ...c.keys.filter(grows)];
  var cardsOf = (sec) => [...sec.cards.filter((c) => !c.keys.some(grows)), ...sec.cards.filter((c) => c.keys.some(grows))];
  var noBox = () => sitesOf(s2.rows["info:sandbox"])?.sandbox;
  var CardBox = (p) => (() => {
    var _el$17 = _tmpl$815();
    var _el$18 = _el$17.firstChild;
    var _el$19 = _el$18.firstChild;
    var _el$20 = _el$19.nextSibling;
    var _el$21 = _el$18.nextSibling;
    var _el$22 = _el$21.nextSibling;
    insert(_el$18, () => {
      return p.card.name;
    }, _el$19);
    insert(_el$18, (() => {
      var _c$6 = memo(() => {
        return !!p.card.graph;
      });
      return () => {
        return _c$6() ? (() => {
          var _el$23 = _tmpl$914();
          var _el$24 = _el$23.firstChild;
          var _el$25 = _el$24.nextSibling;
          insert(_el$23, createComponent(Refresh, {}), _el$24);
          insert(_el$23, createComponent(Stop, {}), _el$25);
          return _el$23;
        })() : void 0;
      };
    })(), _el$20);
    insert(_el$17, (() => {
      var _c$7 = memo(() => {
        return !!p.card.keys.includes("info:sandbox");
      });
      return () => {
        return _c$7() ? (() => {
          var _el$26 = _tmpl$1013();
          var _el$27 = _el$26.firstChild;
          insert(_el$26, (() => {
            var _c$8 = memo(() => {
              return noBox() === void 0;
            });
            return () => {
              return _c$8() ? "" : noBox() ? "Commands can see all your files here. " : "Hides your other folders and apps from commands. ";
            };
          })(), _el$27);
          return _el$26;
        })() : void 0;
      };
    })(), _el$21);
    insert(_el$17, createComponent(For, {
      get each() {
        return keysOf2(p.card);
      },
      children: (key) => createComponent(Show, {
        get when() {
          return s2.rows[key];
        },
        children: (spec) => createComponent(Row5, { get spec() {
          return spec();
        } })
      })
    }), _el$22);
    effect2(() => !!p.card.graph, (_v$, _$p) => {
      _v$ !== _$p && _el$17.classList.toggle("graph-card", _v$);
    });
    return _el$17;
  })();
  var [part3, setPart] = createSignal2("");
  var partOf = (key) => s2.rows[key || ""]?.part || "";
  var partsOf = (sec) => [...new Set(sec.cards.map((c) => partOf(c.keys[0])))];
  var now2 = (sec) => partsOf(sec).includes(part3()) ? part3() : partsOf(sec)[0];
  var showPart = (name2) => {
    setPart(name2);
    flush();
    host.saveTab(s2.tab + "/" + name2);
    listPrs();
  };
  var FIRST = {
    "sec-security": "Access",
    "sec-build": "mentat"
  };
  function listPrs() {
    const sec = layout().find((x) => x.id === s2.tab);
    if (sec && sectionOf(PR_ROW) === sec.id && now2(sec) === partOf(PR_ROW)) shown3();
  }
  var Parts = (p) => (() => {
    var _el$28 = _tmpl$1113();
    insert(_el$28, createComponent(For, {
      get each() {
        return partsOf(p.sec);
      },
      children: (n) => (() => {
        var _el$29 = _tmpl$1211();
        _el$29.addEventListener("click", () => showPart(n));
        insert(_el$29, () => {
          return n || FIRST[p.sec.id];
        });
        effect2(() => tf(now2(p.sec) === n), (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$29, "aria-pressed", _v$);
        });
        return _el$29;
      })()
    }));
    effect2(() => "Parts of " + p.sec.title, (_v$, _$p) => {
      _v$ !== _$p && setAttribute(_el$28, "aria-label", _v$);
    });
    return _el$28;
  })();
  var shown4 = (sec) => partsOf(sec).length > 1 ? cardsOf(sec).filter((c) => partOf(c.keys[0]) === now2(sec)) : cardsOf(sec);
  var Sections = () => createComponent(For, {
    get each() {
      return layout();
    },
    children: (sec) => (() => {
      var _el$30 = _tmpl$138();
      var _el$31 = _el$30.firstChild;
      var _el$32 = _el$31.nextSibling;
      insert(_el$30, (() => {
        var _c$9 = memo(() => {
          return partsOf(sec).length > 1;
        });
        return () => {
          return _c$9() ? createComponent(Parts, { sec }) : void 0;
        };
      })(), _el$31);
      insert(_el$30, createComponent(For, {
        get each() {
          return shown4(sec);
        },
        children: (card2) => createComponent(CardBox, { card: card2 })
      }), _el$32);
      effect2(() => {
        return {
          e: sec.id,
          t: String(sec.cards.length),
          a: s2.tab !== sec.id
        };
      }, ({ e, t, a }, _p$) => {
        e !== _p$?.e && setAttribute(_el$30, "id", e);
        t !== _p$?.t && setAttribute(_el$30, "data-cards", t);
        a !== _p$?.a && setAttribute(_el$30, "hidden", a);
      });
      return _el$30;
    })()
  });
  var Tabs2 = () => createComponent(For, {
    get each() {
      return layout();
    },
    children: (sec) => (() => {
      var _el$33 = _tmpl$148();
      var _el$34 = _el$33.firstChild;
      _el$33.addEventListener("click", () => showTab(sec.id));
      insert(_el$33, createComponent(Icon2, { get name() {
        return sec.id.slice(4);
      } }), _el$34);
      insert(_el$34, () => {
        return sec.title;
      });
      effect2(() => {
        return {
          e: sec.id,
          t: sec.title,
          a: tf(s2.tab === sec.id),
          o: s2.tab === sec.id ? "0" : "-1"
        };
      }, ({ e, t, a, o }, _p$) => {
        e !== _p$?.e && setAttribute(_el$33, "data-sec", e);
        t !== _p$?.t && setAttribute(_el$33, "aria-label", t);
        a !== _p$?.a && setAttribute(_el$33, "aria-selected", a);
        o !== _p$?.o && setAttribute(_el$33, "tabindex", o);
      });
      return _el$33;
    })()
  });
  var BarBtn = (p) => (() => {
    var _el$35 = _tmpl$157();
    var _el$36 = _el$35.firstChild;
    _el$35.addEventListener("click", () => p.onGo());
    insert(_el$35, createComponent(Icon2, { get name() {
      return p.icon;
    } }), _el$36);
    insert(_el$36, () => {
      return p.name;
    });
    effect2(() => {
      return {
        e: p.id,
        t: p.tip,
        a: p.tip
      };
    }, ({ e, t, a }, _p$) => {
      e !== _p$?.e && setAttribute(_el$35, "id", e);
      t !== _p$?.t && setAttribute(_el$35, "data-tip", t);
      a !== _p$?.a && setAttribute(_el$35, "aria-label", a);
    });
    return _el$35;
  })();
  var BarEnd = () => memo(() => {
    return memo(() => {
      return !!layout().length;
    })() ? createComponent(BarBtn, {
      id: "navUpdate",
      icon: "download",
      name: "Update",
      tip: "Update mentat",
      onGo: () => send({
        type: "action",
        action: "update"
      })
    }) : void 0;
  });
  function showTab(want) {
    const [tab2, sub2] = want.replace("sec-access", "sec-security").split("/");
    const id = layout().find((sec) => sec.id === tab2)?.id || "sec-agent";
    if (sub2 !== void 0) setPart(sub2);
    set3((d) => {
      d.tab = id;
    });
    flush();
    piece("setTitle").textContent = layout().find((sec) => sec.id === id)?.title || "";
    host.saveTab(id + "/" + part3());
    listPrs();
  }
  var sectionOf = (key) => layout().find((sec) => sec.cards.some((c) => c.keys.includes(key)))?.id;
  function onTabKey(e) {
    const step = ["ArrowRight", "ArrowDown"].includes(e.key) ? 1 : ["ArrowLeft", "ArrowUp"].includes(e.key) ? -1 : 0, all2 = layout();
    if (!step || !all2.length) return;
    e.preventDefault();
    const to = all2[(all2.findIndex((sec) => sec.id === s2.tab) + step + all2.length) % all2.length];
    if (!to) return;
    showTab(to.id);
    root.querySelector(`#secNav [data-sec="${to.id}"]`)?.focus();
  }
  var statusTimer;
  function flashStatus(t) {
    const el = piece("status");
    el.textContent = t;
    el.classList.add("on");
    clearTimeout(statusTimer);
    statusTimer = window.setTimeout(() => el.classList.remove("on"), 1600);
  }
  function focusRow(want) {
    const key = s2.rows[want] ? want : Object.keys(s2.rows).find((k) => k.startsWith(want + ".")) ?? want, tab2 = sectionOf(key);
    if (!tab2) return;
    showTab(partsOf(layout().find((sec) => sec.id === tab2)).length > 1 ? tab2 + "/" + partOf(key) : tab2);
    const el = document.getElementById("set-" + key);
    if (!el) return;
    el.classList.add("flash");
    setTimeout(() => el.classList.remove("flash"), 900);
    if (key === PR_ROW) return;
    (el.querySelector("input") || el.querySelector(".toggle, .seg button"))?.focus();
  }
  function onHost(m2) {
    switch (m2.type) {
      case "state":
        if (applyState(m2)) showTab(host.savedTab() || "sec-agent");
        break;
      case "models":
        set3((d) => {
          d.models = m2.models || [];
        });
        flush();
        break;
      case "saved":
        flashStatus("Saved");
        break;
      case "prs":
        if (sectionOf(PR_ROW)) fill(m2);
        break;
      case "pr_done":
        if (sectionOf(PR_ROW)) done(m2);
        break;
      case "focus":
        focusRow(m2.key);
        break;
    }
  }
  function visit() {
    setVisits((n) => n + 1);
    flush();
    listPrs();
  }
  function mount(into, h) {
    root = into;
    connect(h);
    render(() => createComponent(Tabs2, {}), piece("secNav"));
    render(() => createComponent(Sections, {}), piece("sections"));
    render(() => createComponent(BarEnd, {}), piece("barEnd"));
    piece("secNav").addEventListener("keydown", onTabKey);
    return onHost;
  }

  // src/panel/views/Settings.tsx
  var body = document.body.classList;
  var page = byId("settingsPage");
  var back = byId("setBack");
  var needs = byId("setNeeds");
  var tell;
  var fresh2 = false;
  var row = "";
  var settingsOpen = () => body.contains("set-open");
  function behind() {
    for (const el of document.body.children) if (el instanceof HTMLElement && el !== page && el.id !== "mTip") el.inert = settingsOpen();
  }
  function land2() {
    if (document.activeElement !== back) page.classList.add("quiet");
    (page.querySelector('.tab[aria-selected="true"]') || back).focus();
  }
  var names2 = matchMedia("(max-width: 559px)");
  function turn() {
    byId("secNav").setAttribute("aria-orientation", names2.matches ? "horizontal" : "vertical");
    if (settingsOpen() && !page.contains(document.activeElement)) land2();
  }
  function openSettings(key = "") {
    row = key;
    tell ||= mount(page, {
      post: (msg) => {
        if (msg.type === "action" && msg.action === "init") closeSettings();
        post({
          type: "settings",
          msg
        });
      },
      savedTab: () => saved().settingsTab,
      saveTab: (settingsTab) => save({ settingsTab })
    });
    hidePop();
    byId("lightbox").classList.remove("open");
    body.add("set-open");
    fresh2 = true;
    behind();
    sideSync();
    visit();
    post({
      type: "settings",
      msg: { type: "ready" }
    });
    land2();
  }
  function closeSettings() {
    if (!settingsOpen()) return;
    body.remove("set-open");
    behind();
    sideSync();
    input.focus();
  }
  function onSettings(m2) {
    tell?.(m2);
    if (m2.type !== "state") return;
    if (fresh2 && document.activeElement === back) land2();
    fresh2 = false;
    if (!row) return;
    tell?.({
      type: "focus",
      key: row
    });
    row = "";
  }
  function mountSettings() {
    turn();
    names2.addEventListener("change", turn);
    watch(() => waiting() > 0, (on2) => {
      needs.hidden = !on2;
    });
    back.onclick = needs.onclick = closeSettings;
    page.addEventListener("mousedown", (e) => {
      if (e.target === page) {
        e.preventDefault();
        closeSettings();
      }
    });
    page.addEventListener("keydown", (e) => {
      page.classList.remove("quiet");
      if (e.key !== "Escape") return;
      e.stopPropagation();
      if (!e.defaultPrevented) closeSettings();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape" || !settingsOpen() || e.target instanceof Node && page.contains(e.target)) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      closeSettings();
    }, true);
  }

  // src/panel/views/Side.ts
  var NARROW = 600;
  var RIGHT2 = ["wv-open", "ov-open", "cx-open", "fv-open"];
  var body2 = document.body.classList;
  var [faded, setFaded] = createSignal2(false);
  var [chats2, setChats] = createSignal2(null);
  var rightHas = () => RIGHT2.some((c) => body2.contains(c));
  function showRight(page2) {
    body2.remove("fv-open");
    body2.add(page2);
  }
  var escFor = (id, e) => window.innerWidth < NARROW || e.target instanceof Node && byId(id).contains(e.target) || e.target === document.body || e.target === document;
  function sideSync() {
    setFaded(settingsOpen());
    body2.toggle("side-open", rightHas());
    byId("ovBtn").classList.toggle("open", tabsOpen());
    chat.syncSoon();
  }
  function listChats() {
    const first2 = all("user")[0];
    const now3 = s.incognito || !first2 ? null : s.chatNow || { ts: Date.now() / 1e3, title: first2.said.replace(/\s+/g, " ").trim().slice(0, 80) };
    const last2 = !s.incognito && !first2 && s.chatNow ? [{ id: "", title: s.chatNow.title, ts: s.chatNow.ts, on: s.log.length > 0 }] : [];
    const day = /* @__PURE__ */ new Date();
    day.setHours(0, 0, 0, 0);
    const today = day.getTime() / 1e3;
    day.setDate(day.getDate() - 1);
    const yesterday = day.getTime() / 1e3;
    const group2 = (t) => t >= today ? "Today" : t >= yesterday ? "Yesterday" : "Earlier";
    const rows = [...now3 ? [{ id: "", title: now3.title, ts: now3.ts, on: true }] : last2, ...s.pastChats.map((x) => ({ id: x.id, title: x.title, ts: x.ts, on: false }))].sort((a, b) => b.ts - a.ts);
    let shown7 = "";
    setChats(rows.map((x) => {
      const g2 = group2(x.ts), head = g2 === shown7 ? "" : g2;
      shown7 = g2;
      return { id: x.id, title: x.title || "Untitled chat", on: x.on, head };
    }));
    flush();
  }
  function onSessions(ev) {
    put2((x) => {
      x.pastChats = ev.sessions ?? [];
      x.chatNow = ev.current ?? null;
    });
    listChats();
  }
  function turnChats(on2) {
    if (on2) put2((x) => {
      if (x.chatNow) x.chatNow.ts = Date.now() / 1e3;
    });
    if (on2) listChats();
    else if (!isDetails) askChats();
  }
  var askChats = () => post({ type: "list_sessions" });
  var free = () => document.activeElement === document.body && !settingsOpen() && (getSelection()?.isCollapsed ?? true);
  var had = document.hasFocus();
  var finding = false;
  function takeKeyboard(late = false) {
    if (late && (had || document.hasFocus())) return;
    finding = false;
    window.focus();
    if (free()) {
      focusFirst();
      input.focus();
    }
  }
  var newChat = () => {
    if (s.busy) return;
    closeSettings();
    post({ type: "clear" });
    emptyChat(true);
    input.focus();
  };
  var findChat = () => post({ type: "show_history" });
  var ghostChat = () => {
    if (s.busy) return;
    closeSettings();
    post({ type: "set_incognito", on: true });
    input.focus();
  };
  function overview() {
    const back2 = settingsOpen();
    closeSettings();
    if (!back2 || !tabsOpen()) ovPress();
  }
  function openChat(id) {
    if (!id) {
      closeSettings();
      return;
    }
    if (s.busy) return;
    closeSettings();
    post({ type: "load_session", id });
    input.focus();
  }
  function chatsAct(act2, id) {
    if (act2 === "new") newChat();
    else if (act2 === "find") findChat();
    else if (act2 === "ghost") ghostChat();
    else if (act2 === "overview") overview();
    else if (act2 === "open") openChat(id);
    else if (act2 === "mode") nextMode();
    else if (act2 === "stop") stopRun();
    else if (act2 === "last") chat.step(-1);
    else if (act2 === "next") chat.step(1);
  }
  function mountSide() {
    window.addEventListener("mentat-side", sideSync);
    if (!isDetails) watch(() => ({ rows: chats2(), waiting: waiting() > 0, busy: s.busy, ghost: s.incognito, faded: faded() }), (all2) => {
      if (all2.rows) post({ type: "chats", ...all2 });
    });
    byId("swapSides").onclick = () => post({ type: "swap_sides" });
    const show3 = byId("showChats");
    show3.dataset.tip = "Show chats (" + (/Mac/.test(navigator.platform) ? "⌃⌘B" : "Alt+B") + ")";
    show3.onclick = () => post({ type: "show_chats" });
    for (const on2 of [true, false]) window.addEventListener(on2 ? "focus" : "blur", () => post({ type: "panel_focus", on: on2 }));
    window.addEventListener("focus", () => {
      had = true;
    });
    if (document.hasFocus()) post({ type: "panel_focus", on: true });
    if (inTab) {
      let clicked = 0;
      window.addEventListener("pointerdown", () => {
        clicked = Date.now();
        finding = false;
      }, true);
      window.addEventListener("keydown", (e) => {
        if ((e.ctrlKey || e.metaKey) && isKey(e, "f")) finding = true;
        else if (e.key === "Escape") finding = false;
      }, true);
      window.addEventListener("keydown", (e) => {
        const text2 = e.key.length === 1 && (!(e.ctrlKey || e.metaKey || e.altKey) || e.getModifierState("AltGraph"));
        const paste = (e.ctrlKey || e.metaKey) && isKey(e, "v");
        if (!finding || e.defaultPrevented || !(text2 || paste) || document.activeElement !== document.body || settingsOpen()) return;
        finding = false;
        input.focus();
      });
      const take = () => setTimeout(() => {
        if (document.hasFocus() && !finding && free() && Date.now() - clicked > 200) input.focus();
      }, 60);
      window.addEventListener("focus", take);
      take();
    }
    const bigMq = matchMedia("(min-width: 900px)");
    const tellHost = () => post({ type: "panel_big", on: bigMq.matches });
    tellHost();
    bigMq.addEventListener("change", tellHost);
  }

  // src/panel/run.ts
  var { renderMarkdown: renderMarkdown3 } = window.mentatMd;
  function setBusy(on2) {
    document.body.classList.toggle("busy", on2);
    if (s.busy !== on2) setTimeout(() => turnChats(on2), 0);
    resetLoading();
    if (on2) startLive();
    else {
      v.runStart = v.runAsk = 0;
      finishWork();
    }
    put2((x) => {
      x.busy = on2;
      if (on2) return;
      x.stopping = false;
      x.stall = "";
      for (const j of x.jobs) if (j.live) {
        j.live = false;
        j.home = 0;
      }
    });
    putLive(on2);
    if (on2) scroll();
  }
  var workTimer = 0;
  function ensureWork() {
    ensureReply();
    if (v.workStart) return;
    v.workStart = Date.now();
    clearInterval(workTimer);
    workTimer = window.setInterval(() => {
      const sec = Math.max(1, Math.round((Date.now() - v.workStart) / 1e3));
      if (s.busy && sec % 6 === 0 && !s.live.detail) nextQuote();
    }, 1e3);
  }
  function finishWork() {
    clearInterval(workTimer);
    workTimer = 0;
  }
  function resetAssistant() {
    finishWork();
    v.curReply = 0;
    v.curRaw = "";
    v.curShown = 0;
    v.workStart = 0;
  }
  function renderStable() {
    let cut2 = -1, pos = 0, fence = false;
    for (const ln of v.curRaw.split("\n").slice(0, -1)) {
      if (/^\s*```/.test(ln)) fence = !fence;
      else if (!fence && !ln.trim() && pos > 0) cut2 = pos;
      pos += ln.length + 1;
    }
    const stable = cut2 > 0 ? v.curRaw.slice(0, cut2).trim() : "";
    if (v.curShown === stable.length) return;
    const fresh3 = firstText();
    v.curShown = stable.length;
    putItem(v.curReply, "reply", (i) => {
      i.fresh ??= fresh3;
      i.body = stable ? renderMarkdown3(stable, false) : "";
    });
    scroll();
  }
  var firstText = () => v.curShown ? void 0 : newLine();
  function settleReply(html, raw) {
    const fresh3 = html ? firstText() : void 0;
    putItem(v.curReply, "reply", (i) => {
      i.fresh ??= fresh3;
      i.body = html;
      i.raw = raw.trim();
      i.settled = true;
      i.at = Date.now();
    });
  }
  function keepSaid() {
    const out = v.curRaw.trim();
    if (v.curReply && out) settleReply(renderMarkdown3(out, false), out);
  }
  function submitTask(text2, imgs, ctx, re) {
    setFirst("");
    const mid = newMid(), more2 = s.busy && s.hasOrchestrator;
    if (!more2) resetAssistant();
    chat.auto = true;
    if (!more2) leaveWelcome();
    addUserMsg(text2, imgs, mid);
    if (!more2) {
      setBusy(true);
      ensureWork();
    }
    post({ type: "task", text: text2, images: imgs, ...ctx ? { ctx } : {}, ...re === void 0 ? {} : { re }, mid });
  }
  function emptyChat(fresh3) {
    if (fresh3) v.clearsDrawn++;
    restoreDraft();
    forgetPrompts();
    window.mentatMd.setFiles([]);
    put2((x) => {
      x.ctxEstimate = 0;
    });
    setRing(0, false);
    finishJob(s.curJob, "stopped");
    setReplyQuote("");
    resetAssistant();
    setBusy(false);
    hidePop();
    closeSplit(true);
    put2((x) => {
      x.chatNow = null;
      x.pastJobs = [];
      x.queuePaused = x.queuedTasks.length > 0;
    });
    clearLog();
    offerFirst();
    showWelcome(fresh3);
    if (fresh3) focusFirst();
    listChats();
  }

  // src/panel/jobs.ts
  var AUTO_STEPS = ["Look at the code", "Make the changes", "Run checks", "Report back"];
  var READ_STEPS = ["Find the relevant files", "Read the files", "Write the answer"];
  var READ_ASK = /^\s*(?:\/explain\b|summari[sz]e|explain|describe|what\b|what's|why\b|how (?:does|do|is|are|can|would)|where\b|which\b|who\b|list\b|show me|tell me|give me an? (?:overview|summary)|walk me through|review|find\b|look at|check (?:what|how|whether|if)|is there|are there|does\b|do we|can you (?:explain|summari[sz]e|tell|describe|find|show))/i;
  var CHANGE_WORDS = /\b(?:fix|add|change|edit|write|create|implement|refactor|rename|remove|delete|update|make|bump|install|commit|push|merge|apply|replace|move|convert|generate|set up|run)\b/i;
  function readOnlyAsk(text2) {
    if (s.curMode === "ask") return true;
    const t = firstLine(text2);
    return READ_ASK.test(t) && !CHANGE_WORDS.test(t.replace(/^\s*\S+/, ""));
  }
  var isOpen2 = (j) => j.status === "working" || j.status === "needs";
  function jobSteps(job) {
    const fin = !isOpen2(job), f = job.flags;
    if (job.steps.length) return job.steps.map((text2, i) => ({
      text: text2,
      state: i < job.done || job.status === "done" ? "done" : i === job.done ? fin ? "stopped" : "cur" : "todo"
    }));
    if (job.kind === "read" && !f.edit) {
      const cur2 = [true, f.read, f.report].lastIndexOf(true);
      return READ_STEPS.map((text2, i) => ({
        text: text2,
        state: i < cur2 || job.status === "done" ? "done" : i === cur2 ? fin ? "stopped" : "cur" : "todo"
      }));
    }
    const cur = [true, f.edit, f.checking, fin || f.report].lastIndexOf(true);
    return AUTO_STEPS.map((text2, i) => {
      const did = i === 0 || i === 1 && f.edit || i === 2 && f.check;
      if (fin) return { text: text2, state: i === 3 ? job.status === "done" ? "done" : "stopped" : did ? "done" : "skip" };
      return { text: text2, state: i < cur ? did ? "done" : "todo" : i === cur ? "cur" : "todo" };
    });
  }
  function stepLine(j, ack) {
    if (!isOpen2(j)) return ENDED[j.status] ?? ack;
    const phases = j.kind === "read" && !j.flags.edit ? READ_STEPS : AUTO_STEPS;
    if (j.steps.length) return j.steps[j.done] ?? phases.at(-1) ?? ack;
    if (!j.tools && s.jobs.find((x) => x.home === j.home)?.id === j.id) return ack;
    return phases[phases === READ_STEPS ? j.flags.read ? 1 : 0 : j.flags.checking ? 2 : j.flags.edit ? 1 : 0] ?? ack;
  }
  var ENDED = { done: "Done.", stopped: "Stopped.", failed: "Failed.", unfinished: "Not finished." };
  var stepsDone = (steps) => steps.filter((x) => x.state === "done" || x.state === "skip").length;
  function jobMeta(job) {
    return {
      id: job.id,
      title: job.title,
      status: job.status,
      steps: jobSteps(job),
      auto: !job.steps.length,
      start: job.start,
      end: job.end,
      now: job.now,
      model: job.model,
      ctx: job.ctx ? { used: job.ctx.used, total: job.ctx.total } : null
    };
  }
  var jobSeq = 0;
  function startJob(title, ack, n = 0, now3 = Date.now()) {
    if (s.curJob) {
      const id2 = s.curJob;
      finishJob(id2, "done");
      jobEvent(id2, { type: "end", how: "Done" });
    }
    ensureWork();
    const home2 = ensureReply(), id = ++jobSeq, ask = all("user").pop();
    putItem(home2, "reply", (i) => {
      if (ack) i.ack = ack;
      i.chips = true;
    });
    jobEvents.set(id, []);
    const kind = readOnlyAsk(lastUserText()) ? "read" : "change";
    put2((x) => {
      x.now = now3;
      x.jobs.push({
        id,
        n,
        title,
        status: "working",
        kind,
        model: x.hasOrchestrator ? "" : x.modelName,
        now: "",
        ask: ask?.id ?? 0,
        askMid: ask?.mid ?? "",
        home: home2,
        live: true,
        steps: [],
        done: 0,
        flags: { edit: false, check: false, checking: false, read: false, report: false },
        start: now3,
        end: 0,
        waited: 0,
        stepAt: now3,
        stepTools: 0,
        tools: 0,
        toolAt: 0,
        ctx: null,
        acts: null,
        branch: "",
        base: "",
        cps: [],
        files: [],
        old: false,
        pr: ""
      });
      x.curJob = id;
    });
    if (v.pendingThink) {
      jobEvent(id, { type: "think", text: v.pendingThink });
      v.pendingThink = "";
    }
    scroll();
  }
  function ensureJob() {
    if (s.curJob) return s.curJob;
    startJob(shortTitle(lastUserText()), "");
    if (v.curRaw.trim()) {
      jobEvent(s.curJob, { type: "say", text: v.curRaw });
      v.curRaw = "";
      v.curShown = 0;
      putItem(v.curReply, "reply", (i) => {
        i.body = "";
        i.fresh = void 0;
      });
    }
    return s.curJob;
  }
  function setJobStatus(id, status2) {
    if (!id || jobOf(id)?.status === status2) return;
    put2((x) => {
      x.now = Date.now();
      for (const j of x.jobs) if (j.id === id) j.status = status2;
    });
    jobChanged(id);
  }
  function finishJob(id, status2) {
    if (!id) return;
    putJob(id, (j) => {
      j.end = j.end || Date.now();
      j.now = "";
      j.live = false;
    });
    setJobStatus(id, status2);
    if (s.curJob === id) put2((x) => {
      x.curJob = 0;
    });
  }
  var STEP_VERB2 = {
    run_command: "Run",
    read_file: "Read",
    list_files: "List",
    search: "Search",
    outline: "Outline",
    write_file: "Write",
    append_file: "Append",
    replace_in_file: "Edit",
    replace_lines: "Edit",
    ask_specialist: "Ask",
    submit_plan: "Plan",
    remote_read: "Read",
    remote_write: "Write",
    remote_exec: "Run"
  };
  var EDITS = /^(write_file|append_file|replace_in_file|replace_lines)$/;
  var MAX_JOB_EVENTS = 4e3;
  function apply2(j, ev, at2) {
    if (ev.type === "tool_start") {
      const n = ev.name || "";
      if (EDITS.test(n) || n === "remote_write") {
        j.flags.edit = true;
        j.flags.checking = false;
      }
      if (/^(run_command|remote_exec)$/.test(n)) {
        j.flags.check = true;
        j.flags.checking = j.flags.edit;
      }
      if (/^(read_file|remote_read|outline)$/.test(n)) j.flags.read = true;
      if (n !== "checklist") {
        j.now = (STEP_VERB2[n] || n.replace(/_/g, " ")) + " " + firstLine(ev.detail).slice(0, 60);
        j.tools++;
        j.stepTools++;
        j.flags.report = false;
        j.toolAt = at2;
      }
    } else if (ev.type === "tool_end") {
      const file = ev.status === "ok" && EDITS.test(ev.name || "") ? firstLine(jobEvents.get(j.id)?.findLast((e) => e.type === "tool_start")?.detail) : "";
      if (file && !j.files.includes(file)) j.files.push(file);
    } else if (ev.type === "say") {
      if (j.tools && ev.text.trim() && !j.flags.report) {
        j.flags.report = true;
        j.now = "Writing the report";
      }
    } else if (ev.type === "checklist" || ev.type === "plan") {
      if (ev.steps?.length) j.steps = ev.steps.map(String).slice(0, 12);
      const done2 = Math.max(0, Number(ev.done) || 0);
      if (done2 !== j.done) {
        j.stepAt = at2;
        j.stepTools = 0;
      }
      j.done = done2;
    } else if (ev.type === "run_start") {
      if (ev.model) j.model = ev.model;
    } else if (ev.type === "worktree") {
      if (ev.branch) j.branch = ev.branch;
      j.base ||= ev.base || "";
    } else if (ev.type === "checkpoint") {
      j.cps.push({ sha: ev.sha || "", label: ev.label || "", n: Number(ev.n) || j.cps.length + 1 });
      if (ev.branch) j.branch = ev.branch;
    }
  }
  function jobEvent(id, event) {
    const job = jobOf(id), events = jobEvents.get(id);
    if (!job || !events) return;
    const at2 = event.at ?? Date.now(), ev = { ...event, at: at2 };
    events.push(ev);
    if (events.length > MAX_JOB_EVENTS) events.splice(0, events.length - MAX_JOB_EVENTS);
    put2((x) => {
      x.now = Date.now();
      const j = x.jobs.find((y) => y.id === id);
      if (j) apply2(j, ev, at2);
    });
    if (s.splitJob === id) workerView.event(id, jobMeta(job), ev);
    if (s.editorJob === id) post({ type: "worker_event", job: id, meta: jobMeta(job), ev });
  }
  function jobChanged(id) {
    const job = jobOf(id);
    if (!job) return;
    if (s.splitJob === id) workerView.event(id, jobMeta(job), null);
    if (s.editorJob === id) post({ type: "worker_event", job: id, meta: jobMeta(job), ev: null });
  }
  function stepWaiting(on2) {
    const j = curJob();
    if (j && on2 && j.status === "working") setJobStatus(j.id, "needs");
    else if (j && !on2 && j.status === "needs") setJobStatus(j.id, "working");
  }
  var workerViewEl = document.getElementById("workerView") ?? document.body;
  var workerView = mountWorker(workerViewEl.appendChild(document.createElement("div")), {
    post: (m2) => post(m2.type === "worker_reply" ? { type: "worker_steer", job: m2.job, text: m2.text } : m2),
    onBack: () => closeSplit(),
    onNeeds: () => {
      const card2 = itemEl.get(ovPending().pop()?.id ?? 0);
      if (!card2) return;
      if (window.innerWidth < 600) {
        v.ovFrom = false;
        closeSplit();
      }
      chat.unpin();
      card2.scrollIntoView({ block: "center" });
      card2.querySelector(".card-actions button, .card-actions input")?.focus({ preventScroll: true });
    },
    onPopOut: (id) => {
      if (jobOf(id)) {
        closeSplit();
        popOut(id);
      }
    }
  });
  function popOut(id) {
    const j = jobOf(id);
    if (!j) return;
    put2((x) => {
      x.editorJob = id;
    });
    post({ type: "open_worker", job: { meta: jobMeta(j), events: jobEvents.get(id) } });
  }
  function openSplit(id) {
    const job = jobOf(id);
    if (!job) return;
    hidePop();
    if (inTab) {
      popOut(id);
      return;
    }
    ovClose();
    cxClose();
    v.ovFrom = false;
    showRight("wv-open");
    put2((x) => {
      x.splitJob = id;
    });
    sideSync();
    workerView.load({ meta: jobMeta(job), events: jobEvents.get(id) ?? [] });
    workerView.play(s.live.play);
    updatePlanBtn();
    requestAnimationFrame(() => {
      workerView.sync();
      chat.sync();
    });
    renderLive();
  }
  function closeSplit(auto = false) {
    const refocus = !auto || workerViewEl.contains(document.activeElement);
    const back2 = v.ovFrom && !auto;
    v.ovFrom = false;
    document.body.classList.remove("wv-open");
    put2((x) => {
      x.splitJob = 0;
    });
    sideSync();
    if (back2) ovOpen();
    else if (refocus) input.focus();
  }
  function closeDone(id) {
    if (id && s.splitJob === id && jobOf(id)?.status === "done" && !workerView.reading()) closeSplit(true);
  }

  // src/panel/views/ModelMenu.tsx
  var badge = byId("modelBadge");
  function setModel(name2) {
    put2((x) => {
      x.modelName = name2;
    });
    fitModel();
  }
  function fitModel() {
    const name2 = s.modelName, at2 = name2.lastIndexOf(":"), cut2 = at2 > name2.lastIndexOf("/") ? at2 : name2.length;
    const part4 = (cls, text3) => {
      const e = document.createElement("span");
      e.className = cls;
      e.textContent = text3;
      return e;
    };
    const stem = part4("mn-stem", name2.slice(0, cut2));
    badge.replaceChildren(stem, part4("mn-tag", name2.slice(cut2)));
    const text2 = document.createRange();
    const over2 = () => {
      text2.selectNodeContents(stem);
      return text2.getBoundingClientRect().width > stem.getBoundingClientRect().width + 0.05;
    };
    if (over2()) stem.textContent = name2.slice(name2.lastIndexOf("/", cut2) + 1, cut2);
    for (let t = stem.textContent; t.length > 1 && over2(); ) {
      t = t.slice(0, -1);
      stem.textContent = t + "…";
    }
  }
  function mountModelMenu() {
    const pill = byId("serverBtn");
    render(() => memo(() => {
      return memo(() => {
        return !!s.modelName;
      })() ? createComponent(ModelIcon, { get name() {
        return s.modelName;
      } }) : void 0;
    }), byId("modelIconEl"));
    watch(() => s.modelName, (name2) => {
      pill.dataset.tip = name2;
    });
    setModel(saved().model || "");
  }

  // src/panel/views/QueueBar.tsx
  var _tmpl$121 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.6 stroke-linecap=round stroke-linejoin=round><path d="M10.5 2.5l3 3L6 13H3v-3z">`);
  var _tmpl$237 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.7 stroke-linecap=round><path d="M4 4l8 8M12 4l-8 8">`);
  var _tmpl$326 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.6 stroke-linecap=round><circle cx=8 cy=8 r=6></circle><path d="M8 5v3l2 1.5">`);
  var _tmpl$425 = /* @__PURE__ */ template(`<div class=queue-head><span></span><!>`);
  var _tmpl$520 = /* @__PURE__ */ template(`<span class=q-spacer>`);
  var _tmpl$618 = /* @__PURE__ */ template(`<button class=q-ctl data-tip="Send next"aria-label="Send next">`);
  var _tmpl$717 = /* @__PURE__ */ template(`<button class=q-ctl data-tip=Resume aria-label=Resume>`);
  var _tmpl$816 = /* @__PURE__ */ template(`<div class=queue-item><button class=q-mode></button><div class=q-text></div><span class=q-acts><button data-tip="Edit in the input"aria-label="Edit in the input"></button><button data-tip="Remove from queue"aria-label="Remove from queue">`);
  var _tmpl$915 = /* @__PURE__ */ template(`<span class=q-img>`);
  var change = (id, to) => put2((x) => {
    for (const t of x.queuedTasks) if (t.id === id) Object.assign(t, to);
  });
  function postSteer(id, re) {
    const t = s.queuedTasks.find((x) => x.id === id);
    if (!t) return;
    change(id, { sent: true });
    post({
      type: "steer",
      id,
      text: t.text,
      images: t.images,
      ...re === void 0 ? {} : { re }
    });
  }
  function unsteer(id) {
    if (!s.queuedTasks.find((x) => x.id === id)?.sent) return;
    change(id, { sent: false });
    post({
      type: "unsteer",
      id
    });
  }
  function takeOut(id) {
    unsteer(id);
    put2((x) => {
      x.queuedTasks = x.queuedTasks.filter((t) => t.id !== id);
    });
    queueChanged();
  }
  function sendNextQueued(byHand = false) {
    const next = s.queuedTasks[0];
    if (!next) return;
    const text2 = next.text, images = [...next.images], mid = newMid();
    put2((x) => {
      x.queuedTasks.shift();
    });
    queueChanged();
    resetAssistant();
    chat.auto = true;
    addUserMsg(text2, images, mid);
    setBusy(true);
    ensureWork();
    post({
      type: "task",
      text: text2,
      images,
      mid,
      queued: !byHand
    });
  }
  function queueChanged() {
    if (!s.queuedTasks.length && s.queuePaused) put2((x) => {
      x.queuePaused = false;
    });
  }
  function flip2(t) {
    const { id } = t, after = t.mode === "steer";
    if (!after && isWafer(t.text, t.images)) return;
    if (after) unsteer(id);
    change(id, { mode: after ? "after" : "steer" });
    if (!after && s.busy && !s.queuePaused) postSteer(id);
  }
  function edit(t) {
    const text2 = t.text, images = [...t.images];
    takeOut(t.id);
    put2((x) => {
      x.pendingImages.push(...images);
    });
    setInput(text2);
    input.focus();
  }
  var EditIcon = () => _tmpl$121();
  var RemoveIcon = () => _tmpl$237();
  var ClockIcon = () => _tmpl$326();
  var Head = () => {
    const n = () => s.queuedTasks.length;
    var _el$4 = _tmpl$425();
    var _el$5 = _el$4.firstChild;
    var _el$6 = _el$5.nextSibling;
    insert(_el$4, createComponent(ClockIcon, {}), _el$5);
    insert(_el$5, (() => {
      var _c$ = memo(() => {
        return !!s.queuePaused;
      });
      return () => {
        return _c$() ? "Paused · " + n() + " queued" : memo(() => {
          return n() === 1;
        })() ? "Queued" : n() + " queued";
      };
    })());
    insert(_el$4, (() => {
      var _c$2 = memo(() => {
        return !!(s.queuePaused && !s.busy);
      });
      return () => {
        return _c$2() ? [
          _tmpl$520(),
          (() => {
            var _el$8 = _tmpl$618();
            _el$8.addEventListener("click", () => {
              sentByHand();
              sendNextQueued(true);
            });
            insert(_el$8, createComponent(LineIcon, {
              d: UP,
              w: 1.4
            }));
            return _el$8;
          })(),
          (() => {
            var _el$9 = _tmpl$717();
            _el$9.addEventListener("click", () => {
              put2((x) => {
                x.queuePaused = false;
              });
              sentByHand();
              sendNextQueued(true);
            });
            insert(_el$9, createComponent(LineIcon, {
              d: "M5.2 3.4v9.2L12.6 8z",
              w: 1.4
            }));
            return _el$9;
          })()
        ] : void 0;
      };
    })(), _el$6);
    return _el$4;
  };
  var Row6 = (p) => (() => {
    var _el$10 = _tmpl$816();
    var _el$11 = _el$10.firstChild;
    var _el$12 = _el$11.nextSibling;
    var _el$13 = _el$12.nextSibling;
    var _el$14 = _el$13.firstChild;
    var _el$15 = _el$14.nextSibling;
    _el$11.addEventListener("click", () => flip2(p.t));
    insert(_el$11, () => {
      return p.t.mode === "steer" ? "Steer" : "After";
    });
    insert(_el$12, () => {
      return p.t.text || "Image";
    });
    insert(_el$10, (() => {
      var _c$3 = memo(() => {
        return !!p.t.images.length;
      });
      return () => {
        return _c$3() ? (() => {
          var _el$16 = _tmpl$915();
          insert(_el$16, (() => {
            var _c$4 = memo(() => {
              return p.t.images.length === 1;
            });
            return () => {
              return _c$4() ? "+1 image" : "+" + p.t.images.length + " images";
            };
          })());
          return _el$16;
        })() : void 0;
      };
    })(), _el$13);
    _el$14.addEventListener("click", () => edit(p.t));
    insert(_el$14, createComponent(EditIcon, {}));
    _el$15.addEventListener("click", () => takeOut(p.t.id));
    insert(_el$15, createComponent(RemoveIcon, {}));
    effect2(() => {
      return {
        e: !!(p.t.mode === "steer"),
        t: p.t.mode === "steer" ? "Steers now; click to send after" : "Sends after; click to steer now",
        a: p.t.text
      };
    }, ({ e, t, a }, _p$) => {
      e !== _p$?.e && _el$11.classList.toggle("steer", e);
      t !== _p$?.t && setAttribute(_el$11, "data-tip", t);
      a !== _p$?.a && setAttribute(_el$12, "data-tip", a);
    });
    return _el$10;
  })();
  function mountQueueBar() {
    const bar = byId("queueBar");
    render(() => memo(() => {
      return memo(() => {
        return !!s.queuedTasks.length;
      })() ? [createComponent(Head, {}), createComponent(For, {
        get each() {
          return s.queuedTasks;
        },
        keyed: (t) => t.id,
        children: (t) => createComponent(Row6, { get t() {
          return t();
        } })
      })] : void 0;
    }), bar);
    let told3 = false;
    watch(() => ({
      items: s.queuedTasks.map((t) => ({
        ...t,
        images: [...t.images]
      })),
      paused: s.queuePaused
    }), (q) => {
      if (told3 || q.items.length) post({
        type: "queue",
        ...q
      });
      told3 = q.items.length > 0;
    });
    watch(() => s.queuedTasks.length > 0, (on2) => {
      bar.classList.toggle("has", on2);
    });
    watch(() => s.queuePaused && s.queuedTasks.length > 0, (on2) => {
      bar.classList.toggle("paused", on2);
    });
  }

  // src/panel/views/Composer.tsx
  var _tmpl$130 = /* @__PURE__ */ template(`<div class=md-quote>`);
  var _tmpl$238 = /* @__PURE__ */ template(`<button data-tip="Remove quote"aria-label="Remove quote">`);
  var { renderMarkdown: renderMarkdown4, ownWords } = window.mentatMd;
  var input = byId("input", HTMLTextAreaElement);
  var card = byId("composerCard");
  var wrap2 = card.parentElement ?? card;
  var sendBtn = byId("sendBtn");
  var stopBtn = byId("stopBtn");
  var quoteBar = byId("quoteBar");
  function fitInput() {
    const top = input.scrollTop, logTop = log.scrollTop;
    const atEnd = log.scrollHeight - logTop - log.clientHeight < 40;
    card.classList.add("slim");
    input.classList.remove("capped");
    input.style.height = "";
    const line3 = parseFloat(getComputedStyle(input).lineHeight);
    const above = !!s.quote || s.pendingImages.length > 0;
    if (above || input.value && input.scrollHeight >= input.clientHeight + line3 / 2) {
      card.classList.remove("slim");
      input.style.height = "0px";
      const cs = getComputedStyle(input), pad = parseFloat(cs.paddingTop) + parseFloat(cs.paddingBottom);
      const box2 = card.getBoundingClientRect(), at2 = input.getBoundingClientRect();
      const room = s.welcome ? window.innerHeight - at2.top - (box2.bottom - at2.bottom) - (wrap2.getBoundingClientRect().bottom - box2.bottom) : Infinity;
      const cap = Math.floor(Math.max(line3 + pad, Math.min(8 * line3 + pad, window.innerHeight * 0.4, room)));
      const full2 = input.scrollHeight;
      input.classList.toggle("capped", full2 > cap + 1);
      input.style.height = Math.min(full2, cap) + "px";
      input.scrollTop = top;
    }
    log.scrollTop = atEnd ? log.scrollHeight : logTop;
  }
  var told2 = "";
  var telling = false;
  function tellDraft() {
    telling = false;
    const text2 = isFirst() ? "" : input.value;
    if (text2 !== told2) post({
      type: "draft",
      text: told2 = text2
    });
  }
  function syncSendState() {
    if (!telling) {
      telling = true;
      queueMicrotask(tellDraft);
    }
    const ready = input.value.trim().length > 0 || s.pendingImages.length > 0;
    sendBtn.classList.toggle("ready", ready);
    if (ready !== s.drafting) put2((x) => {
      x.drafting = ready;
    });
    fitInput();
  }
  function refitOnResize() {
    let w2 = 0, h = 0;
    const refit = () => requestAnimationFrame(() => {
      if (card.clientWidth === w2 && window.innerHeight === h) return;
      w2 = card.clientWidth;
      h = window.innerHeight;
      fitInput();
      fitModel();
    });
    new ResizeObserver(refit).observe(card);
    window.addEventListener("resize", refit);
  }
  var PLACEHOLDER = input.placeholder;
  function syncHint() {
    input.placeholder = s.incognito ? "Ghost chat" : s.welcome && !saved().chats ? "Try: explain this project" : PLACEHOLDER;
  }
  var began = 0;
  var placed2 = false;
  function typing(e) {
    if (!input.value) {
      began = 0;
      placed2 = false;
    } else if (e instanceof InputEvent && e.inputType.startsWith("history")) place3(input.value);
    else if (!placed2) began ||= performance.now();
  }
  function place3(text2) {
    input.value = text2;
    began = 0;
    placed2 = !!text2;
  }
  function setInput(text2, add3 = false) {
    place3((add3 && input.value ? input.value + "\n" : "") + text2);
    syncSendState();
  }
  var prompts = [];
  var at = 0;
  var draft = "";
  var recalled = () => at < prompts.length && input.value === prompts[at];
  function remember(text2) {
    if (text2 && text2 !== prompts.at(-1)) prompts.push(text2);
    at = prompts.length;
    draft = "";
    if (text2 && !text2.startsWith("/") && !s.incognito) save({ chats: true });
  }
  function forgetPrompts() {
    prompts.length = 0;
    at = 0;
    draft = "";
  }
  function restoreDraft() {
    if (recalled()) setInput(draft);
  }
  function recallPrompt(e) {
    if (e.shiftKey || e.ctrlKey || e.altKey || e.metaKey || e.isComposing) return;
    const from2 = input.selectionStart, to = input.selectionEnd, len = input.value.length;
    const atEnd = from2 === len && to === len;
    if (e.key === "ArrowUp") {
      if (!prompts.length || !(recalled() && atEnd || to === 0)) return;
      if (!recalled()) {
        if (input.value || at === prompts.length) draft = input.value;
        at = prompts.length;
      }
      e.preventDefault();
      if (at === 0) return;
      at--;
    } else {
      if (!atEnd || !recalled()) return;
      e.preventDefault();
      at++;
    }
    place3(prompts[at] ?? draft);
    input.setSelectionRange(input.value.length, input.value.length);
    input.scrollTop = input.scrollHeight;
    syncSendState();
  }
  var MAX_QUOTE = 600;
  function setReplyQuote(text2, code = false) {
    const own2 = code ? text2 : ownWords(text2) || text2.trim();
    const cut2 = own2.length > MAX_QUOTE ? own2.slice(0, MAX_QUOTE).trimEnd() + "…" : own2;
    put2((x) => {
      x.quote = code && !cut2.includes("```") ? "```\n" + cut2 + "\n```" : cut2;
    });
    syncSendState();
    if (own2) input.focus();
  }
  function takeQuote(text2) {
    if (!s.quote) return text2;
    const out = s.quote.split("\n").map((l) => ("> " + l).trimEnd()).join("\n") + (text2 ? "\n\n" + text2 : "");
    setReplyQuote("");
    return out;
  }
  function oneLine(md) {
    const t = document.createElement("template");
    t.innerHTML = renderMarkdown4(md, false);
    for (const e of t.content.querySelectorAll(".code-header")) e.remove();
    return (t.content.textContent ?? "").replace(/\s+/g, " ").trim();
  }
  var Quote = () => memo(() => {
    return memo(() => {
      return !!s.quote;
    })() ? [(() => {
      var _el$ = _tmpl$130();
      insert(_el$, () => {
        return oneLine(s.quote);
      });
      return _el$;
    })(), (() => {
      var _el$2 = _tmpl$238();
      _el$2.addEventListener("click", () => {
        setReplyQuote("");
        input.focus();
      });
      insert(_el$2, createComponent(RemoveIcon, {}));
      return _el$2;
    })()] : void 0;
  });
  var INIT = "Inspect this repository (structure, stack, build/test commands, key conventions) and write a concise .mentat/rules.md file (under 40 lines) so future sessions start grounded.";
  function slashCommand(text2) {
    const cmd = text2.toLowerCase();
    switch (cmd) {
      case "/plan":
      case "/act":
        setInput("");
        setMode(cmd === "/plan" ? "ask" : "edit");
        return true;
      case "/init":
        place3(INIT);
        sendTask("", true);
        return true;
    }
    const slash = /^\/([a-z0-9][a-z0-9-]*)(?:\s+([^]*))?$/i.exec(text2);
    const starter = slash?.[1] && findStarter(slash[1].toLowerCase());
    if (starter && starter.prompt !== "/init") {
      runStarter(starter, (slash[2] || "").trim(), true);
      return true;
    }
    switch (cmd) {
      case "/undo":
      case "/rollback":
      case "/clear":
      case "/stats":
      case "/update":
        setInput("");
        if (cmd === "/clear" && s.busy) {
          addNote2("stays" + Date.now(), "A worker is running: stop it first.");
          return true;
        }
        post({ type: cmd === "/undo" ? "undo" : cmd === "/rollback" ? "rollback" : cmd === "/clear" ? "clear" : cmd === "/stats" ? "stats" : "update" });
        if (cmd === "/clear") emptyChat(true);
        return true;
    }
    return false;
  }
  var READ_MS = 1e3;
  function typedFor(plain3) {
    const open3 = ovPending(), card2 = open3[0];
    if (!card2) return void 0;
    return plain3 && open3.length === 1 && began > card2.waits.shown + READ_MS ? card2.ev.id : null;
  }
  var isWafer = (text2, imgs) => !imgs.length && /^\/wafer(?:\s|$)/i.test(text2);
  var queueIds = Date.now();
  function sendTask(ctx = "", expanded = false) {
    const text2 = input.value.trim(), imgs = [...s.pendingImages];
    if (!text2 && !imgs.length) return;
    if (!expanded) remember(text2);
    if (text2 && !imgs.length && slashCommand(text2)) return;
    sentByHand();
    const wafer = isWafer(text2, imgs);
    const re = typedFor(!wafer && !ctx && !expanded && !imgs.length && !s.quote);
    const out = wafer ? text2 : takeQuote(text2);
    put2((x) => {
      x.pendingImages = [];
    });
    setInput("");
    if (s.busy && !s.hasOrchestrator) {
      const id = ++queueIds;
      put2((x) => {
        x.queuedTasks.push({
          id,
          text: out,
          images: imgs,
          mode: wafer ? "after" : "steer",
          sent: false
        });
      });
      if (!s.stopping && !wafer) postSteer(id, re);
      return;
    }
    submitTask(out, imgs, ctx, re);
  }
  function stopRun() {
    if (!s.busy) return;
    for (const id of s.queuedTasks.map((t) => t.id)) unsteer(id);
    put2((x) => {
      x.stopping = true;
      x.queuePaused = x.queuedTasks.length > 0;
    });
    renderLive();
    post({ type: "stop" });
  }
  var NEXT = {
    ask: "edit",
    edit: "auto",
    auto: "ask",
    "hands-off": "ask"
  };
  var nextMode = () => setMode(NEXT[s.curMode]);
  var AGAIN = 600;
  var handed = -Infinity;
  function takeKeys() {
    handed = performance.now();
    input.focus({ preventScroll: true });
  }
  function onKey2(e) {
    if (e.key === "Tab" && e.shiftKey) {
      e.preventDefault();
      nextMode();
      return;
    }
    if (isChord(e) && !s.drafting) return;
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      if (!e.repeat && performance.now() - handed > AGAIN) sendTask();
    }
    if (e.key === "Escape") {
      if (s.splitJob && document.body.matches(".side-open:not(.fv-open)")) closeSplit();
      else stopRun();
    }
    if (e.key === "ArrowUp" || e.key === "ArrowDown") recallPrompt(e);
  }
  function onPaste(e) {
    for (const item of e.clipboardData?.items ?? []) {
      if (!item.type.startsWith("image/")) continue;
      e.preventDefault();
      const file = item.getAsFile();
      if (!file) continue;
      const reader = new FileReader();
      reader.onload = () => {
        const b64 = String(reader.result || "").split(",").pop();
        if (b64) void addPendingImage(b64);
      };
      reader.readAsDataURL(file);
    }
  }
  function mountComposer() {
    render(() => createComponent(Quote, {}), quoteBar);
    watch(() => !!s.quote, (on2) => {
      quoteBar.classList.toggle("has", on2);
    });
    watch(() => s.busy, (on2) => {
      sendBtn.style.display = on2 ? "none" : "inline-flex";
      stopBtn.style.display = on2 ? "inline-flex" : "none";
    });
    sendBtn.onclick = () => sendTask();
    stopBtn.onclick = () => stopRun();
    input.addEventListener("input", (e) => {
      typing(e);
      syncSendState();
    });
    input.addEventListener("keydown", onKey2);
    input.addEventListener("paste", onPaste);
    refitOnResize();
  }

  // src/panel/chat.ts
  var { renderMarkdown: renderMarkdown5, ownWords: ownWords2 } = window.mentatMd;
  function newMid() {
    return "u" + Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  }
  function plain2(html) {
    const t = document.createElement("template");
    t.innerHTML = html;
    return t.content.textContent ?? "";
  }
  function userItem(text2, images, mid, at2, reaction = "") {
    const html = text2 ? renderMarkdown5(text2, false) : "", quotes = html.includes('<div class="md-quote">');
    return { k: "user", id: newId(), text: text2, images, mid, at: at2, reaction, html, quotes, said: quotes ? ownWords2(text2) || "Quote" : plain2(html) };
  }
  function replyItem(html, raw, at2) {
    return { k: "reply", id: newId(), ack: "", chips: false, body: null, html, raw, settled: !!raw, at: at2 };
  }
  var midOf = (id) => all("user").find((i) => i.id === id)?.mid ?? "";
  function lastUserText() {
    return all("user").pop()?.said ?? "";
  }
  function ownText(i) {
    return [i.ack && !i.chips ? plain2(renderMarkdown5(i.ack, false)).trim() : "", i.raw.trim()].filter(Boolean).join("\n\n");
  }
  function addUserMsg(text2, images = [], mid = "", at2 = 0) {
    clearWelcome();
    const id = add(userItem(text2, images, mid, at2));
    if (!s.busy) v.runAsk = id;
    scroll();
    chat.sync();
    return id;
  }
  function addReply(html, raw = "", fresh3 = void 0) {
    clearWelcome();
    const id = add({ ...replyItem(html, raw, Date.now()), fresh: fresh3 });
    scroll();
    return id;
  }
  function addCharts(charts) {
    const last2 = all("reply").findLast((i) => !i.note);
    if (charts?.length && last2) {
      putItem(last2.id, "reply", (i) => {
        i.charts = charts;
      });
      scroll();
    }
  }
  function addNote2(note, text2, charts) {
    const html = renderMarkdown5(text2, false), old = all("reply").find((i) => i.note === note);
    const id = old?.id ?? addReply(html, text2);
    putItem(id, "reply", (i) => {
      i.note = note;
      i.html = html;
      i.raw = text2;
      i.charts = charts;
    });
  }
  function addError(text2) {
    clearWelcome();
    add({ k: "error", text: text2, fresh: newLine() });
    say2("Error: " + text2);
    scroll();
  }
  function addReaction(id, emoji) {
    putItem(id, "user", (i) => {
      i.reaction = emoji;
    });
  }
  function actionsSummary(acts) {
    if (!acts?.length) return null;
    const cmds = acts.filter((a) => a.kind !== "edit"), edits = acts.filter((a) => a.kind === "edit");
    const bad = (xs, st2) => xs.filter((a) => a.status === st2).length;
    const parts3 = [];
    if (cmds.length) {
      let t = cmds.length + (cmds.length === 1 ? " command" : " commands");
      const f = bad(cmds, "failed") + bad(cmds, "timed out"), d = bad(cmds, "declined");
      if (f) t += ", " + f + " failed";
      if (d) t += ", " + d + " not run";
      parts3.push({ t, bad: f + d > 0 });
    }
    if (edits.length) {
      const ok = edits.filter((a) => a.status === "ok").length;
      parts3.push({ t: ok + (ok === 1 ? " edit" : " edits") + (ok < edits.length ? ", " + (edits.length - ok) + " rejected" : ""), bad: ok < edits.length });
    }
    const mark2 = { ok: "✓", failed: "✗", "timed out": "✗", declined: "–", stopped: "■" };
    const title = acts.map((a) => (mark2[a.status] || "·") + " " + a.what + (a.status !== "ok" ? " (" + a.status + ")" : "")).join("\n");
    return { parts: parts3, title };
  }
  function addFoot(how, start, acts, mid = "") {
    add({
      k: "foot",
      text: how + " · " + (start ? since2(start, Date.now()) + " · " : "") + clock2(Date.now()),
      cls: how === "Stopped" ? "stopped" : how === "Not finished" ? "unfinished" : "",
      acts: actionsSummary(acts),
      mid
    });
    scroll();
  }
  function userAfter(id) {
    const at2 = s.log.findIndex((i) => i.id === id);
    return at2 >= 0 && s.log.some((i, n) => n > at2 && i.k === "user");
  }
  function noteAfter(id) {
    const at2 = s.log.findIndex((i) => i.id === id);
    return at2 >= 0 && s.log.some((i, n) => n > at2 && is(i, "reply") && !!i.note);
  }
  var flashing = /* @__PURE__ */ new WeakMap();
  function jumpToAsk(id) {
    const ask = itemEl.get(id);
    if (!ask?.isConnected) return;
    chat.unpin();
    ask.scrollIntoView({ behavior: "smooth", block: "center" });
    ask.classList.remove("re-flash");
    void ask.offsetWidth;
    ask.classList.add("re-flash");
    clearTimeout(flashing.get(ask));
    flashing.set(ask, window.setTimeout(() => ask.classList.remove("re-flash"), 1800));
  }
  function clearLog() {
    setLog([]);
    chat.release();
  }
  var norm = (x) => x.replace(/[^\w]+/g, " ").trim().toLowerCase().slice(0, 40);
  function renderHistory(messages, sent2 = []) {
    clearWelcome();
    forgetPrompts();
    const log2 = [], homes = /* @__PURE__ */ new Map();
    const users = () => log2.filter((i) => is(i, "user"));
    const homeJobs = (ask2, reply2) => {
      if (!ask2?.mid || !s.jobs.some((j) => j.askMid === ask2.mid)) return;
      const home2 = reply2 ?? replyItem("", "", 0);
      if (!reply2) log2.push(home2);
      home2.chips = true;
      homes.set(ask2.mid, { ask: ask2.id, home: home2.id });
    };
    const reported = new Set(messages.map((m2) => m2.of));
    let owed = "";
    const button = (mid) => {
      if (mid) log2.push({ k: "foot", id: newId(), text: "", cls: "old", acts: null, mid });
    };
    const changed = new Set(messages.filter((m2) => m2.changed).map((m2) => m2.mid ?? ""));
    let ask;
    for (const m2 of messages) {
      const content = String(m2.content || "");
      if (m2.role === "user" && /^Summary of earlier work\b/i.test(content)) {
        log2.push({ k: "summary", id: newId(), html: renderMarkdown5(content.replace(/^Summary of earlier work[^:\n]*:\s*/i, ""), false) });
      } else if (m2.role === "user") {
        homeJobs(ask);
        button(owed);
        owed = m2.changed && !reported.has(m2.mid) ? m2.mid ?? "" : "";
        ask = userItem(content, m2.images ?? [], m2.mid ?? "", 0, m2.reaction);
        log2.push(ask);
        const typed2 = content.replace(/^\(From the person, typed while you work:\) /, "");
        if (!(m2.images && typed2 === "Inspect this image.")) remember(typed2);
      } else if (m2.note) {
        log2.push({ ...replyItem(renderMarkdown5(content, false), content, 0), note: m2.note, charts: m2.charts });
      } else if (m2.role === "assistant" && content.trim() !== "Understood. Ready to continue.") {
        if (m2.re && log2.filter((i) => !(is(i, "reply") && i.note)).pop()?.k !== "user") {
          const want = norm(m2.re_ask || "");
          log2.push({ k: "head", id: newId(), title: m2.re, ask: want && users().reverse().find((u) => norm(plain2(u.html)) === want)?.id || 0 });
        }
        const reply2 = { ...replyItem(renderMarkdown5(content, false), content, 0), charts: m2.charts };
        log2.push(reply2);
        homeJobs(ask, reply2);
        ask = void 0;
        if (m2.of && changed.delete(m2.of)) button(m2.of);
      }
    }
    homeJobs(ask);
    button(owed);
    const estimate = Math.round(messages.reduce((n, m2) => n + String(m2.content || "").length, 0) / 4);
    for (const i of sent2) if (is(i, "user")) remember(i.text);
    setLog([...log2, ...sent2]);
    chat.release();
    put2((x) => {
      x.ctxEstimate = estimate;
      for (const j of x.jobs) {
        const h = homes.get(j.askMid);
        if (h) {
          j.ask = h.ask;
          j.home = h.home;
          j.live = false;
          j.old = true;
        }
      }
    });
    setRing(estimate, true);
    chat.sync();
    chat.toLatestSoon();
  }
  function since2(t, end3 = 0) {
    return fmtElapsed(Math.max(end3 ? 1 : 0, Math.round(((end3 || Date.now()) - t) / 1e3)));
  }
  function ensureReply() {
    if (!v.curReply) {
      clearWelcome();
      v.curReply = add({ k: "reply", ack: "", chips: false, body: "", html: "", raw: "", settled: false, at: 0 });
      scroll();
      v.curRaw = "";
      v.curShown = 0;
    }
    return v.curReply;
  }

  // src/panel/views/Allowed.tsx
  var _tmpl$131 = /* @__PURE__ */ template(`<span class=al-empty>No extra commands yet.`);
  var _tmpl$239 = /* @__PURE__ */ template(`<span class=al-tag><span></span><button><svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=2 stroke-linecap=round><path d="M4 4l8 8M12 4l-8 8">`);
  var allowPop = byId("allowPop");
  var allowTags = byId("allowTags");
  var allowStatus = byId("allowStatus");
  var allowInput = byId("allowInput", HTMLInputElement);
  var FLASH_MS = 700;
  var [items, setItems] = createSignal2([]);
  function show2(list3) {
    setItems(list3);
    flush();
    byId("allowCount").textContent = String(list3.length);
  }
  function save2(list3, note) {
    show2(list3);
    allowStatus.textContent = note + " · saving…";
    allowStatus.classList.remove("saved");
    post({
      type: "set_allow",
      items: list3
    });
  }
  function add2() {
    const have = items(), fresh3 = [];
    for (const raw of allowInput.value.split(/[\n,]/)) {
      const c = raw.trim().replace(/\s+/g, " ");
      if (!c) continue;
      const tag = have.includes(c) ? allowTags.children[have.indexOf(c)] : void 0;
      if (tag) {
        tag.classList.add("flash");
        tag.scrollIntoView({ block: "nearest" });
        setTimeout(() => tag.classList.remove("flash"), FLASH_MS);
      } else if (!fresh3.includes(c)) fresh3.push(c);
    }
    allowInput.value = "";
    allowInput.focus();
    if (!fresh3.length) return;
    save2([...have, ...fresh3], "Added " + fresh3.join(", "));
    allowTags.scrollTop = allowTags.scrollHeight;
  }
  function onAllowList(ev) {
    const wasSaving = /saving…$/.test(allowStatus.textContent || "");
    show2(ev.items ?? []);
    if (!wasSaving) return;
    allowStatus.textContent = ev.pending ? "Saved · applies next turn" : "Saved";
    allowStatus.classList.add("saved");
  }
  function openAllow() {
    closeUsage();
    allowStatus.textContent = "";
    allowStatus.classList.remove("saved");
    allowPop.classList.add("open");
    fitPop(allowPop);
    setTimeout(() => allowInput.focus(), 0);
  }
  var close2 = () => allowPop.classList.remove("open");
  function mountAllowed() {
    render(() => createComponent(For, {
      get each() {
        return items();
      },
      get fallback() {
        return _tmpl$131();
      },
      children: (cmd, i) => (() => {
        var _el$2 = _tmpl$239();
        var _el$3 = _el$2.firstChild;
        var _el$4 = _el$3.nextSibling;
        setAttribute(_el$2, "data-tip", cmd);
        insert(_el$3, cmd);
        _el$4.addEventListener("click", (e) => {
          e.stopPropagation();
          save2(items().filter((_, at2) => at2 !== i()), "Removed " + cmd);
        });
        setAttribute(_el$4, "data-tip", "Remove " + cmd);
        setAttribute(_el$4, "aria-label", "Remove " + cmd);
        return _el$2;
      })()
    }), allowTags);
    show2([]);
    byId("allowAddBtn").onclick = add2;
    allowInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        add2();
      }
    });
    byId("allowClose").onclick = close2;
    byId("allowAll").onclick = () => {
      close2();
      openSettings("allowCommands");
    };
    allowPop.addEventListener("click", (e) => e.stopPropagation());
    document.addEventListener("click", close2);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && allowPop.classList.contains("open")) {
        close2();
        input.focus();
      }
    });
  }

  // src/panel/views/Report.ts
  var { renderMarkdown: renderMarkdown6 } = window.mentatMd;
  var REPORT_SHOW = 450;
  var inCode = (text2) => text2.split("```").length % 2 === 0;
  function whole(text2) {
    const out = [];
    for (const part4 of text2.split(/\n\s*\n/)) {
      const last2 = out.at(-1);
      if (last2 !== void 0 && inCode(last2)) out[out.length - 1] = last2 + "\n\n" + part4;
      else out.push(part4);
    }
    return out;
  }
  function cut(text2, at2) {
    const lines = text2.split("\n"), row2 = text2.slice(0, at2).split("\n").length - 1;
    if (lines[row2]?.startsWith("|") && !inCode(text2.slice(0, at2))) {
      let first2 = row2;
      while (lines[first2 - 1]?.startsWith("|")) first2--;
      return lines.slice(0, Math.max(row2, first2 + 3)).join("\n") + "\n\n…";
    }
    const start = text2.slice(0, at2).replace(/\s+\S*$/, "");
    if (!inCode(start)) return start + "…";
    const line3 = start.lastIndexOf("\n");
    return (line3 > start.lastIndexOf("```") ? start.slice(0, line3) : start) + "\n…\n```";
  }
  function reportHtml(text2, job) {
    const t = text2.trim();
    if (!job || t.length <= REPORT_SHOW) return renderMarkdown6(t, false);
    const blocks = whole(t);
    let head = blocks[0] ?? "", i = 1;
    if (head.length > 500) head = cut(head, 400);
    else for (let b = blocks[i]; b !== void 0; b = blocks[++i]) {
      if (/:\s*$/.test(head)) {
        const long = head.length + b.length > 500;
        head += "\n" + (long ? cut(b, Math.max(400 - head.length, 100)) : b);
        if (long) {
          i++;
          break;
        }
      } else if (/^```/.test(b) || head.length + b.length > REPORT_SHOW) break;
      else head += "\n\n" + b;
    }
    if (i >= blocks.length) return renderMarkdown6(t, false);
    return renderMarkdown6(head, false) + '<button class="full-report" data-job="' + job.id + '">Full report</button>';
  }

  // src/panel/notify.ts
  var shown5 = null;
  function notify(title, body3, ended3) {
    if (ended3 && (s.busy || s.queuedTasks.some((t) => t.sent))) return;
    seen2();
    try {
      if (Notification.permission !== "granted") return;
      shown5 = new Notification(title, { body: body3, silent: true });
      shown5.onclick = () => {
        window.focus();
        post({ type: "show_chat" });
      };
    } catch {
    }
  }
  function seen2() {
    shown5?.close();
    shown5 = null;
  }

  // src/panel/on.ts
  var { renderMarkdown: renderMarkdown7 } = window.mentatMd;
  var OF_A_RUN = /* @__PURE__ */ new Set([
    "restored",
    "rewound",
    "edit_confirm",
    "reaction",
    "note",
    "orch_reply",
    "steered",
    "think",
    "say",
    "job_start",
    "checklist",
    "plan",
    "worktree",
    "checkpoint",
    "worker_reply",
    "info",
    "progress",
    "tool_start",
    "tool_end",
    "tool_output",
    "touched",
    "run_start",
    "secret_found",
    "heartbeat",
    "usage",
    "approve_edit",
    "approve_command",
    "approve_access",
    "ask",
    "ssh_prompt",
    "skipped",
    "card_answered",
    "cancelled",
    "error",
    "done"
  ]);
  function on(ev) {
    switch (ev.type) {
      case "hosts":
        onHosts(ev);
        return;
      case "ssh_activity":
        onSshActivity(ev);
        return;
      case "ssh_job_end":
        return;
      // the extension shows a notice when the panel is hidden
      case "context":
      case "context_changed":
        onContext(ev);
        return;
      case "settings":
        onSettings(ev.msg);
        return;
      case "details":
        onDetails(ev);
        return;
      case "details_act":
        onDetailsAct(ev.key);
        return;
      case "details_show":
        if (ev.tab === "cx") cxOpen();
        else ovOpen(ev.tab);
        return;
      case "diff_shown":
        put2((x) => {
          x.shownDiff = ev.id;
        });
        return;
      case "run_shown":
        put2((x) => {
          x.shownRun = ev.mid;
        });
        return;
      case "run_changes":
        onRunChanges(ev);
        return;
      case "follow":
        setFollowing(ev.on === void 0 ? null : { on: ev.on, dot: !!ev.dot });
        return;
      case "open_settings":
        openSettings(ev.key);
        return;
      case "close_settings":
        closeSettings();
        return;
      case "looking":
        look(ev.on);
        if (ev.on) seen2();
        return;
      case "notify":
        notify(ev.title, ev.text, ev.ended);
        return;
    }
    v.lastEventAt = Date.now();
    if ((ev.type === "cancelled" || ev.type === "error" || ev.type === "info") && (ev.gone || ev.type === "cancelled" && ev.back)) v.clearsDrawn = 0;
    if (v.clearsDrawn && OF_A_RUN.has(ev.type)) return;
    switch (ev.type) {
      case "ready":
        onReady(ev);
        break;
      case "mode":
        onMode(ev);
        break;
      case "incognito":
        setIncognito(!!ev.on);
        break;
      case "sessions":
        onSessions(ev);
        save({ chats: !!ev.sessions?.length });
        syncHint();
        break;
      case "restored":
        onRestored(ev);
        break;
      case "asked":
        if (ev.steered) {
          keepSaid();
          resetAssistant();
        }
        addUserMsg(ev.text, ev.images, ev.mid, ev.at);
        if (!s.busy) {
          setBusy(true);
          ensureWork();
          v.runStart = v.workStart = ev.at;
        } else if (ev.steered) ensureWork();
        break;
      case "cleared":
        ovNewChat();
        if (!ev.fresh && v.clearsDrawn) {
          v.clearsDrawn--;
          if (s.welcome) {
            if (ev.first !== void 0) setFirst(ev.first);
            offerFirst();
          }
        } else {
          if (ev.first !== void 0) setFirst(ev.first);
          emptyChat(!!ev.fresh);
          if (ev.fresh) closeSettings();
        }
        break;
      case "chats_act":
        chatsAct(ev.act, ev.id);
        return;
      case "sides":
        document.body.classList.toggle("split", ev.split);
        document.body.classList.toggle("swapped", ev.swapped);
        return;
      case "keyboard":
        takeKeyboard(ev.late);
        return;
      case "chats_shown":
        document.body.classList.toggle("chats-away", !ev.on);
        return;
      case "rail_style":
        onRailStyle(ev.value);
        break;
      case "starters":
        onStarters(ev);
        break;
      case "starters_menu_request":
        onStartersMenuRequest();
        break;
      case "repo_hints":
        onRepoHints(ev);
        break;
      case "attach_image":
        if (ev.b64) void addPendingImage(ev.b64);
        break;
      case "insert_input":
        closeSettings();
        dropFirst();
        setInput(ev.text, true);
        toInput();
        break;
      case "run_init":
        setInput("/init");
        sendTask();
        break;
      case "open_allow":
        closeSettings();
        openAllow();
        break;
      case "allow_list":
        onAllowList(ev);
        break;
      case "hands_off_menu":
        onHandsOffMenu(ev);
        break;
      case "hands_off_added":
        onHandsOffAdded(ev);
        break;
      case "auto_menu":
        onAutoMenu(ev);
        break;
      case "stats":
        if (ev.stats) onStats(ev.stats);
        break;
      case "usage":
        onUsage(ev);
        break;
      case "edit_confirm":
        editConfirm(ev);
        break;
      case "rewound":
        onRewound(ev);
        break;
      case "reaction": {
        const users = all("user"), at2 = ev.mid ? users.find((u) => u.mid === ev.mid) : users.pop();
        if (at2) addReaction(at2.id, ev.emoji ?? "");
        break;
      }
      case "note":
        addNote2(ev.id, ev.text, ev.charts);
        break;
      case "orch_reply":
        if (!ev.text) break;
        addReply(renderMarkdown7(ev.text, false), ev.text, newLine());
        v.isPlan = s.curMode === "ask";
        updatePlanBtn();
        break;
      case "mode_note":
        onModeNote(ev);
        break;
      case "steered":
        onSteered(ev.ids ?? []);
        break;
      case "think":
        put2((x) => {
          x.curAction = "Thinking";
        });
        if (s.curJob) jobEvent(s.curJob, ev);
        else if (s.busy) v.pendingThink = (v.pendingThink + (ev.text || "")).slice(-2e4);
        break;
      case "say":
        if (s.busy && (s.curJob || s.hasOrchestrator)) {
          jobEvent(ensureJob(), ev);
          break;
        }
        ensureReply();
        v.curRaw += ev.text;
        renderStable();
        break;
      case "job_start":
        if (s.busy) startJob(ev.title || shortTitle(lastUserText()), ev.ack || "", ev.job, ev.at);
        break;
      case "checklist":
      case "plan":
        if (s.busy) jobEvent(ensureJob(), ev);
        break;
      case "worktree":
      case "checkpoint": {
        const id = s.curJob || v.cpJob;
        if (id) {
          jobEvent(id, ev);
          if (ev.type === "checkpoint" || ev.branch) v.cpJob = id;
        }
        break;
      }
      case "worker_reply":
        jobEvent(Number(ev.job), { type: "reply", text: ev.text || "" });
        break;
      case "split_closed":
        put2((x) => {
          x.editorJob = 0;
        });
        break;
      case "secret_found":
        onSecret(ev);
        break;
      case "touched":
        window.mentatMd.addFile(ev.path);
        break;
      case "info":
        onInfo(ev.text || "");
        break;
      case "progress":
        onProgress(ev);
        break;
      case "tool_start":
        v.curPhase = "tool";
        v.toolName = ev.name || "";
        v.toolCmd = ev.detail || "";
        v.cmdOpen = /^(run_command|remote_exec)$/.test(v.toolName);
        put2((x) => {
          x.curAction = TOOL_LABELS[v.toolName] || v.toolName;
        });
        if (s.busy) jobEvent(ensureJob(), ev);
        renderLive();
        break;
      case "tool_end":
        v.cmdOpen = false;
        jobEvent(s.curJob, ev);
        break;
      case "tool_output": {
        const text2 = cleanOut(ev.text);
        if (text2) jobEvent(s.curJob, { type: "tool_output", text: text2 });
        break;
      }
      case "run_start":
        dropOpen();
        if (!s.busy) setBusy(true);
        jobEvent(ensureJob(), ev);
        break;
      // not busy: a second message, whose run begins after the first one's answer
      case "heartbeat":
        if (ev.what === "person" && v.curPhase !== "person") waitingOnPerson();
        renderLive();
        stepWaiting(ev.what === "person");
        break;
      case "approve_edit":
      case "approve_command":
      case "approve_access":
      case "ask":
      case "ssh_prompt":
        addCard(ev);
        break;
      case "skipped":
        skipCard(ev.id);
        seen2();
        break;
      case "card_answered":
        typedAnswer(ev);
        seen2();
        break;
      case "cancelled":
        onCancelled(ev);
        break;
      case "error":
        if (s.editing) cancelEdit();
        putJob(s.curJob, (j) => {
          j.waited = ev.waited ?? 0;
        });
        endJob("failed", "Error", ev.text);
        setBusy(false);
        keepSaid();
        resetAssistant();
        addError(ev.text || "");
        break;
      case "done":
        onDone(ev);
        break;
    }
  }
  function onReady(ev) {
    v.clearsDrawn = 0;
    if (typeof ev.orchestrator === "boolean") put2((x) => {
      x.hasOrchestrator = ev.orchestrator === true;
    });
    if (typeof ev.incognito === "boolean") setIncognito(ev.incognito);
    if (!s.busy) post({ type: "list_sessions" });
    window.mentatMd.setRepo(ev.repo ?? null);
    setModel(ev.model || "");
    save({ model: s.modelName });
    put2((x) => {
      x.curMode = ev.mode || (ev.plan ? "ask" : v.pickedMode || "edit");
    });
    v.isPlan = s.curMode === "ask";
    updatePlanBtn();
  }
  function onMode(ev) {
    put2((x) => {
      if (ev.mode) x.curMode = ev.mode;
      if (ev.preset) x.autoPreset = ev.preset;
      x.handsOffFolders = x.curMode === "hands-off" && ev.folders ? ev.folders : null;
    });
    v.isPlan = !!ev.plan;
    updatePlanBtn();
  }
  function onRailStyle(value) {
    for (const x of ["line", "dots", "stars", "resonance", "stitch"]) document.body.classList.toggle("rail-" + x, x === value);
    chat.sync();
    workerView.sync();
  }
  function onUsage(ev) {
    const used = Number(ev.prompt_tokens) || 0;
    put2((x) => {
      x.ctxTotal = Number(ev.context) || x.ctxTotal;
      x.ctxEstimate = 0;
    });
    setRing(used, false);
    if (s.curJob) {
      putJob(s.curJob, (j) => {
        j.ctx = { used, total: s.ctxTotal };
      });
      jobChanged(s.curJob);
    }
  }
  function setPastJobs(chat2) {
    put2((x) => {
      x.pastJobs = chat2?.jobs ?? [];
    });
  }
  function dropRuns() {
    setReplyQuote("");
    closeSplit();
    hidePop();
    v.cpJob = 0;
    jobEvents.clear();
    put2((x) => {
      x.editing = null;
      x.curJob = 0;
      x.jobs = [];
    });
    resetAssistant();
    setBusy(false);
    put2((x) => {
      x.queuedTasks = [];
      x.queuePaused = false;
    });
  }
  function onRunChanges(ev) {
    const files = ev.files ?? [], sum = (k) => files.reduce((n, f) => n + (f.at === "big" ? 0 : f[k] ?? 0), 0);
    put2((x) => {
      x.runs[ev.mid] = { files: files.length, undone: files.filter((f) => f.at === "was").length, added: sum("added"), removed: sum("removed"), why: ev.why ?? "" };
    });
  }
  function onRestored(ev) {
    const at2 = !ev.run && s.busy ? s.log.findIndex((i) => i.id === v.runAsk) : -1, sent2 = at2 < 0 ? [] : s.log.slice(at2);
    if (at2 > 0 && s.log.slice(0, at2).some((i) => i.k === "user")) return;
    if (ev.run?.length) {
      dropRuns();
      clearLog();
    }
    if (ev.run?.length || ev.messages?.length) dropFirst();
    window.mentatMd.setFiles(ev.chat?.files ?? []);
    if (ev.messages?.length) {
      setReplyQuote("");
      renderHistory(ev.messages, sent2);
    }
    setPastJobs(ev.chat);
    const off = ev.now ? Date.now() - ev.now : 0;
    replay(() => {
      for (const e of ev.run ?? []) on(Object.assign({}, e, { at: e.at + off }));
    });
    if (ev.queue?.length) put2((x) => {
      x.queuedTasks = (ev.queue ?? []).map((t) => ({ ...t, sent: t.sent && s.busy }));
      x.queuePaused = !!ev.paused || !s.busy;
    });
  }
  function onRewound(ev) {
    dropRuns();
    if (ev.messages?.length) renderHistory(ev.messages);
    else {
      clearWelcome();
      clearLog();
      forgetPrompts();
    }
    setPastJobs(ev.chat);
    remember(ev.text || "");
    if (ev.note) add({ k: "rewound", text: ev.note.charAt(0).toUpperCase() + ev.note.slice(1) });
    submitTask(ev.text || "", ev.images ?? [], "");
  }
  function onModeNote(ev) {
    if (s.welcome) {
      flashWelcomeNote(ev);
      return;
    }
    add({ k: "mode", text: ev.text || "", handsOff: ev.mode === "hands-off", folders: ev.folders ?? [] });
    scroll();
  }
  function onSteered(ids2) {
    for (const id of ids2) {
      const t = s.queuedTasks.find((x) => x.id === id);
      if (!t) continue;
      const text2 = t.text, images = [...t.images], started = v.runStart;
      put2((x) => {
        x.queuedTasks = x.queuedTasks.filter((q) => q.id !== id);
      });
      keepSaid();
      resetAssistant();
      addUserMsg(text2, images, "", Date.now());
      if (s.busy) v.runStart = started;
      else setBusy(true);
      ensureWork();
    }
    queueChanged();
  }
  function onInfo(text2) {
    if (!s.busy) {
      addReply(window.mentatMd.escHtml(text2));
      return;
    }
    if (/^→ /.test(text2)) {
      v.curPhase = "tool";
      v.toolCmd = text2.slice(2);
      v.toolName = v.toolCmd.split("(")[0] ?? "";
    } else if (/^\$ /.test(text2)) {
      v.curPhase = "tool";
      v.toolName = "run_command";
      v.toolCmd = text2.slice(2);
    } else if ((v.curPhase === "tool" || v.cmdOpen) && /^  /.test(text2)) jobEvent(s.curJob, { type: "tool_output", text: cleanOut(text2.slice(2)) });
    else if (text2.trim()) jobEvent(ensureJob(), { type: "info", text: text2.trim() });
    const action2 = v.curPhase === "tool" && TOOL_LABELS[v.toolName] || text2.replace(/^[|]$/g, "").slice(0, 60);
    put2((x) => {
      x.curAction = action2;
      if (v.workStart) x.live.action = action2;
    });
  }
  function endJob(status2, how, text2 = "") {
    const id = s.curJob;
    if (id) {
      finishJob(id, status2);
      jobEvent(id, { type: "end", how, text: text2 });
    }
    return id;
  }
  function nextInQueue() {
    if (!s.queuePaused && s.queuedTasks.length && !s.queuedTasks.some((t) => t.sent)) sendNextQueued();
    else queueChanged();
  }
  function takeBack(text2) {
    const at2 = s.log.findIndex((i) => i.id === v.runAsk), tail = at2 < 0 ? [] : s.log.slice(at2), back2 = tail.filter((i) => i.k === "user");
    const images = back2.flatMap((i) => i.images), words2 = back2.map((i) => i.text).join("\n") || (back2.length ? "" : text2);
    for (const i of tail) drop(i.id);
    resetAssistant();
    setBusy(false);
    put2((x) => {
      x.pendingImages.unshift(...images);
      for (const t of x.queuedTasks) t.sent = false;
      x.queuePaused = x.queuedTasks.length > 0;
    });
    flush();
    if (!s.log.length) showWelcome(false);
    chat.sync();
    listChats();
    if (words2) setInput(words2, true);
    toInput();
  }
  var toInput = () => {
    if (!document.activeElement?.closest("#term")) input.focus();
  };
  function onCancelled(ev) {
    if (ev.idle && !s.busy) return;
    if (ev.back) {
      takeBack(ev.text || "");
      return;
    }
    keepSaid();
    chat.still(() => {
      put2((x) => {
        for (const i of x.log) {
          if (i.k === "card" && i.state === "open") i.state = "cancelled";
          if (i.k === "confirm") i.cancelled = true;
        }
      });
      flush();
    });
    const acts = actionsSummary(ev.actions), hadWork = v.workStart > 0, start = v.runStart || v.workStart, waited = ev.waited ?? 0, mid = midOf(v.runAsk);
    putJob(s.curJob, (j) => {
      j.acts = acts;
      j.waited = waited;
      j.pr = ev.actions?.findLast((a) => a.url)?.url ?? "";
    });
    const ran = endJob("stopped", "Stopped", ev.text);
    setBusy(false);
    resetAssistant();
    if (ran || hadWork || ev.text) addFoot("Stopped", start && start + waited, ran ? void 0 : ev.actions, mid);
    put2((x) => {
      x.queuePaused = x.queuedTasks.length > 0;
    });
  }
  function onDone(ev) {
    const text2 = (ev.text || "").trim();
    if (ev.reacted && !text2) {
      if (v.curReply && !v.curRaw.trim() && !s.curJob) drop(v.curReply);
      closeDone(endJob("done", "Done"));
      setBusy(false);
      resetAssistant();
      nextInQueue();
      return;
    }
    const job = curJob();
    const wrote = !!v.curReply && userAfter(v.curReply);
    if (job && text2 && v.curReply && (wrote || noteAfter(v.curReply))) {
      const said2 = v.curRaw.trim();
      settleReply(said2 ? renderMarkdown7(said2, false) : "", said2);
      const fresh3 = newLine();
      if (wrote) add({ k: "head", title: job.title, ask: job.ask, fresh: fresh3 });
      addReply(reportHtml(text2, job), text2, wrote ? void 0 : fresh3);
    } else if (v.curReply) {
      let out = v.curRaw.trim();
      if (text2 && !out.endsWith(text2)) out = (out ? out + "\n\n" : "") + text2;
      settleReply(reportHtml(out, job), out);
    } else if (text2) addReply(reportHtml(text2, job), text2, newLine());
    if (text2) addCharts(ev.charts);
    const left3 = ev.unfinished ?? [], unfinished = left3.length > 0 || /^(\*\*)?not finished/i.test(text2);
    const acts = actionsSummary(ev.actions), hadWork = v.workStart > 0, start = v.runStart || v.workStart, waited = ev.waited ?? 0, mid = midOf(v.runAsk);
    putJob(s.curJob, (j) => {
      j.acts = acts;
      j.waited = waited;
      j.pr = ev.actions?.findLast((a) => a.url)?.url ?? "";
    });
    closeDone(endJob(unfinished ? "unfinished" : "done", unfinished ? "Not finished" : "Done", text2));
    setBusy(false);
    resetAssistant();
    if (job || hadWork || ev.actions?.length || left3.length) addFoot(unfinished ? "Not finished" : "Done", start && start + waited, job ? void 0 : ev.actions, mid);
    nextInQueue();
  }

  // src/panel/testhook.ts
  var each = (root2, sel) => Array.from(root2.querySelectorAll(sel));
  var flat = (e) => (e?.textContent ?? "").replace(/\s+/g, " ").trim();
  var mark = (m2) => m2.querySelector(":scope > .msg-react")?.textContent ?? "";
  var said = (m2) => {
    const r = mark(m2), t = flat(m2);
    return r && t.endsWith(r) ? t.slice(0, -r.length) : t;
  };
  var shown6 = (e) => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== "hidden";
  var name = (b) => b.getAttribute("aria-label") || b.textContent.trim();
  var enabled = (b) => !(b instanceof HTMLButtonElement && b.disabled);
  var place4 = (e) => {
    const r = e.getBoundingClientRect();
    return [Math.round(r.left), Math.round(r.width)];
  };
  var pageRows = (cls, page2, row2) => document.body.classList.contains(cls) ? each(byId(page2), ".ov-sec").map((x) => x.id + ":" + x.querySelectorAll(row2).length).join(",") : "";
  var chipOf = (id) => log.querySelector('.wchip[data-job="' + id + '"]');
  var lastChange = Date.now();
  function state() {
    return {
      busy: s.busy,
      mode: s.curMode,
      phase: v.curPhase,
      stopping: s.stopping,
      logoPlays: logoPlays(),
      restPlays: restPlays(),
      queue: s.queuedTasks.map((t) => ({ text: t.text, mode: t.mode, sent: t.sent })),
      paused: s.queuePaused,
      live: shown6(document.getElementById("liveStatus")) ? flat(document.getElementById("liveStatus")).slice(0, 200) : "",
      stall: shown6(byId("stallBar")),
      cards: each(log, ".card").map((c) => ({ text: flat(c).slice(0, 200), buttons: each(c, "button:not(.card-head)").filter(enabled).map(name) })),
      jobs: s.jobs.map((j) => {
        const chip = chipOf(j.id);
        return {
          id: j.id,
          title: j.title,
          status: j.status,
          chip: flat(chip),
          h: Math.round(chip?.getBoundingClientRect().height ?? 0),
          steps: jobSteps(j).map((x) => x.state + ":" + x.text),
          events: jobEvents.get(j.id)?.length ?? 0,
          branch: j.branch,
          cps: j.cps.map((c) => c.label),
          ack: itemEl.get(j.home)?.querySelector(".ack")?.textContent ?? ""
        };
      }),
      pop: s.pop ? flat(popEl()) : "",
      split: s.splitJob,
      editorJob: s.editorJob,
      context: pageRows("cx-open", "cxBody", ".cx-row:not(.cx-new)"),
      overview: pageRows("ov-open", "ovBody", ".ov-row"),
      ovBadge: byId("ovBtnN").textContent,
      worker: s.splitJob ? workerView.state() : null,
      workerShown: workerViewEl.getClientRects().length > 0,
      workerRect: s.splitJob ? place4(workerViewEl) : null,
      logRect: place4(log),
      messages: each(log, ".msg").map((m2) => ({
        role: m2.classList.contains("user") ? "user" : "assistant",
        text: said(m2).slice(0, 300),
        reaction: mark(m2)
      })),
      editing: editBox()?.value ?? null,
      notes: all("rewound").map((n) => n.text),
      input: input.value,
      images: s.pendingImages.length,
      incognito: s.incognito,
      recent: s.pastChats.map((x) => x.title || "Untitled chat"),
      reHeads: each(log, ".re-head").map((h) => ({ text: h.textContent.trim(), h: Math.round(h.getBoundingClientRect().height), below: h.nextElementSibling?.textContent ?? "" })),
      flash: each(log, ".msg.user.re-flash").map((u) => u.textContent.trim()).join("|"),
      scroll: { away: Math.round(log.scrollHeight - log.scrollTop - log.clientHeight), auto: chat.auto }
    };
  }
  function mountTestHook() {
    new MutationObserver((muts) => {
      const live = document.getElementById("turnLive");
      if (muts.some((m2) => !live?.contains(m2.target))) lastChange = Date.now();
    }).observe(document.body, { childList: true, subtree: true, attributes: true, characterData: true });
    window.__mentat = {
      /** Always show the first quote and count as looked at, so a screenshot is the same every run (scripts/mockups). */
      pin() {
        v.quotePin = 0;
        save({ quotePin: 0 });
        pinWelcome();
        pinLook(true);
        return true;
      },
      /** Is the person looking at the chat? null: VS Code says it. */
      look(on2) {
        pinLook(on2);
        return true;
      },
      /** True once the panel has been still for ms, the logo is at rest and the Overview badge matches the cards. */
      quiet(ms = 400) {
        ovBadge();
        return !logoPlaying() && !restPlaying() && Date.now() - lastChange >= ms;
      },
      state,
      send(text2) {
        setInput(text2);
        sendTask();
      },
      stop() {
        stopRun();
      },
      /** The host's own new chat: nothing is typed in the panel. */
      clear() {
        post({ type: "clear" });
        return true;
      },
      /** Takes the newest card out of the chat, unanswered. */
      dropCard() {
        const c = all("card").pop();
        if (c) drop(c.id);
        return !!c;
      },
      replyWorker(text2) {
        workerView.reply(text2);
      },
      undoTo(label) {
        const row2 = each(document, ".wpop .wp-cp").find((r) => r.textContent.includes(label)), b = row2?.querySelector(".wp-undo");
        const can = !!b && !b.disabled;
        if (can) b.click();
        return can;
      },
      clickReHead(i) {
        const h = each(log, ".re-head")[i];
        h?.click();
        return !!h;
      },
      hoverJob(i) {
        const j = s.jobs[i];
        if (j) showPop(j.id, true);
        return !!j;
      },
      context(m2) {
        cxSend(m2);
        return true;
      },
      openChat(i) {
        post({ type: "load_session", id: s.pastChats[i]?.id });
      },
      clickCard(label) {
        const b = each(log, ".card button").reverse().find((x) => enabled(x) && name(x).startsWith(label));
        b?.click();
        return !!b;
      }
    };
  }

  // src/panel/views/Gilb.tsx
  var _tmpl$139 = /* @__PURE__ */ template(`<svg height=20 shape-rendering=crispEdges>`);
  var _tmpl$240 = /* @__PURE__ */ template(`<svg><path></svg>`, 2);
  var _tmpl$327 = /* @__PURE__ */ template(`<u>`);
  var _tmpl$426 = /* @__PURE__ */ template(`<i><b>`);
  var W2 = 16;
  var H3 = 20;
  var LEFT3 = 5;
  var INK = [
    "l",
    "b",
    "d",
    "r",
    "m",
    "s",
    "x",
    "n"
  ];
  var MOUTH = {
    open: [
      "",
      ".mmmm.",
      ".mmmm.",
      "..mm.."
    ],
    half: [
      "",
      "",
      ".mmmm."
    ],
    shut: [
      "",
      "",
      "..mm.."
    ],
    flat: [
      "",
      "",
      "",
      ".mmmm."
    ],
    smile: [
      "",
      "",
      ".m..m.",
      "..mm.."
    ],
    nod: [
      "",
      "",
      "",
      ".m..m.",
      "..mm.."
    ],
    frown: [
      "",
      "",
      "..mm..",
      ".m..m."
    ],
    call: [
      "",
      ".nnnn.",
      ".nnnn.",
      "..nn.."
    ]
  };
  function pose(up, mouth, bend = () => 0, more2 = []) {
    const g2 = Array.from({ length: H3 }, () => Array.from({ length: W2 }, () => "."));
    const lay = (left3, y, row2) => [...row2].forEach((c, i) => {
      const to = g2[y];
      if (to && c !== ".") to[left3 + i] = c;
    });
    for (let r = 0; r < up; r++) {
      lay(LEFT3 + bend(r), H3 - up + r, r === 0 ? ".lbbb." : r > 4 && r % 2 ? "rrrrrr" : "bbbbbd");
      lay(LEFT3 + bend(r), H3 - up + r, MOUTH[mouth][r] ?? "");
    }
    lay(4, H3 - 2, "s");
    lay(2, H3 - 1, "sss");
    lay(11, H3 - 1, "s.s");
    for (const [x, y, row2] of more2) lay(x, y, row2);
    return g2;
  }
  var SPARK2 = [
    [
      7,
      0,
      "nn"
    ],
    [
      6,
      1,
      "nnnn"
    ],
    [
      4,
      2,
      "n..nn..n"
    ]
  ];
  var CROSS = [
    [
      1,
      5,
      "x.x"
    ],
    [
      2,
      6,
      "x"
    ],
    [
      1,
      7,
      "x.x"
    ]
  ];
  var over = (n) => (row2) => Math.max(0, n - Math.floor(row2 / 2));
  var REST = pose(5, "shut");
  var STILL = pose(11, "shut");
  var SMILE = pose(11, "smile");
  var NOD = pose(10, "nod");
  var CHEW = [
    pose(11, "half"),
    pose(12, "open", (row2) => row2 < 4 ? 1 : 0, [[
      3,
      13,
      "s"
    ], [
      12,
      11,
      "s"
    ]]),
    pose(12, "open", void 0, [
      [
        2,
        15,
        "s"
      ],
      [
        13,
        14,
        "s"
      ],
      [
        12,
        9,
        "s"
      ]
    ])
  ];
  var FRAMES = {
    rest: [REST],
    work: [
      ...CHEW,
      ...CHEW,
      pose(11, "half"),
      ...Array.from({ length: 9 }, () => STILL)
    ],
    needs: [
      pose(10, "open"),
      pose(14, "call"),
      pose(16, "call", void 0, SPARK2),
      pose(15, "call", void 0, SPARK2)
    ],
    done: [
      SMILE,
      NOD,
      pose(12, "smile"),
      NOD,
      SMILE,
      pose(9, "smile"),
      pose(7, "shut"),
      REST
    ],
    failed: [
      pose(11, "flat"),
      pose(11, "frown", over(1)),
      pose(10, "frown", over(2)),
      pose(9, "frown", over(3)),
      pose(9, "frown", over(3), CROSS)
    ]
  };
  function paths(frames) {
    const d = /* @__PURE__ */ new Map();
    frames.forEach((g2, f) => g2.forEach((row2, y) => {
      for (let x = 0, e = 0; x < W2; x = e) {
        const c = row2[x] ?? ".";
        for (e = x + 1; row2[e] === c; ) e++;
        if (c !== ".") d.set(c, (d.get(c) ?? "") + `M${f * W2 + x} ${y}h${e - x}v1h${x - e}z`);
      }
    }));
    return INK.flatMap((ink) => {
      const at2 = d.get(ink);
      return at2 ? [{
        ink,
        d: at2
      }] : [];
    });
  }
  var MOODS = [
    "rest",
    "work",
    "needs",
    "done",
    "failed"
  ];
  var Strip2 = (p) => (() => {
    var _el$ = _tmpl$139();
    insert(_el$, createComponent(For, {
      get each() {
        return paths(FRAMES[p.mood]);
      },
      children: (x) => (() => {
        var _el$2 = _tmpl$240();
        effect2(() => {
          return {
            e: "gk-" + x.ink,
            t: x.d
          };
        }, ({ e, t }, _p$) => {
          className(_el$2, e, _p$?.e);
          t !== _p$?.t && setAttribute(_el$2, "d", t);
        });
        return _el$2;
      })()
    }));
    effect2(() => {
      return {
        e: "gilb-" + p.mood,
        t: FRAMES[p.mood].length * W2,
        a: `0 0 ${FRAMES[p.mood].length * W2} ${H3}`
      };
    }, ({ e, t, a }, _p$) => {
      className(_el$, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$, "width", t);
      a !== _p$?.a && setAttribute(_el$, "viewBox", a);
    });
    return _el$;
  })();
  function mood() {
    if (s.busy && s.stopping) return "rest";
    if (ovPending().length || s.busy && s.live.needs) return "needs";
    if (s.busy) return s.live.play ? "rest" : "work";
    const last2 = s.log.findLast((i) => i.k === "error" || i.k === "foot" || i.k === "user");
    if (last2?.k === "error" || last2?.k === "foot" && last2.cls === "unfinished") return "failed";
    return last2?.k === "foot" && !last2.cls ? "done" : "rest";
  }
  var SAYS = {
    rest: "Gilb is resting",
    work: "Gilb is working",
    needs: "Gilb needs you",
    done: "Gilb is done",
    failed: "Gilb hit a problem"
  };
  var GAP = 10;
  var AWAY = 60;
  function gilbOn(at2, { mood: mood2, seat: wish = GAP, left: left3, right, fits }) {
    let body3, path;
    render(() => [(() => {
      var _el$3 = _tmpl$327();
      ref(() => {
        return (e) => {
          path = e;
        };
      }, _el$3);
      return _el$3;
    })(), (() => {
      var _el$4 = _tmpl$426();
      var _el$5 = _el$4.firstChild;
      addEvent(_el$4, "click", dive);
      _el$4.addEventListener("mousedown", (e) => {
        e.preventDefault();
      });
      ref(() => {
        return (e) => {
          body3 = e;
        };
      }, _el$5);
      insert(_el$5, createComponent(For, {
        each: MOODS,
        children: (m2) => createComponent(Strip2, { mood: m2 })
      }));
      effect2(() => SAYS[mood2()], (_v$, _$p) => {
        _v$ !== _$p && setAttribute(_el$4, "data-tip", _v$);
      });
      return _el$4;
    })()], at2);
    watch(mood2, (m2) => {
      at2.dataset.mood = m2;
    });
    let first2 = wish, last2 = wish, seat = wish;
    const sit = () => {
      const edge = at2.getBoundingClientRect();
      if (!edge.width) return;
      const moved = seat !== first2;
      first2 = Math.max(first2, right ? Math.ceil(edge.right - right.getBoundingClientRect().left) + GAP : 0);
      last2 = Math.floor(edge.right - (left3?.getBoundingClientRect().right ?? edge.left)) - GAP - W2;
      seat = moved ? Math.max(first2, Math.min(seat, last2)) : first2;
      at2.style.setProperty("--seat", seat + "px");
      at2.classList.toggle("fits", last2 >= first2);
      fits?.(last2 >= first2);
    };
    const sizes2 = new ResizeObserver(sit);
    for (const e of [
      at2,
      right,
      left3
    ]) if (e) sizes2.observe(e);
    const elsewhere = () => {
      const near = Math.max(0, seat - AWAY - first2), far = Math.max(0, last2 - AWAY - seat), to = Math.random() * (near + far);
      if (!near && !far) return last2 - seat > seat - first2 ? last2 : first2;
      return Math.round(to < near ? first2 + to : seat + AWAY + to - near);
    };
    const sink = () => body3.getAnimations()[0], dig = () => path.getAnimations({ subtree: true })[0];
    const after = (a, next) => {
      if (a) a.finished.then(next, next);
      else next();
    };
    function dive() {
      if (at2.dataset.dive) return;
      const was = seat;
      delete at2.dataset.path;
      at2.dataset.dive = "down";
      after(sink(), () => {
        seat = elsewhere();
        sit();
        const way = Math.abs(seat - was);
        at2.dataset.to = seat > was ? "left" : "right";
        for (const [name2, value] of [
          ["from", Math.min(seat, was) + W2 / 2 + "px"],
          ["way", way + "px"],
          ["go", 200 + 2 * way + "ms"],
          ["bits", `steps(${Math.max(1, Math.round(way / 3))})`]
        ]) path.style.setProperty("--" + name2, value ?? "");
        at2.dataset.dive = "go";
        after(dig(), () => {
          at2.dataset.dive = "up";
          after(sink(), () => {
            delete at2.dataset.dive;
            at2.dataset.path = "fades";
            after(dig(), () => {
              if (!at2.dataset.dive) delete at2.dataset.path;
            });
          });
        });
      });
    }
  }
  function mountGilb() {
    const right = document.querySelector(".status-cluster"), left3 = document.querySelector(".mode-seg");
    if (right && left3) gilbOn(byId("gilb"), {
      mood,
      seat: 108,
      left: left3,
      right,
      fits: (room) => {
        document.body.classList.toggle("gilb-on", room);
        if (s.gilb !== room) put2((x) => {
          x.gilb = room;
        });
      }
    });
  }

  // src/panel/main.tsx
  for (const mount2 of [
    mountLog,
    mountPickQuote,
    mountStepPop,
    mountModeStrip,
    mountQueueBar,
    mountLiveLine,
    mountGilb,
    mountUsage,
    mountHosts,
    mountAllowed,
    mountModelMenu,
    mountAttach,
    mountComposer,
    mountModePop,
    mountOverview,
    mountSide,
    mountContext,
    mountSettings,
    mountWelcome,
    mountFirst,
    mountTestHook
  ]) mount2();
  listen(on);
  document.body.classList.remove("boot");
  post({ type: "webview_ready" });

  // src/panel/selftest.tsx
  var selftest_exports = {};
  __export(selftest_exports, {
    draws: () => draws
  });

  // src/shared/selftest.tsx
  var _tmpl$140 = /* @__PURE__ */ template(`<button type=button>`);
  function draws() {
    const [n, setN] = createSignal2(1);
    const box2 = document.createElement("div"), shown7 = [];
    const stop = render(() => (() => {
      var _el$ = _tmpl$140();
      _el$.addEventListener("click", () => setN((x) => x + 1));
      insert(_el$, n);
      effect2(() => n(), (_v$, _$p) => {
        _v$ !== _$p && setAttribute(_el$, "data-n", _v$);
      });
      return _el$;
    })(), box2);
    const button = box2.querySelector("button");
    const look2 = () => {
      flush();
      shown7.push(`${button?.dataset.n}${box2.textContent}`);
    };
    look2();
    setN(5);
    look2();
    button?.click();
    look2();
    stop();
    return shown7.join();
  }

  // src/panel/panel.js
  window.mentatViews = { main: main_exports, selftest: selftest_exports };
})();
