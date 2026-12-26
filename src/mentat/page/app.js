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
    for (var name in all2)
      __defProp(target, name, { get: all2[name], enumerable: true });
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
    let n2 = e.pe;
    while (n2) {
      n2.R |= REACTIVE_ZOMBIE;
      markDisposal(n2);
      n2 = n2.Ge;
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
    const n2 = cleanupError;
    cleanupError = void 0;
    if (n2 && !e) throw n2[0];
  }
  function unlink(e) {
    const n2 = e.Me;
    const r = e.Ge;
    if (n2 !== null) n2.Ge = r;
    else e._parent.pe = r;
    if (r !== null) r.Me = n2;
    e.Me = null;
  }
  function disposeChildren(e, n2 = false, r) {
    const t = e.R;
    if (t & REACTIVE_DISPOSED) return;
    if (n2) {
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
    if (n2 && !r && !(t & REACTIVE_ZOMBIE) && e._parent !== null && !(e._parent.R & REACTIVE_DISPOSED)) {
      unlink(e);
    }
    runDisposal(e, r);
    if (n2 && e.ze) {
      const n3 = e.ze;
      e.ze = void 0;
      runCleanup(n3);
    }
  }
  function linkChild(e, n2) {
    const r = e.pe;
    n2.Me = null;
    n2.Ge = r;
    if (r !== null) r.Me = n2;
    e.pe = n2;
  }
  function runDisposal(e, n2) {
    const r = n2 ? e.T.Le : e.ke;
    if (!r) return;
    if (n2) e.T.Le = null;
    else e.ke = null;
    if (Array.isArray(r)) {
      for (let e2 = r.length - 1; e2 >= 0; e2--) {
        runCleanup(r[e2]);
      }
    } else {
      runCleanup(r);
    }
  }
  function childId(e, n2) {
    while (e.l & CONFIG_TRANSPARENT && e._parent) e = e._parent;
    if (e.id != null) return formatId(e.id, n2 ? e.be++ : e.be);
    throw new Error();
  }
  function getNextChildId(e) {
    return childId(e, true);
  }
  function inheritId(e, n2, r) {
    return e?.id ?? (n2 ? r?.id : r?.id != null ? getNextChildId(r) : void 0);
  }
  function formatId(e, n2) {
    const r = n2.toString(36), t = r.length - 1;
    return e + (t ? String.fromCharCode(64 + t) : "") + r;
  }
  function getOwner() {
    return context;
  }
  function cleanup(e, n2 = context) {
    if (!n2) return e;
    if (!n2.ke) n2.ke = e;
    else if (Array.isArray(n2.ke)) n2.ke.push(e);
    else n2.ke = [n2.ke, e];
    return e;
  }
  function park(e) {
    const n2 = e.Ke, r = n2?.R & REACTIVE_RECOMPUTING_DEPS && !(e.R & REACTIVE_DISPOSED) && ext(n2);
    if (r) {
      unlink(e);
      e.R |= REACTIVE_ZOMBIE;
      e._parent = n2;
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
    const n2 = context;
    const r = e?.transparent ?? false;
    const t = {
      id: inheritId(e, r, n2),
      l: r ? CONFIG_TRANSPARENT : 0,
      // Present from birth: disposeChildren marks death here on roots too, and
      // a first store of a missing property is a shape transition plus a
      // properties-store allocation per root — on a 100×4 table teardown that
      // was 12 KB and most of disposal's time.
      R: REACTIVE_NONE,
      Qe: true,
      Ke: creatorPass(n2),
      pe: null,
      Ge: null,
      Me: null,
      ke: null,
      A: n2?.A || defaultContext,
      be: 0,
      T: null,
      _parent: n2,
      dispose: disposeRootSelf
    };
    if (n2) linkChild(n2, t);
    return t;
  }
  function createRoot(e, n2) {
    const r = createOwner(n2);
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
    const n2 = {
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
    if (!e) transactions.push(n2);
    return n2;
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
    const o = e && liveTx(e), n2 = flushTransaction;
    if (n2 === null) {
      if (e === null || o) flushTransaction = o || newTransaction(false);
    } else if (o) merge(o, n2);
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
  function blockedBy(e, o, n2) {
    for (let t = 0; t < e.length; t++) {
      const l = e[t];
      if (!(l.m & STATUS_PENDING) || l.R & REACTIVE_DISPOSED || l.l & CONFIG_GUESS || l.T.Re !== null && txOf(l) !== o || n2 && !n2(l, o) || // A guess lane's member waiting on re-asks only (`reasks`) keeps what
      // it shows, and a `refresh()` holds nothing new (D-34 ¶3): it does not
      // keep the lane's other work off the screen (#4834: a memo over the
      // shown guess and a fresh answer stayed on its stale committed value).
      guessing && o.P && l.T.se && reasks(l)) continue;
      if (l.i === EFFECT_RENDER) {
        if (!(observeFlightHook && l.l & CONFIG_AHEAD && !o.P) && onScreen(l, judge ?? o)) return true;
        continue;
      }
      for (let e2 = l.o; e2 !== null; e2 = e2.t) {
        const n3 = e2.u;
        if ((n3.i === EFFECT_RENDER && n3.m & STATUS_PENDING && !(observeFlightHook && n3.l & CONFIG_AHEAD && !o.P) || n3.R & REACTIVE_FRAME_READ || n3.l & CONFIG_REDERIVE && n3.m === STATUS_PENDING) && (e2.Ne === n3.de || n3.T?.U != null) && !(n3.R & REACTIVE_DISPOSED) && onScreen(n3, judge ?? o)) return true;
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
    const n2 = ext(e);
    if (n2.Re === o) return;
    n2.Re = o;
    o.ln.push(e);
  }
  function holdFrame(e, o) {
    for (let n2 = e.pe; n2 !== null; n2 = n2.Ge) {
      if (n2.T?.Re?.P) continue;
      if (n2.X !== void 0) {
        if (!(n2.l & CONFIG_HELD)) holdNode(n2, o);
        n2.l |= CONFIG_HELD_FRAME;
      }
      holdFrame(n2, o);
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
    const n2 = e !== void 0 && globalThis.reportError;
    n2 || e === void 0 ? console.error(o) : console.error(o, e);
    n2 && n2(e);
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
        for (let n4 = 0; n4 < e2; n4++) {
          const e3 = pendingNodes[n4];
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
        const n3 = deferredZombies.splice(0);
        if (observeFlightHook) {
          n3.sort((e3, o2) => e3.he - o2.he);
          for (const e3 of n3) {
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
      const n2 = this.rn;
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
        if (s) append(l.rn[e2], n2[e2]);
        this.rn[e2] = s || t?.[e2].length || this.rn[e2].length ? (t ? t[e2] : []).concat(s ? [] : n2[e2], this.rn[e2]) : n2[e2];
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
    enqueue(e, o, n2 = passLane) {
      if (e) (n2?.P ? n2 : this).rn[e - 1].push(o);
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
    notify(e, o, n2, t) {
      if (catchHook?.(e, n2 & o, t)) return true;
      if (o & STATUS_PENDING) {
        if (n2 & STATUS_PENDING) {
          if (passLane === null) joinFuture(null);
        }
        return true;
      }
      return false;
    }
  };
  function reruns(e) {
    let o;
    for (let n2 = 0; n2 < e.fn.length; n2++) {
      const t = e.fn[n2];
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
      const n2 = e.ln[o2];
      if (n2.T.Re === null || txOf(n2) !== e) continue;
      n2.T.Re = null;
      commitPendingNode(n2);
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
    for (let n2 = 0; n2 < o.length; n2++) e.push(o[n2]);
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
    const n2 = (o & CONFIG_HAS_SNAPSHOT) !== 0 && e.T?.De !== void 0;
    for (let o2 = e.o; o2 !== null; o2 = o2.t) {
      const t = o2.u;
      if (t.R & REACTIVE_RECOMPUTING_DEPS && o2.Ne === t.de && (o2 !== t._ || !e.X)) t.R |= REACTIVE_MISSED_WAKE;
      if (n2 && t.l & CONFIG_IN_SNAPSHOT_SCOPE) {
        t.R |= REACTIVE_SNAPSHOT_STALE;
        continue;
      }
      enqueueSub(t);
      if (t.R & REACTIVE_OWNER_READS) markNode(t._parent, REACTIVE_CHECK);
    }
  }
  function reasks(e, o = new NewSet()) {
    return [...e.T.se ?? [e]].every((n2) => n2 === e ? n2.T.Ve : o.has(n2) || (o.add(n2), reasks(n2, o)));
  }
  function laneDirty(e, o) {
    insertSubs(e);
    for (let n2 = e.o; n2 !== null; n2 = n2.t) {
      const t = n2.u;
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
    const n2 = e.l & CONFIG_STAGED_ERROR;
    if (!o && e.T) e.T.Te = null;
    e.l = o ? e.l & -1048833 | CONFIG_INPUTS_PUBLISHED : e.l & -3147137;
    if (n2) {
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
    for (const n2 of e) runItem(n2, o);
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
    const n2 = e.he;
    const I = t.et[n2];
    if (I === void 0) t.et[n2] = e;
    else {
      const t2 = I.We;
      t2.ve = e;
      e.We = t2;
      I.We = e;
    }
    if (n2 > t.Et) t.Et = n2;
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
    const n2 = e.he;
    if (e.We === e) t.et[n2] = void 0;
    else {
      const E2 = e.ve;
      const I = t.et[n2];
      const i = E2 ?? I;
      if (e === I) t.et[n2] = E2;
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
      const n2 = t2.S;
      if (n2.X && t2.Ne === e.de && n2.he >= E) E = n2.he + 1;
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
    const n2 = e.S;
    const l = e.G;
    const o = e.t;
    const s = e.en;
    if (o !== null) o.en = s;
    else n2.Ze = s;
    if (s !== null) s.t = o;
    else {
      n2.o = o;
      if (o === null) {
        if (n2.l & CONFIG_SLOT_NODE) slotUnobservedHook(n2);
        else if (n2.T?.Ye) runCleanup(n2.T.Ye);
        n2.X && n2.l & CONFIG_AUTO_DISPOSE && !(n2.R & REACTIVE_ZOMBIE) && !(n2.m & STATUS_PENDING) && (deferredReleases ? deferredReleases.push(n2) : unobserved(n2));
      }
    }
    return l;
  }
  function trimStaleDeps(e) {
    const n2 = e._;
    let l = n2 !== null ? n2.G : e.C;
    if (l !== null) {
      do {
        l = unlinkSubs(l);
      } while (l !== null);
      if (n2 !== null) n2.G = null;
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
  function link(e, n2) {
    const l = n2._;
    if (l !== null && l.S === e) return;
    let o = null;
    const s = n2.R & REACTIVE_RECOMPUTING_DEPS;
    if (s) {
      o = l !== null ? l.G : n2.C;
      if (o !== null && o.S === e) {
        o.Ne = n2.de;
        return n2._ = o;
      }
    }
    const r = e.Ze;
    if (r !== null && r.u === n2 && (!s || r.Ne === n2.de)) return;
    const t = n2._ = e.Ze = {
      S: e,
      u: n2,
      G: o,
      en: r,
      t: null,
      Ne: n2.de
    };
    if (l !== null) l.G = t;
    else n2.C = t;
    if (r !== null) r.t = t;
    else e.o = t;
    bumpNotifyEpoch();
  }

  // node_modules/@solidjs/signals/dist/prod/core/async.js
  function addPendingSource(e, n2) {
    if (e.T?.se?.has(n2)) return false;
    (ext(e).se ??= new NewSet()).add(n2);
    return true;
  }
  function removePendingSource(e, n2) {
    const t = e.T?.se;
    if (!t?.delete(n2)) return false;
    if (!t.size) e.T.se = void 0;
    return true;
  }
  function clearInFlight(e) {
    if (e.T !== null) e.T.Ee = null;
  }
  function clearPendingSources(e) {
    if (e.T !== null) e.T.se = void 0;
  }
  function retryReaches(e, n2) {
    for (let t = e.C; t; t = t.G) {
      const e2 = t.S;
      if (!(e2.R & REACTIVE_DISPOSED) && (e2 === n2 ? e2.m & STATUS_PENDING : e2.T?.se?.has(n2))) return true;
    }
    return false;
  }
  function parkLoadingWindow(e, n2) {
    ext(e).fe = true;
    if (n2.source) addPendingSource(e, n2.source);
    if (!(e.m & STATUS_ERROR)) setPendingError(e, n2.source, n2);
  }
  function setPendingError(e, n2, t) {
    if (!n2) {
      if (e.T !== null) e.T.U = null;
      return;
    }
    const r = t instanceof NotReadyError && t.source === n2 ? t : e.T?.U;
    ext(e).U = r instanceof NotReadyError && r.source === n2 ? r : new NotReadyError(n2);
  }
  function forEachDependent(e, n2) {
    for (let t = e.o; t !== null; t = t.t) n2(t.u, t);
  }
  function walkDependents(e, n2) {
    const t = new NewSet();
    const visit = (e2) => {
      const r = t.has(e2);
      if (n2(e2, r) !== false && !r) {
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
    let n2;
    walkDependents(e, (e2, t) => {
      if (!t && !e2.o && e2.l & CONFIG_AUTO_DISPOSE) (n2 ??= []).push(e2);
    });
    if (n2) for (const e2 of n2) releaseIfSettledUnobserved(e2);
  }
  function stageError(e, n2, t) {
    if (!(e.l & CONFIG_HELD || t && e.R & REACTIVE_STAGED_READ && globalQueue.Y && !e.rr) || passLane) return false;
    clearPendingSources(e);
    if (e.T) e.T.fe = false;
    if (!((e.m &= STATUS_ERROR | STATUS_UNINITIALIZED) & STATUS_ERROR)) setPendingError(e);
    e.ue = n2 instanceof StatusError ? n2 : new StatusError(e, n2);
    e.l |= CONFIG_STAGED | CONFIG_STAGED_ERROR;
    settlePendingSource(e);
    schedule();
    return true;
  }
  function settleErroredDependents(e, n2) {
    let t = false;
    walkDependents(e, (e2, r) => {
      if (!r && e2.T?.U === n2) {
        enqueueSub(e2);
        t = true;
      }
    });
    if (t) schedule();
  }
  function settlePendingSource(e, n2 = e) {
    removePendingSource(e, n2);
    let t = false;
    let r;
    walkDependents(e, (o, s) => {
      if (s || // Another dependency may still carry the source. Not marked visited: that
      // dependency may be a later branch of this walk.
      n2 !== e && retryReaches(o, n2) || !removePendingSource(o, n2))
        return holdWorkHook && (o.l & CONFIG_VERDICT ? enqueueSub(o) : stageMarkHook(o, e)), false;
      o.ie = clock;
      const i = o.T?.se?.values().next().value;
      const u = o.m & STATUS_ERROR;
      if (i) {
        if (!u) setPendingError(o, i);
      } else {
        o.m &= ~STATUS_PENDING;
        if (!u) setPendingError(o);
        if (o.l & CONFIG_HELD && !(n2.m & STATUS_PENDING)) joinFuture(txOf(o));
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
    const n2 = e.T?.Se;
    if (n2 != null) {
      e.T.Se = null;
      n2();
    }
  }
  function handleAsync(e, n2, t, r) {
    let o = false;
    let s = false;
    if (typeof n2 === "object" && n2 !== null) {
      untrack(() => {
        o = n2[Symbol.asyncIterator];
        s = !o && isThenable(n2);
      });
    }
    if (!s && !o) {
      if (e.T !== null) {
        e.T.Ee = null;
        if (holdWorkHook) e.l &= ~CONFIG_ASYNC;
      }
      e.Ie = false;
      return n2;
    }
    ext(e).Ee = n2;
    if (holdWorkHook) e.l |= CONFIG_ASYNC;
    e.T.ce = question || MAINLINE_QUESTION;
    e.T.se = void 0;
    let i;
    const handleError = (t2) => {
      if (e.T?.Ee !== n2) return;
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
      if (e.T?.Ee !== n2) return;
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
      const close2 = () => {
        if (u2) return;
        u2 = true;
        try {
          const e2 = o2.return?.();
          if (isThenable(e2)) e2.then(void 0, () => {
          });
        } catch {
        }
      };
      cleanup(close2, r2);
      ext(e).Se = close2;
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
          } else if (e.T?.Ee !== n2) {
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
          } else if (e.T?.Ee === n2) {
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
    const flattenIfIterable = (e2, n3) => {
      let t2 = false;
      if (typeof e2 === "object" && e2 !== null) {
        untrack(() => {
          t2 = e2[Symbol.asyncIterator];
        });
      }
      if (!t2) return false;
      i = void 0;
      const r2 = consumeIterator(e2, n3);
      if (!n3) u = r2;
      return true;
    };
    if (s) {
      let t2 = false, r2 = false, o2, s2 = true;
      n2.then((r3) => {
        if (s2) {
          i = r3;
          t2 = true;
        } else {
          try {
            if (e.T?.Ee === n2 && !(e.R & REACTIVE_DISPOSED) && flattenIfIterable(r3, e)) return;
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
    if (o) flattenIfIterable(n2);
    if (u !== null) {
      if (!u) {
        if (e.Ie) return e.le;
        throw new NotReadyError(context);
      }
      e.Ie = false;
    }
    return i;
  }
  function clearStatus(e, n2 = false) {
    if (e.T?.se) clearPendingSources(e);
    if (e.T?.fe) e.T.fe = false;
    e.m = n2 ? 0 : e.m & STATUS_UNINITIALIZED;
    if (e.T?.U) setPendingError(e);
    const t = statusNotifierOf(e);
    if (t) t.call(e);
  }
  function landStatus(e, n2 = false) {
    const t = e.T?.se;
    if (t && (t.delete(e), t.size)) {
      e.T.fe = false;
      if (n2) e.m = STATUS_PENDING;
      setPendingError(e, t.values().next().value);
    } else clearStatus(e, n2);
  }
  function notifyStatus(e, n2, t) {
    if (n2 === STATUS_ERROR && !(t instanceof StatusError) && !(t instanceof NotReadyError)) t = new StatusError(e, t);
    const r = n2 === STATUS_PENDING && t instanceof NotReadyError && t.source;
    if (r) {
      if (e.m & STATUS_ERROR) e.T.Te = e.T.U;
      addPendingSource(e, r);
    } else clearPendingSources(e);
    e.m = n2 | (n2 === STATUS_ERROR ? e.m & (STATUS_UNINITIALIZED | STATUS_NO_VALUE) ? STATUS_NO_VALUE : 0 : n2 === STATUS_PENDING && e.m & STATUS_NO_VALUE ? STATUS_UNINITIALIZED : e.m & STATUS_UNINITIALIZED);
    if (r) setPendingError(e, r, t);
    else ext(e).U = t;
    if (guessing && n2 === STATUS_PENDING && e.l & CONFIG_GUESS) {
      if (passLane === null && !(e.R & REACTIVE_REASK)) {
        joinFuture(txOf(e)._parent);
        forEachDependent(e, (e2, n3) => {
          if (n3.Ce === e2.de) enqueueSub(e2), schedule();
        });
      }
      return;
    }
    const o = statusNotifierOf(e);
    if (o) {
      o.call(e);
      return;
    }
    propagateStatus(e, n2, t);
  }
  function propagateStatus(e, n2, t) {
    const r = n2 === STATUS_PENDING && t instanceof NotReadyError && t.source;
    forEachDependent(e, (o, s) => {
      o.ie = clock;
      if (o.l & CONFIG_REDERIVE || holdWorkHook && (o.l & CONFIG_VERDICT || r && o.l & CONFIG_STAGED_ERROR) && !(r && holdWorkHook(o, e)) || n2 === STATUS_PENDING && s.Ne !== o.de) {
        if (n2 !== STATUS_PENDING && removePendingSource(o, e)) settlePendingSource(o, e);
        enqueueSub(o);
        schedule();
        return;
      }
      if (r && o.T?.se?.has(r)) {
        if (passLane === null && (o.l & (CONFIG_HELD | CONFIG_OVERRIDE)) === CONFIG_HELD && globalQueue.Y && !freshHook?.(o, r.ie === clock)) joinFuture(txOf(o));
        return;
      }
      if (r || n2 !== STATUS_PENDING && (o.T?.U !== t || o.T?.se)) {
        if (laneStageHook && passLane !== null) laneStageHook(o, passLane, true, e);
        else {
          queuePendingNode(o);
          if (n2 === STATUS_PENDING && (o.l & (CONFIG_HELD | CONFIG_OVERRIDE)) === CONFIG_HELD && !o.i) if (guessing && o.m & STATUS_PENDING && reasks(o))
            unhold(o);
          else joinFuture(txOf(o));
        }
        notifyStatus(o, n2, t);
        o.rr?.st(n2, t);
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
    const n2 = e.i;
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
      const n3 = t ? creatorPass(context) : null;
      const o2 = n3?.R | 0;
      if (o2 & REACTIVE_PROBED || n3 && (n3.l & CONFIG_MOUNT_AHEAD && n3.m & STATUS_UNINITIALIZED || n3.i === EFFECT_RENDER && n3._ && hasDep(n3, (e2) => e2.l & CONFIG_VERDICT, n3._))) e.l |= CONFIG_MOUNT_AHEAD;
      setPassLane((e.R & REACTIVE_LANE_DIRTY || (e.l & (CONFIG_OVERRIDE | CONFIG_GUESS)) === CONFIG_OVERRIDE) && e.T?.Re?.P ? e.T.Re : (
        // Loose `!=`: false with no creator lane (undefined == null).
        s?._parent.Pe != s && o2 & REACTIVE_RECOMPUTING_DEPS ? s : null
      ));
    }
    const i = e.l & CONFIG_STAGED_ERROR;
    let a;
    if (!t) {
      deleteFromHeap(e, dirtyQueue);
      if (laneStageHook && !n2 && (e.m & STATUS_PENDING || (e.l & (CONFIG_ASYNC | CONFIG_OWN_PROBE | CONFIG_HELD)) === (CONFIG_ASYNC | CONFIG_HELD))) e.l &= ~CONFIG_VERDICT;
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
      if (n2 === EFFECT_TRACKED || e.l & CONFIG_STAGED) {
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
    let C2 = e.ue !== NOT_PENDING ? e.ue : e.le;
    let O = e.he;
    let d = false;
    let D = false;
    let p = tracking;
    tracking = true;
    try {
      if (e.l & CONFIG_SYNC) {
        C2 = e.X(C2);
        if (e.T !== null) e.T.Ee = null;
        e.Ie = false;
      } else {
        const t2 = e.T?.Ee;
        const n3 = e.X(C2);
        const o2 = typeof n3 === "object" && n3 !== null;
        const E2 = e.T?.Ee !== t2;
        if (false) ;
        C2 = E2 || !o2 ? n3 : handleAsync(e, n3);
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
      const n3 = t2 instanceof NotReadyError;
      if (holdWorkHook && (!n3 || e.Ie)) e.l &= ~CONFIG_ASYNC;
      if (n3 && e.Ie) {
        parkLoadingWindow(e, t2);
      } else {
        if (n3 || !(T = stageError(e, t2, true))) {
          if (n3) ext(e).fe = true;
          notifyStatus(e, n3 ? STATUS_PENDING : STATUS_ERROR, t2);
          if (n3 && f && !e.T?.Ee) settlePendingSource(e);
        }
        if ((n3 || T) && u) {
          for (const t3 of u) if (t3 !== e && (t3.R & REACTIVE_DISPOSED || !(e.T?.se?.has(t3) && (t3.m & STATUS_PENDING || retryReaches(e, t3))))) settlePendingSource(e, t3);
        }
      }
    } finally {
      tracking = p;
      if (laneStageHook) laneRoot = r;
      d = (e.R & REACTIVE_MISSED_WAKE) !== 0;
      D = !!(e.R & (l ? s || n2 || !(e.m & STATUS_PENDING) ? REACTIVE_JOINED | REACTIVE_STAGED_READ : 0 : REACTIVE_JOINED));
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
      const r2 = o2 && _ && !n2 || !!e.T?.Te || // In a flush that joined a hold, a recovery to the last good value is a
      // change of answer (D-41, S-53).
      !!(I && s2) || !!i || // Lane work on a node a held pass created has no screen: its value is a
      // change (F-11, #3835).
      G !== null && e._parent?.l & CONFIG_HELD || !isSame(e, E2, C2);
      if (n2 && r2 && // A stale lane reader that computed what it last applied owes no run.
      !(e.R & REACTIVE_SCREEN_READ && !e.Ae && Object.is(e.ge, C2)) && // A re-staging pass owes no run: the commit replays the effect (#3802).
      o2) {
        e.Ae = !e.T?.U;
        if (!t) globalQueue.enqueue(n2, e, G);
      }
      if (laneOutcomeHook && !t && G === null && e.l & CONFIG_GUESS && laneOutcomeHook(e, C2, F, R)) ;
      else if (F) ;
      else if (r2) {
        if (G !== null) {
          if (n2 && e.ue === NOT_PENDING) e.le = C2;
          else e.ue = C2;
          if (t && !n2) e.m |= STATUS_UNINITIALIZED;
        } else if (t ? !(s2 !== null && (D || creatorPass(A)?.R & REACTIVE_JOINED)) : n2 && e.ue === NOT_PENDING) {
          e.le = C2;
        } else {
          e.ue = C2;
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
      t2 && !t2.P && (n2 && freshHook?.(e) === CAUGHT_REARMED || holdNode(e, t2));
    }
    if (!e.T?.U && (G !== null || e.ue === NOT_PENDING) && !(n2 && e.Ae)) {
      if (t || n2 === EFFECT_TRACKED) trimStaleDeps(e);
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
    if (keepReadersHook && E !== NOT_PENDING && Object.is(C2, E)) keepReadersHook(e);
    if (c) releaseIfSettledUnobserved(e);
  }
  function updateIfNecessary(e) {
    if (e.R & (REACTIVE_RECOMPUTING_DEPS | REACTIVE_DISPOSED)) return;
    if (e.R & REACTIVE_CHECK) {
      for (let t = e.C; t; t = t.G) {
        const n2 = t.S;
        if (n2.X) {
          updateIfNecessary(n2);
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
    const n2 = t?.transparent ?? false;
    const o = t !== null && typeof t === "object" && "loadingValue" in t;
    const E = {
      id: inheritId(t, n2, context),
      l: (n2 ? CONFIG_TRANSPARENT : 0) | (t?.ownedWrite ? CONFIG_OWNED_WRITE : 0) | (!context || t?.lazy ? CONFIG_AUTO_DISPOSE : 0) | (t?.sync ? CONFIG_SYNC : 0) | (t?.ae ? CONFIG_NO_SNAPSHOT : 0) | (t?.xe ?? 0) | (snapshotCaptureActive && ownerInSnapshotScope(context) ? CONFIG_IN_SNAPSHOT_SCOPE : 0),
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
    const n2 = observeFlightHook && e.l & CONFIG_VERDICT;
    const o = laneStageHook && passLane !== null;
    if (laneStageHook && e.l & CONFIG_MOUNT_AHEAD && e.m & STATUS_UNINITIALIZED && (!o || t.m & STATUS_PENDING)) {
      joinPass(e, t);
      return false;
    }
    if (!(n2 && holdStagingHook(e, t)) && !((!o || e.m & STATUS_UNINITIALIZED && t.m & STATUS_PENDING) && !n2 && (!(e.l & EFFECT_RENDER << 23) || t.l & CONFIG_INPUTS_PUBLISHED))) {
      const E = txOf(t);
      if (o && passLane.over && resolveTx(passLane.over) === E && !n2) return false;
      if (!(!o && E === flushTransaction && !n2 || bornInto(e, E))) {
        staleReader(e, E);
        if (o || n2) laneServedHook(e, t);
        return true;
      }
    }
    joinPass(e, t);
    return false;
  }
  function bornInto(e, t) {
    return (e.m & STATUS_UNINITIALIZED || e.l & CONFIG_HELD_FRAME) && e.l & CONFIG_HELD && txOf(e) === t;
  }
  function hasDep(e, t, n2) {
    for (let o = e.C; o !== null; o = o === n2 ? null : o.G) if (t(o.S)) return 1;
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
  function createEffectNode(e, t, n2, o, E) {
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
      Je: n2,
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
    const n2 = creatorPass(context);
    if (context) linkChild(context, e);
    if (n2) e.he = n2.he + 1;
    wireExternalSourceHook?.(e);
    !t?.lazy && recompute(e, true);
    if (snapshotCaptureActive && !t?.lazy) {
      if (!(e.m & STATUS_PENDING) && !(e.l & CONFIG_NO_SNAPSHOT)) takeSnapshot(e, e.le);
    }
  }
  function signal(e, t) {
    const n2 = {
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
    if (t?.unobserved) ext(n2).Ye = t.unobserved;
    if (snapshotCaptureActive && !(n2.l & CONFIG_NO_SNAPSHOT)) takeSnapshot(n2, e);
    return n2;
  }
  function isEqual(e, t) {
    return e === t;
  }
  var verdict = null;
  function untrack(e, t) {
    const n2 = tracking;
    tracking = false;
    try {
      if (externalUntrackHook) return externalUntrackHook(e);
      return e();
    } finally {
      tracking = n2;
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
    const n2 = e.he;
    if (e._parent === t) e.R |= REACTIVE_OWNER_READS;
    else if (n2 >= t.he) liftOwned(t, t.he = n2 + 1);
  }
  function servesStaged(e, t, n2) {
    return passLane === null && e.m & n2.m & STATUS_UNINITIALIZED && t.ue !== NOT_PENDING && !(t.l & (CONFIG_HELD | CONFIG_STAGED_ERROR)) && !e.i && (e.R & REACTIVE_MISSED_WAKE || e.ue === NOT_PENDING && e.T?.$e !== clock && (!(e.m & STATUS_PENDING) || e.T?.se?.delete(n2.T.U.source)) && (ext(e).$e = clock, e.R |= REACTIVE_MISSED_WAKE));
  }
  function heldRead() {
    return context.R & REACTIVE_FRAME_READ;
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
      const n3 = e.ue === e.le && Object.is(e.ue, e.le);
      if (n3 || (observeFlightHook && t.l & CONFIG_VERDICT || laneStageHook && passLane?.folded) && stagedScreen(t, e)) {
        return e.le;
      }
      stagedRead(t);
      return e.ue;
    }
    let n2 = false;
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
              const n3 = resolveTx(t.l & CONFIG_HELD ? txOf(t) : flushTransaction), o2 = ext(e);
              if (o2.Dt !== n3) {
                o2.Dt = n3;
                recompute(e);
              }
            }
          }
          if (observeFlightHook && !t.i) t.R |= e.l & CONFIG_VERDICT & (e.m & STATUS_PENDING && (t.l & CONFIG_STAGED || t.m & STATUS_UNINITIALIZED) ? t.l : -1);
        }
      }
      if (e.l & CONFIG_HELD && !(e.l & CONFIG_OVERRIDE) && !(t.l & CONFIG_CHILDREN_FORBIDDEN)) {
        if (e.m & STATUS_UNINITIALIZED) joinPass(t, e);
        else n2 = frameRead(t, e);
      }
    }
    if (laneReadHook && e.l & CONFIG_OVERRIDE) {
      const n3 = laneReadHook(t, e);
      if (n3 !== NOT_PENDING) return n3;
    }
    if (snapshotCaptureActive && t && t.l & CONFIG_IN_SNAPSHOT_SCOPE) {
      const n3 = e.T?.De;
      if (n3 !== void 0 && !(e.m & STATUS_ERROR)) {
        const o2 = n3 === NO_SNAPSHOT ? void 0 : n3;
        const E2 = e.ue !== NOT_PENDING ? e.ue : e.le;
        if (E2 !== o2 && (context !== refOwner || tracking)) t.R |= REACTIVE_SNAPSHOT_STALE;
        return o2;
      }
    }
    if (laneStageHook && e.m & STATUS_PENDING && !n2 && !(e.l & CONFIG_OVERRIDE) && !(e.m & STATUS_UNINITIALIZED)) {
      if (t !== null && t.l & CONFIG_VERDICT && !(t.l & CONFIG_MOUNT_AHEAD && t.m & STATUS_UNINITIALIZED)) n2 = observeFlightHook(t, e);
      else if (passLane !== null && (!(t?.m & STATUS_UNINITIALIZED) || bornOfLaneRerun(t)))
        n2 = laneServedHook(t, e, true);
    }
    if (e.m & STATUS_PENDING && !n2) {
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
      if (!n2 && e.l & CONFIG_STAGED_ERROR) serve(e, t);
      throw e.T?.U;
    }
    if (n2 || !t) throwShown(e);
    const E = serve(e, n2 ? null : t);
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
    const n2 = t && unflushedStaged ? unflushedValue(e) : NOT_PENDING;
    if (n2 !== NOT_PENDING) {
      markLateLinker(t);
      return n2;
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
  function isSame(e, t, n2) {
    if (e.ye === isEqual) return t === n2;
    try {
      return e.ye && e.ye(t, n2);
    } catch (t2) {
      if (!(t2 instanceof NotReadyError)) return notifyStatus(e, STATUS_ERROR, t2), true;
    }
  }
  function setSignal(e, t) {
    if (writeHook !== null) writeHook(e);
    const n2 = e.ue === NOT_PENDING ? e.le : e.ue;
    if (typeof t === "function") t = t(n2);
    if (laneWriteHook && e.l & CONFIG_OVERRIDE) return laneWriteHook(e, t);
    if (e.l & CONFIG_HELD) joinFuture(txOf(e));
    const o = observeFlightHook ? e.ye !== isEqual : null;
    const E = !!(e.m & STATUS_UNINITIALIZED) || !!e.T?.Te || (o === false ? n2 !== t : !isSame(e, n2, t));
    if (!E) return t;
    if (snapshotCaptureActive) captureWriteSnapshot(e, n2);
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
    const n2 = e.l & CONFIG_HELD && !(e.R & REACTIVE_MANUAL_WRITE) && txOf(e) !== flushTransaction;
    if (n2 && typeof t === "function") {
      const n3 = t(e.le);
      t = () => n3;
    }
    if (e.m & STATUS_ERROR) {
      e.T.Te = e.T.U;
      notifyStatus(e, STATUS_NONE);
    }
    t = setSignal(e, t);
    e.l &= ~CONFIG_STAGED_ERROR;
    if (n2) {
      e.R = e.R & ~REACTIVE_CHECK | REACTIVE_DIRTY;
      insertIntoHeap(e, dirtyQueue);
      schedule();
    } else if (e.ue !== NOT_PENDING) e.R |= REACTIVE_MANUAL_WRITE;
    return t;
  }
  function runWithOwner(e, t, n2) {
    const o = context;
    const E = tracking;
    context = e;
    tracking = false;
    try {
      return n2 === void 0 ? t() : t(n2);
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
  var $PROXY = /* @__PURE__ */ Symbol(0);
  var OBJECT_PROTO = Object.prototype;

  // node_modules/@solidjs/signals/dist/prod/signals.js
  function onCleanup(e) {
    return cleanup(e);
  }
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
    const s = typeof i?.keyed === "function" ? i.keyed : void 0;
    const n2 = e.length > 1;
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
      lt: n2 && i?.keyed !== false ? [] : void 0,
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
    const n2 = t.ot;
    const r = t.it - 1;
    const o = [];
    const f = [];
    const h = [];
    let c = 256;
    let a = s;
    let l = s;
    while (a <= r && l <= i - 1) {
      const t2 = n2[a];
      const s2 = e[l];
      if (t2 === s2) {
        const t3 = a;
        do {
          l++;
        } while (++a <= r && l < i && n2[a] === e[l]);
        h.push(t3, l - a + t3, a - t3);
        continue;
      }
      let u = -1;
      let d = Math.min(32 - o.length, r - a, c);
      for (let t3 = 1; t3 <= d; t3++) {
        if (n2[a + t3] === s2) {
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
  function commitSmallMove(t, e, i, s, n2, r, o) {
    const f = t.ot;
    let h;
    let c;
    let a;
    if (r.length !== 0) {
      a = new Array(n2.length);
      for (c = 0; c < r.length; c++) {
        let t2 = -1;
        for (h = 0; h < n2.length; h++) {
          if (!a[h] && f[n2[h]] === e[r[c]]) {
            t2 = h;
            break;
          }
        }
        if (t2 === -1) return false;
        a[t2] = true;
        r[c] = r[c] << 6 | t2;
      }
    }
    for (h = 0; h < n2.length; h++) {
      const t2 = f[n2[h]];
      if (t2 === void 0) return false;
      for (c = s - 1; (c = f.indexOf(t2, c + 1)) !== -1; ) if (!n2.includes(c)) return false;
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
      const e2 = n2[r[c] & 63];
      d[t2] = l[e2];
      w[t2] = u[e2];
    }
    t.ht = d;
    t.ln = w;
    t.it = i;
    t.ot = e;
    for (h = 0; h < n2.length; h++) {
      if (a === void 0 || !a[h]) u[n2[h]].dispose();
    }
    return true;
  }
  function stageRemoval(t, e, i, s, n2, r, o, f, h) {
    const c = t.Xe;
    const a = t.ot;
    const l = t.ln;
    const u = [];
    let d = i;
    for (let w = i; w <= n2; d++, w++) {
      const n3 = c ? c(e[w]) : e[w];
      while (d <= s && (c ? c(a[d]) : a[d]) !== n3) u.push(l[d++]);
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
  function commitWindow(t, e, i, s, n2, r, o, f, h) {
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
      for (w = u - 1, p = i - 1; w > n2; w--, p--) {
        c[p] = c[w];
        if (a) a[p] = a[w];
        if (l) l[p] = l[w];
      }
    } else if (d < 0) {
      for (w = n2 + 1, p = r + 1; w < u; w++, p++) {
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
    let s, n2, r, o, f, h = this.ct ? this.ut ? () => {
      o[r] = signal(i[n2], pureOptions);
      return this.ft(accessor(o[r]), n2);
    } : () => {
      o[r] = signal(i[n2], pureOptions);
      f && (f[r] = signal(n2, pureOptions));
      return this.ft(accessor(o[r]), f ? accessor(f[r]) : void 0);
    } : this.lt ? () => {
      const t2 = i[n2];
      f[r] = signal(n2, pureOptions);
      return this.ft(t2, accessor(f[r]));
    } : () => {
      const t2 = i[n2];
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
        for (n2 = 0; n2 < e; n2++) {
          r = n2;
          t2[n2] = runWithOwner(c[n2] = createOwner(), h);
        }
      } catch (t3) {
        for (s = 0; s <= n2; s++) c[s] && disposeChildren(c[s], true);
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
        const n3 = i[s2];
        const r2 = Math.min(c, s2 + 32);
        let o2 = Math.max(t2, s2 - 32);
        while (o2 <= r2 && this.ot[o2] !== n3) o2++;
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
        for (n2 = a; n2 >= t2; n2--) {
          l = i[n2];
          u = this.Xe ? this.Xe(l) : l;
          s = d.get(u);
          w[n2 - t2] = s === void 0 ? -1 : s;
          d.set(u, n2);
        }
        for (s = t2; s <= c; s++) {
          l = this.ot[s];
          u = this.Xe ? this.Xe(l) : l;
          n2 = d.get(u);
          if (n2 !== void 0 && n2 !== -1) {
            A[n2] = this.ht[s];
            R[n2 - t2] = this.ln[s];
            o && (o[n2 - t2] = this.ct[s]);
            f && (f[n2 - t2] = this.lt[s]);
            n2 = w[n2 - t2];
            d.set(u, n2);
          } else {
            (p ??= []).push(this.ln[s]);
          }
        }
        try {
          for (n2 = t2; n2 <= a; n2++) {
            if (R[n2 - t2] !== void 0) continue;
            (m ??= []).push(R[n2 - t2] = createOwner());
            if (false) ;
            r = n2 - t2;
            A[n2] = runWithOwner(R[n2 - t2], h);
          }
        } catch (t3) {
          if (m) for (s = 0; s < m.length; s++) disposeChildren(m[s], true);
          throw t3;
        }
      }
      for (s = 0; s < t2; s++) A[s] = this.ht[s];
      for (n2 = a + 1; n2 < e; n2++) A[n2] = this.ht[n2 - _];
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
    for (let n2 = 0; n2 < r.length; n2++) {
      try {
        let o2 = r[n2];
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
    let shown3;
    return createMemo(() => {
      const c = condition(), run = shown3 = {};
      if (c) {
        const child = props.children;
        const fn = typeof child === "function" && child.length > 0;
        return fn ? keyed ? untrack(() => child(c), IS_DEV) : untrack(() => child(() => {
          verdict && shown3 === run || condition() || narrowedError("Show");
          return conditionValue();
        }), IS_DEV) : child;
      }
      return props.fallback;
    }, {
      sync: true
    });
  }

  // node_modules/solid-js/dist/internal.js
  var heldRead2 = heldRead;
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
    const insert2 = (n2, ref3) => {
      mv && n2.isConnected ? parentNode.moveBefore(n2, ref3) : parentNode.insertBefore(n2, ref3);
      if (marker || n2[$$SLOT]) n2[$$SLOT] = slot;
    };
    if (!aEnd) {
      for (const n2 of b) insert2(n2, marker);
      return;
    }
    const isLive = (n2) => n2 && n2.parentNode === parentNode && (!(n2 = n2[$$SLOT]) || n2 === slot);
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
  var hasOwn = Object.prototype.hasOwnProperty;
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
  function registerDelegatedRoot(root5) {
    registerDelegatedContainer(root5, root5);
  }
  function unregisterDelegatedRoot(root5) {
    unregisterDelegatedContainer(root5, root5);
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
    if (claimHandlers !== null && node._$claimed && claimAttributeSets.some((set2) => set2.includes(name.slice(name.indexOf(":") + 1)))) runClaimHandlers(claimHandlers, node);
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
      const key3 = prevKeys[i];
      if (!key3 || key3 === "undefined" || hasOwn.call(value, key3)) continue;
      node.classList.remove(key3);
    }
    for (i = 0, len = classKeys.length; i < len; i++) {
      const key3 = classKeys[i], classValue = !!value[key3];
      if (!key3 || key3 === "undefined" || applied[key3] === classValue || !classValue) continue;
      node.classList.add(key3);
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
        const again2 = ran;
        ran = true;
        if (typeof value !== "function") return value;
        const innerOptions = again2 && !(options && options.schedule) ? {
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
  function classListToObject(classList) {
    if (Array.isArray(classList)) {
      const result = {};
      flattenClassList(classList, result);
      classList = result;
    }
    if (classList && typeof classList === "object") {
      const result = {}, keys = Object.keys(classList);
      for (let i = 0, len = keys.length; i < len; i++) {
        const key3 = keys[i];
        if (!classList[key3]) continue;
        const classNames = key3.trim().split(/\s+/);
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
    const key3 = EVENT_KEY + e.type;
    const define = (name, value) => Object.defineProperty(e, name, {
      configurable: true,
      value
    });
    const handleNode = () => {
      const handler = node[key3];
      if (handler && !node.disabled) {
        define("currentTarget", node);
        const data = node[`${key3}Data`];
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
    current.forEach((n2, k) => {
      const at2 = items2.indexOf(current[k - 1]) + 1;
      if (items2.includes(n2)) n2._$u = 0;
      else if (n2._$u && n2.data != "" + items2[at2]) {
        items2.splice(at2, 0, n2);
        kept = items2;
      }
    });
    return kept || value;
  }
  function insertExpression(parent2, value, current, marker) {
    if (hydrationRt !== null && isHydrating(parent2)) {
      if (value && value !== current) {
        const arr = Array.isArray(value);
        for (const n2 of arr ? value : [value]) {
          if (n2 && n2.nodeType) {
            if (!isHydrating(n2)) return current;
          } else if (arr && (typeof n2 === "string" || typeof n2 === "number")) {
            return current;
          }
        }
        if (arr && Array.isArray(current) && value.every((n2) => current.includes(n2))) {
          current.forEach((n2) => value.includes(n2) || (n2._$u = 1));
          return current;
        }
      }
      return value;
    }
    if (value === current) return value;
    if (hydrationRt !== null && sharedConfig2.hydrating && value && value.length !== 0) {
      const tracked = [].concat(current ?? []);
      const items2 = [].concat(value);
      if (items2.every((n2) => (n2 === tracked[0] && tracked.shift(), n2?.parentNode === parent2)) && !tracked.length) return value;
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
    const first2 = parent2.firstChild;
    return first2 !== null && first2.nodeType === 3 && parent2.lastChild === first2;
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
      const first2 = parent2.firstChild;
      if (first2 && first2.nodeType === 3) first2.remove();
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

  // src/app/dialogBoxes.tsx
  var dialogBoxes_exports = {};
  __export(dialogBoxes_exports, {
    AskBox: () => AskBox,
    ConfirmBox: () => ConfirmBox,
    FolderBox: () => FolderBox,
    PickBox: () => PickBox
  });

  // src/app/dialogIcons.tsx
  var dialogIcons_exports = {};
  __export(dialogIcons_exports, {
    Icon: () => Icon2
  });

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

  // src/settings/icons.tsx
  var _tmpl$2 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linecap=round stroke-linejoin=round aria-hidden=true>`);
  var FOLDER = '<path d="M2 4.5V12.5a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1H8L6.5 3H3a1 1 0 0 0-1 1.5z"/>';
  var BRANCH = '<circle cx="4.5" cy="3.5" r="1.5"/><circle cx="4.5" cy="12.5" r="1.5"/><circle cx="11.5" cy="5.5" r="1.5"/><path d="M4.5 5v6M11.5 7c0 2.5-2 3-5 3.8"/>';
  var P = {
    agent: '<path d="M8 1.5v2M8 12.5v2M1.5 8h2M12.5 8h2"/><rect x="4" y="4" width="8" height="8" rx="2"/>',
    project: FOLDER,
    security: '<path d="M8 1.8 13 3.8v4c0 3-2.2 5.2-5 6.4-2.8-1.2-5-3.4-5-6.4v-4z"/>',
    models: '<ellipse cx="8" cy="4" rx="5" ry="2"/><path d="M3 4v8c0 1.1 2.2 2 5 2s5-.9 5-2V4M3 8c0 1.1 2.2 2 5 2s5-.9 5-2"/>',
    build: BRANCH,
    json: '<path d="M5.5 2.5c-1.5 0-2 .7-2 2v1.5c0 1-.5 1.5-1.5 2 1 .5 1.5 1 1.5 2v1.5c0 1.3.5 2 2 2M10.5 2.5c1.5 0 2 .7 2 2v1.5c0 1 .5 1.5 1.5 2-1 .5-1.5 1-1.5 2v1.5c0 1.3-.5 2-2 2"/>',
    list: '<path d="M5.5 4h8M5.5 8h8M5.5 12h8"/><path d="M2.5 4h.5M2.5 8h.5M2.5 12h.5"/>',
    folder: FOLDER + '<path d="M8 7.5v4M6 9.5h4"/>',
    key: '<circle cx="5.5" cy="10.5" r="3"/><path d="M7.7 8.3 13.5 2.5M11.5 4.5l1.5 1.5"/>',
    edit: '<path d="M10.5 2.5l3 3-8 8H2.5v-3z"/>',
    out: '<path d="M9.5 2.8h3.7v3.7M13.2 2.8 7.8 8.2M11.5 9.8v3.4H2.8V4.5h3.4"/>',
    away: '<path d="M5 11l6-6M6 5h5v5"/>',
    person: '<circle cx="8" cy="5.5" r="2.8"/><path d="M2.8 14c.6-2.8 2.7-4.3 5.2-4.3s4.6 1.5 5.2 4.3"/>',
    spark: '<path d="M8 1.8 9.4 6.6 14.2 8 9.4 9.4 8 14.2 6.6 9.4 1.8 8 6.6 6.6z"/>',
    eject: '<path d="M8 3 13 9H3z"/><path d="M3 12.5h10"/>',
    trash: '<path d="M2.5 4.5h11M6 4.5V3h4v1.5M4 4.5l.7 9h6.6l.7-9"/>',
    download: '<path d="M8 2.5v8M4.5 7 8 10.5 11.5 7M3 13.5h10"/>',
    home: '<path d="M2.5 7.5 8 2.5l5.5 5"/><path d="M4 6.5v7h8v-7"/>',
    play: '<path d="M5 3.2v9.6L12.5 8z"/>',
    stop: '<rect x="4" y="4" width="8" height="8" rx="1"/>',
    reset: '<path d="M3 8a5 5 0 1 0 1.5-3.6"/><path d="M3 2.5V5h2.5"/>',
    workspace: FOLDER,
    // the positions of a sliding switch
    reject: '<circle cx="8" cy="8" r="5.6"/><path d="M4.2 11.8 11.8 4.2"/>',
    ask: '<path d="M5.3 6a2.75 2.75 0 1 1 4.3 2.25c-1 .7-1.6 1.15-1.6 2.15M8 13v.01"/>',
    allow: '<path d="M3.2 8.6 6.4 11.7 12.8 4.8"/>'
  };
  var Icon = (p) => (() => {
    var _el$ = _tmpl$2();
    effect2(() => P[p.name] || "", (_v$) => {
      _el$.innerHTML = _v$;
    });
    return _el$;
  })();

  // src/app/dialogIcons.tsx
  var _tmpl$3 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linecap=round stroke-linejoin=round aria-hidden=true>`);
  var EYE = '<path d="M1.6 8S4 3.6 8 3.6 14.4 8 14.4 8 12 12.4 8 12.4 1.6 8 1.6 8z"/><circle cx="8" cy="8" r="2"/>';
  var PIN = '<path d="M5.8 2.5h4.4M6.4 2.5v4L4.2 9.2v.6h7.6v-.6L9.6 6.5v-4M8 9.8v3.9"/>';
  var P2 = {
    add: '<path d="M8 3v10M3 8h10"/>',
    close: '<path d="M4 4l8 8M12 4l-8 8"/>',
    search: '<circle cx="7" cy="7" r="4.4"/><path d="m10.3 10.3 3.2 3.2"/>',
    history: '<circle cx="8" cy="8" r="5.7"/><path d="M8 4.8V8l2.2 1.6"/>',
    ghost: '<path d="M3 13.5V7.8a5 5 0 0 1 10 0v5.7c-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0z"/><path d="M6.2 7.6v.4M9.8 7.6v.4"/>',
    undo: '<path d="M6.6 3C5.9 4.7 4.8 5.8 3.2 6.3c1.6.5 2.7 1.6 3.4 3.3"/><path d="M3.4 6.3h5.4a3.5 3.5 0 0 1 0 7H6"/>',
    stats: '<path d="M1.8 8.5h2.7L6.4 3.4l3 9.2 1.8-4.1h3"/>',
    log: '<path d="M3.5 2.5h9v11h-9z"/><path d="M6 5.5h4M6 8h4M6 10.5h2.5"/>',
    engine: '<rect x="2.5" y="3" width="11" height="4.3" rx="1.2"/><rect x="2.5" y="8.7" width="11" height="4.3" rx="1.2"/><path d="M5 5.2h.01M5 10.9h.01"/>',
    settings: '<path d="M2 5h7M12.5 5H14M2 11h1.5M7 11h7"/><circle cx="10.7" cy="5" r="1.7"/><circle cx="5.2" cy="11" r="1.7"/>',
    flask: '<path d="M6 2.3v4L3 12.1a1.2 1.2 0 0 0 1.1 1.7h7.8a1.2 1.2 0 0 0 1.1-1.7L10 6.3v-4M5 2.3h6"/>',
    file: '<path d="M4 2h5l3 3v9H4zM9 2v3h3"/>',
    terminal: '<rect x="2" y="3" width="12" height="10" rx="1.6"/><path d="M4.8 6.2 6.6 8 4.8 9.8M8.2 10h3"/>',
    starts: '<path d="M2.5 5h11M2.5 8h6M2.5 11h.01M5 11h.01M7.5 11h.01"/>',
    up: '<path d="M8 13V3.4M4.7 6.8C6.4 6.1 7.5 5 8 3.4c.5 1.6 1.6 2.7 3.3 3.4"/>',
    back: '<path d="M12.6 8H3.4M6.8 4.7C6.1 6.4 5 7.5 3.4 8c1.6.5 2.7 1.6 3.4 3.3"/>',
    ticks: '<path d="M2.4 4.6 3.5 5.7 5.6 3.1M2.4 11 3.5 12.1 5.6 9.5M8.2 4.7h5.4M8.2 11.1h5.4"/>',
    tick: '<path d="M4.4 8.3 6.9 10.8 11.6 5.4"/>',
    pin: PIN,
    pinned: PIN.replace("<path", '<path fill="currentColor" fill-opacity=".45"'),
    eye: EYE,
    hidden: EYE + '<path d="M3 13 13 3"/>',
    info: '<circle cx="8" cy="8" r="6"/><path d="M8 7.4v3.8M8 4.9v.1"/>',
    warn: '<path d="M8 2.4 14.2 13H1.8z"/><path d="M8 6.4v3.2M8 11.3v.1"/>',
    error: '<path d="M5.4 2h5.2L14 5.4v5.2L10.6 14H5.4L2 10.6V5.4z"/><path d="M8 4.9v3.8M8 11v.1"/>'
  };
  var Icon2 = (p) => p.name in P2 ? (() => {
    var _el$ = _tmpl$3();
    effect2(() => P2[p.name], (_v$) => {
      _el$.innerHTML = _v$;
    });
    return _el$;
  })() : createComponent(Icon, { get name() {
    return p.name;
  } });

  // src/app/dialogList.tsx
  var dialogList_exports = {};
  __export(dialogList_exports, {
    Filter: () => Filter,
    List: () => List,
    More: () => More,
    inside: () => inside,
    room: () => room,
    useRows: () => useRows
  });
  var _tmpl$4 = /* @__PURE__ */ template(`<div class=dl-find><input type=text role=combobox aria-expanded=true aria-controls=dlRows aria-autocomplete=list spellcheck=false autocomplete=off>`);
  var _tmpl$22 = /* @__PURE__ */ template(`<div class=dl-rows id=dlRows role=listbox>`);
  var _tmpl$32 = /* @__PURE__ */ template(`<div class=dl-none>`);
  var _tmpl$42 = /* @__PURE__ */ template(`<div class=dl-row role=option><!><span class=dl-label></span><span class=dl-about></span><!>`);
  var _tmpl$5 = /* @__PURE__ */ template(`<span class=dl-tick>`);
  var _tmpl$6 = /* @__PURE__ */ template(`<span class=dl-ico>`);
  var _tmpl$7 = /* @__PURE__ */ template(`<span class=dl-btns>`);
  var _tmpl$8 = /* @__PURE__ */ template(`<button class=dl-ib>`);
  var _tmpl$9 = /* @__PURE__ */ template(`<span class=dl-more role=status>`);
  var ROW = 30;
  var MOST = 12;
  var REST = 172;
  var [high, setHigh] = createSignal2(innerHeight);
  var [wide, setWide] = createSignal2(innerWidth);
  window.addEventListener("resize", () => {
    setHigh(innerHeight);
    setWide(innerWidth);
  });
  var inside = () => Math.min(560, wide() - 16) - 24;
  var top = () => Math.min(140, Math.max(8, high() * 0.14));
  var room = () => Math.max(2, Math.min(MOST, Math.floor((high() - top() - REST) / ROW)));
  function useRows(items2, slots) {
    const [find, setFind] = createSignal2(""), [want, setAt2] = createSignal2(0), [from3, setFrom] = createSignal2(0);
    const found = createMemo2(() => {
      const words = find().toLowerCase().split(/\s+/).filter(Boolean);
      if (!words.length) return items2();
      const has = (text) => words.every((w) => text.toLowerCase().includes(w));
      const hits = items2().filter((i) => has(`${i.label} ${i.about ?? ""} ${i.value}`));
      return [...hits.filter((i) => has(i.label)), ...hits.filter((i) => !has(i.label))];
    });
    const at2 = () => Math.max(0, Math.min(want(), found().length - 1));
    const first2 = () => Math.max(0, Math.min(from3(), found().length - slots()));
    const shown3 = createMemo2(() => found().slice(first2(), first2() + slots()));
    const go2 = (to) => {
      const n2 = found().length, on = n2 ? (to + n2) % n2 : 0;
      setFrom(on < first2() ? on : on >= first2() + slots() ? on - slots() + 1 : first2());
      setAt2(on);
      flush();
    };
    return {
      find,
      found,
      shown: shown3,
      first: first2,
      at: at2,
      go: go2,
      now: () => found()[at2()],
      more: () => found().length - shown3().length,
      type: (text) => {
        setFind(text);
        setAt2(0);
        setFrom(0);
        flush();
      },
      /** True: the key was for the list. */
      key: (e) => {
        const step3 = {
          ArrowDown: 1,
          ArrowUp: -1,
          PageDown: slots(),
          PageUp: -slots()
        }[e.key];
        if (!step3) return false;
        e.preventDefault();
        go2(Math.abs(step3) === 1 ? at2() + step3 : Math.max(0, Math.min(at2() + step3, found().length - 1)));
        return true;
      }
    };
  }
  var Filter = (p) => (() => {
    var _el$ = _tmpl$4();
    var _el$2 = _el$.firstChild;
    insert(_el$, createComponent(Icon2, { name: "search" }), _el$2);
    _el$2.addEventListener("input", (e) => p.rows.type(e.currentTarget.value));
    effect2(() => {
      return {
        e: p.rows.now() ? "dl" + p.rows.at() : void 0,
        t: p.name,
        a: p.hint
      };
    }, ({ e, t, a }, _p$) => {
      e !== _p$?.e && setAttribute(_el$2, "aria-activedescendant", e);
      t !== _p$?.t && setAttribute(_el$2, "aria-label", t);
      a !== _p$?.a && setAttribute(_el$2, "placeholder", a);
    });
    return _el$;
  })();
  function List(p) {
    const icons = () => p.rows.found().some((i) => i.icon);
    var _el$3 = _tmpl$22();
    insert(_el$3, createComponent(For, {
      get each() {
        return p.rows.shown();
      },
      keyed: (i) => i.value,
      get fallback() {
        var _el$4 = _tmpl$32();
        insert(_el$4, () => {
          return p.none;
        });
        return _el$4;
      },
      children: (i, n2) => {
        const at2 = () => p.rows.first() + n2(), on = () => at2() === p.rows.at(), ticked = () => p.ticked?.(i()) ?? false;
        var _el$5 = _tmpl$42();
        var _el$6 = _el$5.firstChild;
        var _el$7 = _el$6.nextSibling;
        var _el$8 = _el$7.nextSibling;
        var _el$9 = _el$8.nextSibling;
        _el$5.addEventListener("click", () => p.take(i()));
        _el$5.addEventListener("pointermove", () => {
          if (!on()) p.rows.go(at2());
        });
        insert(_el$5, (() => {
          var _c$ = memo(() => {
            return !!p.ticked;
          });
          return () => {
            return _c$() ? (() => {
              var _el$10 = _tmpl$5();
              insert(_el$10, createComponent(Icon2, { name: "tick" }));
              effect2(() => !!ticked(), (_v$, _$p) => {
                _v$ !== _$p && _el$10.classList.toggle("on", _v$);
              });
              return _el$10;
            })() : void 0;
          };
        })(), _el$6);
        insert(_el$5, (() => {
          var _c$2 = memo(() => {
            return !!icons();
          });
          return () => {
            return _c$2() ? (() => {
              var _el$11 = _tmpl$6();
              insert(_el$11, createComponent(Icon2, { get name() {
                return i().icon ?? "";
              } }));
              return _el$11;
            })() : void 0;
          };
        })(), _el$7);
        insert(_el$7, () => {
          return i().label;
        });
        insert(_el$8, () => {
          return i().about;
        });
        insert(_el$5, (() => {
          var _c$3 = memo(() => {
            return !!i().buttons?.length;
          });
          return () => {
            return _c$3() ? (() => {
              var _el$12 = _tmpl$7();
              insert(_el$12, createComponent(For, {
                get each() {
                  return i().buttons;
                },
                children: (b) => (() => {
                  var _el$13 = _tmpl$8();
                  _el$13.addEventListener("click", async (e) => {
                    e.stopPropagation();
                    await b.press();
                    p.pressed?.();
                  });
                  insert(_el$13, createComponent(Icon2, { get name() {
                    return b.icon;
                  } }));
                  effect2(() => {
                    return {
                      e: !!(b.danger === true),
                      t: b.tip,
                      a: `${b.tip}: ${i().label}`,
                      o: on() ? "0" : "-1"
                    };
                  }, ({ e, t, a, o }, _p$) => {
                    e !== _p$?.e && _el$13.classList.toggle("danger", e);
                    t !== _p$?.t && setAttribute(_el$13, "data-tip", t);
                    a !== _p$?.a && setAttribute(_el$13, "aria-label", a);
                    o !== _p$?.o && setAttribute(_el$13, "tabindex", o);
                  });
                  return _el$13;
                })()
              }));
              return _el$12;
            })() : void 0;
          };
        })(), _el$9);
        effect2(() => {
          return {
            e: !!on(),
            t: "dl" + at2(),
            a: (p.ticked ? ticked() : on()) ? "true" : "false",
            o: i().buttons?.length ?? 0
          };
        }, ({ e, t, a, o }, _p$) => {
          e !== _p$?.e && _el$5.classList.toggle("on", e);
          t !== _p$?.t && setAttribute(_el$5, "id", t);
          a !== _p$?.a && setAttribute(_el$5, "aria-selected", a);
          o !== _p$?.o && setStyleProperty(_el$5, "--btns", o);
        });
        return _el$5;
      }
    }));
    effect2(() => {
      return {
        e: p.name,
        t: p.ticked ? "true" : void 0,
        a: p.slots * ROW + "px"
      };
    }, ({ e, t, a }, _p$) => {
      e !== _p$?.e && setAttribute(_el$3, "aria-label", e);
      t !== _p$?.t && setAttribute(_el$3, "aria-multiselectable", t);
      a !== _p$?.a && setStyleProperty(_el$3, "height", a);
    });
    return _el$3;
  }
  var More = (p) => (() => {
    var _el$14 = _tmpl$9();
    insert(_el$14, () => {
      return p.why || (p.rows.more() ? `${p.rows.more()} more: type to find` : "");
    });
    effect2(() => !!Boolean(p.why), (_v$, _$p) => {
      _v$ !== _$p && _el$14.classList.toggle("why", _v$);
    });
    return _el$14;
  })();

  // src/app/host.ts
  var api = acquireVsCodeApi();
  var locals = /* @__PURE__ */ new Map();
  var heard = /* @__PURE__ */ new Map();
  var waiting = /* @__PURE__ */ new Map();
  var ids = 0;
  window.mentatPage = { take(m) {
    return (locals.get(m.type) ?? []).some((on) => on(m) !== false);
  } };
  function local(type, on) {
    locals.set(type, [on, ...locals.get(type) ?? []]);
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

  // src/app/dialogBoxes.tsx
  var _tmpl$10 = /* @__PURE__ */ template(`<div class="dl-box dl-pick"role=dialog aria-modal=true><div class=dl-head><span class=dl-title></span></div><!><!><!>`);
  var _tmpl$23 = /* @__PURE__ */ template(`<button class=dl-ib>`);
  var _tmpl$33 = /* @__PURE__ */ template(`<div class=dl-foot><!><!>`);
  var _tmpl$43 = /* @__PURE__ */ template(`<div class=dl-end>`);
  var _tmpl$52 = /* @__PURE__ */ template(`<button class="dl-btn main"><span class=dl-n>`);
  var _tmpl$62 = /* @__PURE__ */ template(`<div class="dl-box dl-ask"role=alertdialog aria-modal=true aria-describedby=dlText><p id=dlText></p><div class=dl-foot><span class=dl-more></span><button class=dl-btn>Cancel</button><button class="dl-btn main">`);
  var _tmpl$72 = /* @__PURE__ */ template(`<div class="dl-box dl-ask"role=dialog aria-modal=true><div class=dl-head><span class=dl-title></span></div><div class=dl-find><input type=text aria-describedby=dlWhy spellcheck=false autocomplete=off></div><div class=dl-foot><span class="dl-more why"id=dlWhy role=status></span><button class=dl-btn>Cancel</button><button class="dl-btn main">`);
  var _tmpl$82 = /* @__PURE__ */ template(`<div class="dl-box dl-pick"role=dialog aria-modal=true><div class=dl-head><span class=dl-title></span></div><div class=dl-path><button class=dl-ib data-tip="Go up"aria-label="Go up"></button></div><!><div class=dl-foot><button class=dl-btn>Cancel</button><button class="dl-btn main">`);
  var _tmpl$92 = /* @__PURE__ */ template(`<button class=dl-crumb>`);
  var _tmpl$102 = /* @__PURE__ */ template(`<span class=dl-by aria-hidden=true>/`);
  var inButton = (e) => e.target instanceof HTMLButtonElement;
  function PickBox(p) {
    const o = p.o, [turn2, setTurn] = createSignal2(0), given = o.items;
    const all2 = createMemo2(() => {
      turn2();
      return typeof given === "function" ? given() : given;
    });
    const most = createMemo2((last2) => Math.max(last2 ?? 1, all2().length));
    const slots = () => Math.min(room(), most()), rows = useRows(all2, slots);
    const [ticks, setTicks] = createSignal2(new Set(all2().filter((i) => i.on).map((i) => i.value)));
    const ticked = () => all2().filter((i) => ticks().has(i.value)).map((i) => i.value);
    let box3;
    const take2 = (i) => {
      if (!i || o.stay) return;
      if (!o.many) {
        p.done([i.value]);
        return;
      }
      setTicks((was) => {
        const now3 = new Set(was);
        if (!now3.delete(i.value)) now3.add(i.value);
        return now3;
      });
      flush();
    };
    const takeAll = () => {
      if (ticked().length) p.done(ticked());
    };
    const key3 = (e) => {
      if (rows.key(e) || e.key !== "Enter" || inButton(e)) return;
      e.preventDefault();
      if (o.many && (e.ctrlKey || e.metaKey)) takeAll();
      else take2(rows.now());
    };
    var _el$ = _tmpl$10();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.firstChild;
    var _el$4 = _el$2.nextSibling;
    var _el$5 = _el$4.nextSibling;
    var _el$6 = _el$5.nextSibling;
    _el$.addEventListener("keydown", key3);
    ref(() => {
      return (el) => {
        box3 = el;
      };
    }, _el$);
    insert(_el$3, () => {
      return o.title;
    });
    insert(_el$2, createComponent(For, {
      get each() {
        return o.tools ?? [];
      },
      children: (b) => (() => {
        var _el$7 = _tmpl$23();
        _el$7.addEventListener("click", () => {
          void b.press();
        });
        insert(_el$7, createComponent(Icon2, { get name() {
          return b.icon;
        } }));
        effect2(() => {
          return {
            e: !!(b.danger === true),
            t: b.tip,
            a: b.tip
          };
        }, ({ e, t, a }, _p$) => {
          e !== _p$?.e && _el$7.classList.toggle("danger", e);
          t !== _p$?.t && setAttribute(_el$7, "data-tip", t);
          a !== _p$?.a && setAttribute(_el$7, "aria-label", a);
        });
        return _el$7;
      })()
    }), null);
    insert(_el$, createComponent(Filter, {
      rows,
      get name() {
        return `Find in ${o.title}`;
      },
      get hint() {
        return o.hint || "Type to find";
      }
    }), _el$4);
    insert(_el$, createComponent(List, {
      rows,
      get slots() {
        return slots();
      },
      get name() {
        return o.title;
      },
      get none() {
        return memo(() => {
          return !!all2().length;
        })() ? "Nothing found" : o.empty || "Nothing here yet";
      },
      take: take2,
      get ticked() {
        return o.many ? (i) => ticks().has(i.value) : void 0;
      },
      pressed: () => {
        setTurn((n2) => n2 + 1);
        flush();
        box3?.querySelector("input")?.focus();
      }
    }), _el$5);
    insert(_el$, (() => {
      var _c$ = memo(() => {
        return !!(o.many || o.tools?.length || most() > slots());
      });
      return () => {
        return _c$() ? (() => {
          var _el$8 = _tmpl$33();
          var _el$9 = _el$8.firstChild;
          var _el$10 = _el$9.nextSibling;
          insert(_el$8, createComponent(More, { rows }), _el$9);
          insert(_el$8, createComponent(Show, {
            get when() {
              return o.many;
            },
            children: (verb) => (() => {
              var _el$12 = _tmpl$52();
              var _el$13 = _el$12.firstChild;
              _el$12.addEventListener("click", takeAll);
              insert(_el$12, verb, _el$13);
              insert(_el$13, () => {
                return ticked().length || "";
              });
              effect2(() => {
                return {
                  e: !!(o.danger === true),
                  t: !ticked().length
                };
              }, ({ e, t }, _p$) => {
                e !== _p$?.e && _el$12.classList.toggle("danger", e);
                t !== _p$?.t && setAttribute(_el$12, "disabled", t);
              });
              return _el$12;
            })()
          }), _el$10);
          return _el$8;
        })() : _tmpl$43();
      };
    })(), _el$6);
    effect2(() => o.title, (_v$, _$p) => {
      _v$ !== _$p && setAttribute(_el$, "aria-label", _v$);
    });
    return _el$;
  }
  var ConfirmBox = (p) => (() => {
    var _el$14 = _tmpl$62();
    var _el$15 = _el$14.firstChild;
    var _el$16 = _el$15.nextSibling;
    var _el$17 = _el$16.firstChild;
    var _el$18 = _el$17.nextSibling;
    var _el$19 = _el$18.nextSibling;
    insert(_el$15, () => {
      return p.o.text;
    });
    _el$18.addEventListener("click", () => p.done(null));
    _el$19.addEventListener("click", () => p.done(true));
    insert(_el$19, () => {
      return p.o.yes;
    });
    effect2(() => {
      return {
        e: p.o.yes,
        t: p.o.danger,
        a: !!p.o.danger,
        o: !p.o.danger
      };
    }, ({ e, t, a, o }, _p$) => {
      e !== _p$?.e && setAttribute(_el$14, "aria-label", e);
      t !== _p$?.t && setAttribute(_el$18, "autofocus", t);
      a !== _p$?.a && _el$19.classList.toggle("danger", a);
      o !== _p$?.o && setAttribute(_el$19, "autofocus", o);
    });
    return _el$14;
  })();
  function AskBox(p) {
    const [why, setWhy] = createSignal2("");
    let input3;
    const send = () => {
      const text = input3?.value.trim() ?? "", wrong = p.o.check?.(text) || (text ? "" : "Type something first");
      if (!wrong) {
        p.done(text);
        return;
      }
      setWhy(wrong);
      flush();
      input3?.focus();
    };
    var _el$20 = _tmpl$72();
    var _el$21 = _el$20.firstChild;
    var _el$22 = _el$21.firstChild;
    var _el$23 = _el$21.nextSibling;
    var _el$24 = _el$23.firstChild;
    var _el$25 = _el$23.nextSibling;
    var _el$26 = _el$25.firstChild;
    var _el$27 = _el$26.nextSibling;
    var _el$28 = _el$27.nextSibling;
    insert(_el$22, () => {
      return p.o.title;
    });
    _el$24.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.isComposing) {
        e.preventDefault();
        send();
      }
    });
    _el$24.addEventListener("input", (e) => {
      setWhy(e.currentTarget.value.trim() ? p.o.check?.(e.currentTarget.value.trim()) ?? "" : "");
      flush();
    });
    ref(() => {
      return (el) => {
        input3 = el;
      };
    }, _el$24);
    insert(_el$26, why);
    _el$27.addEventListener("click", () => p.done(null));
    _el$28.addEventListener("click", send);
    insert(_el$28, () => {
      return p.o.yes || "OK";
    });
    effect2(() => {
      return {
        e: p.o.title,
        t: p.o.title,
        a: why() ? "true" : void 0,
        o: p.o.hint
      };
    }, ({ e, t, a, o }, _p$) => {
      e !== _p$?.e && setAttribute(_el$20, "aria-label", e);
      t !== _p$?.t && setAttribute(_el$24, "aria-label", t);
      a !== _p$?.a && setAttribute(_el$24, "aria-invalid", a);
      o !== _p$?.o && setAttribute(_el$24, "placeholder", o);
    });
    return _el$20;
  }
  function crumbs(path, chars) {
    const by = path.includes("\\") ? "\\" : "/", names = path.split(by).filter(Boolean), root5 = path.startsWith("/") ? "/" : "";
    const all2 = names.map((name, i) => ({
      name,
      path: root5 + names.slice(0, i + 1).join(by) + (/:$/.test(name) ? by : "")
    }));
    if (root5) all2.unshift({
      name: "/",
      path: "/"
    });
    let left2 = chars, from3 = all2.length - 1;
    while (from3 > 0 && (left2 -= (all2[from3]?.name.length ?? 0) + 2) > (all2[from3 - 1]?.name.length ?? 0)) from3--;
    const cut = all2[from3 - 1];
    return cut ? [{
      name: "…",
      path: cut.path
    }, ...all2.slice(from3)] : all2;
  }
  function FolderBox(p) {
    const [at2, setAt2] = createSignal2({
      path: "",
      up: null,
      names: []
    }), [why, setWhy] = createSignal2("");
    const slots = () => Math.min(room(), 10);
    const rows = useRows(() => at2().names.map((n2) => ({
      value: n2,
      label: n2,
      icon: "project"
    })), slots);
    const parts = createMemo2(() => crumbs(at2().path, (inside() - 56) / 8));
    let box3, asked2 = 0;
    const open2 = async (path) => {
      const mine = ++asked2, got2 = await ask({
        type: "folders",
        ...path ? { path } : {}
      });
      if (mine !== asked2) return;
      if (got2.why || !got2.path) setWhy(got2.why || "That folder can't be opened.");
      else {
        setWhy("");
        setAt2({
          path: got2.path,
          up: got2.up ?? null,
          names: got2.names ?? []
        });
        const input3 = box3?.querySelector("input");
        if (input3) input3.value = "";
        rows.type("");
      }
      flush();
      box3?.querySelector("input")?.focus();
    };
    const into = (i) => {
      const { path } = at2(), by = path.includes("\\") ? "\\" : "/";
      if (i) void open2(path.endsWith(by) ? path + i.value : path + by + i.value);
    };
    const up = () => {
      const to = at2().up;
      if (to) void open2(to);
    };
    const key3 = (e) => {
      if (rows.key(e) || inButton(e)) return;
      if (e.key === "Backspace" && !rows.find()) {
        e.preventDefault();
        up();
      } else if (e.key === "Enter") {
        e.preventDefault();
        if (e.ctrlKey || e.metaKey) p.done(at2().path || null);
        else into(rows.now());
      }
    };
    void open2(p.o.from);
    var _el$29 = _tmpl$82();
    var _el$30 = _el$29.firstChild;
    var _el$31 = _el$30.firstChild;
    var _el$32 = _el$30.nextSibling;
    var _el$33 = _el$32.firstChild;
    var _el$34 = _el$32.nextSibling;
    var _el$35 = _el$34.nextSibling;
    var _el$36 = _el$35.firstChild;
    var _el$37 = _el$36.nextSibling;
    _el$29.addEventListener("keydown", key3);
    ref(() => {
      return (el) => {
        box3 = el;
      };
    }, _el$29);
    insert(_el$31, () => {
      return p.o.title;
    });
    _el$33.addEventListener("click", up);
    insert(_el$33, createComponent(Icon2, { name: "up" }));
    insert(_el$32, createComponent(For, {
      get each() {
        return parts();
      },
      keyed: false,
      children: (c, i) => [memo(() => {
        return memo(() => {
          return !!(i > 1 || i === 1 && parts()[0]?.name !== "/");
        })() ? _tmpl$102() : void 0;
      }), (() => {
        var _el$38 = _tmpl$92();
        _el$38.addEventListener("click", () => {
          void open2(c().path);
        });
        insert(_el$38, () => {
          return c().name;
        });
        effect2(() => c().path, (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$38, "aria-label", _v$);
        });
        return _el$38;
      })()]
    }), null);
    insert(_el$29, createComponent(Filter, {
      rows,
      name: "Find a folder",
      hint: "Type to find a folder"
    }), _el$34);
    insert(_el$29, createComponent(List, {
      rows,
      get slots() {
        return slots();
      },
      name: "Folders",
      get none() {
        return memo(() => {
          return !at2().path;
        })() ? "" : at2().names.length ? "Nothing found" : "No folders in here";
      },
      take: into
    }), _el$35);
    insert(_el$35, createComponent(More, {
      rows,
      get why() {
        return why();
      }
    }), _el$36);
    _el$36.addEventListener("click", () => p.done(null));
    _el$37.addEventListener("click", () => p.done(at2().path));
    insert(_el$37, () => {
      return p.o.yes;
    });
    effect2(() => {
      return {
        e: p.o.title,
        t: !at2().up,
        a: !at2().path
      };
    }, ({ e, t, a }, _p$) => {
      e !== _p$?.e && setAttribute(_el$29, "aria-label", e);
      t !== _p$?.t && setAttribute(_el$33, "disabled", t);
      a !== _p$?.a && setAttribute(_el$37, "disabled", a);
    });
    return _el$29;
  }

  // src/app/dialogNotices.tsx
  var dialogNotices_exports = {};
  __export(dialogNotices_exports, {
    Notices: () => Notices,
    notice: () => notice
  });
  var _tmpl$11 = /* @__PURE__ */ template(`<span class=dn-bar role=progressbar aria-valuemin=0 aria-valuemax=100><i>`);
  var _tmpl$24 = /* @__PURE__ */ template(`<div class=dn aria-live=polite>`);
  var _tmpl$34 = /* @__PURE__ */ template(`<div><span class=dn-text></span><!><!><button class=dl-ib data-tip=Close aria-label=Close></button><!>`);
  var _tmpl$44 = /* @__PURE__ */ template(`<span class=dn-pct>%`);
  var _tmpl$53 = /* @__PURE__ */ template(`<button class="dl-btn main">`);
  var _tmpl$63 = /* @__PURE__ */ template(`<button class=dl-ib data-tip=Stop aria-label=Stop>`);
  var STAY = 4e3;
  var MOST2 = 4;
  var [lines, setLines] = createSignal2([]);
  var [high2, setHigh2] = createSignal2(false);
  var timers = /* @__PURE__ */ new Map();
  var root;
  var held = false;
  var ids2 = 0;
  var goes = (n2) => (n2.level ?? "info") === "info" && n2.percent === void 0 && !n2.act;
  function drop(id) {
    clearTimeout(timers.get(id));
    timers.delete(id);
    setLines((all2) => all2.filter((n2) => n2.notice !== id));
    flush();
  }
  function wait(id) {
    clearTimeout(timers.get(id));
    timers.set(id, window.setTimeout(() => {
      if (document.hidden) document.addEventListener("visibilitychange", () => {
        if (timers.has(id)) wait(id);
      }, { once: true });
      else if (held) wait(id);
      else drop(id);
    }, STAY));
  }
  function place() {
    if (!root) return;
    const wide3 = Math.min(340, innerWidth - 24), left2 = innerWidth - 12 - wide3, up = innerHeight - 20 - Math.max(root.offsetHeight, 44);
    setHigh2([...document.querySelectorAll(".composer-card, .mode-strip, .model-line")].some((el) => {
      const r = el.getBoundingClientRect();
      return r.width > 0 && r.right > left2 && r.bottom > up;
    }));
    flush();
  }
  function notice(n2) {
    const id = n2.notice || "n" + ++ids2;
    if (n2.gone) {
      drop(id);
      return;
    }
    const line = {
      ...n2,
      notice: id
    };
    setLines((all2) => all2.some((x) => x.notice === id) ? all2.map((x) => x.notice === id ? line : x) : [...all2, line]);
    flush();
    place();
    clearTimeout(timers.get(id));
    if (goes(n2)) wait(id);
  }
  var Bar = (p) => (() => {
    var _el$ = _tmpl$11();
    var _el$2 = _el$.firstChild;
    effect2(() => {
      return {
        e: !!(p.at === null),
        t: p.at ?? void 0,
        a: (p.at ?? 30) + "%"
      };
    }, ({ e, t, a }, _p$) => {
      e !== _p$?.e && _el$.classList.toggle("unknown", e);
      t !== _p$?.t && setAttribute(_el$, "aria-valuenow", t);
      a !== _p$?.a && setStyleProperty(_el$2, "width", a);
    });
    return _el$;
  })();
  var Notices = () => (() => {
    var _el$3 = _tmpl$24();
    _el$3.addEventListener("pointerleave", () => {
      held = false;
    });
    _el$3.addEventListener("pointerenter", () => {
      held = true;
    });
    ref(() => {
      return (el) => {
        root = el;
      };
    }, _el$3);
    insert(_el$3, createComponent(For, {
      get each() {
        return lines().slice(-MOST2);
      },
      keyed: (n2) => n2.notice,
      children: (n2) => (() => {
        var _el$4 = _tmpl$34();
        var _el$5 = _el$4.firstChild;
        var _el$6 = _el$5.nextSibling;
        var _el$7 = _el$6.nextSibling;
        var _el$8 = _el$7.nextSibling;
        var _el$9 = _el$8.nextSibling;
        insert(_el$4, createComponent(Icon2, { get name() {
          return n2().level ?? "info";
        } }), _el$5);
        insert(_el$5, () => {
          return n2().text;
        });
        insert(_el$4, (() => {
          var _c$ = memo(() => {
            return typeof n2().percent === "number";
          });
          return () => {
            return _c$() ? (() => {
              var _el$10 = _tmpl$44();
              var _el$11 = _el$10.firstChild;
              insert(_el$10, () => {
                return Math.round(n2().percent ?? 0);
              }, _el$11);
              return _el$10;
            })() : void 0;
          };
        })(), _el$6);
        insert(_el$4, createComponent(Show, {
          get when() {
            return n2().act;
          },
          children: (a) => (() => {
            var _el$12 = _tmpl$53();
            _el$12.addEventListener("click", () => {
              a().press();
              drop(n2().notice);
            });
            insert(_el$12, () => {
              return a().label;
            });
            return _el$12;
          })()
        }), _el$7);
        insert(_el$4, (() => {
          var _c$2 = memo(() => {
            return !!n2().stop;
          });
          return () => {
            return _c$2() ? (() => {
              var _el$13 = _tmpl$63();
              _el$13.addEventListener("click", () => post({
                type: "notice_stop",
                notice: n2().notice
              }));
              insert(_el$13, createComponent(Icon2, { name: "stop" }));
              return _el$13;
            })() : void 0;
          };
        })(), _el$8);
        _el$8.addEventListener("click", () => drop(n2().notice));
        insert(_el$8, createComponent(Icon2, { name: "close" }));
        insert(_el$4, (() => {
          var _c$3 = memo(() => {
            return n2().percent !== void 0;
          });
          return () => {
            return _c$3() ? createComponent(Bar, { get at() {
              return n2().percent ?? null;
            } }) : void 0;
          };
        })(), _el$9);
        effect2(() => {
          return {
            e: readShallow(["dn-line", n2().level ?? "info"]),
            t: n2().level === "error" ? "alert" : void 0
          };
        }, ({ e, t }, _p$) => {
          className(_el$4, e, _p$?.e);
          t !== _p$?.t && setAttribute(_el$4, "role", t);
        });
        return _el$4;
      })()
    }));
    effect2(() => !!high2(), (_v$, _$p) => {
      _v$ !== _$p && _el$3.classList.toggle("high", _v$);
    });
    return _el$3;
  })();
  window.addEventListener("resize", () => {
    if (lines().length) place();
  });

  // src/app/Dialogs.tsx
  var _tmpl$12 = /* @__PURE__ */ template(`<div class=dl-over>`);
  var root2 = document.createElement("div");
  var news = document.createElement("div");
  var [now, setNow] = createSignal2(null);
  var from2 = null;
  function behind() {
    const settings2 = document.body.classList.contains("set-open");
    for (const el of document.body.children) if (el instanceof HTMLElement && el !== root2 && el.id !== "mTip") el.inert = now() !== null || settings2 && el.id !== "settingsPage" && el !== news;
    root2.inert = false;
  }
  function back() {
    if (from2 instanceof HTMLElement && from2.isConnected && from2.checkVisibility()) from2.focus();
    if (document.activeElement === document.body || !document.activeElement) document.querySelector(document.body.classList.contains("set-open") ? '#settingsPage .tab[aria-selected="true"]' : "#input")?.focus();
    from2 = null;
  }
  var land2 = () => {
    (root2.querySelector("[autofocus]") ?? root2.querySelector("input") ?? root2.querySelector("button"))?.focus();
  };
  function show(box3) {
    now()?.end();
    return new Promise((ok) => {
      const done = (v) => {
        if (now() !== me) return;
        setNow(null);
        flush();
        behind();
        back();
        ok(v);
      };
      const me = {
        draw: () => box3(done),
        end: () => done(null)
      };
      from2 = document.activeElement;
      setNow(me);
      flush();
      behind();
      land2();
    });
  }
  var pick = (o) => show((done) => createComponent(PickBox, {
    o,
    done
  }));
  var confirm = async (text, yes, danger = false) => await show((done) => createComponent(ConfirmBox, {
    o: {
      text,
      yes,
      danger
    },
    done
  })) === true;
  var askText = (o) => show((done) => createComponent(AskBox, {
    o,
    done
  }));
  var pickFolder = (o) => show((done) => createComponent(FolderBox, {
    o,
    done
  }));
  function tab(e) {
    const all2 = [...root2.querySelectorAll("input, button")].filter((b) => b.tabIndex >= 0 && b.checkVisibility({ visibilityProperty: true }) && !b.matches(":disabled"));
    const at2 = all2.findIndex((b) => b === document.activeElement), to = all2[(at2 + (e.shiftKey ? -1 : 1) + all2.length) % all2.length];
    e.preventDefault();
    to?.focus();
  }
  var level = (v) => v === "warn" || v === "error" ? v : "info";
  function mountDialogs() {
    root2.id = "dialogs";
    news.id = "notices";
    document.body.append(news, root2);
    render(() => createComponent(Show, {
      get when() {
        return now();
      },
      keyed: true,
      children: (d) => (() => {
        var _el$ = _tmpl$12();
        insert(_el$, () => {
          return d.draw();
        });
        return _el$;
      })()
    }), root2);
    render(() => createComponent(Notices, {}), news);
    window.addEventListener("keydown", (e) => {
      const open2 = now();
      if (!open2) return;
      if (e.key === "Escape" && !e.isComposing) {
        e.preventDefault();
        e.stopImmediatePropagation();
        open2.end();
      } else if (e.key === "Tab") {
        e.stopImmediatePropagation();
        tab(e);
      } else if (!(e.target instanceof Node && root2.contains(e.target))) {
        e.stopImmediatePropagation();
        land2();
      }
    }, true);
    let down = null;
    root2.addEventListener("pointerdown", (e) => {
      down = e.target;
    });
    root2.addEventListener("mousedown", (e) => {
      if (!(e.target instanceof Element && e.target.closest("input, button, p"))) e.preventDefault();
    });
    root2.addEventListener("click", (e) => {
      if (e.target === down && e.target instanceof Element && e.target.matches(".dl-over")) now()?.end();
    });
    for (const type of ["click", "keydown"]) for (const el of [root2, news]) el.addEventListener(type, (e) => e.stopPropagation());
    new MutationObserver(() => {
      if (news.inert && !now()) news.inert = false;
    }).observe(news, {
      attributes: true,
      attributeFilter: ["inert"]
    });
    hear("notice", (m) => {
      if (typeof m.notice !== "string") return;
      notice({
        notice: m.notice,
        text: typeof m.text === "string" ? m.text : "",
        level: level(m.level),
        stop: m.stop === true,
        gone: m.gone === true,
        ...m.percent === null || typeof m.percent === "number" ? { percent: m.percent } : {}
      });
    });
    flush();
  }

  // src/app/FileList.tsx
  var FileList_exports = {};
  __export(FileList_exports, {
    FileFind: () => FileFind,
    FileList: () => FileList,
    Stats: () => Stats,
    clearList: () => clearList,
    focusList: () => focusList,
    folderOf: () => folderOf,
    keepPick: () => keepPick,
    nameOf: () => nameOf,
    startList: () => startList
  });

  // src/app/fileicons.tsx
  var fileicons_exports = {};
  __export(fileicons_exports, {
    FileIcon: () => FileIcon
  });
  var _tmpl$13 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linecap=round stroke-linejoin=round aria-hidden=true><path>`);
  var PAGE = "M4 1.8h5.5L12 4.3v9.9H4z";
  var ICON = {
    new: PAGE + "M8 6v4M6 8h4",
    edited: PAGE + "M6.2 6.6h3.6M6.2 9h3.6",
    deleted: PAGE + "M6 8h4",
    renamed: PAGE + "M5.8 8.6c.7-1.2 1.5-1.2 2.2-.6s1.5.6 2.2-.6",
    list: "M6.5 4h7M6.5 8h7M6.5 12h7M2.5 4h1.4M2.5 8h1.4M2.5 12h1.4",
    whole: PAGE + "M6.2 7h3.6M6.2 9.4h3.6M6.2 11.8h2.2",
    change: "M8 2.6v6M5 5.6h6M5 12.6h6",
    editor: "M8.5 3H3v10h10V7.5M6.4 9.6l.5-2.2 5.6-5.6 1.7 1.7-5.6 5.6z",
    close: "M4 4l8 8M12 4l-8 8"
  };
  var FileIcon = (p) => (() => {
    var _el$ = _tmpl$13();
    var _el$2 = _el$.firstChild;
    effect2(() => ICON[p.name], (_v$, _$p) => {
      _v$ !== _$p && setAttribute(_el$2, "d", _v$);
    });
    return _el$;
  })();

  // src/app/FileList.tsx
  var _tmpl$14 = /* @__PURE__ */ template(`<span class=fv-stats><span class=stat-add></span><span class=stat-del>`);
  var _tmpl$25 = /* @__PURE__ */ template(`<input class=fv-filter type=text spellcheck=false autocomplete=off role=combobox aria-expanded=true aria-controls=fvList aria-label="Find a changed file">`);
  var _tmpl$35 = /* @__PURE__ */ template(`<div class=fv-list><div id=fvList role=listbox aria-label="Changed files"></div><!><!>`);
  var _tmpl$45 = /* @__PURE__ */ template(`<div class=fv-row role=option><span role=img></span><span class=fv-name></span><span class=fv-dir>`);
  var _tmpl$54 = /* @__PURE__ */ template(`<div class=fv-more> more: type to find`);
  var _tmpl$64 = /* @__PURE__ */ template(`<p class=fv-none>`);
  var STATE = {
    new: {
      icon: "new",
      tip: "New"
    },
    edited: {
      icon: "edited",
      tip: "Edited"
    },
    deleted: {
      icon: "deleted",
      tip: "Deleted"
    },
    renamed: {
      icon: "renamed",
      tip: "Renamed"
    }
  };
  var ROW2 = 30;
  var nameOf = (path) => path.split(/[\\/]/).pop() || path;
  var folderOf = (path) => path.split(/[\\/]/).slice(0, -1).join("/") || (path.startsWith("/") ? "/" : "");
  var Stats = (p) => (() => {
    var _el$ = _tmpl$14();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.nextSibling;
    insert(_el$2, (() => {
      var _c$ = memo(() => {
        return !!p.added;
      });
      return () => {
        return _c$() ? "+" + p.added : "";
      };
    })());
    insert(_el$3, (() => {
      var _c$2 = memo(() => {
        return !!p.removed;
      });
      return () => {
        return _c$2() ? "−" + p.removed : "";
      };
    })());
    return _el$;
  })();
  var [query, setQuery] = createSignal2("");
  var [picked, setPicked] = createSignal2(0);
  var [high3, setHigh3] = createSignal2(0);
  var input;
  var focusList = () => input?.focus();
  function startList(at2) {
    setQuery("");
    setPicked(Math.max(0, at2));
    flush();
  }
  function clearList() {
    if (!query()) return false;
    startList(0);
    return true;
  }
  var shown = (files2) => {
    const words = query().toLowerCase().split(/\s+/).filter(Boolean);
    return words.length ? files2.filter((f) => words.every((w) => f.path.toLowerCase().includes(w))) : files2;
  };
  function keepPick(was, is) {
    const path = shown(was)[picked()]?.path, i = shown(is).findIndex((f) => f.path === path);
    if (i >= 0) setPicked(i);
  }
  var FileFind = (p) => {
    function key3(e) {
      const all2 = shown(p.files), last2 = all2.length - 1, page2 = Math.max(1, Math.floor(high3() / ROW2) - 1);
      const to = {
        ArrowDown: picked() + 1,
        ArrowUp: picked() - 1,
        PageDown: picked() + page2,
        PageUp: picked() - page2
      };
      if (e.key in to && !e.altKey) {
        e.preventDefault();
        setPicked(Math.max(0, Math.min(last2, to[e.key] ?? 0)));
      } else if (e.key === "Enter" && !e.isComposing) {
        const f = all2[Math.min(picked(), last2)];
        if (f) {
          e.preventDefault();
          p.onOpen(f.path);
        }
      }
    }
    var _el$4 = _tmpl$25();
    _el$4.addEventListener("keydown", key3);
    _el$4.addEventListener("input", (e) => {
      setQuery(e.currentTarget.value);
      setPicked(0);
    });
    ref(() => {
      return (el) => {
        input = el;
      };
    }, _el$4);
    effect2(() => {
      return {
        e: "fv-" + picked(),
        t: `${p.files.length} changed ${p.files.length === 1 ? "file" : "files"}`,
        a: query(),
        o: heldRead2()
      };
    }, ({ e, t, a, o }, _p$) => {
      e !== _p$?.e && setAttribute(_el$4, "aria-activedescendant", e);
      t !== _p$?.t && setAttribute(_el$4, "placeholder", t);
      (a !== _p$?.a || !o) && (_el$4.value = a ?? "");
    });
    return _el$4;
  };
  var FileList = (p) => {
    let box3;
    const all2 = createMemo2(() => shown(p.files)), at2 = () => Math.min(picked(), all2().length - 1);
    const fit2 = () => {
      const n2 = Math.floor(high3() / ROW2);
      return all2().length > n2 ? Math.max(1, n2 - 1) : n2;
    };
    const from3 = createMemo2(() => Math.max(0, Math.min(at2() - Math.floor(fit2() / 2), all2().length - fit2())));
    const more2 = () => all2().length - fit2();
    onSettled(() => {
      if (!box3) return;
      const el = box3, size = new ResizeObserver(() => {
        setHigh3(el.clientHeight);
      });
      size.observe(el);
      return () => size.disconnect();
    });
    var _el$5 = _tmpl$35();
    var _el$6 = _el$5.firstChild;
    var _el$7 = _el$6.nextSibling;
    var _el$8 = _el$7.nextSibling;
    ref(() => {
      return (el) => {
        box3 = el;
      };
    }, _el$5);
    insert(_el$6, createComponent(For, {
      get each() {
        return all2().slice(from3(), from3() + fit2());
      },
      keyed: (f) => f.path,
      children: (f, i) => (() => {
        var _el$9 = _tmpl$45();
        var _el$10 = _el$9.firstChild;
        var _el$11 = _el$10.nextSibling;
        var _el$12 = _el$11.nextSibling;
        _el$9.addEventListener("click", () => p.onOpen(f().path));
        insert(_el$10, createComponent(FileIcon, { get name() {
          return STATE[f().state].icon;
        } }));
        insert(_el$11, () => {
          return nameOf(f().path);
        });
        insert(_el$12, () => {
          return folderOf(f().path);
        });
        insert(_el$9, createComponent(Stats, {
          get added() {
            return f().added;
          },
          get removed() {
            return f().removed;
          }
        }), null);
        effect2(() => {
          return {
            e: "fv-" + (from3() + i()),
            t: from3() + i() === at2() ? "true" : "false",
            a: readShallow(["fv-state", f().state]),
            o: STATE[f().state].tip,
            i: STATE[f().state].tip
          };
        }, ({ e, t, a, o, i: i2 }, _p$) => {
          e !== _p$?.e && setAttribute(_el$9, "id", e);
          t !== _p$?.t && setAttribute(_el$9, "aria-selected", t);
          className(_el$10, a, _p$?.a);
          o !== _p$?.o && setAttribute(_el$10, "aria-label", o);
          i2 !== _p$?.i && setAttribute(_el$10, "data-tip", i2);
        });
        return _el$9;
      })()
    }));
    insert(_el$5, (() => {
      var _c$3 = memo(() => {
        return more2() > 0;
      });
      return () => {
        return _c$3() ? (() => {
          var _el$13 = _tmpl$54();
          var _el$14 = _el$13.firstChild;
          insert(_el$13, more2, _el$14);
          return _el$13;
        })() : void 0;
      };
    })(), _el$7);
    insert(_el$5, (() => {
      var _c$4 = memo(() => {
        return !all2().length;
      });
      return () => {
        return _c$4() ? (() => {
          var _el$15 = _tmpl$64();
          insert(_el$15, () => {
            return p.files.length ? "No file has that name." : "No changes.";
          });
          return _el$15;
        })() : void 0;
      };
    })(), _el$8);
    return _el$5;
  };

  // src/app/FileText.tsx
  var FileText_exports = {};
  __export(FileText_exports, {
    FileText: () => FileText,
    closeFind: () => closeFind,
    focusText: () => focusText,
    inView: () => inView,
    openFind: () => openFind,
    startAt: () => startAt,
    stayAt: () => stayAt,
    topLine: () => topLine
  });

  // src/app/filecode.ts
  var NUM = String.raw`\b(?:0[xXbBoO][\da-fA-F_]+|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?)n?\b`;
  var DQ = String.raw`"[^"\\]*(?:\\.[^"\\]*)*"?`;
  var SQ = String.raw`'[^'\\]*(?:\\.[^'\\]*)*'?`;
  var WORD = String.raw`[A-Za-z_$][\w$]*`;
  var set = (s) => new Set(s.split(" "));
  function lang(p, words = "", anyCase = false) {
    const groups = Object.entries({ c: p.c, o: p.o, k: p.k, s: p.s, w: words && WORD }).filter(([, r]) => r).map(([n2, r]) => `(?<${n2}>${r})`);
    return { token: new RegExp(groups.join("|"), "g"), words: set(words), anyCase };
  }
  var ENDS = {
    "/*": { end: /\*\//g, look: "c" },
    "<!--": { end: /-->/g, look: "c" },
    "`": { end: /(?<!\\)(?:\\\\)*`/g, look: "s" },
    '"""': { end: /"""/g, look: "s" },
    "'''": { end: /'''/g, look: "s" },
    "```": { end: /```/g, look: "" }
  };
  var JS = "as async await break case catch class const continue debugger declare default delete do else enum export extends false finally for from function get if implements import in instanceof interface keyof let new null of private protected public readonly return satisfies set static super switch this throw true try type typeof undefined var void while with yield";
  var PY = "False None True and as assert async await break case class continue def del elif else except finally for from global if import in is lambda match nonlocal not or pass raise return self try while with yield";
  var SH = "case do done elif else esac exit export fi for function if in local readonly return set shift source then trap unset until while";
  var SQL = "add all alter and as asc between by case cast check column constraint create cross default delete desc distinct drop else end except exists false foreign from full group having if in index inner insert intersect into is join key left like limit not null offset on or order outer over partition primary references returning right select set table then true truncate union unique update using values view when where window with";
  var C = "abstract as async auto await bool break byte case catch char class const constexpr continue crate default defer delete do double dyn else enum explicit export extends extern false final finally float fn for foreach func go goto if impl implements import in inline int interface internal let long loop map match mod module move mut namespace new nil null nullptr operator override package private protected pub public range readonly ref return self short signed sizeof static string struct super switch template this throw throws trait true try type typedef typename union unsafe unsigned use using val var virtual void volatile where while yield";
  var RB = "alias and begin break case class def do else elsif end ensure false for if in module next nil not or redo require rescue retry return self super then true undef unless until when while yield";
  var HASH = String.raw`(?<![^\s;(])#.*`;
  var BY_END = /* @__PURE__ */ new Map();
  for (const [ends, its] of [
    // A regular expression only after what can't end a value, or a division would open one.
    ["js mjs cjs jsx ts mts cts tsx", lang({ c: "//.*", o: "/\\*|`", s: `${DQ}|${SQ}|(?<=(?:^|[=(,:;!&|?{}[]|return)\\s*)/(?![*/\\s])(?:[^\\\\/[]|\\\\.|\\[(?:[^\\]\\\\]|\\\\.)*\\])+/[a-z]*|${NUM}` }, JS)],
    ["py pyi pyw", lang({ c: "#.*", o: `"""|'''`, s: `${DQ}|${SQ}|${NUM}`, k: String.raw`^\s*@[\w.]+` }, PY)],
    ["json jsonc jsonl json5 ipynb", lang({ c: "//.*", o: "/\\*", k: `"[^"\\\\]*(?:\\\\.[^"\\\\]*)*"(?=\\s*:)`, s: `${DQ}|-?${NUM}` }, "false null true")],
    ["html htm xml svg vue svelte xaml csproj", lang({ o: "<!--", k: String.raw`<\/?[A-Za-z][\w:.-]*|<!\w+|\/?>`, s: `(?<==\\s*)(?:"[^"]*"?|'[^']*'?)` })],
    ["css scss less", lang({ o: "/\\*", s: String.raw`${DQ}|${SQ}|#[\da-fA-F]{3,8}\b|-?\b\d+(?:\.\d+)?(?:%|[a-z]+\b)?`, k: String.raw`@[\w-]+|--[\w-]+|\b[\w-]+(?=\s*:\s)` })],
    ["sh bash zsh fish env dockerfile makefile mk gitignore dockerignore", lang({ c: HASH, s: String.raw`${DQ}|'[^']*'?|\$(?:\w+|\{[^}]*\}|[@#?*!$-])` }, SH)],
    ["sql ddl", lang({ c: "--.*", o: "/\\*", s: `'[^']*(?:''[^']*)*'?|${NUM}` }, SQL, true)],
    ["yaml yml", lang({ c: HASH, k: String.raw`^\s*(?:-\s+)*[\w./$-]+(?=\s*:(?:\s|$))|^(?:---|\.\.\.)$`, s: `${DQ}|'[^']*'?|${NUM}` }, "false no null off on true yes")],
    ["toml ini cfg conf editorconfig gitconfig properties", lang({ c: "[#;].*", o: `"""|'''`, k: String.raw`^\s*\[.*\]\s*$|^\s*[\w.-]+(?=\s*=)`, s: `${DQ}|${SQ}|${NUM}` }, "false true")],
    ["md markdown mdx", lang({ o: "```|<!--", k: String.raw`^#{1,6}\s.*|\*\*[^*]+\*\*|^\s*(?:[-*+]|\d+[.)])(?=\s)`, c: String.raw`^>.*`, s: "`[^`]+`|(?<=\\])\\([^)\\s]*\\)" })],
    ["c h cc cpp hpp cs go rs java kt kts swift scala dart php proto jsl groovy gradle zig", lang({ c: "//.*|^\\s*#\\w+", o: "/\\*", s: `${DQ}|'(?:[^'\\\\]|\\\\.[^']*)'|${NUM}` }, C)],
    ["rb rake gemfile", lang({ c: HASH, s: `${DQ}|${SQ}|:\\w+\\b|${NUM}` }, RB)]
  ]) for (const e of ends.split(" ")) BY_END.set(e, its);
  function langOf(path) {
    const parts = (path.split(/[\\/]/).pop() ?? "").toLowerCase().split(".");
    return BY_END.get(parts.at(-1) ?? "") ?? BY_END.get(parts[0] ?? "");
  }
  var LONG = 3e3;
  function colour(line, open2, by) {
    const pieces = [];
    const put = (t, look2) => {
      const last2 = pieces.at(-1);
      if (!t) return;
      if (last2 && last2[1] === look2) last2[0] += t;
      else pieces.push([t, look2]);
    };
    let at2 = 0;
    const through = (opener, from3) => {
      const how = ENDS[opener];
      if (!how) return true;
      how.end.lastIndex = from3;
      const hit = how.end.exec(line), to = hit ? hit.index + hit[0].length : line.length;
      put(line.slice(at2, to), how.look);
      at2 = to;
      return hit !== null;
    };
    if (open2 && !through(open2, 0)) return { pieces, open: open2 };
    for (; ; ) {
      by.token.lastIndex = at2;
      const m = by.token.exec(line), g = m?.groups;
      if (!m || !g || !m[0]) break;
      put(line.slice(at2, m.index), "");
      at2 = m.index;
      if (g.o) {
        if (!through(g.o, at2 + g.o.length)) return { pieces, open: g.o };
        continue;
      }
      put(m[0], g.c ? "c" : g.s ? "s" : g.k || line[m.index - 1] !== "." && by.words.has(by.anyCase ? m[0].toLowerCase() : m[0]) ? "k" : "");
      at2 += m[0].length;
    }
    put(line.slice(at2), "");
    return { pieces, open: "" };
  }
  function colours(lines2, by, fresh2 = /* @__PURE__ */ new Set()) {
    if (!by) return (i) => [[lines2[i] ?? "", ""]];
    const open2 = [""];
    const look2 = (i) => {
      const line = lines2[i] ?? "", before2 = fresh2.has(i) ? "" : open2[i] ?? "";
      const got2 = line.length > LONG ? { pieces: [[line, ""]], open: before2 } : colour(line, before2, by);
      open2[i + 1] = got2.open;
      return got2.pieces;
    };
    return (i) => {
      for (let k = open2.length - 1; k < i; k++) look2(k);
      return look2(i);
    };
  }
  function over(pieces, spans, look2) {
    if (!spans.length) return pieces;
    const out = [];
    let at2 = 0, k = 0;
    for (const [text, was] of pieces) {
      for (let from3 = 0; from3 < text.length; ) {
        while (k < spans.length && (spans[k]?.[1] ?? 0) <= at2 + from3) k++;
        const [a, b] = spans[k] ?? [Infinity, Infinity], inside2 = a <= at2 + from3, to = Math.min(text.length, (inside2 ? b : a) - at2);
        out.push([text.slice(from3, to), inside2 ? (was + " " + look2).trim() : was]);
        from3 = to;
      }
      at2 += text.length;
    }
    return out;
  }

  // src/app/filesheet.ts
  var columns = (s) => /[\t\u1100-\uffff]/.test(s) ? [...s].reduce((n2, c) => n2 + (c === "	" ? 4 : c >= "ᄀ" ? 2 : 1), 0) : s.length;
  var widest = (all2) => all2.reduce((n2, l) => l.length * 4 <= n2 ? n2 : Math.max(n2, columns(l)), 0);
  function fileSheet(text, path) {
    const texts = text.split(/\r?\n/);
    if (texts.at(-1) === "") texts.pop();
    const look2 = colours(texts, langOf(path));
    return {
      diff: false,
      texts,
      wide: widest(texts),
      digits: Math.max(3, String(texts.length).length),
      line: (i) => ({ kind: "", old: 0, now: i + 1, text: texts[i] ?? "", pieces: look2(i), words: [] }),
      row: (line) => Math.min(Math.max(line, 1), texts.length) - 1
    };
  }
  function diffSheet(rows, path) {
    const side2 = (not) => {
      const its = [], at2 = /* @__PURE__ */ new Map(), fresh2 = /* @__PURE__ */ new Set();
      for (const r of rows) if (r.kind === "gap") fresh2.add(its.length);
      else if (r.kind !== not) {
        at2.set(r, its.length);
        its.push(r.text);
      }
      return { at: at2, look: colours(its, langOf(path), fresh2) };
    };
    const old2 = side2("add"), now3 = side2("del"), last2 = rows.at(-1);
    const pieces = (r) => {
      if (r.kind === "gap") return [[r.text, "c"]];
      const its = r.kind === "del" ? old2 : now3;
      return its.look(its.at.get(r) ?? 0);
    };
    const texts = rows.map((r) => r.text);
    return {
      diff: true,
      texts,
      wide: widest(texts),
      digits: Math.max(3, String(Math.max(last2?.old ?? 0, last2?.now ?? 0)).length),
      line: (i) => {
        const r = rows[i];
        return r ? { ...r, pieces: pieces(r), words: r.words() } : { kind: "", old: 0, now: 0, text: "", pieces: [], words: [] };
      },
      row: (line) => {
        const i = rows.findIndex((r) => r.now >= line && r.kind !== "gap");
        return i < 0 ? Math.max(0, rows.length - 1) : i;
      }
    };
  }
  function moved(was, is, i) {
    const a = was.texts, b = is.texts;
    let top3 = 0, end = 0;
    while (top3 < a.length && top3 < b.length && a[top3] === b[top3]) top3++;
    if (i < top3) return i;
    while (end < a.length - top3 && end < b.length - top3 && a[a.length - 1 - end] === b[b.length - 1 - end]) end++;
    return a.length - i <= end ? i + b.length - a.length : Math.min(i, Math.max(0, b.length - 1));
  }

  // src/app/FileText.tsx
  var _tmpl$15 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$26 = /* @__PURE__ */ template(`<div><span class=fv-g><b></b><i class=fv-s></i></span><span class=fv-t>
`);
  var _tmpl$36 = /* @__PURE__ */ template(`<b>`);
  var _tmpl$46 = /* @__PURE__ */ template(`<i class=fv-m>`);
  var _tmpl$55 = /* @__PURE__ */ template(`<button tabindex=-1 data-tip="Show this change"aria-label="Show this change">`);
  var _tmpl$65 = /* @__PURE__ */ template(`<div class=fv-text tabindex=0 role=region><span class=fv-zeros aria-hidden=true></span><div class=fv-all><div class=fv-in>`);
  var _tmpl$73 = /* @__PURE__ */ template(`<div class=fv-find><input type=text spellcheck=false autocomplete=off placeholder=Find aria-label="Find in this file"><span data-tip="Enter: next, Shift+Enter: back"aria-live=polite>`);
  var ROW3 = 19;
  var MORE = 25;
  var STEP = 500;
  var HITS = 5e3;
  var KEEP = 3e3;
  var GAP = 26;
  var [top2, setTop] = createSignal2(0);
  var [left, setLeft] = createSignal2(0);
  var [box, setBox] = createSignal2({
    w: 0,
    h: 0,
    ch: 8
  });
  var [query2, setQuery2] = createSignal2(null);
  var [picked2, setPicked2] = createSignal2(0);
  var area;
  var all = false;
  var focusText = () => area?.focus({ preventScroll: true });
  var topLine = (sheet) => sheet.line(Math.ceil((area?.scrollTop ?? 0) / ROW3)).now;
  var inView = (row2) => {
    const y = row2 * ROW3 - (area?.scrollTop ?? 0);
    return y >= 0 && y + ROW3 <= (area?.clientHeight ?? 0);
  };
  var scrollTo = (y, x) => {
    if (!area) return;
    area.scrollTop = Math.max(0, y);
    if (x !== void 0) area.scrollLeft = x;
    setTop(area.scrollTop);
    setLeft(area.scrollLeft);
  };
  function startAt(row2) {
    setQuery2(null);
    flush();
    scrollTo(row2 ? row2 * ROW3 - Math.round((area?.clientHeight ?? 0) / 3) : 0, 0);
    flush();
  }
  function stayAt(was, is) {
    const y = area?.scrollTop ?? 0, i = Math.floor(y / ROW3);
    scrollTo(y + (moved(was, is, i) - i) * ROW3);
    flush();
  }
  function openFind() {
    const chosen = String(getSelection() ?? "");
    setQuery2((q) => chosen && !chosen.includes("\n") ? chosen : q ?? "");
    flush();
    const input3 = area?.parentElement?.querySelector(".fv-find input");
    input3?.focus();
    input3?.select();
  }
  function closeFind() {
    if (query2() === null) return false;
    setQuery2(null);
    flush();
    focusText();
    return true;
  }
  var Pieces = (p) => createComponent(For, {
    get each() {
      return p.of;
    },
    children: ([text, look2]) => look2 ? (() => {
      var _el$ = _tmpl$15();
      insert(_el$, text);
      effect2(() => readShallow(look2), (_v$, _$p) => {
        className(_el$, _v$, _$p);
      });
      return _el$;
    })() : text
  });
  var Row = (p) => {
    const line = createMemo2(() => p.sheet.line(p.i));
    const from3 = createMemo2(() => line().text.length > LONG ? Math.max(0, Math.floor(left() / box().ch / STEP) - 1) * STEP : 0);
    const pieces = createMemo2(() => {
      const l = line(), a = from3(), b = a + Math.ceil(box().w / box().ch / STEP + 3) * STEP;
      const cut = (s) => a ? s.map(([x, y]) => [Math.max(0, x - a), y - a]).filter(([, y]) => y > 0) : [...s];
      const base2 = l.text.length > LONG ? [[l.text.slice(a, b), ""]] : l.pieces;
      return over(over(over(base2, cut(l.words), "w"), cut(p.hits), "f"), p.now ? cut([p.now]) : [], "f-now");
    });
    const mark = () => p.marks.get(line().now);
    var _el$2 = _tmpl$26();
    var _el$3 = _el$2.firstChild;
    var _el$4 = _el$3.firstChild;
    var _el$5 = _el$4.nextSibling;
    var _el$6 = _el$3.nextSibling;
    var _el$7 = _el$6.firstChild;
    insert(_el$3, (() => {
      var _c$ = memo(() => {
        return !!p.sheet.diff;
      });
      return () => {
        return _c$() ? (() => {
          var _el$8 = _tmpl$36();
          insert(_el$8, (() => {
            var _c$3 = memo(() => {
              return !!(line().kind === "add" || line().kind === "gap");
            });
            return () => {
              return _c$3() ? "" : line().old;
            };
          })());
          return _el$8;
        })() : createComponent(Show, {
          get when() {
            return mark();
          },
          get fallback() {
            return _tmpl$46();
          },
          children: (m) => (() => {
            var _el$10 = _tmpl$55();
            _el$10.addEventListener("click", () => p.onMark(line().now));
            effect2(() => readShallow(["fv-m", m()]), (_v$, _$p) => {
              className(_el$10, _v$, _$p);
            });
            return _el$10;
          })()
        });
      };
    })(), _el$4);
    insert(_el$4, (() => {
      var _c$2 = memo(() => {
        return !!(line().kind === "del" || line().kind === "gap");
      });
      return () => {
        return _c$2() ? "" : line().now;
      };
    })());
    insert(_el$6, createComponent(Pieces, { get of() {
      return pieces();
    } }), _el$7);
    effect2(() => {
      return {
        e: readShallow([
          "fv-l",
          line().kind,
          { asked: !p.sheet.diff && line().now === p.asked }
        ]),
        t: line().kind === "add" || line().kind === "del" ? "img" : void 0,
        a: line().kind === "add" ? "added" : line().kind === "del" ? "removed" : void 0,
        o: from3() + "ch"
      };
    }, ({ e, t, a, o }, _p$) => {
      className(_el$2, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$5, "role", t);
      a !== _p$?.a && setAttribute(_el$5, "aria-label", a);
      o !== _p$?.o && setStyleProperty(_el$6, "margin-left", o);
    });
    return _el$2;
  };
  var FileText = (p) => {
    let zeros;
    const rows = createMemo2((last2) => {
      const count2 = p.sheet.texts.length;
      let from3 = Math.max(0, Math.floor(top2() / ROW3) - MORE), to = Math.min(count2, Math.ceil((top2() + box().h) / ROW3) + MORE);
      const chosen = getSelection();
      const held2 = last2?.length && chosen && !chosen.isCollapsed && area?.contains(chosen.anchorNode) ? last2 : null;
      if (held2 && Math.max(to, (held2.at(-1) ?? 0) + 1) - Math.min(from3, held2[0] ?? 0) < KEEP) {
        from3 = Math.min(from3, held2[0] ?? 0);
        to = Math.min(count2, Math.max(to, (held2.at(-1) ?? 0) + 1));
      }
      return Array.from({ length: Math.max(0, to - from3) }, (_, k) => from3 + k);
    });
    const hits = createMemo2(() => {
      const q = query2(), out = [];
      if (!q) return out;
      const find = new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "giu");
      p.sheet.texts.forEach((text, row2) => {
        for (const m of text.matchAll(find)) {
          if (out.length >= HITS) return;
          out.push({
            row: row2,
            span: [m.index, m.index + m[0].length]
          });
        }
      });
      return out;
    });
    const byRow = createMemo2(() => {
      const out = /* @__PURE__ */ new Map();
      for (const h of hits()) {
        const its = out.get(h.row);
        if (its) its.push(h.span);
        else out.set(h.row, [h.span]);
      }
      return out;
    });
    const now3 = () => hits()[picked2()];
    function go2(to) {
      const n2 = hits().length;
      if (!n2) return;
      setPicked2((to + n2) % n2);
      flush();
      const h = now3();
      if (!h) return;
      const x = h.span[0] * box().ch, seen = x >= left() && x < left() + box().w - 160;
      scrollTo(inView(h.row) ? area?.scrollTop ?? 0 : h.row * ROW3 - Math.round(box().h / 3), seen ? void 0 : Math.max(0, x - box().w / 3));
    }
    function typed(q) {
      setQuery2(q);
      flush();
      const from3 = Math.floor(top2() / ROW3), i = hits().findIndex((h) => h.row >= from3);
      go2(Math.max(0, i));
    }
    function key3(e) {
      all = (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a" || all && (e.ctrlKey || e.metaKey);
      if (!all || e.key.toLowerCase() !== "a" || !area) return;
      e.preventDefault();
      getSelection()?.selectAllChildren(area);
    }
    function copy2(e) {
      if (!all) return;
      e.preventDefault();
      e.clipboardData?.setData("text/plain", untrack(() => p.sheet.texts).join("\n") + "\n");
    }
    onSettled(() => {
      const el = area;
      if (!el) return;
      const size = new ResizeObserver(() => {
        setBox({
          w: el.clientWidth,
          h: el.clientHeight,
          ch: (zeros?.offsetWidth ?? 800) / 100 || 8
        });
      });
      size.observe(el);
      return () => size.disconnect();
    });
    onCleanup(() => {
      area = void 0;
    });
    const numbers = () => (p.sheet.diff ? 2 : 1) * p.sheet.digits;
    return [(() => {
      var _el$11 = _tmpl$65();
      var _el$12 = _el$11.firstChild;
      var _el$13 = _el$12.nextSibling;
      var _el$14 = _el$13.firstChild;
      _el$11.addEventListener("pointerdown", () => {
        all = false;
      });
      _el$11.addEventListener("copy", copy2);
      _el$11.addEventListener("keydown", key3);
      _el$11.addEventListener("scroll", () => {
        if (area) {
          setTop(area.scrollTop);
          setLeft(area.scrollLeft);
        }
      });
      ref(() => {
        return (el) => {
          area = el;
        };
      }, _el$11);
      ref(() => {
        return (el) => {
          zeros = el;
        };
      }, _el$12);
      insert(_el$12, () => {
        return "0".repeat(100);
      });
      insert(_el$14, createComponent(For, {
        get each() {
          return rows();
        },
        children: (i) => createComponent(Row, {
          i,
          get hits() {
            return byRow().get(i) ?? [];
          },
          get now() {
            return memo(() => {
              return now3()?.row === i;
            })() ? now3()?.span : void 0;
          },
          get sheet() {
            return p.sheet;
          },
          get name() {
            return p.name;
          },
          get asked() {
            return p.asked;
          },
          get marks() {
            return p.marks;
          },
          get onMark() {
            return p.onMark;
          }
        })
      }));
      effect2(() => {
        return {
          e: !!p.sheet.diff,
          t: p.name,
          a: p.sheet.digits + "ch",
          o: p.sheet.texts.length * ROW3 + "px",
          i: `calc(${numbers() + p.sheet.wide}ch + ${GAP * 2 + 20}px)`,
          n: (rows()[0] ?? 0) * ROW3 + "px"
        };
      }, ({ e, t, a, o, i, n: n2 }, _p$) => {
        e !== _p$?.e && _el$11.classList.toggle("diff", e);
        t !== _p$?.t && setAttribute(_el$11, "aria-label", t);
        a !== _p$?.a && setStyleProperty(_el$11, "--digits", a);
        o !== _p$?.o && setStyleProperty(_el$13, "height", o);
        i !== _p$?.i && setStyleProperty(_el$13, "width", i);
        n2 !== _p$?.n && setStyleProperty(_el$14, "top", n2);
      });
      return _el$11;
    })(), memo(() => {
      return memo(() => {
        return query2() !== null;
      })() ? (() => {
        var _el$15 = _tmpl$73();
        var _el$16 = _el$15.firstChild;
        var _el$17 = _el$16.nextSibling;
        _el$16.addEventListener("keydown", (e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            go2(picked2() + (e.shiftKey ? -1 : 1));
          }
        });
        _el$16.addEventListener("input", (e) => typed(e.currentTarget.value));
        insert(_el$17, (() => {
          var _c$4 = memo(() => {
            return !!query2();
          });
          return () => {
            return _c$4() ? memo(() => {
              return !!hits().length;
            })() ? `${picked2() + 1} of ${hits().length}${hits().length >= HITS ? "+" : ""}` : "none" : "";
          };
        })());
        effect2(() => query2() ?? "", (_v$) => {
          _el$16.value = _v$ ?? "";
        });
        return _el$15;
      })() : void 0;
    })];
  };

  // src/app/Files.tsx
  var Files_exports = {};
  __export(Files_exports, {
    mountFiles: () => mountFiles,
    openChanges: () => openChanges,
    openFile: () => openFile
  });

  // src/app/filediff.ts
  var WORDS = 200;
  var AHEAD = 6;
  var RUN = 100;
  var NONE = () => [];
  function parseDiff(diff) {
    const rows = [], lines2 = diff.split(/\r?\n/);
    if (lines2.at(-1) === "") lines2.pop();
    let old2 = 1, now3 = 1;
    const plain = !lines2.some((l) => l.startsWith("@@"));
    let inside2 = plain;
    let gone = [], come = [];
    const pair = () => {
      if (gone.length && come.length) pairUp(gone, come);
      gone = [];
      come = [];
    };
    for (const line of lines2) {
      const hunk = /^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)/.exec(line);
      if (hunk) {
        pair();
        old2 = Number(hunk[1]) + (hunk[2] === "0" ? 1 : 0);
        now3 = Number(hunk[3]) + (hunk[4] === "0" ? 1 : 0);
        if (rows.length) rows.push({ kind: "gap", old: 0, now: now3, text: hunk[5] ?? "", words: NONE });
        inside2 = true;
        continue;
      }
      if (!inside2 || line.startsWith("\\") || plain && !rows.length && /^(--- |\+\+\+ |diff |index )/.test(line)) continue;
      const text = line.slice(1);
      if (line[0] === "-") {
        if (come.length) pair();
        const r = { kind: "del", old: old2++, now: now3, text, words: NONE };
        gone.push(r);
        rows.push(r);
      } else if (line[0] === "+") {
        const r = { kind: "add", old: old2, now: now3++, text, words: NONE };
        come.push(r);
        rows.push(r);
      } else {
        pair();
        rows.push({ kind: "same", old: old2++, now: now3++, text, words: NONE });
      }
    }
    pair();
    return rows;
  }
  function pairUp(gone, come) {
    if (gone.length > RUN || come.length > RUN) return;
    let done = false;
    const spans = /* @__PURE__ */ new Map();
    const work = () => {
      done = true;
      let j = 0;
      for (const g of gone) {
        let hit = -1, best = null;
        for (let k = j; k < Math.min(come.length, j + AHEAD); k++) {
          const got2 = compare2(g.text, come[k]?.text ?? "");
          if (got2 && got2.share > (best?.share ?? 0)) {
            best = got2;
            hit = k;
          }
        }
        const c = come[hit];
        if (!best || !c) continue;
        spans.set(g, best.old);
        spans.set(c, best.now);
        j = hit + 1;
      }
    };
    for (const r of [...gone, ...come]) r.words = () => {
      if (!done) work();
      return spans.get(r) ?? [];
    };
  }
  var split = (s) => s.match(/[\p{L}\p{M}\p{N}_]+|\s+|[^\p{L}\p{M}\p{N}_\s]/gu) ?? [];
  var letters = (s) => s.replace(/[^\p{L}\p{M}\p{N}_]/gu, "").length;
  function compare2(old2, now3) {
    const a = split(old2), b = split(now3);
    let top3 = 0, end = 0;
    while (top3 < a.length && top3 < b.length && a[top3] === b[top3]) top3++;
    while (end < a.length - top3 && end < b.length - top3 && a[a.length - 1 - end] === b[b.length - 1 - end]) end++;
    const x = a.slice(top3, a.length - end), y = b.slice(top3, b.length - end);
    if (x.length > WORDS || y.length > WORDS) return null;
    const sameX = x.map(() => false), sameY = y.map(() => false);
    const best = Array.from({ length: x.length + 1 }, () => new Uint16Array(y.length + 1));
    const at2 = (i, j) => best[i]?.[j] ?? 0;
    for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--) {
      const row2 = best[i];
      if (row2) row2[j] = x[i] === y[j] ? at2(i + 1, j + 1) + 1 : Math.max(at2(i + 1, j), at2(i, j + 1));
    }
    for (let i = 0, j = 0; i < x.length && j < y.length; ) {
      if (x[i] === y[j]) {
        sameX[i++] = true;
        sameY[j++] = true;
      } else if (at2(i + 1, j) >= at2(i, j + 1)) i++;
      else j++;
    }
    const kept = [...a.slice(0, top3), ...x.filter((_, i) => sameX[i]), ...a.slice(a.length - end)].reduce((n2, w) => n2 + letters(w), 0);
    const small = Math.min(letters(old2), letters(now3));
    if (!small || kept * 5 < small * 2) return null;
    return { old: changed(a, top3, sameX), now: changed(b, top3, sameY), share: kept / Math.max(letters(old2), letters(now3)) };
  }
  function changed(all2, top3, same) {
    const isNew = (i) => i >= top3 && i < top3 + same.length && !same[i - top3];
    const out = [];
    let at2 = 0;
    all2.forEach((w, i) => {
      const on = isNew(i) || isNew(i - 1) && isNew(i + 1) && w.length < 3 && !/[\p{L}\p{N}_]/u.test(w), last2 = out.at(-1);
      if (on && last2 && last2[1] === at2) last2[1] = at2 + w.length;
      else if (on) out.push([at2, at2 + w.length]);
      at2 += w.length;
    });
    return out;
  }

  // src/app/Files.tsx
  var _tmpl$16 = /* @__PURE__ */ template(`<button type=button><!><!>`);
  var _tmpl$27 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$37 = /* @__PURE__ */ template(`<span class=fv-title><b></b><span>`);
  var _tmpl$47 = /* @__PURE__ */ template(`<span class=fv-turn role=group aria-label="What to show"><!><!>`);
  var _tmpl$56 = /* @__PURE__ */ template(`<div class=fv-head><!><!>`);
  var _tmpl$66 = /* @__PURE__ */ template(`<div class=fv-body tabindex=-1>`);
  var _tmpl$74 = /* @__PURE__ */ template(`<span class=fv-where data-tip="mentat's own copy">`);
  var _tmpl$83 = /* @__PURE__ */ template(`<p class=fv-foot>Only the first part is shown: this file is too big.`);
  var _tmpl$93 = /* @__PURE__ */ template(`<div class=fv-picture><img>`);
  var _tmpl$103 = /* @__PURE__ */ template(`<div class=fv-why><p>`);
  var [at, setAt] = createSignal2(null);
  var [body, setBody] = createSignal2(null);
  var [changes, setChanges] = createSignal2([]);
  var [where, setWhere] = createSignal2("");
  var [marks, setMarks] = createSignal2(/* @__PURE__ */ new Map());
  var cards = /* @__PURE__ */ new Map();
  var root3 = document.createElement("div");
  var page = document.body.classList;
  var folder = "";
  var worktree = "";
  var turn = 0;
  var before = null;
  var str = (x) => typeof x === "string" ? x : "";
  var card = (m) => m.id === void 0 ? "" : String(m.id);
  var num = (x) => typeof x === "number" && x > 0 ? Math.floor(x) : 0;
  var obj = (x) => typeof x === "object" && x ? Object.fromEntries(Object.entries(x)) : {};
  function short(path) {
    const home = [worktree, folder].find((f) => f && path.startsWith(f + "/"));
    return home ? path.slice(home.length + 1) : path;
  }
  var changeOf = (path) => changes().find((c) => c.path === short(path));
  function go(next2) {
    if (!at()) {
      before = document.activeElement;
      page.add("fv-open");
      window.dispatchEvent(new Event("mentat-side"));
    }
    if (page.contains("set-open")) tell({
      type: "chats_act",
      act: "open",
      id: ""
    });
    if ((at()?.card ?? "") !== (next2.card ?? "")) tell({
      type: "diff_shown",
      id: cards.get(next2.card ?? "")?.id ?? ""
    });
    setAt({
      path: "",
      line: 0,
      near: 0,
      card: "",
      listed: false,
      ...next2
    });
    if (next2.view === "list") {
      setBody(null);
      startList(changes().findIndex((c) => c.path === short(next2.path ?? "")));
    }
    flush();
    focusView();
    void load();
  }
  var focusView = () => {
    if (at()?.view === "list") focusList();
    else if (body()?.sheet) focusText();
    else root3.querySelector(".fv-body")?.focus();
  };
  function close(back3 = true) {
    if (!at()) return;
    if (at()?.card) tell({
      type: "diff_shown",
      id: ""
    });
    turn++;
    setAt(null);
    setBody(null);
    setMarks(/* @__PURE__ */ new Map());
    page.remove("fv-open");
    flush();
    window.dispatchEvent(new Event("mentat-side"));
    if (back3) (before instanceof HTMLElement && before !== document.body && before.isConnected && before.offsetParent ? before : document.getElementById("input"))?.focus({ preventScroll: true });
  }
  function openFile(path, line = 0) {
    if (path) go({
      view: "file",
      path,
      line,
      near: line
    });
  }
  function openChanges() {
    go({ view: "list" });
  }
  function back2() {
    const now3 = at();
    if (now3?.listed && now3.view !== "list") go({
      view: "list",
      path: now3.path
    });
    else close();
  }
  function turnTo(view, line = 0) {
    const now3 = at(), sheet = body()?.sheet;
    if (now3 && now3.view !== view) go({
      ...now3,
      view,
      line: 0,
      near: line || (sheet ? topLine(sheet) : 0)
    });
  }
  function step(by) {
    const all2 = changes(), now3 = at();
    if (!all2.length || !now3 || now3.view === "list") return;
    const i = all2.findIndex((c) => c.path === short(now3.path)), next2 = all2[i < 0 ? 0 : (i + by + all2.length) % all2.length];
    if (next2) go({
      view: "change",
      path: next2.path,
      listed: now3.listed
    });
  }
  function toEditor() {
    const now3 = at(), sheet = body()?.sheet;
    if (!now3) return;
    const line = !sheet ? 0 : now3.line && inView(sheet.row(now3.line)) ? now3.line : topLine(sheet);
    post({
      type: "editor_open",
      path: now3.path,
      ...line > 1 ? { line } : {}
    });
  }
  async function load() {
    const now3 = at(), mine = ++turn;
    if (!now3) return;
    if (now3.view === "list") {
      await loadChanges();
      return;
    }
    const key3 = now3.view + " " + now3.path;
    const show3 = (b) => {
      if (mine !== turn) return;
      const was = body(), same = was?.key === key3 ? was.sheet : void 0, held2 = root3.contains(document.activeElement) || document.activeElement === document.body;
      if (same && b.sheet && same.diff === b.sheet.diff && same.texts.join("\n") === b.sheet.texts.join("\n")) return;
      if (!same) setMarks(/* @__PURE__ */ new Map());
      if (same && b.sheet && now3.line) {
        const line = moved(same, b.sheet, now3.line - 1) + 1;
        setAt((x) => x && {
          ...x,
          line
        });
      }
      setBody({
        ...b,
        key: key3
      });
      flush();
      if (b.sheet && same) stayAt(same, b.sheet);
      else if (b.sheet) startAt(now3.near ? b.sheet.row(now3.near) : 0);
      if (held2 && !same) focusView();
    };
    if (now3.view === "file") {
      const wait2 = ask({
        type: "file",
        path: now3.path
      }), list3 = loadChanges(), got2 = await wait2;
      if (got2.text !== void 0) show3({
        sheet: fileSheet(got2.text, now3.path),
        more: got2.more ?? false,
        ...got2.text ? {} : { why: "This file is empty." }
      });
      else show3(got2.picture?.startsWith("data:image/") ? { picture: got2.picture } : { why: got2.why || "That file can't be shown here." });
      await list3;
      const diff = changeOf(now3.path) ? (await ask({
        type: "change",
        path: now3.path
      })).diff : "";
      if (mine === turn) {
        setMarks(marksOf(parseDiff(diff ?? "")));
        flush();
      }
    } else {
      const wait2 = now3.card ? {
        diff: cards.get(now3.card)?.diff,
        why: ""
      } : ask({
        type: "change",
        path: now3.path
      });
      void loadChanges();
      const got2 = await wait2;
      const rows = parseDiff(got2.diff ?? "");
      show3(rows.length ? { sheet: diffSheet(rows, now3.path) } : { why: got2.why || (/^(Binary files|GIT binary)/m.test(got2.diff ?? "") ? "This change isn't text." : got2.diff ? "No line changed, only the file's name or rights." : "Nothing changed in this file.") });
    }
  }
  async function loadChanges() {
    const got2 = await ask({ type: "changes" });
    keepPick(changes(), got2.files ?? []);
    setChanges(got2.files ?? []);
    setWhere(got2.where ?? "");
    flush();
  }
  function marksOf(rows) {
    const out = /* @__PURE__ */ new Map();
    rows.forEach((r, i) => {
      if (r.kind === "add") out.set(r.now, "new");
      else if (r.kind === "del" && rows[i + 1]?.kind !== "del" && !out.has(r.now)) out.set(i + 1 < rows.length ? r.now : Math.max(1, r.now - 1), "gone");
    });
    return out;
  }
  var Button = (p) => (() => {
    var _el$ = _tmpl$16();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.nextSibling;
    _el$.addEventListener("click", () => p.press());
    insert(_el$, createComponent(FileIcon, { get name() {
      return p.icon;
    } }), _el$2);
    insert(_el$, (() => {
      var _c$ = memo(() => {
        return !!p.word;
      });
      return () => {
        return _c$() ? (() => {
          var _el$4 = _tmpl$27();
          insert(_el$4, () => {
            return p.word;
          });
          return _el$4;
        })() : void 0;
      };
    })(), _el$3);
    effect2(() => {
      return {
        e: readShallow(["fv-btn", p.cls]),
        t: p.word ?? p.tip.split(/\n| \(/)[0],
        a: p.on === void 0 ? void 0 : p.on ? "true" : "false",
        o: p.tip
      };
    }, ({ e, t, a, o }, _p$) => {
      className(_el$, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$, "aria-label", t);
      a !== _p$?.a && setAttribute(_el$, "aria-pressed", a);
      o !== _p$?.o && setAttribute(_el$, "data-tip", o);
    });
    return _el$;
  })();
  var Total = () => createComponent(Stats, {
    get added() {
      return changes().reduce((n2, c) => n2 + c.added, 0);
    },
    get removed() {
      return changes().reduce((n2, c) => n2 + c.removed, 0);
    }
  });
  function FileHead(p) {
    const change = () => {
      const asks = cards.get(p.at.card);
      if (!asks) return changeOf(p.at.path);
      const rows = parseDiff(asks.diff), n2 = (kind) => rows.filter((r) => r.kind === kind).length;
      return {
        state: /^@@ -0,0 /m.test(asks.diff) ? "new" : "edited",
        added: n2("add"),
        removed: n2("del")
      };
    };
    return [
      (() => {
        var _el$5 = _tmpl$37();
        var _el$6 = _el$5.firstChild;
        var _el$7 = _el$6.nextSibling;
        insert(_el$6, () => {
          return nameOf(p.at.path);
        });
        insert(_el$7, () => {
          return folderOf(short(p.at.path));
        });
        effect2(() => short(p.at.path), (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$5, "data-tip", _v$);
        });
        return _el$5;
      })(),
      createComponent(Show, {
        get when() {
          return change();
        },
        children: (c) => [createComponent(Stats, {
          get added() {
            return c().added;
          },
          get removed() {
            return c().removed;
          }
        }), memo(() => {
          return memo(() => {
            return !!(c().state !== "deleted" && !(p.at.card && c().state === "new"));
          })() ? (() => {
            var _el$8 = _tmpl$47();
            var _el$9 = _el$8.firstChild;
            var _el$10 = _el$9.nextSibling;
            insert(_el$8, createComponent(Button, {
              icon: "change",
              tip: "Change",
              get on() {
                return p.at.view === "change";
              },
              press: () => turnTo("change")
            }), _el$9);
            insert(_el$8, createComponent(Button, {
              icon: "whole",
              tip: "Whole file",
              get on() {
                return p.at.view === "file";
              },
              press: () => turnTo("file")
            }), _el$10);
            return _el$8;
          })() : void 0;
        })]
      }),
      memo(() => {
        return memo(() => {
          return change()?.state !== "deleted";
        })() ? createComponent(Button, {
          icon: "editor",
          tip: "Read-only here, edit there",
          word: "Open in my editor",
          cls: "fv-edit",
          press: toEditor
        }) : void 0;
      })
    ];
  }
  var Page = () => memo(() => {
    return memo(() => {
      return !!at();
    })() ? [(() => {
      var _el$11 = _tmpl$56();
      var _el$12 = _el$11.firstChild;
      var _el$13 = _el$12.nextSibling;
      insert(_el$11, (() => {
        var _c$2 = memo(() => {
          return at().view !== "list";
        });
        return () => {
          return _c$2() ? [createComponent(Button, {
            icon: "list",
            tip: "All changes\nAlt+Up, Alt+Down: other files",
            press: () => go({
              view: "list",
              path: at().path
            })
          }), createComponent(FileHead, { get at() {
            return at();
          } })] : [
            createComponent(FileFind, {
              get files() {
                return changes();
              },
              onOpen: openListed
            }),
            memo(() => {
              return memo(() => {
                return !!where();
              })() ? (() => {
                var _el$15 = _tmpl$74();
                insert(_el$15, where);
                return _el$15;
              })() : void 0;
            }),
            createComponent(Total, {})
          ];
        };
      })(), _el$12);
      insert(_el$11, createComponent(Button, {
        icon: "close",
        tip: "Close (Esc)",
        press: close
      }), _el$13);
      return _el$11;
    })(), (() => {
      var _el$14 = _tmpl$66();
      insert(_el$14, (() => {
        var _c$3 = memo(() => {
          return at().view !== "list";
        });
        return () => {
          return _c$3() ? [
            createComponent(Show, {
              get when() {
                return body()?.sheet;
              },
              children: (sheet) => createComponent(FileText, {
                get sheet() {
                  return sheet();
                },
                get name() {
                  return nameOf(at().path);
                },
                get asked() {
                  return at().line;
                },
                get marks() {
                  return marks();
                },
                onMark: (line) => turnTo("change", line)
              })
            }),
            createComponent(Show, {
              get when() {
                return body()?.picture;
              },
              children: (src) => (() => {
                var _el$17 = _tmpl$93();
                var _el$18 = _el$17.firstChild;
                effect2(() => {
                  return {
                    e: src(),
                    t: nameOf(at().path)
                  };
                }, ({ e, t }, _p$) => {
                  e !== _p$?.e && setAttribute(_el$18, "src", e);
                  t !== _p$?.t && setAttribute(_el$18, "alt", t);
                });
                return _el$17;
              })()
            }),
            createComponent(Show, {
              get when() {
                return body()?.why;
              },
              children: (why) => (() => {
                var _el$19 = _tmpl$103();
                var _el$20 = _el$19.firstChild;
                insert(_el$20, why);
                insert(_el$19, (() => {
                  var _c$4 = memo(() => {
                    return !body()?.sheet;
                  });
                  return () => {
                    return _c$4() ? createComponent(Button, {
                      icon: "editor",
                      tip: "Opens this file there",
                      word: "Open in my editor",
                      cls: "fv-edit",
                      press: toEditor
                    }) : void 0;
                  };
                })(), null);
                return _el$19;
              })()
            }),
            createComponent(Show, {
              get when() {
                return body()?.more;
              },
              get children() {
                return _tmpl$83();
              }
            })
          ] : createComponent(FileList, {
            get files() {
              return changes();
            },
            onOpen: openListed
          });
        };
      })());
      return _el$14;
    })()] : void 0;
  });
  var openListed = (path) => go({
    view: "change",
    path,
    listed: true
  });
  var ctx = {};
  function openContextItem(m) {
    const list3 = (x) => Array.isArray(x) ? x.map(obj) : [];
    if (m.what === "rules") {
      const r = list3(ctx.rules)[Number(m.index)];
      if (r?.path) openFile(str(r.path));
      else if (r) post({ type: "open_rules" });
    } else if (m.what === "pin") {
      const p = list3(ctx.pins)[Number(m.index)], path = str(ctx.root) + "/" + str(p?.path);
      if (p?.kind === "folder") post({
        type: "editor_open",
        path
      });
      else if (p) openFile(path, num(p.start));
    } else if (m.what === "saved") {
      const it = list3(ctx.saved).find((x) => x.name === m.name);
      if (it) openFile(str(ctx.dir) + "/saved/" + nameOf(str(it.name)));
    }
  }
  function key(e) {
    const now3 = at(), mine = e.target instanceof Node && root3.contains(e.target);
    if (!now3 || e.defaultPrevented || page.contains("set-open") || !(mine || e.target === document.body)) return;
    let used = true;
    if (e.key === "Escape") {
      if (!closeFind() && !(now3.view === "list" && clearList())) back2();
    } else if (!mine) used = false;
    else if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "f") {
      if (now3.view === "list") focusList();
      else if (body()?.sheet) openFind();
      else used = false;
    } else if (e.altKey && (e.key === "ArrowDown" || e.key === "ArrowUp") && now3.view !== "list") step(e.key === "ArrowDown" ? 1 : -1);
    else used = false;
    if (used) {
      e.preventDefault();
      e.stopImmediatePropagation();
    }
  }
  var soon = 0;
  var again = () => {
    clearTimeout(soon);
    if (at()) soon = window.setTimeout(() => void load(), 120);
  };
  async function askFolder() {
    const now3 = str((await ask({ type: "projects" })).now);
    if (folder && now3 !== folder) {
      cards.clear();
      worktree = "";
      close();
    }
    folder = now3;
  }
  function mountFiles() {
    root3.id = "fileView";
    root3.className = "ov";
    root3.role = "region";
    root3.ariaLabel = "File";
    document.body.append(root3);
    render(Page, root3);
    document.addEventListener("keydown", key, true);
    new MutationObserver(() => {
      if (at() && !page.contains("fv-open")) close(false);
    }).observe(document.body, { attributeFilter: ["class"] });
    window.addEventListener("focus", again);
    local("open_file", (m) => openFile(str(m.path), num(m.line) > 1 ? num(m.line) : 0));
    local("show_diff", (m) => {
      const c = cards.get(card(m));
      if (c) go({
        view: "change",
        path: c.path,
        card: card(m)
      });
    });
    local("context", (m) => {
      if (m.op !== "open") return false;
      openContextItem(m);
    });
    local("approval", (m) => {
      if (at()?.card && at()?.card === card(m)) {
        if (m.approved) setAt((x) => x && {
          ...x,
          card: ""
        });
        else close(false);
        flush();
      }
      return false;
    });
    hear("approve_edit", (m) => {
      cards.set(card(m), {
        id: m.id,
        path: str(m.path),
        diff: str(m.diff)
      });
      for (const id of [...cards.keys()].slice(0, -20)) cards.delete(id);
    });
    for (const type of [
      "cancelled",
      "skipped",
      "card_answered"
    ]) hear(type, (m) => {
      if (at()?.card && (m.id === void 0 || card(m) === at()?.card)) close(false);
    });
    hear("context", (m) => {
      if (m.context) ctx = obj(m.context);
    });
    for (const type of [
      "open_path",
      "rules_file",
      "presets_file"
    ]) hear(type, (m) => {
      openFile(str(m.path));
      if (m.reset) notice({ text: "mentat's rules are the built-in ones again." });
    });
    hear("worktree", (m) => {
      worktree = str(m.path);
      again();
    });
    hear("edit", again);
    hear("done", again);
    hear("cancelled", again);
    hear("restored", again);
    hear("ready", () => void askFolder());
  }

  // src/app/Left.tsx
  var Left_exports = {};
  __export(Left_exports, {
    mountLeft: () => mountLeft
  });

  // src/shared/chat/Logo.tsx
  var _tmpl$17 = /* @__PURE__ */ template(`<svg><g class=lg-turn><g transform="rotate(-45 12 12)"><path class=lg-a d="M22 7 H10 Q7 7 7 10 V17"></path><path class=lg-b d="M2 17 H14 Q17 17 17 14 V7"></path></g><path class=lg-slash pathLength=1 d="M14 4.5 10 19.5"></svg>`, 2);
  var _tmpl$28 = /* @__PURE__ */ template(`<svg><g class=lg-code><g transform="rotate(-45 12 12)"stroke-dasharray="0 7.4 14 40"><path transform="translate(-2.1 -2.1)"d="M22 7 H10 Q7 7 7 10 V17"></path><path transform="translate(2.1 2.1)"d="M2 17 H14 Q17 17 17 14 V7"></path></g><path d="M14 4.5 10 19.5"></svg>`, 2);
  var LogoShapes = () => [_tmpl$17(), _tmpl$28()];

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
    step: () => step2
  });
  var _tmpl$18 = /* @__PURE__ */ template(`<div class=l-project><button class=row aria-haspopup=menu><span>`);
  var _tmpl$29 = /* @__PURE__ */ template(`<div class=l-pop role=menu aria-label=Projects><!><button class="row last"role=menuitem tabindex=-1><span>Open a folder`);
  var _tmpl$38 = /* @__PURE__ */ template(`<div class=row role=menuitem tabindex=-1><span></span><small></small><!>`);
  var _tmpl$48 = /* @__PURE__ */ template(`<i class=l-none>`);
  var _tmpl$57 = /* @__PURE__ */ template(`<button class=l-x tabindex=-1 data-tip="Forget this project">`);
  var _tmpl$67 = /* @__PURE__ */ template(`<button class=row role=menuitem tabindex=-1><span>`);
  var _tmpl$75 = /* @__PURE__ */ template(`<div class=l-trust><div class=l-box role=alertdialog aria-modal=true aria-labelledby=lTrustT aria-describedby="lTrustP lTrustA"tabindex=-1><h2 id=lTrustT>Do you trust this folder?</h2><p id=lTrustP class=l-path></p><p id=lTrustA>mentat reads this project's rules and runs commands here only after your yes. Say no if you don't know who wrote it.</p><div class=l-btns><button class=l-no>No</button><button class=l-yes>Yes, open it`);
  var BUSY = "Stop the run first";
  var FOLDER2 = "M2 12.4V4.1c0-.5.4-.9.9-.9h3.3l1.5 1.7h5.4c.5 0 .9.4.9.9v6.6c0 .5-.4.9-.9.9H2.9c-.5 0-.9-.4-.9-.9z";
  var FOLDER_ADD = FOLDER2 + "M8 7.1v4M6 9.1h4";
  var TICK = "M3.5 8.6 6.6 11.5 12.6 5";
  var CROSS = "M4 4l8 8M12 4l-8 8";
  var ROW4 = 30;
  var PAD = 13;
  var MOST3 = 8;
  var last = (path) => path.split("/").filter(Boolean).at(-1) ?? path;
  var parent = (path) => last(path.slice(0, path.lastIndexOf("/")) || "/");
  var [now2, setNow2] = createSignal2({
    path: "",
    name: ""
  });
  var [items, setItems] = createSignal2([]);
  var [room2, setRoom] = createSignal2(0);
  var [trust, setTrust] = createSignal2(null);
  var row;
  var popup;
  var box2;
  var opening = false;
  var projectName = () => now2().name;
  function take(got2) {
    if (got2.items) setItems(got2.items);
    if (got2.now) setNow2({
      path: got2.now,
      name: got2.items?.find((p) => p.path === got2.now)?.name || last(got2.now)
    });
  }
  var load2 = () => {
    void ask({ type: "projects" }).then(take);
  };
  async function open(path) {
    if (opening || path === now2().path) return;
    opening = true;
    try {
      let got2 = await ask({
        type: "project_open",
        path
      });
      if (got2.type === "project_ask") {
        const at2 = got2.path ?? path, yes = await question2(at2, got2.name || last(at2));
        if (!yes) {
          post({
            type: "project_trust",
            path: at2,
            yes
          });
          return;
        }
        got2 = await ask({
          type: "project_trust",
          path: at2,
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
        on: p.path === now2().path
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
      box2?.focus();
    });
  }
  var popupOpen = () => room2() > 0;
  function closePopup(back3 = false) {
    if (!popupOpen()) return;
    setRoom(0);
    flush();
    if (back3) row?.focus();
  }
  function openPopup() {
    const top3 = row?.getBoundingClientRect().bottom ?? 0;
    setRoom(Math.max(2, Math.min(MOST3, Math.floor((innerHeight - top3 - 2 * PAD) / ROW4) - 2)));
    flush();
    (popup?.querySelector("[aria-current]") ?? popup?.querySelector("[role=menuitem]"))?.focus();
  }
  var shown2 = () => {
    const all2 = items(), some = all2.slice(0, room2()), on = all2.find((p) => p.path === now2().path);
    return !on || some.includes(on) ? some : [...some.slice(0, -1), on];
  };
  var more = () => items().length - shown2().length;
  async function forget(path) {
    take(await ask({
      type: "project_forget",
      path
    }));
    flush();
    if (popupOpen() && !popup?.contains(document.activeElement)) popup?.querySelector("[role=menuitem]")?.focus();
  }
  function press(e, p, busy, go2) {
    if (closest(e, ".l-x")) {
      void forget(p.path);
      return;
    }
    if (busy && p.path !== now2().path) return;
    go2();
    void open(p.path);
  }
  var ProjectRow = (p) => {
    const off = () => p.busy ? "true" : void 0, why = () => p.busy ? BUSY : void 0;
    var _el$ = _tmpl$18();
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
      d: FOLDER2,
      w: 1.4
    }), _el$3);
    insert(_el$3, () => {
      return now2().name;
    });
    insert(_el$, (() => {
      var _c$ = memo(() => {
        return !!popupOpen();
      });
      return () => {
        return _c$() ? (() => {
          var _el$4 = _tmpl$29();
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
              return shown2();
            },
            keyed: (x) => x.path,
            children: (x) => {
              const on = () => x().path === now2().path;
              var _el$8 = _tmpl$38();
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
                  }) : _tmpl$48();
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
                    var _el$13 = _tmpl$57();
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
                var _el$14 = _tmpl$67();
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
        a: "Project: " + now2().name,
        o: popupOpen() ? void 0 : now2().path || void 0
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
      var _el$16 = _tmpl$75();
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
          box2 = e;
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
      const buttons = [...box2?.querySelectorAll("button") ?? []], at2 = buttons.findIndex((b) => b === document.activeElement);
      if (e.key === "Escape") asked2.answer(false);
      else if (e.key === "Tab" || e.key === "ArrowLeft" || e.key === "ArrowRight") buttons[at2 < 0 ? 1 : 1 - at2]?.focus();
      else return false;
      return true;
    }
    if (!popupOpen()) return false;
    if (e.key === "Escape" || e.key === "Tab") closePopup(true);
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") step2(popup, e.key === "ArrowDown" ? 1 : -1);
    else return false;
    return true;
  }
  function step2(where2, by) {
    const rows = [...where2?.querySelectorAll(".row") ?? []];
    const at2 = rows.findIndex((r) => r === document.activeElement);
    rows[(at2 < 0 ? by > 0 ? 0 : -1 : at2 + by + rows.length) % rows.length]?.focus();
  }
  function mountProjects(onNew) {
    load2();
    hear("project", (m) => {
      if (typeof m.path === "string") setNow2({
        path: m.path,
        name: typeof m.name === "string" ? m.name : last(m.path)
      });
      onNew();
      load2();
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
  var _tmpl$19 = /* @__PURE__ */ template(`<button class=row><span></span><!>`);
  var _tmpl$210 = /* @__PURE__ */ template(`<div class="row chat"role=button tabindex=0><span></span><!><!>`);
  var _tmpl$39 = /* @__PURE__ */ template(`<b class=state><!><!>`);
  var _tmpl$49 = /* @__PURE__ */ template(`<i role=img aria-label="Waiting for you">`);
  var _tmpl$58 = /* @__PURE__ */ template(`<svg class=work role=img aria-label=Working viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.6 stroke-linecap=round><path d="M8 2.4a5.6 5.6 0 1 1-5.6 5.6">`);
  var _tmpl$68 = /* @__PURE__ */ template(`<button class=l-x data-tip="Delete chat">`);
  var _tmpl$76 = /* @__PURE__ */ template(`<div class=l-back>`);
  var _tmpl$84 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linejoin=round><path d="M3 13.5V7.8a5 5 0 0 1 10 0v5.7c-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0z"></path><g fill=currentColor stroke=none><circle cx=6.2 cy=7.8 r=.9></circle><circle cx=9.8 cy=7.8 r=.9>`);
  var _tmpl$94 = /* @__PURE__ */ template(`<nav id=left aria-label=mentat><div class=l-mark><svg aria-hidden=true viewBox="0 0 24 24"fill=none stroke=currentColor stroke-width=2.4 stroke-linecap=butt></svg><span>mentat</span></div><div class=l-acts><!><!><!><!><!></div><div class=l-list role=group aria-label=Chats></div><!>`);
  var _tmpl$104 = /* @__PURE__ */ template(`<small class=l-n>`);
  var _tmpl$112 = /* @__PURE__ */ template(`<div class=day>`);
  var ROW5 = 30;
  var SWAP = "mentat-swapped";
  var wide2 = matchMedia("(min-width: 900px)");
  var body2 = document.body.classList;
  var [got, setGot] = createSignal2(asRows({ type: "chats" }));
  var [high4, setHigh4] = createSignal2(0);
  var [changed2, setChanged] = createSignal2(0);
  var old = false;
  var list2;
  var side;
  var dropped = -1;
  function fit() {
    let left2 = high4();
    const rows = got().rows, end = rows.findIndex((r) => (left2 -= r.head ? 2 * ROW5 : ROW5) < 0);
    if (end < 0) return rows;
    const at2 = rows.findIndex((r) => r.on), open2 = rows[at2];
    return open2 && at2 >= end && end > 0 ? [...rows.slice(0, end - 1), {
      ...open2,
      head: ""
    }] : rows.slice(0, end);
  }
  var over2 = () => body2.contains("left-open");
  function show2() {
    body2.add("left-open");
    side?.querySelector(".row")?.focus();
  }
  function hide() {
    closePopup();
    if (!over2()) return;
    body2.remove("left-open");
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
  function key2(e, id) {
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
    var _el$ = _tmpl$19();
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
    var _el$4 = _tmpl$210();
    var _el$5 = _el$4.firstChild;
    var _el$6 = _el$5.nextSibling;
    var _el$7 = _el$6.nextSibling;
    _el$4.addEventListener("keydown", (e) => key2(e, p.c.id));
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
          var _el$8 = _tmpl$39();
          var _el$9 = _el$8.firstChild;
          var _el$10 = _el$9.nextSibling;
          insert(_el$8, (() => {
            var _c$3 = memo(() => {
              return !!got().waiting;
            });
            return () => {
              return _c$3() ? _tmpl$49() : void 0;
            };
          })(), _el$9);
          insert(_el$8, (() => {
            var _c$4 = memo(() => {
              return !!(got().busy && !got().waiting);
            });
            return () => {
              return _c$4() ? _tmpl$58() : void 0;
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
          var _el$13 = _tmpl$68();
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
        var _el$14 = _tmpl$76();
        _el$14.addEventListener("click", hide);
        return _el$14;
      })(),
      (() => {
        var _el$15 = _tmpl$94();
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
            return _tmpl$84();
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
            var _el$27 = _tmpl$104();
            insert(_el$27, (() => {
              var _c$5 = memo(() => {
                return changed2() > 999;
              });
              return () => {
                return _c$5() ? "999+" : changed2() || "";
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
              var _el$28 = _tmpl$112();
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
    const root5 = document.createElement("div");
    root5.id = "leftRoot";
    document.body.prepend(root5);
    render(() => createComponent(Left, {}), root5);
    flush();
    if (list2) new ResizeObserver(() => setHigh4(list2?.clientHeight ?? 0)).observe(list2);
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
    const sides = (on) => body2.toggle("swapped", on);
    sides(sessionStorage.getItem(SWAP) === "1");
    local("swap_sides", () => {
      sessionStorage.setItem(SWAP, sides(!body2.contains("swapped")) ? "1" : "0");
      window.dispatchEvent(new Event("resize"));
    });
    local("show_chats", () => {
      if (over2()) hide();
      else show2();
    });
    wide2.addEventListener("change", hide);
    window.addEventListener("keydown", (e) => {
      const inside2 = e.target instanceof Node && side?.contains(e.target);
      if (projectKey(e)) {
      } else if (e.key === "Escape" && over2()) hide();
      else if (e.key === "Escape" && inside2) toChat();
      else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && inside2 && !popupOpen()) step2(side, e.key === "ArrowDown" ? 1 : -1);
      else return;
      e.preventDefault();
      e.stopImmediatePropagation();
    }, true);
    window.addEventListener("load", () => {
      const show3 = document.getElementById("showChats");
      if (!show3) return;
      show3.dataset.tip = "Show chats";
      tell({ type: "keyboard" });
    }, { once: true });
  }

  // src/app/main.tsx
  var main_exports = {};

  // src/app/menuData.ts
  var isRec = (x) => typeof x === "object" && x !== null;
  var recs = (x) => Array.isArray(x) ? x.filter(isRec) : [];
  var str2 = (x) => typeof x === "string" ? x : "";
  var strs = (x) => Array.isArray(x) ? x.filter((v) => typeof v === "string") : [];
  var base = (path) => path.replace(/[\\/]+$/, "").split(/[\\/]/).pop() || path;

  // src/app/menuNotify.ts
  var LONG2 = 3e4;
  var wanted = true;
  var running = false;
  var began = 0;
  var project = "";
  var looking = true;
  var missed = false;
  var offered = false;
  var away = () => document.hidden || !document.hasFocus();
  var can = () => "Notification" in window ? Notification.permission : "denied";
  async function allow() {
    if (can() === "default") await Notification.requestPermission();
    if (can() === "denied") notice({ level: "warn", text: "Your browser blocks mentat's notifications. Allow them in the site settings beside the address." });
  }
  function news2(text, ended) {
    if (!away()) return;
    if (!document.title.startsWith("(1) ")) document.title = `(1) ${document.title}`;
    if (!wanted) return;
    missed = can() === "default";
    queueMicrotask(() => tell({ type: "notify", title: ["mentat", project].filter(Boolean).join(" · "), text, ended }));
  }
  function look() {
    if (looking === !away()) return;
    looking = !looking;
    tell({ type: "looking", on: looking });
    if (!looking) return;
    document.title = document.title.replace(/^\(1\) /, "");
    if (!missed || offered || !wanted) return;
    offered = true;
    notice({ notice: "desktop", text: "mentat can tell you on the desktop when it needs you.", act: { label: "Turn on", press: () => {
      void allow();
    } } });
  }
  function notifySetting(m) {
    if (!isRec(m.msg)) return;
    if (m.msg.type === "set" && m.msg.key === "notify") {
      wanted = m.msg.value === true;
      if (wanted) void allow();
    }
    if (m.msg.type !== "state") return;
    const row2 = recs(m.msg.sections).flatMap((s) => recs(s.rows)).find((r) => r.key === "notify");
    if (row2) wanted = row2.value === true;
  }
  function mountNotify() {
    local("task", (m) => {
      if (!running && !m.queued) began = Date.now();
      running = true;
      return false;
    });
    local("show_chat", () => {
    });
    hear("ready", (m) => {
      project = base(str2(m.root));
    });
    hear("settings", notifySetting);
    hear("steered", () => {
      running = true;
    });
    for (const type of ["approve_edit", "approve_command", "approve_access", "ask", "ssh_prompt"]) hear(type, () => news2("mentat is waiting for your answer.", false));
    const over3 = (text, seen = false) => {
      const was = running;
      running = false;
      if (text && !seen && Date.now() - began >= LONG2 && (was || text === "mentat has finished.")) news2(text, true);
    };
    hear("done", () => over3("mentat has finished."));
    hear("error", () => over3("mentat stopped with an error."));
    hear("cancelled", (m) => over3("mentat stopped.", m.by !== "mentat"));
    hear("ssh_job_end", (m) => {
      if (!away()) return;
      const ok = m.state === "done" && m.exit === 0, how = ok ? "finished" : m.state === "done" ? `failed (exit ${String(m.exit)})` : "stopped";
      const text = `Job on ${str2(m.host)} ${how}: ${str2(m.what).slice(0, 60)}`;
      notice({ level: ok ? "info" : "warn", text });
      news2(text, false);
    });
    for (const type of ["focus", "blur", "load"]) window.addEventListener(type, look);
  }

  // src/app/menus.ts
  var ENGINE = "llama.cpp";
  var PICTURES = "image/png,image/jpeg,image/webp,image/gif";
  var MOST4 = 24 * 1024 * 1024;
  var version = "";
  var root4 = "";
  var [past, setPast] = createSignal2([]);
  var [rules, setRules] = createSignal2([]);
  var [pinned, setPinned] = createSignal2([]);
  var [hidden, setHidden] = createSignal2([]);
  var context2 = {};
  var editing = false;
  var n = (count2, what) => `${count2} ${what}${count2 === 1 ? "" : "s"}`;
  var one = async (o) => (await pick(o))?.[0] ?? "";
  var waits = /* @__PURE__ */ new Map();
  function next(type) {
    const all2 = waits.get(type) ?? [];
    if (!waits.has(type)) {
      waits.set(type, all2);
      hear(type, () => {
        for (const go2 of all2.splice(0)) go2();
      });
    }
    return new Promise((go2) => {
      all2.push(go2);
    });
  }
  function stays() {
    const on = document.body.classList.contains("busy");
    if (on) tell({ type: "note", id: "stays" + Date.now(), text: "A worker is running: stop it first." });
    return on;
  }
  var settings = (key3 = "") => tell({ type: "open_settings", key: key3 });
  async function mainMenu() {
    const what = await one({ title: "mentat", hint: version ? `mentat v${version} · local` : "Type to find", items: [
      { value: "history", icon: "history", label: "History", about: "past chats" },
      { value: "ghost", icon: "ghost", label: "New ghost chat", about: "nothing saved" },
      { value: "starters", icon: "starts", label: "Starters…", about: "add, pin, hide" },
      { value: "rollback", icon: "reset", label: "Rollback", about: "last turn" },
      { value: "undo", icon: "undo", label: "Undo last edit", about: "files as before" },
      // a button on VS Code's title row
      { value: "stats", icon: "stats", label: "Stats for Nerds", about: "speed, VRAM" },
      { value: "log", icon: "log", label: "Worker log", about: "last run" },
      { value: "engine", icon: "engine", label: ENGINE + "…", about: "GPU, models" },
      { value: "settings", icon: "settings", label: "Settings…", about: "rules, permissions" },
      { value: "try_pr", icon: "flask", label: "Try PR", about: "dev profile" },
      { value: "update", icon: "download", label: "Update mentat", about: version ? "v" + version : "" }
    ] });
    if (what === "history") void history();
    else if (what === "ghost") {
      if (!stays()) tell({ type: "chats_act", act: "ghost", id: "" });
    } else if (what === "starters") tell({ type: "starters_menu_request" });
    else if (what === "rollback" || what === "undo" || what === "stats" || what === "update") post({ type: what });
    else if (what === "log") post({ type: "open_worker_log" });
    else if (what === "engine") void engineMenu();
    else if (what === "settings") settings();
    else if (what === "try_pr") settings("action:try_pr");
  }
  async function engineMenu() {
    const act2 = await one({ title: ENGINE, items: [
      { value: "unload", icon: "eject", label: "Free the GPU", about: "until your next message" },
      { value: "remove", icon: "trash", label: "Remove model…", about: "free disk" },
      { value: "start", icon: "play", label: "Start " + ENGINE },
      { value: "stop", icon: "stop", label: "Stop " + ENGINE }
    ] });
    if (act2 === "remove") void removeModel();
    else if (act2) post({ type: "engine", act: act2 });
  }
  async function removeModel() {
    const { models, why } = await ask({ type: "engine_models" });
    if (why) {
      notice({ level: "error", text: why });
      return;
    }
    const items2 = recs(models).map((m) => ({ value: str2(m.name), icon: "models", label: str2(m.name), about: str2(m.size) }));
    const name = await one({ title: "Remove a model", hint: "The one to delete from this computer", items: items2, empty: "No local models installed." });
    if (name && await confirm(`Delete local model ${name}?`, "Delete", true)) post({ type: "engine", act: "remove", name });
  }
  async function history(ticking = false) {
    if (!ticking) post({ type: "list_sessions" });
    const drop2 = (ids3) => {
      post({ type: "delete_sessions", ids: ids3 });
      setPast((all2) => all2.filter((c) => !ids3.includes(str2(c.id))));
      notice({ notice: "chats", text: `Deleted ${n(ids3.length, "chat")}` });
    };
    const items2 = () => past().map((c) => {
      const id = str2(c.id), turns = Number(c.turns) || 1, ts = Number(c.ts);
      return {
        value: id,
        label: str2(c.title) || "Untitled chat",
        about: n(turns, "turn") + (ts ? " · " + new Date(ts * 1e3).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : ""),
        ...ticking ? {} : { buttons: [{ icon: "trash", tip: "Delete chat", danger: true, press: () => drop2([id]) }] }
      };
    });
    const tools = ticking ? [{ icon: "back", tip: "Back to the list", press: () => history() }] : [{ icon: "ticks", tip: "Select chats", press: () => {
      if (past().length) void history(true);
    } }, { icon: "trash", tip: "Delete all chats", danger: true, press: clearHistory }];
    const got2 = await pick({ title: "Chat history", hint: ticking ? "Tick the chats to delete" : "Find a chat to go on with", items: items2, tools, empty: "No past chats in this project yet.", ...ticking ? { many: "Delete", danger: true } : {} });
    if (!got2) return;
    if (ticking) drop2(got2);
    else if (!stays()) {
      tell({ type: "close_settings" });
      post({ type: "load_session", id: got2[0] });
    }
  }
  async function clearHistory() {
    if (!past().length || !await confirm(`Delete all ${n(past().length, "past chat")}?`, "Delete", true)) return;
    post({ type: "clear_history" });
    notice({ notice: "chats", text: "Chat history cleared" });
  }
  async function approved() {
    const answer = next("rules");
    post({ type: "list_rules" });
    await answer;
    const where2 = { chat: "this chat", project: "this project", global: "all projects (older)" };
    const items2 = () => rules().map((r) => {
      const rule = str2(r.rule), scope = str2(r.scope), start = r.kind === "prefix";
      return {
        value: `${scope} ${str2(r.kind)} ${rule}`,
        icon: start ? "key" : "terminal",
        label: start ? rule + " …" : (rule.split("\n")[0] ?? "").slice(0, 90),
        about: `${start ? "any command starting with this" : "this exact command"} · ${where2[scope] ?? scope}`,
        buttons: [{ icon: "trash", tip: "Remove approval", danger: true, press: () => {
          post({ type: "revoke_rule", scope: r.scope, kind: r.kind, rule: r.rule });
          setRules((all2) => all2.filter((x) => x !== r));
        } }]
      };
    });
    await pick({ title: "Approved commands", hint: "Find a command", items: items2, stay: true, empty: 'None yet. Press "Always" or "Session" on a command card.' });
  }
  async function agentRules() {
    const what = await one({ title: "Rules mentat follows in every chat", items: [
      { value: "open_rules", icon: "edit", label: "Edit rules", about: "opens your rules file" },
      { value: "reset_rules", icon: "reset", label: "Reset to defaults", about: "back to the built-in list" }
    ] });
    if (what === "reset_rules" && !await confirm("Replace your rules file with the built-in list?", "Reset", true)) return;
    if (what) post({ type: what });
  }
  var editFile = (path) => {
    editing = true;
    post({ type: "editor_open", path });
  };
  var EDITOR = ["explain-file", "write-tests", "fix-problems"];
  async function startersMenu(given) {
    const all2 = given.filter((c) => !EDITOR.includes(str2(c.id)) || (str2(c.source) || "default") !== "default");
    const files2 = new Map(all2.map((c) => [str2(c.id), str2(c.file)]));
    const items2 = () => [{ value: "", icon: "add", label: "Add starter", about: "new prompt file" }, ...all2.map((c) => {
      const id = str2(c.id), file = str2(c.file), pin2 = c.pin === true || pinned().includes(id), off = hidden().includes(id);
      const set2 = (what, on) => async () => {
        if (what === "pinned" && !on && c.pin === true) {
          notice({ text: `"${str2(c.label)}" is pinned in its file (pin: true).` });
          return;
        }
        const answer = next("starters");
        post({ type: "starter_set", starter: id, [what]: on });
        await answer;
      };
      return { value: id, icon: pin2 ? "pinned" : "spark", label: str2(c.label), about: `/${id} · ${str2(c.source) || "default"}${off ? " · hidden" : ""}${c.hint ? " · " + str2(c.hint) : ""}`, buttons: [
        { icon: pin2 ? "pinned" : "pin", tip: pin2 ? "Unpin" : "Pin", press: set2("pinned", !pin2) },
        { icon: off ? "hidden" : "eye", tip: off ? "Show" : "Hide", press: set2("hidden", !off) },
        ...file ? [{ icon: "edit", tip: "Edit file", press: () => editFile(file) }] : []
      ] };
    })];
    const got2 = await pick({ title: "Starters", hint: "Pin, hide or edit · 8 show, pinned first", items: items2 });
    if (got2?.[0] === "") void addStarter();
    else if (got2) {
      const file = files2.get(got2[0] ?? "");
      if (file) editFile(file);
    }
  }
  async function addStarter() {
    const where2 = await one({ title: "Add starter", hint: "Where should it live?", items: [
      { value: "project", icon: "project", label: "This project", about: ".mentat/starters" },
      { value: "all", icon: "home", label: "All projects", about: "~/.mentat/starters" }
    ] });
    if (!where2) return;
    const name = await askText({ title: "Name the starter", hint: "e.g. Deploy check", yes: "Add", check: (v) => !v ? "Name it" : v.split(/\s+/).length > 2 ? "2 words at most" : "" });
    if (!name) return;
    editing = true;
    post({ type: "starter_add", where: where2, name });
  }
  async function files() {
    const got2 = await ask({ type: "files" });
    if (got2.why) {
      notice({ level: "error", text: got2.why });
      return null;
    }
    const items2 = strs(got2.paths).map((path) => ({ value: path, icon: "file", label: base(path), about: path.slice(0, -base(path).length).replace(/\/$/, "") }));
    return { items: items2.sort((a, b) => a.value < b.value ? -1 : 1), more: got2.more === true };
  }
  var first = (more2) => more2 ? " · the first 5,000" : "";
  async function pickFile() {
    const got2 = await files();
    if (!got2) return;
    const path = await one({ title: "Attach a file", hint: "Find a file" + first(got2.more), items: got2.items, empty: "No files in this project yet." });
    if (path) tell({ type: "insert_input", text: `In ${path}: ` });
  }
  var input2 = Object.assign(document.createElement("input"), { type: "file", multiple: true, accept: PICTURES });
  function pickImage() {
    input2.value = "";
    input2.click();
  }
  input2.onchange = async () => {
    for (const file of input2.files ?? []) {
      if (!PICTURES.split(",").includes(file.type)) {
        notice({ level: "warn", text: `${file.name} isn't a PNG, JPG, WebP or GIF picture.` });
        continue;
      }
      if (file.size > MOST4) {
        notice({ level: "warn", text: `${file.name} is too big: 24 MB at most.` });
        continue;
      }
      const read2 = new FileReader(), done = new Promise((ok) => {
        read2.onloadend = ok;
      });
      read2.readAsDataURL(file);
      await done;
      const b64 = typeof read2.result === "string" ? read2.result.split(",")[1] : "";
      if (b64) tell({ type: "attach_image", b64, name: file.name });
      else notice({ level: "error", text: `${file.name} couldn't be read.` });
    }
  };
  async function folderFor(title, yes, go2, from3 = "") {
    const path = await pickFolder({ title, yes, ...from3 ? { from: from3 } : {} });
    if (path) go2(path);
  }
  async function pin() {
    const got2 = await files(), send = (path2) => post({ type: "context", op: "pin", path: path2 });
    if (!got2) return;
    const path = (await pick({ title: "Pin for mentat", hint: "Find a file" + first(got2.more), items: [{ value: "", icon: "folder", label: "Choose a folder…", about: "one of this project" }, ...got2.items] }))?.[0];
    if (path) send(path);
    else if (path === "") void folderFor("Pin a folder of this project", "Pin", send, root4);
  }
  async function openPinned(m) {
    const at2 = Number(m.index) || 0, inRoot = (path) => `${str2(context2.root)}/${path}`;
    if (m.what === "rules") {
      const rule = recs(context2.rules)[at2];
      if (rule && !str2(rule.path)) post({ type: "open_rules" });
      else if (rule) openFile(str2(rule.path));
    } else if (m.what === "pin") {
      const p = recs(context2.pins)[at2], path = str2(p?.path);
      if (!p || !path) return;
      if (p.kind !== "folder") {
        openFile(inRoot(path), Number(p.start) || 0);
        return;
      }
      const all2 = await files(), dir = path.replace(/\/+$/, "") + "/";
      if (!all2) return;
      const file = await one({ title: dir, hint: "Find a file", items: all2.items.filter((i) => i.value.startsWith(dir)), empty: "No files in this folder." });
      if (file) openFile(file);
    } else if (m.what === "saved" && recs(context2.saved).some((x) => x.name === m.name)) openFile(`${str2(context2.dir)}/saved/${base(str2(m.name))}`);
  }
  async function trustEnv() {
    const what = await one({ title: ".env and direnv values in this project", items: [
      { value: "mask", icon: "hidden", label: "Mask values", about: "the model sees KEY=•••• (default)" },
      { value: "show", icon: "eye", label: "Trust this project", about: "the model sees the real values" }
    ] });
    if (what) post({ type: "trust_env", on: what === "show" });
  }
  async function profile() {
    const name = await one({ title: "Choose mentat's specialist profile", items: [
      { value: "coder", label: "coder", about: "General software engineering (TS/React, Python, SQL)" },
      { value: "ux", label: "ux", about: "UI/UX reviewer (layout, contrast, responsiveness, CSS)" },
      { value: "stats", label: "stats", about: "Statistics and manufacturing (SPC, Cpk, ANOVA, DOE, Gage R&R)" },
      { value: "sysops", label: "sysops", about: "Linux server administration, read-only diagnostics" }
    ] });
    if (name) post({ type: "set_profile", profile: name });
  }
  var ACTIONS = {
    rules: () => {
      void approved();
    },
    agent_rules: () => {
      void agentRules();
    },
    trust_env: () => {
      void trustEnv();
    },
    profile: () => {
      void profile();
    },
    remove_model: () => {
      void removeModel();
    },
    starters: () => tell({ type: "starters_menu_request" }),
    auto_presets: () => post({ type: "edit_presets" }),
    add_folder: () => {
      void folderFor("Let mentat read a folder", "Let mentat read it", (path) => post({ type: "add_read_folder", path }));
    },
    init: () => tell({ type: "run_init" })
  };
  async function copy(command) {
    try {
      await navigator.clipboard.writeText(command);
      notice({ notice: "copied", text: "Copied. Paste it in a terminal." });
    } catch {
      notice({ notice: "copied", level: "warn", text: `Your browser didn't let mentat copy this: ${command}` });
    }
  }
  var quoted = (a) => /^[\w./:@%+=,-]+$/.test(a) ? a : `'${a.replace(/'/g, "'\\''")}'`;
  var HOST = /^[\w@][\w.@:-]{0,127}$/;
  function menuButton() {
    const b = document.getElementById("serverBtn");
    if (!b) return;
    b.tabIndex = 0;
    b.role = "button";
    b.ariaHasPopup = "dialog";
    b.onclick = () => {
      void mainMenu();
    };
    b.onkeydown = (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        void mainMenu();
      }
    };
  }
  function mountMenus() {
    mountNotify();
    window.addEventListener("DOMContentLoaded", menuButton);
    hear("ready", (m) => {
      version = str2(m.version) || version;
      root4 = str2(m.root) || root4;
    });
    hear("sessions", (m) => {
      setPast(recs(m.sessions));
    });
    hear("rules", (m) => {
      setRules(recs(m.rules));
    });
    hear("starters", (m) => {
      setPinned(strs(m.pinned));
      setHidden(strs(m.hidden));
    });
    hear("context", (m) => {
      if (isRec(m.context)) context2 = m.context;
    });
    hear("rules_file", (m) => {
      openFile(str2(m.path));
      if (m.reset) notice({ text: "mentat rules reset to the built-in list." });
    });
    for (const type of ["presets_file", "open_path"]) hear(type, (m) => openFile(str2(m.path)));
    hear("host_terminal", (m) => {
      const argv = strs(m.argv);
      if (argv[0] === "ssh" && argv.at(-1) === m.alias && HOST.test(str2(m.alias))) void copy(argv.map(quoted).join(" "));
    });
    window.addEventListener("focus", () => {
      if (editing) post({ type: "get_starters" });
      editing = false;
    });
    local("server_menu", () => {
      void mainMenu();
    });
    local("show_history", () => {
      void history();
    });
    local("show_rules", () => {
      void approved();
    });
    local("starters_menu", (m) => {
      void startersMenu(recs(m.items));
    });
    local("hands_off_add_folder", () => {
      void folderFor("Add a folder for Hands-off", "Allow Hands-off here", (path) => post({ type: "hands_off_add", folders: [path] }));
    });
    local("pick_file", () => {
      void pickFile();
    });
    local("pick_image", pickImage);
    local("context", (m) => {
      if (m.op === "pin_pick") void pin();
      else if (m.op === "open") void openPinned(m);
      else return false;
    });
    local("settings", (m) => {
      notifySetting(m);
      const go2 = isRec(m.msg) && m.msg.type === "action" ? ACTIONS[str2(m.msg.action)] : void 0;
      if (!go2) return false;
      go2();
    });
    local("hide_starter", () => {
      notice({ text: "Starter hidden. It's under Starters in mentat's menu." });
      return false;
    });
    local("run_in_terminal", (m) => {
      void copy(str2(m.command));
    });
    local("host_terminal", (m) => {
      if (HOST.test(str2(m.alias))) void copy("ssh " + str2(m.alias));
    });
    for (const type of ["attach_context", "chats", "show_chats", "swap_sides", "follow", "panel_big", "panel_focus", "details", "details_act", "details_show", "worker_event", "open_worker"])
      local(type, () => {
      });
  }

  // src/app/main.tsx
  for (const mount of [
    mountDialogs,
    mountFiles,
    mountMenus,
    mountLeft
  ]) mount();

  // src/app/app.js
  window.mentatApp = { Dialogs: Dialogs_exports, FileList: FileList_exports, FileText: FileText_exports, Files: Files_exports, Left: Left_exports, dialogBoxes: dialogBoxes_exports, dialogIcons: dialogIcons_exports, dialogList: dialogList_exports, dialogNotices: dialogNotices_exports, fileicons: fileicons_exports, leftProjects: leftProjects_exports, main: main_exports };
})();
