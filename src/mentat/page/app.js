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

  // src/app/Dialogs.tsx
  var Dialogs_exports = {};
  __export(Dialogs_exports, {
    askText: () => askText,
    confirm: () => confirm,
    mountDialogs: () => mountDialogs,
    notice: () => notice,
    pick: () => pick,
    pickFolder: () => pickFolder
  });
  async function pick(_o) {
    return null;
  }
  async function confirm(_text, _yes, _danger = false) {
    return false;
  }
  async function askText(_o) {
    return null;
  }
  async function pickFolder(_o) {
    return null;
  }
  function notice(_n) {
  }
  function mountDialogs() {
  }

  // src/app/Files.tsx
  var Files_exports = {};
  __export(Files_exports, {
    mountFiles: () => mountFiles,
    openChanges: () => openChanges,
    openFile: () => openFile
  });
  function openFile(_path, _line = 0) {
  }
  function openChanges() {
  }
  function mountFiles() {
  }

  // src/app/Left.tsx
  var Left_exports = {};
  __export(Left_exports, {
    mountLeft: () => mountLeft
  });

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
      const s = l !== null;
      for (let e2 = 0; e2 < 2; e2++) {
        if (s) append(l.rn[e2], n[e2]);
        this.rn[e2] = s || t?.[e2].length || this.rn[e2].length ? (t ? t[e2] : []).concat(s ? [] : n[e2], this.rn[e2]) : n[e2];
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
      let l = t.T?.Re, s = t.i === EFFECT_RENDER;
      if ((t.m & (STATUS_PENDING | STATUS_UNINITIALIZED)) === STATUS_PENDING && !(t.l & CONFIG_OVERRIDE) && (reasks(t) || !t.i && l && !l.P && resolveTx(l) === resolveTx(o._parent))) list(t, l = o);
      if (s && e.l & CONFIG_VERDICT) t.l |= CONFIG_VERDICT, t.R &= ~REACTIVE_LANE_DIRTY;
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
  function unlinkSubs(e) {
    const n = e.S;
    const l = e.G;
    const o = e.t;
    const s = e.en;
    if (o !== null) o.en = s;
    else n.Ze = s;
    if (s !== null) s.t = o;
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
    const s = n.R & REACTIVE_RECOMPUTING_DEPS;
    if (s) {
      o = l !== null ? l.G : n.C;
      if (o !== null && o.S === e) {
        o.Ne = n.de;
        return n._ = o;
      }
    }
    const r = e.Ze;
    if (r !== null && r.u === n && (!s || r.Ne === n.de)) return;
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
    walkDependents(e, (o, s) => {
      if (s || // Another dependency may still carry the source. Not marked visited: that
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
  function handleAsync(e, n, t, r) {
    let o = false;
    let s = false;
    if (typeof n === "object" && n !== null) {
      untrack(() => {
        o = n[Symbol.asyncIterator];
        s = !o && isThenable(n);
      });
    }
    if (!s && !o) {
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
      const s2 = holdWorkHook && pendingNodes.some((e2) => e2.ue !== NOT_PENDING);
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
      if (o2 || !s2) flush();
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
      let s2 = false;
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
            s2 = true;
            asyncWrite(r4.value, iterateOrRelease);
          } else {
            u2 = true;
            if (s2) {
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
          s2 = true;
          return iterate();
        }
        return l2 && t3.done;
      };
      const l = iterate();
      f = false;
      return s2 || l;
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
    if (s) {
      let t2 = false, r2 = false, o2, s2 = true;
      n.then((r3) => {
        if (s2) {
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
        if (s2) {
          o2 = e2;
          r2 = true;
        } else {
          handleError(e2);
          settleAutodispose();
        }
      });
      s2 = false;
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
    forEachDependent(e, (o, s) => {
      o.ie = clock;
      if (o.l & CONFIG_REDERIVE || holdWorkHook && (o.l & CONFIG_VERDICT || r && o.l & CONFIG_STAGED_ERROR) && !(r && holdWorkHook(o, e)) || n === STATUS_PENDING && s.Ne !== o.de) {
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
    const s = passLane;
    const r = laneRoot;
    const l = laneStageHook && (laneRoot = t && (s || r));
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
        s?._parent.Pe != s && o2 & REACTIVE_RECOMPUTING_DEPS ? s : null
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
      D = !!(e.R & (l ? s || n || !(e.m & STATUS_PENDING) ? REACTIVE_JOINED | REACTIVE_STAGED_READ : 0 : REACTIVE_JOINED));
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
      if (laneStageHook) setPassLane(s);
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
      const s2 = flushTransaction ?? passTx;
      const r2 = o2 && _ && !n || !!e.T?.Te || // In a flush that joined a hold, a recovery to the last good value is a
      // change of answer (D-41, S-53).
      !!(I && s2) || !!i || // Lane work on a node a held pass created has no screen: its value is a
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
        } else if (t ? !(s2 !== null && (D || creatorPass(A)?.R & REACTIVE_JOINED)) : n && e.ue === NOT_PENDING) {
          e.le = C;
        } else {
          e.ue = C;
          if (S) ext(e).Ve = true;
          if (I) e.T.Te = I;
          if (t) {
            holdNode(e, s2);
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
    if (laneStageHook) setPassLane(s);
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
    const s = E?.transparent ?? false;
    const r = {
      id: inheritId(E, s, context),
      l: (
        // CONFIG_FRAME for a render effect.
        o << 23 | (s ? CONFIG_TRANSPARENT : 0) | (E?.ownedWrite ? CONFIG_OWNED_WRITE : 0) | (E?.sync ? CONFIG_SYNC : 0) | (E?.xe ?? 0) | (snapshotCaptureActive && ownerInSnapshotScope(context) ? CONFIG_IN_SNAPSHOT_SCOPE : 0)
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
    const s = e.ue !== NOT_PENDING;
    if (!s) queuePendingNode(e);
    else if (e.l & CONFIG_HELD && !globalQueue.Y) stashFlushed(e);
    e.ue = o && s && !(e.m & STATUS_UNINITIALIZED || e.T?.Te) && isSame(e, e.le, t) ? e.le : t;
    if (context !== null) notePromotedWrite(e);
    if (e.X !== void 0) e.ie = clock;
    if (s && e.we === notifyEpoch) return t;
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
  setEffectStatusNotify(notifyEffectStatus);

  // node_modules/@solidjs/signals/dist/prod/store/types.js
  var $TRACK = /* @__PURE__ */ Symbol(0);
  var OBJECT_PROTO = Object.prototype;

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

  // node_modules/@solidjs/signals/dist/prod/map.js
  function mapArray(t, e, i) {
    const s = typeof i?.keyed === "function" ? i.keyed : void 0;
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
      Xe: s,
      ct: s || i?.keyed === false ? [] : void 0,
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
  function trySmallMove(t, e, i, s) {
    const n = t.ot;
    const r = t.it - 1;
    const o = [];
    const f = [];
    const h = [];
    let c = 256;
    let a = s;
    let l = s;
    while (a <= r && l <= i - 1) {
      const t2 = n[a];
      const s2 = e[l];
      if (t2 === s2) {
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
        if (n[a + t3] === s2) {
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
    return commitSmallMove(t, e, i, s, o, f, h);
  }
  function commitSmallMove(t, e, i, s, n, r, o) {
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
      for (c = s - 1; (c = f.indexOf(t2, c + 1)) !== -1; ) if (!n.includes(c)) return false;
    }
    const l = t.ht;
    const u = t.ln;
    const d = l.slice(0, i);
    const w = u.slice(0, i);
    for (let t2 = 0; t2 < o.length; t2 += 3) {
      const e2 = o[t2];
      const i2 = o[t2 + 1];
      if (e2 !== i2) {
        for (let s2 = 0; s2 < o[t2 + 2]; s2++) {
          d[i2 + s2] = l[e2 + s2];
          w[i2 + s2] = u[e2 + s2];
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
  function stageRemoval(t, e, i, s, n, r, o, f, h) {
    const c = t.Xe;
    const a = t.ot;
    const l = t.ln;
    const u = [];
    let d = i;
    for (let w = i; w <= n; d++, w++) {
      const n2 = c ? c(e[w]) : e[w];
      while (d <= s && (c ? c(a[d]) : a[d]) !== n2) u.push(l[d++]);
      if (d > s) {
        o.fill(void 0);
        return null;
      }
      r[w] = t.ht[d];
      o[w - i] = l[d];
      if (f) f[w - i] = t.ct[d];
      if (h) h[w - i] = t.lt[d];
    }
    for (; d <= s; d++) u.push(l[d]);
    return u;
  }
  function commitWindow(t, e, i, s, n, r, o, f, h) {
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
    for (p = s; p <= r; p++) {
      c[p] = o[p - s];
      if (a) writeRow(a[p] = f[p - s], e[p]);
      if (l) setSignal(l[p] = h[p - s], p);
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
    for (let s = 0; s < t.it; s++) {
      if (bindings(t.ln[s], 0) === 1) {
        disposeChildren(t.ln[s], true);
        i ||= [t.ot, t.ct, t.lt, t.ln, t.ht = t.ht.slice()];
        e || t.wt >= 0 && t.wt++;
      } else {
        if (i) for (const t2 of i) t2 && (t2[e] = t2[s]);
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
    let s, n, r, o, f, h = this.ct ? this.ut ? () => {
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
        for (s = 0; s <= n; s++) c[s] && disposeChildren(c[s], true);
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
        const s2 = t2 + (a - t2 >> 1);
        const n2 = i[s2];
        const r2 = Math.min(c, s2 + 32);
        let o2 = Math.max(t2, s2 - 32);
        while (o2 <= r2 && this.ot[o2] !== n2) o2++;
        if (o2 <= r2 && trySmallMove(this, i, e, t2)) return;
      }
      const _ = e - this.it;
      const y = a - t2 + 1;
      const A = new Array(e);
      const R = new Array(y);
      o = this.ct ? new Array(y) : void 0;
      f = this.lt ? new Array(y) : void 0;
      const g = _ < 0 ? stageRemoval(this, i, t2, c, a, A, R, o, f) : null;
      if (g !== null) {
        if (g.length !== 0) p = g;
      } else {
        d = /* @__PURE__ */ new Map();
        w = new Array(y);
        for (n = a; n >= t2; n--) {
          l = i[n];
          u = this.Xe ? this.Xe(l) : l;
          s = d.get(u);
          w[n - t2] = s === void 0 ? -1 : s;
          d.set(u, n);
        }
        for (s = t2; s <= c; s++) {
          l = this.ot[s];
          u = this.Xe ? this.Xe(l) : l;
          n = d.get(u);
          if (n !== void 0 && n !== -1) {
            A[n] = this.ht[s];
            R[n - t2] = this.ln[s];
            o && (o[n - t2] = this.ct[s]);
            f && (f[n - t2] = this.lt[s]);
            n = w[n - t2];
            d.set(u, n);
          } else {
            (p ??= []).push(this.ln[s]);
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
          if (m) for (s = 0; s < m.length; s++) disposeChildren(m[s], true);
          throw t3;
        }
      }
      for (s = 0; s < t2; s++) A[s] = this.ht[s];
      for (n = a + 1; n < e; n++) A[n] = this.ht[n - _];
      commitWindow(this, i, e, t2, c, a, R, o, f);
      this.ht = A;
      this.it = e;
      this.ot = i;
      if (p) for (s = 0; s < p.length; s++) p[s].dispose();
    }
  }
  function compare(t, e, i) {
    return t ? t(e) === t(i) : true;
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
  var sharedConfig = {
    hydrating: false,
    registry: void 0,
    done: false
  };
  var _createMemo;
  var _createEffect;
  var createMemo2 = (...args) => {
    return (_createMemo || createMemo)(...args);
  };
  var createSignal2 = createSignal;
  var createRoot2 = createRoot;
  var createRenderEffect2 = createRenderEffect;
  var createEffect2 = (...args) => (_createEffect || createEffect)(...args);
  function createComponent(Comp, props, name, loc) {
    return untrack(() => Comp(props || {}));
  }
  function For(props) {
    const options = "fallback" in props ? {
      keyed: props.keyed,
      fallback: () => props.fallback
    } : {
      keyed: props.keyed
    };
    return mapArray(() => props.each, props.children, options);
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
    const slot = marker || parentNode;
    const insert2 = (n, ref3) => {
      mv && n.isConnected ? parentNode.moveBefore(n, ref3) : parentNode.insertBefore(n, ref3);
      if (marker || n[$$SLOT]) n[$$SLOT] = slot;
    };
    if (!aEnd) {
      for (const n of b) insert2(n, marker);
      return;
    }
    const isLive = (n) => n && n.parentNode === parentNode && (!(n = n[$$SLOT]) || n === slot);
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
              if (marker || newNode[$$SLOT]) newNode[$$SLOT] = slot;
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
  var INNER_OWNED = {};
  var delegatedEvents = /* @__PURE__ */ new Set();
  var delegatedContainers = /* @__PURE__ */ new Map();
  function render(code, element, init, options = {}) {
    let disposer;
    registerDelegatedRoot(element);
    try {
      createRoot2((dispose) => {
        disposer = dispose;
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
  function registerDelegatedRoot(root) {
    registerDelegatedContainer(root, root);
  }
  function unregisterDelegatedRoot(root) {
    unregisterDelegatedContainer(root, root);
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
    const count2 = state.owners.get(owner);
    if (count2 > 1) state.owners.set(owner, count2 - 1);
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
    if (claimHandlers !== null && node._$claimed && claimAttributeSets.some((set) => set.includes(name.slice(name.indexOf(":") + 1)))) runClaimHandlers(claimHandlers, node);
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
  function insert(parent2, accessor2, marker, current, options) {
    const multi = marker !== void 0;
    if (multi && !current) current = [];
    if (hydrationRt !== null) current = hydrationRt.claimInitial(parent2, multi, current);
    if (typeof accessor2 !== "function") {
      accessor2 = normalize(accessor2, current, multi, true);
      if (typeof accessor2 !== "function") {
        insertExpression(parent2, accessor2, current, marker);
        hostRt !== null && options && options.host && hostRt(accessor2, options.host);
        return;
      }
    }
    if (multi && current.length === 0) {
      const placeholder = document.createTextNode("");
      parent2.insertBefore(placeholder, marker);
      current = [placeholder];
    }
    let ran = false;
    effect2(
      () => {
        if (hydrationRt !== null) current = hydrationRt.reclaimRegion(current, parent2, marker);
        const value = normalize(accessor2(), current, multi, true);
        const again = ran;
        ran = true;
        if (typeof value !== "function") return value;
        const innerOptions = again && !(options && options.schedule) ? {
          ...options,
          schedule: true
        } : options;
        effect2(() => (hydrationRt !== null && (current = hydrationRt.reclaimRegion(current, parent2, marker)), normalize(value, current, multi)), (inner) => {
          current = insertExpression(parent2, inner, current, marker);
          hostRt !== null && options && options.host && hostRt(current, options.host);
        }, innerOptions);
        return INNER_OWNED;
      },
      (value) => {
        if (value === INNER_OWNED) return;
        current = insertExpression(parent2, value, current, marker);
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
    const key2 = EVENT_KEY + e.type;
    const define = (name, value) => Object.defineProperty(e, name, {
      configurable: true,
      value
    });
    const handleNode = () => {
      const handler = node[key2];
      if (handler && !node.disabled) {
        define("currentTarget", node);
        const data = node[`${key2}Data`];
        data !== void 0 ? handler.call(node, data, e) : typeof handler === "function" ? handler.call(node, e) : handler.handleEvent(e);
        if (e.cancelBubble) return;
      }
      const host = shadowHost(node);
      host && !host._$host && node.contains(e.target) && define("target", host);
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
    let kept;
    current.forEach((n, k) => {
      const at = items2.indexOf(current[k - 1]) + 1;
      if (items2.includes(n)) n._$u = 0;
      else if (n._$u && n.data != "" + items2[at]) {
        items2.splice(at, 0, n);
        kept = items2;
      }
    });
    return kept || value;
  }
  function insertExpression(parent2, value, current, marker) {
    if (hydrationRt !== null && isHydrating(parent2)) {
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
      if (items2.every((n) => (n === tracked[0] && tracked.shift(), n?.parentNode === parent2)) && !tracked.length) return value;
    }
    const t = typeof value;
    if (t === "string" || t === "number") {
      const tc = typeof current;
      if (tc === "string" || tc === "number") {
        parent2.firstChild.data = value;
      } else {
        if (ownsAllChildren(parent2, current)) parent2.textContent = value;
        else {
          removeOwnedChildren(parent2, current);
          parent2.insertBefore(document.createTextNode(value), parent2.firstChild);
        }
      }
    } else if (value === void 0) {
      cleanChildren(parent2, current, marker);
    } else if (value.nodeType) {
      if (Array.isArray(current)) {
        cleanChildren(parent2, current, marker ?? null, value);
      } else if (current != null && current.nodeType) {
        current.parentNode === parent2 ? parent2.replaceChild(value, current) : parent2.appendChild(value);
      } else if (current != null && parent2.firstChild) {
        parent2.replaceChild(value, parent2.firstChild);
      } else {
        parent2.appendChild(value);
      }
      if (marker || value[$$SLOT]) value[$$SLOT] = marker || parent2;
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
        cleanChildren(parent2, current, marker);
      } else if (currentArray) {
        reconcileArrays(parent2, current, value, marker);
      } else {
        if (current != null) cleanChildren(parent2, current);
        reconcileArrays(parent2, [], value);
      }
    } else ;
    selectInsert && selectInsert(parent2);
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
  function ownsAllChildren(parent2, current) {
    if (current == null) return true;
    if (Array.isArray(current)) {
      return current.length ? parent2.firstChild === current[0] && parent2.lastChild === current[current.length - 1] : parent2.firstChild === null;
    }
    if (current === "") return parent2.firstChild === null;
    if (current.nodeType) return parent2.firstChild === current && parent2.lastChild === current;
    const first = parent2.firstChild;
    return first !== null && first.nodeType === 3 && parent2.lastChild === first;
  }
  function removeOwnedChildren(parent2, current) {
    if (Array.isArray(current)) {
      for (let i = 0; i < current.length; i++) {
        const el = current[i];
        if (el.parentNode === parent2) el.remove();
      }
    } else if (current.nodeType) {
      if (current.parentNode === parent2) current.remove();
    } else {
      const first = parent2.firstChild;
      if (first && first.nodeType === 3) first.remove();
    }
  }
  function cleanChildren(parent2, current, marker, replacement) {
    if (marker === void 0) {
      if (ownsAllChildren(parent2, current)) return parent2.textContent = "";
      return removeOwnedChildren(parent2, current);
    }
    if (current.length) {
      let inserted = false;
      for (let i = current.length - 1; i >= 0; i--) {
        const el = current[i];
        if (replacement !== el) {
          const tag = el[$$SLOT];
          const owns = el.parentNode === parent2 && (!tag || tag === (marker || parent2));
          if (replacement && !inserted && !i) owns ? parent2.replaceChild(replacement, el) : parent2.insertBefore(replacement, marker);
          else if (owns) el.remove();
        } else inserted = true;
      }
    } else if (replacement) parent2.insertBefore(replacement, marker);
    if (replacement && (marker || replacement[$$SLOT])) replacement[$$SLOT] = marker || parent2;
  }

  // src/shared/chat/icons.tsx
  var _tmpl$ = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-linecap=round stroke-linejoin=round><path>`);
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

  // src/shared/chat/Logo.tsx
  var _tmpl$2 = /* @__PURE__ */ template(`<svg><g class=lg-turn><g transform="rotate(-45 12 12)"><path class=lg-a d="M22 7 H10 Q7 7 7 10 V17"></path><path class=lg-b d="M2 17 H14 Q17 17 17 14 V7"></path></g><path class=lg-slash pathLength=1 d="M14 4.5 10 19.5"></svg>`, 2);
  var _tmpl$22 = /* @__PURE__ */ template(`<svg><g class=lg-code><g transform="rotate(-45 12 12)"stroke-dasharray="0 7.4 14 40"><path transform="translate(-2.1 -2.1)"d="M22 7 H10 Q7 7 7 10 V17"></path><path transform="translate(2.1 2.1)"d="M2 17 H14 Q17 17 17 14 V7"></path></g><path d="M14 4.5 10 19.5"></svg>`, 2);
  var LogoShapes = () => [_tmpl$2(), _tmpl$22()];

  // src/shared/dom.ts
  function closest(e, sel) {
    const x = e.target instanceof Element ? e.target.closest(sel) : null;
    return x instanceof HTMLElement ? x : null;
  }
  function watch(value, apply) {
    createRoot2(() => createEffect2(value, (v) => {
      apply(v);
    }));
  }

  // src/app/host.ts
  var api = acquireVsCodeApi();
  var locals = /* @__PURE__ */ new Map();
  var heard = /* @__PURE__ */ new Map();
  var waiting = /* @__PURE__ */ new Map();
  var ids = 0;
  window.mentatPage = { take(m) {
    const on = locals.get(m.type);
    on?.(m);
    return Boolean(on);
  } };
  function local(type, on) {
    locals.set(type, on);
  }
  function post(m) {
    api.postMessage(m);
  }
  function ask(m) {
    const id = "p" + ++ids;
    return new Promise((done) => {
      waiting.set(id, (got2) => done(got2));
      post({ ...m, id });
    });
  }
  function tell(m) {
    window.dispatchEvent(new MessageEvent("message", { data: m }));
  }
  function hear(type, on) {
    heard.set(type, [...heard.get(type) ?? [], on]);
  }
  window.addEventListener("message", ({ data }) => {
    const m = data;
    if (typeof m?.type !== "string") return;
    const answer = typeof m.id === "string" ? waiting.get(m.id) : void 0;
    if (answer) {
      waiting.delete(m.id);
      answer(m);
      return;
    }
    for (const on of heard.get(m.type) ?? []) on(m);
  });

  // src/app/leftProjects.tsx
  var leftProjects_exports = {};
  __export(leftProjects_exports, {
    BUSY: () => BUSY,
    ProjectRow: () => ProjectRow,
    TrustBox: () => TrustBox,
    closePopup: () => closePopup,
    mountProjects: () => mountProjects,
    popupOpen: () => popupOpen,
    projectKey: () => projectKey,
    projectName: () => projectName,
    step: () => step
  });
  var _tmpl$3 = /* @__PURE__ */ template(`<div class=l-project><button class=row aria-haspopup=menu><span>`);
  var _tmpl$23 = /* @__PURE__ */ template(`<div class=l-pop role=menu aria-label=Projects><!><button class="row last"role=menuitem tabindex=-1><span>Open a folder`);
  var _tmpl$32 = /* @__PURE__ */ template(`<div class=row role=menuitem tabindex=-1><span></span><small></small><!>`);
  var _tmpl$4 = /* @__PURE__ */ template(`<i class=l-none>`);
  var _tmpl$5 = /* @__PURE__ */ template(`<button class=l-x tabindex=-1 data-tip="Forget this project">`);
  var _tmpl$6 = /* @__PURE__ */ template(`<button class=row role=menuitem tabindex=-1><span>`);
  var _tmpl$7 = /* @__PURE__ */ template(`<div class=l-trust><div class=l-box role=alertdialog aria-modal=true aria-labelledby=lTrustT aria-describedby="lTrustP lTrustA"tabindex=-1><h2 id=lTrustT>Do you trust this folder?</h2><p id=lTrustP class=l-path></p><p id=lTrustA>mentat reads this project's rules and runs commands here only after your yes. Say no if you don't know who wrote it.</p><div class=l-btns><button class=l-no>No</button><button class=l-yes>Yes, open it`);
  var BUSY = "Stop the run first";
  var FOLDER = "M2 12.4V4.1c0-.5.4-.9.9-.9h3.3l1.5 1.7h5.4c.5 0 .9.4.9.9v6.6c0 .5-.4.9-.9.9H2.9c-.5 0-.9-.4-.9-.9z";
  var FOLDER_ADD = FOLDER + "M8 7.1v4M6 9.1h4";
  var TICK = "M3.5 8.6 6.6 11.5 12.6 5";
  var CROSS = "M4 4l8 8M12 4l-8 8";
  var ROW = 30;
  var PAD = 13;
  var MOST = 8;
  var last = (path) => path.split("/").filter(Boolean).at(-1) ?? path;
  var parent = (path) => last(path.slice(0, path.lastIndexOf("/")) || "/");
  var [now, setNow] = createSignal2({
    path: "",
    name: ""
  });
  var [items, setItems] = createSignal2([]);
  var [room, setRoom] = createSignal2(0);
  var [trust, setTrust] = createSignal2(null);
  var row;
  var popup;
  var box;
  var opening = false;
  var projectName = () => now().name;
  function take(got2) {
    if (got2.items) setItems(got2.items);
    if (got2.now) setNow({
      path: got2.now,
      name: got2.items?.find((p) => p.path === got2.now)?.name || last(got2.now)
    });
  }
  var load = () => {
    void ask({ type: "projects" }).then(take);
  };
  async function open(path) {
    if (opening || path === now().path) return;
    opening = true;
    try {
      let got2 = await ask({
        type: "project_open",
        path
      });
      if (got2.type === "project_ask") {
        const at = got2.path ?? path, yes = await question2(at, got2.name || last(at));
        if (!yes) {
          post({
            type: "project_trust",
            path: at,
            yes
          });
          return;
        }
        got2 = await ask({
          type: "project_trust",
          path: at,
          yes
        });
      }
      if (got2.why) notice({
        text: got2.why,
        level: "warn"
      });
      else tell({
        type: "project",
        path: got2.path ?? path,
        name: got2.name || last(got2.path ?? path)
      });
    } finally {
      opening = false;
    }
  }
  async function openFolder() {
    const path = await pickFolder({
      title: "Open a folder",
      yes: "Open"
    });
    if (path) await open(path);
  }
  async function openOther() {
    const got2 = await pick({
      title: "Open a project",
      items: items().map((p) => ({
        value: p.path,
        label: p.name,
        about: parent(p.path),
        on: p.path === now().path
      }))
    });
    if (got2?.[0]) await open(got2[0]);
  }
  function question2(path, name) {
    return new Promise((done) => {
      setTrust({
        path,
        name,
        answer: (yes) => {
          setTrust(null);
          flush();
          tell({ type: "keyboard" });
          done(yes);
        }
      });
      flush();
      box?.focus();
    });
  }
  var popupOpen = () => room() > 0;
  function closePopup(back = false) {
    if (!popupOpen()) return;
    setRoom(0);
    flush();
    if (back) row?.focus();
  }
  function openPopup() {
    const top = row?.getBoundingClientRect().bottom ?? 0;
    setRoom(Math.max(2, Math.min(MOST, Math.floor((innerHeight - top - 2 * PAD) / ROW) - 2)));
    flush();
    (popup?.querySelector("[aria-current]") ?? popup?.querySelector("[role=menuitem]"))?.focus();
  }
  var shown = () => {
    const all = items(), some = all.slice(0, room()), on = all.find((p) => p.path === now().path);
    return !on || some.includes(on) ? some : [...some.slice(0, -1), on];
  };
  var more = () => items().length - shown().length;
  async function forget(path) {
    take(await ask({
      type: "project_forget",
      path
    }));
    flush();
    if (popupOpen() && !popup?.contains(document.activeElement)) popup?.querySelector("[role=menuitem]")?.focus();
  }
  function press(e, p, busy, go) {
    if (closest(e, ".l-x")) {
      void forget(p.path);
      return;
    }
    if (busy && p.path !== now().path) return;
    go();
    void open(p.path);
  }
  var ProjectRow = (p) => {
    const off = () => p.busy ? "true" : void 0, why = () => p.busy ? BUSY : void 0;
    var _el$ = _tmpl$3();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.firstChild;
    _el$2.addEventListener("click", () => {
      if (popupOpen()) closePopup();
      else openPopup();
    });
    ref(() => {
      return (e) => {
        row = e;
      };
    }, _el$2);
    insert(_el$2, createComponent(LineIcon, {
      d: FOLDER,
      w: 1.4
    }), _el$3);
    insert(_el$3, () => {
      return now().name;
    });
    insert(_el$, (() => {
      var _c$ = memo(() => {
        return !!popupOpen();
      });
      return () => {
        return _c$() ? (() => {
          var _el$4 = _tmpl$23();
          var _el$5 = _el$4.firstChild;
          var _el$6 = _el$5.nextSibling;
          var _el$7 = _el$6.firstChild;
          ref(() => {
            return (e) => {
              popup = e;
            };
          }, _el$4);
          insert(_el$4, createComponent(For, {
            get each() {
              return shown();
            },
            keyed: (x) => x.path,
            children: (x) => {
              const on = () => x().path === now().path;
              var _el$8 = _tmpl$32();
              var _el$9 = _el$8.firstChild;
              var _el$10 = _el$9.nextSibling;
              var _el$11 = _el$10.nextSibling;
              _el$8.addEventListener("keydown", (e) => {
                if (e.target !== e.currentTarget) return;
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  if (!e.repeat) press(e, x(), p.busy, p.go);
                } else if (e.key === "Delete" && !on()) {
                  e.preventDefault();
                  void forget(x().path);
                }
              });
              _el$8.addEventListener("click", (e) => press(e, x(), p.busy, p.go));
              insert(_el$8, (() => {
                var _c$3 = memo(() => {
                  return !!on();
                });
                return () => {
                  return _c$3() ? createComponent(LineIcon, {
                    d: TICK,
                    w: 1.4
                  }) : _tmpl$4();
                };
              })(), _el$9);
              insert(_el$9, () => {
                return x().name;
              });
              insert(_el$10, () => {
                return parent(x().path);
              });
              insert(_el$8, (() => {
                var _c$4 = memo(() => {
                  return !on();
                });
                return () => {
                  return _c$4() ? (() => {
                    var _el$13 = _tmpl$5();
                    insert(_el$13, createComponent(LineIcon, {
                      d: CROSS,
                      w: 1.8
                    }));
                    effect2(() => "Forget " + x().name, (_v$, _$p) => {
                      _v$ !== _$p && setAttribute(_el$13, "aria-label", _v$);
                    });
                    return _el$13;
                  })() : void 0;
                };
              })(), _el$11);
              effect2(() => {
                return {
                  e: on() ? "true" : void 0,
                  t: on() ? void 0 : off(),
                  a: on() ? x().path : why() ?? x().path
                };
              }, ({ e, t, a }, _p$) => {
                e !== _p$?.e && setAttribute(_el$8, "aria-current", e);
                t !== _p$?.t && setAttribute(_el$8, "aria-disabled", t);
                a !== _p$?.a && setAttribute(_el$8, "data-tip", a);
              });
              return _el$8;
            }
          }), _el$5);
          insert(_el$4, (() => {
            var _c$2 = memo(() => {
              return !!more();
            });
            return () => {
              return _c$2() ? (() => {
                var _el$14 = _tmpl$6();
                var _el$15 = _el$14.firstChild;
                _el$14.addEventListener("click", () => {
                  if (!p.busy) {
                    p.go();
                    void openOther();
                  }
                });
                insert(_el$14, createComponent(LineIcon, {
                  d: "M4 8h.01M8 8h.01M12 8h.01",
                  w: 1.8
                }), _el$15);
                insert(_el$15, () => {
                  return more() + " more";
                });
                effect2(() => {
                  return {
                    e: off(),
                    t: why()
                  };
                }, ({ e, t }, _p$) => {
                  e !== _p$?.e && setAttribute(_el$14, "aria-disabled", e);
                  t !== _p$?.t && setAttribute(_el$14, "data-tip", t);
                });
                return _el$14;
              })() : void 0;
            };
          })(), _el$6);
          _el$6.addEventListener("click", () => {
            if (!p.busy) {
              p.go();
              void openFolder();
            }
          });
          insert(_el$6, createComponent(LineIcon, {
            d: FOLDER_ADD,
            w: 1.4
          }), _el$7);
          effect2(() => {
            return {
              e: off(),
              t: why()
            };
          }, ({ e, t }, _p$) => {
            e !== _p$?.e && setAttribute(_el$6, "aria-disabled", e);
            t !== _p$?.t && setAttribute(_el$6, "data-tip", t);
          });
          return _el$4;
        })() : void 0;
      };
    })(), null);
    effect2(() => {
      return {
        e: !!popupOpen(),
        t: popupOpen() ? "true" : "false",
        a: "Project: " + now().name,
        o: popupOpen() ? void 0 : now().path || void 0
      };
    }, ({ e, t, a, o }, _p$) => {
      e !== _p$?.e && _el$2.classList.toggle("open", e);
      t !== _p$?.t && setAttribute(_el$2, "aria-expanded", t);
      a !== _p$?.a && setAttribute(_el$2, "aria-label", a);
      o !== _p$?.o && setAttribute(_el$2, "data-tip", o);
    });
    return _el$;
  };
  var TrustBox = () => memo(() => {
    return memo(() => {
      return !!trust();
    })() ? (() => {
      var _el$16 = _tmpl$7();
      var _el$17 = _el$16.firstChild;
      var _el$18 = _el$17.firstChild;
      var _el$19 = _el$18.nextSibling;
      var _el$20 = _el$19.nextSibling;
      var _el$21 = _el$20.nextSibling;
      var _el$22 = _el$21.firstChild;
      var _el$23 = _el$22.nextSibling;
      _el$16.addEventListener("click", (e) => {
        if (e.target === e.currentTarget) trust().answer(false);
      });
      ref(() => {
        return (e) => {
          box = e;
        };
      }, _el$17);
      insert(_el$19, () => {
        return trust().path;
      });
      _el$22.addEventListener("click", () => trust().answer(false));
      _el$23.addEventListener("click", () => trust().answer(true));
      return _el$16;
    })() : void 0;
  });
  function projectKey(e) {
    const asked2 = trust();
    if (asked2) {
      const buttons = [...box?.querySelectorAll("button") ?? []], at = buttons.findIndex((b) => b === document.activeElement);
      if (e.key === "Escape") asked2.answer(false);
      else if (e.key === "Tab" || e.key === "ArrowLeft" || e.key === "ArrowRight") buttons[at < 0 ? 1 : 1 - at]?.focus();
      else return false;
      return true;
    }
    if (!popupOpen()) return false;
    if (e.key === "Escape" || e.key === "Tab") closePopup(true);
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") step(popup, e.key === "ArrowDown" ? 1 : -1);
    else return false;
    return true;
  }
  function step(where, by) {
    const rows = [...where?.querySelectorAll(".row") ?? []];
    const at = rows.findIndex((r) => r === document.activeElement);
    rows[(at < 0 ? by > 0 ? 0 : -1 : at + by + rows.length) % rows.length]?.focus();
  }
  function mountProjects(onNew) {
    load();
    hear("project", (m) => {
      if (typeof m.path === "string") setNow({
        path: m.path,
        name: typeof m.name === "string" ? m.name : last(m.path)
      });
      onNew();
      load();
    });
    window.addEventListener("pointerdown", (e) => {
      if (popupOpen() && !closest(e, ".l-project")) closePopup();
    }, true);
    window.addEventListener("resize", () => closePopup());
  }

  // src/app/leftRows.ts
  function asRows(m) {
    const rows = [];
    for (const r of Array.isArray(m.rows) ? m.rows : [])
      rows.push({ id: String(r.id), title: String(r.title), on: r.on === true, head: String(r.head) });
    return { rows, waiting: m.waiting === true, busy: m.busy === true, ghost: m.ghost === true, faded: m.faded === true };
  }

  // src/app/Left.tsx
  var _tmpl$8 = /* @__PURE__ */ template(`<button class=row><span></span><!>`);
  var _tmpl$24 = /* @__PURE__ */ template(`<div class="row chat"role=button tabindex=0><span></span><!><!>`);
  var _tmpl$33 = /* @__PURE__ */ template(`<b class=state><!><!>`);
  var _tmpl$42 = /* @__PURE__ */ template(`<i role=img aria-label="Waiting for you">`);
  var _tmpl$52 = /* @__PURE__ */ template(`<svg class=work role=img aria-label=Working viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.6 stroke-linecap=round><path d="M8 2.4a5.6 5.6 0 1 1-5.6 5.6">`);
  var _tmpl$62 = /* @__PURE__ */ template(`<button class=l-x data-tip="Delete chat">`);
  var _tmpl$72 = /* @__PURE__ */ template(`<div class=l-back>`);
  var _tmpl$82 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linejoin=round><path d="M3 13.5V7.8a5 5 0 0 1 10 0v5.7c-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0z"></path><g fill=currentColor stroke=none><circle cx=6.2 cy=7.8 r=.9></circle><circle cx=9.8 cy=7.8 r=.9>`);
  var _tmpl$9 = /* @__PURE__ */ template(`<nav id=left aria-label=mentat><div class=l-mark><svg aria-hidden=true viewBox="0 0 24 24"fill=none stroke=currentColor stroke-width=2.4 stroke-linecap=butt></svg><span>mentat</span></div><div class=l-acts><!><!><!><!><!></div><div class=l-list role=group aria-label=Chats></div><!>`);
  var _tmpl$10 = /* @__PURE__ */ template(`<small class=l-n>`);
  var _tmpl$11 = /* @__PURE__ */ template(`<div class=day>`);
  var ROW2 = 30;
  var SWAP = "mentat-swapped";
  var wide = matchMedia("(min-width: 900px)");
  var body = document.body.classList;
  var [got, setGot] = createSignal2(asRows({ type: "chats" }));
  var [high, setHigh] = createSignal2(0);
  var [changed, setChanged] = createSignal2(0);
  var old = false;
  var list2;
  var side;
  var dropped = -1;
  function fit() {
    let left = high();
    const rows = got().rows, end = rows.findIndex((r) => (left -= r.head ? 2 * ROW2 : ROW2) < 0);
    if (end < 0) return rows;
    const at = rows.findIndex((r) => r.on), open2 = rows[at];
    return open2 && at >= end && end > 0 ? [...rows.slice(0, end - 1), {
      ...open2,
      head: ""
    }] : rows.slice(0, end);
  }
  var over = () => body.contains("left-open");
  function show() {
    body.add("left-open");
    side?.querySelector(".row")?.focus();
  }
  function hide() {
    closePopup();
    if (!over()) return;
    body.remove("left-open");
    toChat();
  }
  function toChat() {
    if (document.activeElement instanceof HTMLElement && side?.contains(document.activeElement)) document.activeElement.blur();
    tell({ type: "keyboard" });
  }
  function act(what, id = "") {
    const busy = got().busy;
    if (busy && (id || what === "new" || what === "ghost")) return;
    if (what === "delete") {
      post({
        type: "delete_sessions",
        ids: [id]
      });
      return;
    }
    hide();
    if (what === "settings") tell({ type: "open_settings" });
    else if (what === "changes") openChanges();
    else tell({
      type: "chats_act",
      act: what,
      id
    });
  }
  function remove(id) {
    dropped = [...list2?.querySelectorAll(".row") ?? []].findIndex((r) => r.contains(document.activeElement));
    act("delete", id);
  }
  function key(e, id) {
    if (e.target !== e.currentTarget) return;
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      act("open", id);
    } else if (e.key === "Delete" && id) {
      e.preventDefault();
      remove(id);
    }
  }
  var Act = (p) => {
    const off = () => Boolean(p.leaves && got().busy);
    var _el$ = _tmpl$8();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.nextSibling;
    _el$.addEventListener("click", () => act(p.act));
    insert(_el$, () => {
      return p.children;
    }, _el$2);
    insert(_el$2, () => {
      return p.name;
    });
    insert(_el$, () => {
      return p.end;
    }, _el$3);
    effect2(() => {
      return {
        e: !!p.on,
        t: off() ? "true" : void 0,
        a: off() ? BUSY : p.tip
      };
    }, ({ e, t, a }, _p$) => {
      e !== _p$?.e && _el$.classList.toggle("on", e);
      t !== _p$?.t && setAttribute(_el$, "aria-disabled", t);
      a !== _p$?.a && setAttribute(_el$, "data-tip", a);
    });
    return _el$;
  };
  var Chat = (p) => {
    const off = () => got().busy && !p.c.on;
    var _el$4 = _tmpl$24();
    var _el$5 = _el$4.firstChild;
    var _el$6 = _el$5.nextSibling;
    var _el$7 = _el$6.nextSibling;
    _el$4.addEventListener("keydown", (e) => key(e, p.c.id));
    _el$4.addEventListener("click", (e) => {
      if (closest(e, ".l-x")) remove(p.c.id);
      else act("open", p.c.id);
    });
    insert(_el$5, () => {
      return p.c.title;
    });
    insert(_el$4, (() => {
      var _c$ = memo(() => {
        return !!p.c.on;
      });
      return () => {
        return _c$() ? (() => {
          var _el$8 = _tmpl$33();
          var _el$9 = _el$8.firstChild;
          var _el$10 = _el$9.nextSibling;
          insert(_el$8, (() => {
            var _c$3 = memo(() => {
              return !!got().waiting;
            });
            return () => {
              return _c$3() ? _tmpl$42() : void 0;
            };
          })(), _el$9);
          insert(_el$8, (() => {
            var _c$4 = memo(() => {
              return !!(got().busy && !got().waiting);
            });
            return () => {
              return _c$4() ? _tmpl$52() : void 0;
            };
          })(), _el$10);
          return _el$8;
        })() : void 0;
      };
    })(), _el$6);
    insert(_el$4, (() => {
      var _c$2 = memo(() => {
        return !p.c.on;
      });
      return () => {
        return _c$2() ? (() => {
          var _el$13 = _tmpl$62();
          insert(_el$13, createComponent(LineIcon, {
            d: "M4 4l8 8M12 4l-8 8",
            w: 1.8
          }));
          effect2(() => "Delete " + p.c.title, (_v$, _$p) => {
            _v$ !== _$p && setAttribute(_el$13, "aria-label", _v$);
          });
          return _el$13;
        })() : void 0;
      };
    })(), _el$7);
    effect2(() => {
      return {
        e: !!p.c.on,
        t: p.c.on ? "true" : void 0,
        a: off() ? "true" : void 0,
        o: off() ? BUSY : void 0
      };
    }, ({ e, t, a, o }, _p$) => {
      e !== _p$?.e && _el$4.classList.toggle("on", e);
      t !== _p$?.t && setAttribute(_el$4, "aria-current", t);
      a !== _p$?.a && setAttribute(_el$4, "aria-disabled", a);
      o !== _p$?.o && setAttribute(_el$4, "data-tip", o);
    });
    return _el$4;
  };
  var Left = () => {
    const rows = createMemo2(fit);
    return [
      (() => {
        var _el$14 = _tmpl$72();
        _el$14.addEventListener("click", hide);
        return _el$14;
      })(),
      (() => {
        var _el$15 = _tmpl$9();
        var _el$16 = _el$15.firstChild;
        var _el$17 = _el$16.firstChild;
        var _el$18 = _el$16.nextSibling;
        var _el$19 = _el$18.firstChild;
        var _el$20 = _el$19.nextSibling;
        var _el$22 = _el$20.nextSibling;
        var _el$23 = _el$22.nextSibling;
        var _el$24 = _el$23.nextSibling;
        var _el$25 = _el$18.nextSibling;
        var _el$26 = _el$25.nextSibling;
        ref(() => {
          return (e) => {
            side = e;
          };
        }, _el$15);
        insert(_el$17, createComponent(LogoShapes, {}));
        insert(_el$15, createComponent(ProjectRow, {
          get busy() {
            return got().busy;
          },
          go: hide
        }), _el$18);
        insert(_el$18, createComponent(Act, {
          act: "new",
          name: "New chat",
          leaves: true,
          get children() {
            return createComponent(LineIcon, {
              d: "M8 3v10M3 8h10",
              w: 1.4
            });
          }
        }), _el$19);
        insert(_el$18, createComponent(Act, {
          act: "find",
          name: "Search",
          tip: "Search chats",
          get children() {
            return createComponent(LineIcon, {
              d: "M11.4 7A4.4 4.4 0 1 1 2.6 7a4.4 4.4 0 0 1 8.8 0zM10.3 10.3l3.2 3.2",
              w: 1.4
            });
          }
        }), _el$20);
        insert(_el$18, createComponent(Act, {
          act: "ghost",
          name: "Ghost chat",
          tip: "Ghost chat: saves nothing",
          leaves: true,
          get on() {
            return got().ghost;
          },
          get children() {
            return _tmpl$82();
          }
        }), _el$22);
        insert(_el$18, createComponent(Act, {
          act: "overview",
          name: "Overview",
          get children() {
            return createComponent(LineIcon, {
              d: "M2.5 9.5 4.2 3.5h7.6l1.7 6M2.5 9.5h3.2l.9 1.6h2.8l.9-1.6h3.2v3.5h-11z",
              w: 1.4
            });
          }
        }), _el$23);
        insert(_el$18, createComponent(Act, {
          act: "changes",
          name: "Changes",
          tip: "Files changed since the commit",
          get end() {
            var _el$27 = _tmpl$10();
            insert(_el$27, (() => {
              var _c$5 = memo(() => {
                return changed() > 999;
              });
              return () => {
                return _c$5() ? "999+" : changed() || "";
              };
            })());
            return _el$27;
          },
          get children() {
            return createComponent(LineIcon, {
              d: "M8 2.6v6.8M4.6 6h6.8M4.6 13h6.8",
              w: 1.4
            });
          }
        }), _el$24);
        ref(() => {
          return (e) => {
            list2 = e;
          };
        }, _el$25);
        insert(_el$25, createComponent(For, {
          get each() {
            return rows();
          },
          keyed: (c) => c.id,
          children: (c) => [memo(() => {
            return memo(() => {
              return !!c().head;
            })() ? (() => {
              var _el$28 = _tmpl$11();
              insert(_el$28, () => {
                return c().head;
              });
              return _el$28;
            })() : void 0;
          }), createComponent(Chat, { get c() {
            return c();
          } })]
        }));
        insert(_el$15, createComponent(Act, {
          act: "settings",
          name: "Settings",
          get children() {
            return createComponent(LineIcon, {
              d: "M2 5h7M12.5 5H14M2 11h1.5M7 11h7M12.4 5A1.7 1.7 0 1 1 9 5a1.7 1.7 0 0 1 3.4 0zM6.9 11a1.7 1.7 0 1 1-3.4 0 1.7 1.7 0 0 1 3.4 0z",
              w: 1.4
            });
          }
        }), _el$26);
        return _el$15;
      })(),
      createComponent(TrustBox, {})
    ];
  };
  var asked = 0;
  function count() {
    const mine = ++asked;
    void ask({ type: "changes" }).then((m) => {
      if (mine === asked) setChanged(m.files?.length ?? 0);
    });
  }
  function onProject() {
    old = true;
    setGot(asRows({ type: "chats" }));
    setChanged(0);
    tell({
      type: "cleared",
      fresh: true
    });
    tell({ type: "context_changed" });
    count();
  }
  function mountLeft() {
    const root = document.createElement("div");
    root.id = "leftRoot";
    document.body.prepend(root);
    render(() => createComponent(Left, {}), root);
    flush();
    if (list2) new ResizeObserver(() => setHigh(list2?.clientHeight ?? 0)).observe(list2);
    mountProjects(onProject);
    count();
    for (const end of [
      "done",
      "cancelled",
      "error"
    ]) hear(end, count);
    window.addEventListener("focus", count);
    hear("sessions", () => {
      old = false;
    });
    local("chats", (m) => {
      if (old) return;
      setGot(asRows(m));
      if (dropped < 0) return;
      flush();
      const rows = list2?.querySelectorAll(".row");
      rows?.[Math.min(dropped, rows.length - 1)]?.focus();
      dropped = -1;
    });
    watch(() => [
      projectName(),
      "mentat",
      got().waiting ? "needs you" : ""
    ].filter(Boolean).join(" · "), (t) => {
      document.title = t;
    });
    const sides = (on) => body.toggle("swapped", on);
    sides(sessionStorage.getItem(SWAP) === "1");
    local("swap_sides", () => {
      sessionStorage.setItem(SWAP, sides(!body.contains("swapped")) ? "1" : "0");
      window.dispatchEvent(new Event("resize"));
    });
    local("show_chats", () => {
      if (over()) hide();
      else show();
    });
    wide.addEventListener("change", hide);
    window.addEventListener("keydown", (e) => {
      const inside = e.target instanceof Node && side?.contains(e.target);
      if (projectKey(e)) {
      } else if (e.key === "Escape" && over()) hide();
      else if (e.key === "Escape" && inside) toChat();
      else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && inside && !popupOpen()) step(side, e.key === "ArrowDown" ? 1 : -1);
      else return;
      e.preventDefault();
      e.stopImmediatePropagation();
    }, true);
    window.addEventListener("load", () => {
      const show2 = document.getElementById("showChats");
      if (!show2) return;
      show2.dataset.tip = "Show chats";
      tell({ type: "keyboard" });
    }, { once: true });
  }

  // src/app/main.tsx
  var main_exports = {};

  // src/app/menus.ts
  function mountMenus() {
  }

  // src/app/main.tsx
  for (const mount of [
    mountDialogs,
    mountFiles,
    mountMenus,
    mountLeft
  ]) mount();

  // src/app/app.js
  window.mentatApp = { Dialogs: Dialogs_exports, Files: Files_exports, Left: Left_exports, leftProjects: leftProjects_exports, main: main_exports };
})();
