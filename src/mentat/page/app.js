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
  var __export = (target, all3) => {
    for (var name in all3)
      __defProp(target, name, { get: all3[name], enumerable: true });
  };

  // src/app/Analysis.tsx
  var Analysis_exports = {};
  __export(Analysis_exports, {
    AnalysisView: () => AnalysisView,
    RunIt: () => RunIt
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
    let n3 = e.pe;
    while (n3) {
      n3.R |= REACTIVE_ZOMBIE;
      markDisposal(n3);
      n3 = n3.Ge;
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
    const n3 = cleanupError;
    cleanupError = void 0;
    if (n3 && !e) throw n3[0];
  }
  function unlink(e) {
    const n3 = e.Me;
    const r = e.Ge;
    if (n3 !== null) n3.Ge = r;
    else e._parent.pe = r;
    if (r !== null) r.Me = n3;
    e.Me = null;
  }
  function disposeChildren(e, n3 = false, r) {
    const t = e.R;
    if (t & REACTIVE_DISPOSED) return;
    if (n3) {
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
    if (n3 && !r && !(t & REACTIVE_ZOMBIE) && e._parent !== null && !(e._parent.R & REACTIVE_DISPOSED)) {
      unlink(e);
    }
    runDisposal(e, r);
    if (n3 && e.ze) {
      const n4 = e.ze;
      e.ze = void 0;
      runCleanup(n4);
    }
  }
  function linkChild(e, n3) {
    const r = e.pe;
    n3.Me = null;
    n3.Ge = r;
    if (r !== null) r.Me = n3;
    e.pe = n3;
  }
  function runDisposal(e, n3) {
    const r = n3 ? e.T.Le : e.ke;
    if (!r) return;
    if (n3) e.T.Le = null;
    else e.ke = null;
    if (Array.isArray(r)) {
      for (let e2 = r.length - 1; e2 >= 0; e2--) {
        runCleanup(r[e2]);
      }
    } else {
      runCleanup(r);
    }
  }
  function childId(e, n3) {
    while (e.l & CONFIG_TRANSPARENT && e._parent) e = e._parent;
    if (e.id != null) return formatId(e.id, n3 ? e.be++ : e.be);
    throw new Error();
  }
  function getNextChildId(e) {
    return childId(e, true);
  }
  function inheritId(e, n3, r) {
    return e?.id ?? (n3 ? r?.id : r?.id != null ? getNextChildId(r) : void 0);
  }
  function formatId(e, n3) {
    const r = n3.toString(36), t = r.length - 1;
    return e + (t ? String.fromCharCode(64 + t) : "") + r;
  }
  function getOwner() {
    return context;
  }
  function cleanup(e, n3 = context) {
    if (!n3) return e;
    if (!n3.ke) n3.ke = e;
    else if (Array.isArray(n3.ke)) n3.ke.push(e);
    else n3.ke = [n3.ke, e];
    return e;
  }
  function park(e) {
    const n3 = e.Ke, r = n3?.R & REACTIVE_RECOMPUTING_DEPS && !(e.R & REACTIVE_DISPOSED) && ext(n3);
    if (r) {
      unlink(e);
      e.R |= REACTIVE_ZOMBIE;
      e._parent = n3;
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
    const n3 = context;
    const r = e?.transparent ?? false;
    const t = {
      id: inheritId(e, r, n3),
      l: r ? CONFIG_TRANSPARENT : 0,
      // Present from birth: disposeChildren marks death here on roots too, and
      // a first store of a missing property is a shape transition plus a
      // properties-store allocation per root — on a 100×4 table teardown that
      // was 12 KB and most of disposal's time.
      R: REACTIVE_NONE,
      Qe: true,
      Ke: creatorPass(n3),
      pe: null,
      Ge: null,
      Me: null,
      ke: null,
      A: n3?.A || defaultContext,
      be: 0,
      T: null,
      _parent: n3,
      dispose: disposeRootSelf
    };
    if (n3) linkChild(n3, t);
    return t;
  }
  function createRoot(e, n3) {
    const r = createOwner(n3);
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
    const n3 = {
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
    if (!e) transactions.push(n3);
    return n3;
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
    const o = e && liveTx(e), n3 = flushTransaction;
    if (n3 === null) {
      if (e === null || o) flushTransaction = o || newTransaction(false);
    } else if (o) merge(o, n3);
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
  function blockedBy(e, o, n3) {
    for (let t = 0; t < e.length; t++) {
      const l = e[t];
      if (!(l.m & STATUS_PENDING) || l.R & REACTIVE_DISPOSED || l.l & CONFIG_GUESS || l.T.Re !== null && txOf(l) !== o || n3 && !n3(l, o) || // A guess lane's member waiting on re-asks only (`reasks`) keeps what
      // it shows, and a `refresh()` holds nothing new (D-34 ¶3): it does not
      // keep the lane's other work off the screen (#4834: a memo over the
      // shown guess and a fresh answer stayed on its stale committed value).
      guessing && o.P && l.T.se && reasks(l)) continue;
      if (l.i === EFFECT_RENDER) {
        if (!(observeFlightHook && l.l & CONFIG_AHEAD && !o.P) && onScreen(l, judge ?? o)) return true;
        continue;
      }
      for (let e2 = l.o; e2 !== null; e2 = e2.t) {
        const n4 = e2.u;
        if ((n4.i === EFFECT_RENDER && n4.m & STATUS_PENDING && !(observeFlightHook && n4.l & CONFIG_AHEAD && !o.P) || n4.R & REACTIVE_FRAME_READ || n4.l & CONFIG_REDERIVE && n4.m === STATUS_PENDING) && (e2.Ne === n4.de || n4.T?.U != null) && !(n4.R & REACTIVE_DISPOSED) && onScreen(n4, judge ?? o)) return true;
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
    const n3 = ext(e);
    if (n3.Re === o) return;
    n3.Re = o;
    o.ln.push(e);
  }
  function holdFrame(e, o) {
    for (let n3 = e.pe; n3 !== null; n3 = n3.Ge) {
      if (n3.T?.Re?.P) continue;
      if (n3.X !== void 0) {
        if (!(n3.l & CONFIG_HELD)) holdNode(n3, o);
        n3.l |= CONFIG_HELD_FRAME;
      }
      holdFrame(n3, o);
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
    const n3 = e !== void 0 && globalThis.reportError;
    n3 || e === void 0 ? console.error(o) : console.error(o, e);
    n3 && n3(e);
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
        for (let n5 = 0; n5 < e2; n5++) {
          const e3 = pendingNodes[n5];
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
        const n4 = deferredZombies.splice(0);
        if (observeFlightHook) {
          n4.sort((e3, o2) => e3.he - o2.he);
          for (const e3 of n4) {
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
      const n3 = this.rn;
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
        if (s) append(l.rn[e2], n3[e2]);
        this.rn[e2] = s || t?.[e2].length || this.rn[e2].length ? (t ? t[e2] : []).concat(s ? [] : n3[e2], this.rn[e2]) : n3[e2];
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
    enqueue(e, o, n3 = passLane) {
      if (e) (n3?.P ? n3 : this).rn[e - 1].push(o);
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
    notify(e, o, n3, t) {
      if (catchHook?.(e, n3 & o, t)) return true;
      if (o & STATUS_PENDING) {
        if (n3 & STATUS_PENDING) {
          if (passLane === null) joinFuture(null);
        }
        return true;
      }
      return false;
    }
  };
  function reruns(e) {
    let o;
    for (let n3 = 0; n3 < e.fn.length; n3++) {
      const t = e.fn[n3];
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
      const n3 = e.ln[o2];
      if (n3.T.Re === null || txOf(n3) !== e) continue;
      n3.T.Re = null;
      commitPendingNode(n3);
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
    for (let n3 = 0; n3 < o.length; n3++) e.push(o[n3]);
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
    const n3 = (o & CONFIG_HAS_SNAPSHOT) !== 0 && e.T?.De !== void 0;
    for (let o2 = e.o; o2 !== null; o2 = o2.t) {
      const t = o2.u;
      if (t.R & REACTIVE_RECOMPUTING_DEPS && o2.Ne === t.de && (o2 !== t._ || !e.X)) t.R |= REACTIVE_MISSED_WAKE;
      if (n3 && t.l & CONFIG_IN_SNAPSHOT_SCOPE) {
        t.R |= REACTIVE_SNAPSHOT_STALE;
        continue;
      }
      enqueueSub(t);
      if (t.R & REACTIVE_OWNER_READS) markNode(t._parent, REACTIVE_CHECK);
    }
  }
  function reasks(e, o = new NewSet()) {
    return [...e.T.se ?? [e]].every((n3) => n3 === e ? n3.T.Ve : o.has(n3) || (o.add(n3), reasks(n3, o)));
  }
  function laneDirty(e, o) {
    insertSubs(e);
    for (let n3 = e.o; n3 !== null; n3 = n3.t) {
      const t = n3.u;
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
    const n3 = e.l & CONFIG_STAGED_ERROR;
    if (!o && e.T) e.T.Te = null;
    e.l = o ? e.l & -1048833 | CONFIG_INPUTS_PUBLISHED : e.l & -3147137;
    if (n3) {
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
    for (const n3 of e) runItem(n3, o);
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
    const n3 = e.he;
    const I = t.et[n3];
    if (I === void 0) t.et[n3] = e;
    else {
      const t2 = I.We;
      t2.ve = e;
      e.We = t2;
      I.We = e;
    }
    if (n3 > t.Et) t.Et = n3;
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
    const n3 = e.he;
    if (e.We === e) t.et[n3] = void 0;
    else {
      const E2 = e.ve;
      const I = t.et[n3];
      const i = E2 ?? I;
      if (e === I) t.et[n3] = E2;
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
      const n3 = t2.S;
      if (n3.X && t2.Ne === e.de && n3.he >= E) E = n3.he + 1;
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
    const n3 = e.S;
    const l = e.G;
    const o = e.t;
    const s = e.en;
    if (o !== null) o.en = s;
    else n3.Ze = s;
    if (s !== null) s.t = o;
    else {
      n3.o = o;
      if (o === null) {
        if (n3.l & CONFIG_SLOT_NODE) slotUnobservedHook(n3);
        else if (n3.T?.Ye) runCleanup(n3.T.Ye);
        n3.X && n3.l & CONFIG_AUTO_DISPOSE && !(n3.R & REACTIVE_ZOMBIE) && !(n3.m & STATUS_PENDING) && (deferredReleases ? deferredReleases.push(n3) : unobserved(n3));
      }
    }
    return l;
  }
  function trimStaleDeps(e) {
    const n3 = e._;
    let l = n3 !== null ? n3.G : e.C;
    if (l !== null) {
      do {
        l = unlinkSubs(l);
      } while (l !== null);
      if (n3 !== null) n3.G = null;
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
  function link(e, n3) {
    const l = n3._;
    if (l !== null && l.S === e) return;
    let o = null;
    const s = n3.R & REACTIVE_RECOMPUTING_DEPS;
    if (s) {
      o = l !== null ? l.G : n3.C;
      if (o !== null && o.S === e) {
        o.Ne = n3.de;
        return n3._ = o;
      }
    }
    const r = e.Ze;
    if (r !== null && r.u === n3 && (!s || r.Ne === n3.de)) return;
    const t = n3._ = e.Ze = {
      S: e,
      u: n3,
      G: o,
      en: r,
      t: null,
      Ne: n3.de
    };
    if (l !== null) l.G = t;
    else n3.C = t;
    if (r !== null) r.t = t;
    else e.o = t;
    bumpNotifyEpoch();
  }

  // node_modules/@solidjs/signals/dist/prod/core/async.js
  function addPendingSource(e, n3) {
    if (e.T?.se?.has(n3)) return false;
    (ext(e).se ??= new NewSet()).add(n3);
    return true;
  }
  function removePendingSource(e, n3) {
    const t = e.T?.se;
    if (!t?.delete(n3)) return false;
    if (!t.size) e.T.se = void 0;
    return true;
  }
  function clearInFlight(e) {
    if (e.T !== null) e.T.Ee = null;
  }
  function clearPendingSources(e) {
    if (e.T !== null) e.T.se = void 0;
  }
  function retryReaches(e, n3) {
    for (let t = e.C; t; t = t.G) {
      const e2 = t.S;
      if (!(e2.R & REACTIVE_DISPOSED) && (e2 === n3 ? e2.m & STATUS_PENDING : e2.T?.se?.has(n3))) return true;
    }
    return false;
  }
  function parkLoadingWindow(e, n3) {
    ext(e).fe = true;
    if (n3.source) addPendingSource(e, n3.source);
    if (!(e.m & STATUS_ERROR)) setPendingError(e, n3.source, n3);
  }
  function setPendingError(e, n3, t) {
    if (!n3) {
      if (e.T !== null) e.T.U = null;
      return;
    }
    const r = t instanceof NotReadyError && t.source === n3 ? t : e.T?.U;
    ext(e).U = r instanceof NotReadyError && r.source === n3 ? r : new NotReadyError(n3);
  }
  function forEachDependent(e, n3) {
    for (let t = e.o; t !== null; t = t.t) n3(t.u, t);
  }
  function walkDependents(e, n3) {
    const t = new NewSet();
    const visit = (e2) => {
      const r = t.has(e2);
      if (n3(e2, r) !== false && !r) {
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
    let n3;
    walkDependents(e, (e2, t) => {
      if (!t && !e2.o && e2.l & CONFIG_AUTO_DISPOSE) (n3 ??= []).push(e2);
    });
    if (n3) for (const e2 of n3) releaseIfSettledUnobserved(e2);
  }
  function stageError(e, n3, t) {
    if (!(e.l & CONFIG_HELD || t && e.R & REACTIVE_STAGED_READ && globalQueue.Y && !e.rr) || passLane) return false;
    clearPendingSources(e);
    if (e.T) e.T.fe = false;
    if (!((e.m &= STATUS_ERROR | STATUS_UNINITIALIZED) & STATUS_ERROR)) setPendingError(e);
    e.ue = n3 instanceof StatusError ? n3 : new StatusError(e, n3);
    e.l |= CONFIG_STAGED | CONFIG_STAGED_ERROR;
    settlePendingSource(e);
    schedule();
    return true;
  }
  function settleErroredDependents(e, n3) {
    let t = false;
    walkDependents(e, (e2, r) => {
      if (!r && e2.T?.U === n3) {
        enqueueSub(e2);
        t = true;
      }
    });
    if (t) schedule();
  }
  function settlePendingSource(e, n3 = e) {
    removePendingSource(e, n3);
    let t = false;
    let r;
    walkDependents(e, (o, s) => {
      if (s || // Another dependency may still carry the source. Not marked visited: that
      // dependency may be a later branch of this walk.
      n3 !== e && retryReaches(o, n3) || !removePendingSource(o, n3))
        return holdWorkHook && (o.l & CONFIG_VERDICT ? enqueueSub(o) : stageMarkHook(o, e)), false;
      o.ie = clock;
      const i = o.T?.se?.values().next().value;
      const u = o.m & STATUS_ERROR;
      if (i) {
        if (!u) setPendingError(o, i);
      } else {
        o.m &= ~STATUS_PENDING;
        if (!u) setPendingError(o);
        if (o.l & CONFIG_HELD && !(n3.m & STATUS_PENDING)) joinFuture(txOf(o));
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
    const n3 = e.T?.Se;
    if (n3 != null) {
      e.T.Se = null;
      n3();
    }
  }
  function handleAsync(e, n3, t, r) {
    let o = false;
    let s = false;
    if (typeof n3 === "object" && n3 !== null) {
      untrack(() => {
        o = n3[Symbol.asyncIterator];
        s = !o && isThenable(n3);
      });
    }
    if (!s && !o) {
      if (e.T !== null) {
        e.T.Ee = null;
        if (holdWorkHook) e.l &= ~CONFIG_ASYNC;
      }
      e.Ie = false;
      return n3;
    }
    ext(e).Ee = n3;
    if (holdWorkHook) e.l |= CONFIG_ASYNC;
    e.T.ce = question || MAINLINE_QUESTION;
    e.T.se = void 0;
    let i;
    const handleError = (t2) => {
      if (e.T?.Ee !== n3) return;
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
      if (e.T?.Ee !== n3) return;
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
          } else if (e.T?.Ee !== n3) {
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
          } else if (e.T?.Ee === n3) {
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
    const flattenIfIterable = (e2, n4) => {
      let t2 = false;
      if (typeof e2 === "object" && e2 !== null) {
        untrack(() => {
          t2 = e2[Symbol.asyncIterator];
        });
      }
      if (!t2) return false;
      i = void 0;
      const r2 = consumeIterator(e2, n4);
      if (!n4) u = r2;
      return true;
    };
    if (s) {
      let t2 = false, r2 = false, o2, s2 = true;
      n3.then((r3) => {
        if (s2) {
          i = r3;
          t2 = true;
        } else {
          try {
            if (e.T?.Ee === n3 && !(e.R & REACTIVE_DISPOSED) && flattenIfIterable(r3, e)) return;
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
    if (o) flattenIfIterable(n3);
    if (u !== null) {
      if (!u) {
        if (e.Ie) return e.le;
        throw new NotReadyError(context);
      }
      e.Ie = false;
    }
    return i;
  }
  function clearStatus(e, n3 = false) {
    if (e.T?.se) clearPendingSources(e);
    if (e.T?.fe) e.T.fe = false;
    e.m = n3 ? 0 : e.m & STATUS_UNINITIALIZED;
    if (e.T?.U) setPendingError(e);
    const t = statusNotifierOf(e);
    if (t) t.call(e);
  }
  function landStatus(e, n3 = false) {
    const t = e.T?.se;
    if (t && (t.delete(e), t.size)) {
      e.T.fe = false;
      if (n3) e.m = STATUS_PENDING;
      setPendingError(e, t.values().next().value);
    } else clearStatus(e, n3);
  }
  function notifyStatus(e, n3, t) {
    if (n3 === STATUS_ERROR && !(t instanceof StatusError) && !(t instanceof NotReadyError)) t = new StatusError(e, t);
    const r = n3 === STATUS_PENDING && t instanceof NotReadyError && t.source;
    if (r) {
      if (e.m & STATUS_ERROR) e.T.Te = e.T.U;
      addPendingSource(e, r);
    } else clearPendingSources(e);
    e.m = n3 | (n3 === STATUS_ERROR ? e.m & (STATUS_UNINITIALIZED | STATUS_NO_VALUE) ? STATUS_NO_VALUE : 0 : n3 === STATUS_PENDING && e.m & STATUS_NO_VALUE ? STATUS_UNINITIALIZED : e.m & STATUS_UNINITIALIZED);
    if (r) setPendingError(e, r, t);
    else ext(e).U = t;
    if (guessing && n3 === STATUS_PENDING && e.l & CONFIG_GUESS) {
      if (passLane === null && !(e.R & REACTIVE_REASK)) {
        joinFuture(txOf(e)._parent);
        forEachDependent(e, (e2, n4) => {
          if (n4.Ce === e2.de) enqueueSub(e2), schedule();
        });
      }
      return;
    }
    const o = statusNotifierOf(e);
    if (o) {
      o.call(e);
      return;
    }
    propagateStatus(e, n3, t);
  }
  function propagateStatus(e, n3, t) {
    const r = n3 === STATUS_PENDING && t instanceof NotReadyError && t.source;
    forEachDependent(e, (o, s) => {
      o.ie = clock;
      if (o.l & CONFIG_REDERIVE || holdWorkHook && (o.l & CONFIG_VERDICT || r && o.l & CONFIG_STAGED_ERROR) && !(r && holdWorkHook(o, e)) || n3 === STATUS_PENDING && s.Ne !== o.de) {
        if (n3 !== STATUS_PENDING && removePendingSource(o, e)) settlePendingSource(o, e);
        enqueueSub(o);
        schedule();
        return;
      }
      if (r && o.T?.se?.has(r)) {
        if (passLane === null && (o.l & (CONFIG_HELD | CONFIG_OVERRIDE)) === CONFIG_HELD && globalQueue.Y && !freshHook?.(o, r.ie === clock)) joinFuture(txOf(o));
        return;
      }
      if (r || n3 !== STATUS_PENDING && (o.T?.U !== t || o.T?.se)) {
        if (laneStageHook && passLane !== null) laneStageHook(o, passLane, true, e);
        else {
          queuePendingNode(o);
          if (n3 === STATUS_PENDING && (o.l & (CONFIG_HELD | CONFIG_OVERRIDE)) === CONFIG_HELD && !o.i) if (guessing && o.m & STATUS_PENDING && reasks(o))
            unhold(o);
          else joinFuture(txOf(o));
        }
        notifyStatus(o, n3, t);
        o.rr?.st(n3, t);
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
    const n3 = e.i;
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
      const n4 = t ? creatorPass(context) : null;
      const o2 = n4?.R | 0;
      if (o2 & REACTIVE_PROBED || n4 && (n4.l & CONFIG_MOUNT_AHEAD && n4.m & STATUS_UNINITIALIZED || n4.i === EFFECT_RENDER && n4._ && hasDep(n4, (e2) => e2.l & CONFIG_VERDICT, n4._))) e.l |= CONFIG_MOUNT_AHEAD;
      setPassLane((e.R & REACTIVE_LANE_DIRTY || (e.l & (CONFIG_OVERRIDE | CONFIG_GUESS)) === CONFIG_OVERRIDE) && e.T?.Re?.P ? e.T.Re : (
        // Loose `!=`: false with no creator lane (undefined == null).
        s?._parent.Pe != s && o2 & REACTIVE_RECOMPUTING_DEPS ? s : null
      ));
    }
    const i = e.l & CONFIG_STAGED_ERROR;
    let a;
    if (!t) {
      deleteFromHeap(e, dirtyQueue);
      if (laneStageHook && !n3 && (e.m & STATUS_PENDING || (e.l & (CONFIG_ASYNC | CONFIG_OWN_PROBE | CONFIG_HELD)) === (CONFIG_ASYNC | CONFIG_HELD))) e.l &= ~CONFIG_VERDICT;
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
      if (n3 === EFFECT_TRACKED || e.l & CONFIG_STAGED) {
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
        const n4 = e.X(C2);
        const o2 = typeof n4 === "object" && n4 !== null;
        const E2 = e.T?.Ee !== t2;
        if (false) ;
        C2 = E2 || !o2 ? n4 : handleAsync(e, n4);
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
      const n4 = t2 instanceof NotReadyError;
      if (holdWorkHook && (!n4 || e.Ie)) e.l &= ~CONFIG_ASYNC;
      if (n4 && e.Ie) {
        parkLoadingWindow(e, t2);
      } else {
        if (n4 || !(T = stageError(e, t2, true))) {
          if (n4) ext(e).fe = true;
          notifyStatus(e, n4 ? STATUS_PENDING : STATUS_ERROR, t2);
          if (n4 && f && !e.T?.Ee) settlePendingSource(e);
        }
        if ((n4 || T) && u) {
          for (const t3 of u) if (t3 !== e && (t3.R & REACTIVE_DISPOSED || !(e.T?.se?.has(t3) && (t3.m & STATUS_PENDING || retryReaches(e, t3))))) settlePendingSource(e, t3);
        }
      }
    } finally {
      tracking = p;
      if (laneStageHook) laneRoot = r;
      d = (e.R & REACTIVE_MISSED_WAKE) !== 0;
      D = !!(e.R & (l ? s || n3 || !(e.m & STATUS_PENDING) ? REACTIVE_JOINED | REACTIVE_STAGED_READ : 0 : REACTIVE_JOINED));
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
      const r2 = o2 && _ && !n3 || !!e.T?.Te || // In a flush that joined a hold, a recovery to the last good value is a
      // change of answer (D-41, S-53).
      !!(I && s2) || !!i || // Lane work on a node a held pass created has no screen: its value is a
      // change (F-11, #3835).
      G !== null && e._parent?.l & CONFIG_HELD || !isSame(e, E2, C2);
      if (n3 && r2 && // A stale lane reader that computed what it last applied owes no run.
      !(e.R & REACTIVE_SCREEN_READ && !e.Ae && Object.is(e.ge, C2)) && // A re-staging pass owes no run: the commit replays the effect (#3802).
      o2) {
        e.Ae = !e.T?.U;
        if (!t) globalQueue.enqueue(n3, e, G);
      }
      if (laneOutcomeHook && !t && G === null && e.l & CONFIG_GUESS && laneOutcomeHook(e, C2, F, R)) ;
      else if (F) ;
      else if (r2) {
        if (G !== null) {
          if (n3 && e.ue === NOT_PENDING) e.le = C2;
          else e.ue = C2;
          if (t && !n3) e.m |= STATUS_UNINITIALIZED;
        } else if (t ? !(s2 !== null && (D || creatorPass(A)?.R & REACTIVE_JOINED)) : n3 && e.ue === NOT_PENDING) {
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
      t2 && !t2.P && (n3 && freshHook?.(e) === CAUGHT_REARMED || holdNode(e, t2));
    }
    if (!e.T?.U && (G !== null || e.ue === NOT_PENDING) && !(n3 && e.Ae)) {
      if (t || n3 === EFFECT_TRACKED) trimStaleDeps(e);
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
        const n3 = t.S;
        if (n3.X) {
          updateIfNecessary(n3);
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
    const n3 = t?.transparent ?? false;
    const o = t !== null && typeof t === "object" && "loadingValue" in t;
    const E = {
      id: inheritId(t, n3, context),
      l: (n3 ? CONFIG_TRANSPARENT : 0) | (t?.ownedWrite ? CONFIG_OWNED_WRITE : 0) | (!context || t?.lazy ? CONFIG_AUTO_DISPOSE : 0) | (t?.sync ? CONFIG_SYNC : 0) | (t?.ae ? CONFIG_NO_SNAPSHOT : 0) | (t?.xe ?? 0) | (snapshotCaptureActive && ownerInSnapshotScope(context) ? CONFIG_IN_SNAPSHOT_SCOPE : 0),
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
    const n3 = observeFlightHook && e.l & CONFIG_VERDICT;
    const o = laneStageHook && passLane !== null;
    if (laneStageHook && e.l & CONFIG_MOUNT_AHEAD && e.m & STATUS_UNINITIALIZED && (!o || t.m & STATUS_PENDING)) {
      joinPass(e, t);
      return false;
    }
    if (!(n3 && holdStagingHook(e, t)) && !((!o || e.m & STATUS_UNINITIALIZED && t.m & STATUS_PENDING) && !n3 && (!(e.l & EFFECT_RENDER << 23) || t.l & CONFIG_INPUTS_PUBLISHED))) {
      const E = txOf(t);
      if (o && passLane.over && resolveTx(passLane.over) === E && !n3) return false;
      if (!(!o && E === flushTransaction && !n3 || bornInto(e, E))) {
        staleReader(e, E);
        if (o || n3) laneServedHook(e, t);
        return true;
      }
    }
    joinPass(e, t);
    return false;
  }
  function bornInto(e, t) {
    return (e.m & STATUS_UNINITIALIZED || e.l & CONFIG_HELD_FRAME) && e.l & CONFIG_HELD && txOf(e) === t;
  }
  function hasDep(e, t, n3) {
    for (let o = e.C; o !== null; o = o === n3 ? null : o.G) if (t(o.S)) return 1;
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
  function createEffectNode(e, t, n3, o, E) {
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
      Je: n3,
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
    const n3 = creatorPass(context);
    if (context) linkChild(context, e);
    if (n3) e.he = n3.he + 1;
    wireExternalSourceHook?.(e);
    !t?.lazy && recompute(e, true);
    if (snapshotCaptureActive && !t?.lazy) {
      if (!(e.m & STATUS_PENDING) && !(e.l & CONFIG_NO_SNAPSHOT)) takeSnapshot(e, e.le);
    }
  }
  function signal(e, t) {
    const n3 = {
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
    if (t?.unobserved) ext(n3).Ye = t.unobserved;
    if (snapshotCaptureActive && !(n3.l & CONFIG_NO_SNAPSHOT)) takeSnapshot(n3, e);
    return n3;
  }
  function isEqual(e, t) {
    return e === t;
  }
  var verdict = null;
  function untrack(e, t) {
    const n3 = tracking;
    tracking = false;
    try {
      if (externalUntrackHook) return externalUntrackHook(e);
      return e();
    } finally {
      tracking = n3;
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
    const n3 = e.he;
    if (e._parent === t) e.R |= REACTIVE_OWNER_READS;
    else if (n3 >= t.he) liftOwned(t, t.he = n3 + 1);
  }
  function servesStaged(e, t, n3) {
    return passLane === null && e.m & n3.m & STATUS_UNINITIALIZED && t.ue !== NOT_PENDING && !(t.l & (CONFIG_HELD | CONFIG_STAGED_ERROR)) && !e.i && (e.R & REACTIVE_MISSED_WAKE || e.ue === NOT_PENDING && e.T?.$e !== clock && (!(e.m & STATUS_PENDING) || e.T?.se?.delete(n3.T.U.source)) && (ext(e).$e = clock, e.R |= REACTIVE_MISSED_WAKE));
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
      const n4 = e.ue === e.le && Object.is(e.ue, e.le);
      if (n4 || (observeFlightHook && t.l & CONFIG_VERDICT || laneStageHook && passLane?.folded) && stagedScreen(t, e)) {
        return e.le;
      }
      stagedRead(t);
      return e.ue;
    }
    let n3 = false;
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
              const n4 = resolveTx(t.l & CONFIG_HELD ? txOf(t) : flushTransaction), o2 = ext(e);
              if (o2.Dt !== n4) {
                o2.Dt = n4;
                recompute(e);
              }
            }
          }
          if (observeFlightHook && !t.i) t.R |= e.l & CONFIG_VERDICT & (e.m & STATUS_PENDING && (t.l & CONFIG_STAGED || t.m & STATUS_UNINITIALIZED) ? t.l : -1);
        }
      }
      if (e.l & CONFIG_HELD && !(e.l & CONFIG_OVERRIDE) && !(t.l & CONFIG_CHILDREN_FORBIDDEN)) {
        if (e.m & STATUS_UNINITIALIZED) joinPass(t, e);
        else n3 = frameRead(t, e);
      }
    }
    if (laneReadHook && e.l & CONFIG_OVERRIDE) {
      const n4 = laneReadHook(t, e);
      if (n4 !== NOT_PENDING) return n4;
    }
    if (snapshotCaptureActive && t && t.l & CONFIG_IN_SNAPSHOT_SCOPE) {
      const n4 = e.T?.De;
      if (n4 !== void 0 && !(e.m & STATUS_ERROR)) {
        const o2 = n4 === NO_SNAPSHOT ? void 0 : n4;
        const E2 = e.ue !== NOT_PENDING ? e.ue : e.le;
        if (E2 !== o2 && (context !== refOwner || tracking)) t.R |= REACTIVE_SNAPSHOT_STALE;
        return o2;
      }
    }
    if (laneStageHook && e.m & STATUS_PENDING && !n3 && !(e.l & CONFIG_OVERRIDE) && !(e.m & STATUS_UNINITIALIZED)) {
      if (t !== null && t.l & CONFIG_VERDICT && !(t.l & CONFIG_MOUNT_AHEAD && t.m & STATUS_UNINITIALIZED)) n3 = observeFlightHook(t, e);
      else if (passLane !== null && (!(t?.m & STATUS_UNINITIALIZED) || bornOfLaneRerun(t)))
        n3 = laneServedHook(t, e, true);
    }
    if (e.m & STATUS_PENDING && !n3) {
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
      if (!n3 && e.l & CONFIG_STAGED_ERROR) serve(e, t);
      throw e.T?.U;
    }
    if (n3 || !t) throwShown(e);
    const E = serve(e, n3 ? null : t);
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
    const n3 = t && unflushedStaged ? unflushedValue(e) : NOT_PENDING;
    if (n3 !== NOT_PENDING) {
      markLateLinker(t);
      return n3;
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
  function isSame(e, t, n3) {
    if (e.ye === isEqual) return t === n3;
    try {
      return e.ye && e.ye(t, n3);
    } catch (t2) {
      if (!(t2 instanceof NotReadyError)) return notifyStatus(e, STATUS_ERROR, t2), true;
    }
  }
  function setSignal(e, t) {
    if (writeHook !== null) writeHook(e);
    const n3 = e.ue === NOT_PENDING ? e.le : e.ue;
    if (typeof t === "function") t = t(n3);
    if (laneWriteHook && e.l & CONFIG_OVERRIDE) return laneWriteHook(e, t);
    if (e.l & CONFIG_HELD) joinFuture(txOf(e));
    const o = observeFlightHook ? e.ye !== isEqual : null;
    const E = !!(e.m & STATUS_UNINITIALIZED) || !!e.T?.Te || (o === false ? n3 !== t : !isSame(e, n3, t));
    if (!E) return t;
    if (snapshotCaptureActive) captureWriteSnapshot(e, n3);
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
    const n3 = e.l & CONFIG_HELD && !(e.R & REACTIVE_MANUAL_WRITE) && txOf(e) !== flushTransaction;
    if (n3 && typeof t === "function") {
      const n4 = t(e.le);
      t = () => n4;
    }
    if (e.m & STATUS_ERROR) {
      e.T.Te = e.T.U;
      notifyStatus(e, STATUS_NONE);
    }
    t = setSignal(e, t);
    e.l &= ~CONFIG_STAGED_ERROR;
    if (n3) {
      e.R = e.R & ~REACTIVE_CHECK | REACTIVE_DIRTY;
      insertIntoHeap(e, dirtyQueue);
      schedule();
    } else if (e.ue !== NOT_PENDING) e.R |= REACTIVE_MANUAL_WRITE;
    return t;
  }
  function runWithOwner(e, t, n3) {
    const o = context;
    const E = tracking;
    context = e;
    tracking = false;
    try {
      return n3 === void 0 ? t() : t(n3);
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
    const run3 = () => {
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
                  run3();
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
    u.Z = run3;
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
    const n3 = e.length > 1;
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
      lt: n3 && i?.keyed !== false ? [] : void 0,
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
    const n3 = t.ot;
    const r = t.it - 1;
    const o = [];
    const f = [];
    const h = [];
    let c = 256;
    let a = s;
    let l = s;
    while (a <= r && l <= i - 1) {
      const t2 = n3[a];
      const s2 = e[l];
      if (t2 === s2) {
        const t3 = a;
        do {
          l++;
        } while (++a <= r && l < i && n3[a] === e[l]);
        h.push(t3, l - a + t3, a - t3);
        continue;
      }
      let u = -1;
      let d = Math.min(32 - o.length, r - a, c);
      for (let t3 = 1; t3 <= d; t3++) {
        if (n3[a + t3] === s2) {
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
  function commitSmallMove(t, e, i, s, n3, r, o) {
    const f = t.ot;
    let h;
    let c;
    let a;
    if (r.length !== 0) {
      a = new Array(n3.length);
      for (c = 0; c < r.length; c++) {
        let t2 = -1;
        for (h = 0; h < n3.length; h++) {
          if (!a[h] && f[n3[h]] === e[r[c]]) {
            t2 = h;
            break;
          }
        }
        if (t2 === -1) return false;
        a[t2] = true;
        r[c] = r[c] << 6 | t2;
      }
    }
    for (h = 0; h < n3.length; h++) {
      const t2 = f[n3[h]];
      if (t2 === void 0) return false;
      for (c = s - 1; (c = f.indexOf(t2, c + 1)) !== -1; ) if (!n3.includes(c)) return false;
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
      const e2 = n3[r[c] & 63];
      d[t2] = l[e2];
      w[t2] = u[e2];
    }
    t.ht = d;
    t.ln = w;
    t.it = i;
    t.ot = e;
    for (h = 0; h < n3.length; h++) {
      if (a === void 0 || !a[h]) u[n3[h]].dispose();
    }
    return true;
  }
  function stageRemoval(t, e, i, s, n3, r, o, f, h) {
    const c = t.Xe;
    const a = t.ot;
    const l = t.ln;
    const u = [];
    let d = i;
    for (let w = i; w <= n3; d++, w++) {
      const n4 = c ? c(e[w]) : e[w];
      while (d <= s && (c ? c(a[d]) : a[d]) !== n4) u.push(l[d++]);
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
  function commitWindow(t, e, i, s, n3, r, o, f, h) {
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
      for (w = u - 1, p = i - 1; w > n3; w--, p--) {
        c[p] = c[w];
        if (a) a[p] = a[w];
        if (l) l[p] = l[w];
      }
    } else if (d < 0) {
      for (w = n3 + 1, p = r + 1; w < u; w++, p++) {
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
    let s, n3, r, o, f, h = this.ct ? this.ut ? () => {
      o[r] = signal(i[n3], pureOptions);
      return this.ft(accessor(o[r]), n3);
    } : () => {
      o[r] = signal(i[n3], pureOptions);
      f && (f[r] = signal(n3, pureOptions));
      return this.ft(accessor(o[r]), f ? accessor(f[r]) : void 0);
    } : this.lt ? () => {
      const t2 = i[n3];
      f[r] = signal(n3, pureOptions);
      return this.ft(t2, accessor(f[r]));
    } : () => {
      const t2 = i[n3];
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
        for (n3 = 0; n3 < e; n3++) {
          r = n3;
          t2[n3] = runWithOwner(c[n3] = createOwner(), h);
        }
      } catch (t3) {
        for (s = 0; s <= n3; s++) c[s] && disposeChildren(c[s], true);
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
        const n4 = i[s2];
        const r2 = Math.min(c, s2 + 32);
        let o2 = Math.max(t2, s2 - 32);
        while (o2 <= r2 && this.ot[o2] !== n4) o2++;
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
        for (n3 = a; n3 >= t2; n3--) {
          l = i[n3];
          u = this.Xe ? this.Xe(l) : l;
          s = d.get(u);
          w[n3 - t2] = s === void 0 ? -1 : s;
          d.set(u, n3);
        }
        for (s = t2; s <= c; s++) {
          l = this.ot[s];
          u = this.Xe ? this.Xe(l) : l;
          n3 = d.get(u);
          if (n3 !== void 0 && n3 !== -1) {
            A[n3] = this.ht[s];
            R[n3 - t2] = this.ln[s];
            o && (o[n3 - t2] = this.ct[s]);
            f && (f[n3 - t2] = this.lt[s]);
            n3 = w[n3 - t2];
            d.set(u, n3);
          } else {
            (p ??= []).push(this.ln[s]);
          }
        }
        try {
          for (n3 = t2; n3 <= a; n3++) {
            if (R[n3 - t2] !== void 0) continue;
            (m ??= []).push(R[n3 - t2] = createOwner());
            if (false) ;
            r = n3 - t2;
            A[n3] = runWithOwner(R[n3 - t2], h);
          }
        } catch (t3) {
          if (m) for (s = 0; s < m.length; s++) disposeChildren(m[s], true);
          throw t3;
        }
      }
      for (s = 0; s < t2; s++) A[s] = this.ht[s];
      for (n3 = a + 1; n3 < e; n3++) A[n3] = this.ht[n3 - _];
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
    for (let n3 = 0; n3 < r.length; n3++) {
      try {
        let o2 = r[n3];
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
    let shown6;
    return createMemo(() => {
      const c = condition(), run3 = shown6 = {};
      if (c) {
        const child = props.children;
        const fn = typeof child === "function" && child.length > 0;
        return fn ? keyed ? untrack(() => child(c), IS_DEV) : untrack(() => child(() => {
          verdict && shown6 === run3 || condition() || narrowedError("Show");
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
    const insert2 = (n3, ref3) => {
      mv && n3.isConnected ? parentNode.moveBefore(n3, ref3) : parentNode.insertBefore(n3, ref3);
      if (marker || n3[$$SLOT]) n3[$$SLOT] = slot;
    };
    if (!aEnd) {
      for (const n3 of b) insert2(n3, marker);
      return;
    }
    const isLive = (n3) => n3 && n3.parentNode === parentNode && (!(n3 = n3[$$SLOT]) || n3 === slot);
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
  var $$EVENT_TUPLE = /* @__PURE__ */ Symbol();
  var hasOwn = Object.prototype.hasOwnProperty;
  var INNER_OWNED = {};
  var delegatedEvents = /* @__PURE__ */ new Set();
  var delegatedContainers = /* @__PURE__ */ new Map();
  function render(code, element2, init, options = {}) {
    let disposer;
    registerDelegatedRoot(element2);
    try {
      createRoot2((dispose2) => {
        disposer = dispose2;
        if (options.onError) getOwner()[ROOT_ERROR_HOOK] = options.onError;
        const tree2 = code();
        if (element2 === document) effect2(() => flatten(tree2), () => {
        });
        else insert(element2, () => tree2, element2.firstChild ? null : void 0, init, {
          ...options.insertOptions,
          schedule: true
        });
      }, {
        id: options.renderId
      });
      flush();
    } catch (err) {
      if (disposer) disposer();
      unregisterDelegatedRoot(element2);
      throw err;
    } finally {
    }
    return () => {
      disposer();
      unregisterDelegatedRoot(element2);
      element2.textContent = "";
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
    const count3 = state.owners.get(owner);
    if (count3 > 1) state.owners.set(owner, count3 - 1);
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
      const key4 = prevKeys[i];
      if (!key4 || key4 === "undefined" || hasOwn.call(value, key4)) continue;
      node.classList.remove(key4);
    }
    for (i = 0, len = classKeys.length; i < len; i++) {
      const key4 = classKeys[i], classValue = !!value[key4];
      if (!key4 || key4 === "undefined" || applied[key4] === classValue || !classValue) continue;
      node.classList.add(key4);
    }
    node._$classes = value;
  }
  function addEvent(node, name, handler, delegate) {
    if (delegate) {
      const key4 = EVENT_KEY + name;
      let data;
      if (Array.isArray(handler)) {
        data = handler[1];
        node[key4] = handler[0];
      } else node[key4] = handler;
      node[`${key4}Data`] = data;
      return;
    }
    if (Array.isArray(handler)) {
      const handlerFn = handler[0];
      const listener = (e) => handlerFn.call(node, handler[1], e);
      listener[$$EVENT_TUPLE] = handler;
      node.addEventListener(name, listener);
      return listener;
    }
    node.addEventListener(name, handler, typeof handler !== "function" && handler);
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
    let v, s;
    for (s in applied) {
      if (!hasOwn.call(value, s) || value[s] == null) {
        nodeStyle.removeProperty(s);
        delete applied[s];
      }
    }
    for (s in value) {
      if (!hasOwn.call(value, s)) continue;
      v = value[s];
      if (v != null && v !== applied[s]) {
        nodeStyle.setProperty(s, v);
        applied[s] = v;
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
  function setStyleProperty(node, name, value) {
    if (isHydrating(node)) return;
    value != null ? node.style.setProperty(name, value) : node.style.removeProperty(name);
  }
  function applyRef(r, element2) {
    Array.isArray(r) ? r.flat(Infinity).forEach((f) => f && f(element2)) : r(element2);
  }
  function ref(fn, element2) {
    const resolved = untrack(fn);
    if (resolved === void 0) return;
    runRefCallback(() => applyRef(resolved, element2));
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
        const again5 = ran;
        ran = true;
        if (typeof value !== "function") return value;
        const innerOptions = again5 && !(options && options.schedule) ? {
          ...options,
          schedule: true
        } : options;
        effect2(() => (hydrationRt !== null && (current = hydrationRt.reclaimRegion(current, parent, marker)), normalize(value, current, multi)), (inner) => {
          current = insertExpression(parent, inner, current, marker);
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
        const key4 = keys2[i];
        if (!classList[key4]) continue;
        const classNames = key4.trim().split(/\s+/);
        for (let j = 0, nameLen = classNames.length; j < nameLen; j++) classNames[j] && (result[classNames[j]] = true);
      }
      return result;
    }
    return classList;
  }
  function flattenClassList(list5, result) {
    for (let i = 0, len = list5.length; i < len; i++) {
      const item = list5[i];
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
    const key4 = EVENT_KEY + e.type;
    const define = (name, value) => Object.defineProperty(e, name, {
      configurable: true,
      value
    });
    const handleNode = () => {
      const handler = node[key4];
      if (handler && !node.disabled) {
        define("currentTarget", node);
        const data = node[`${key4}Data`];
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
    let kept5;
    current.forEach((n3, k) => {
      const at6 = items2.indexOf(current[k - 1]) + 1;
      if (items2.includes(n3)) n3._$u = 0;
      else if (n3._$u && n3.data != "" + items2[at6]) {
        items2.splice(at6, 0, n3);
        kept5 = items2;
      }
    });
    return kept5 || value;
  }
  function insertExpression(parent, value, current, marker) {
    if (hydrationRt !== null && isHydrating(parent)) {
      if (value && value !== current) {
        const arr = Array.isArray(value);
        for (const n3 of arr ? value : [value]) {
          if (n3 && n3.nodeType) {
            if (!isHydrating(n3)) return current;
          } else if (arr && (typeof n3 === "string" || typeof n3 === "number")) {
            return current;
          }
        }
        if (arr && Array.isArray(current) && value.every((n3) => current.includes(n3))) {
          current.forEach((n3) => value.includes(n3) || (n3._$u = 1));
          return current;
        }
      }
      return value;
    }
    if (value === current) return value;
    if (hydrationRt !== null && sharedConfig2.hydrating && value && value.length !== 0) {
      const tracked = [].concat(current ?? []);
      const items2 = [].concat(value);
      if (items2.every((n3) => (n3 === tracked[0] && tracked.shift(), n3?.parentNode === parent)) && !tracked.length) return value;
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
            const last3 = prev._$d;
            if (last3 !== item && (last3 !== void 0 || prev.data !== "" + item)) prev.data = prev._$d = item;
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
    const first5 = parent.firstChild;
    return first5 !== null && first5.nodeType === 3 && parent.lastChild === first5;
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
      const first5 = parent.firstChild;
      if (first5 && first5.nodeType === 3) first5.remove();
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

  // src/shared/format.ts
  var clock2 = (at6) => new Date(at6).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

  // src/chart/axis.ts
  var nice = (raw) => {
    const p = 10 ** Math.floor(Math.log10(raw));
    return ([1, 2, 5, 10].find((m) => m * p >= raw * 0.999999) ?? 10) * p;
  };
  function said(v, step2) {
    const a = Math.abs(v), exact2 = -Math.floor(Math.log10(step2) + 1e-9);
    if (a < step2 * 1e-6) return "0";
    const digits = (n3) => Math.min(12, Math.max(0, n3));
    if (a >= 1e6 || a < 1e-4) return v.toExponential(digits(Math.floor(Math.log10(a) + 1e-9) + exact2)).replace("e+", "e").replace("-", "−");
    return v.toFixed(digits(exact2)).replace("-", "−");
  }
  function numbers(lo, hi, px, fits2) {
    for (let step2 = nice((hi - lo) / Math.max(2, Math.min(8, px / 45))); ; step2 = nice(step2 * 1.5)) {
      const first5 = Math.ceil(lo / step2 - 1e-9), n3 = Math.max(0, Math.floor((hi - first5 * step2) / step2 + 1e-9) + 1);
      const ticks2 = Array.from({ length: Math.min(n3, 50) }, (_, i) => ({ v: (first5 + i) * step2, label: said((first5 + i) * step2, step2) }));
      if (fits2(ticks2)) return ticks2;
    }
  }
  var MIN = 6e4;
  var HOUR = 60 * MIN;
  var DAY = 24 * HOUR;
  var MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
  var SHORT = [1e3, 5e3, 15e3, 3e4, MIN, 5 * MIN, 15 * MIN, 30 * MIN, HOUR, 3 * HOUR, 6 * HOUR, 12 * HOUR, DAY, 2 * DAY, 7 * DAY, 14 * DAY];
  var MONTHLY = [1, 3, 6, 12, 24, 60, 120, 240, 600, 1200, 6e3, 12e3, 24e3];
  var MONDAY = 4 * DAY;
  var two = (n3) => String(n3).padStart(2, "0");
  function when(t, step2, last3) {
    const d = new Date(t), before4 = last3 === void 0 ? void 0 : new Date(last3), year = d.getUTCFullYear(), newYear = before4?.getUTCFullYear() !== year;
    if (step2 >= 360 * DAY) return String(year);
    if (step2 >= 28 * DAY) return MONTHS[d.getUTCMonth()] + (newYear ? ` ${year}` : "");
    const date = `${MONTHS[d.getUTCMonth()]} ${d.getUTCDate()}${newYear ? ` ${year}` : ""}`;
    if (step2 >= DAY) return date;
    const clock3 = `${two(d.getUTCHours())}:${two(d.getUTCMinutes())}${step2 < MIN ? `:${two(d.getUTCSeconds())}` : ""}`;
    return before4 && Math.floor(t / DAY) === Math.floor(before4.getTime() / DAY) ? clock3 : `${date} ${clock3}`;
  }
  function times(lo, hi, fits2) {
    const label2 = (at6, step2) => at6.map((v, i) => ({ v, label: when(v, step2, at6[i - 1]) }));
    for (const step2 of SHORT.filter((s) => (hi - lo) / s <= 12)) {
      const at6 = [], shift = step2 >= 7 * DAY ? MONDAY : 0;
      for (let t = Math.ceil((lo - shift) / step2) * step2 + shift; t <= hi; t += step2) at6.push(t);
      const ticks2 = label2(at6, step2);
      if (fits2(ticks2) && ticks2.length) return ticks2;
    }
    for (const months of MONTHLY.filter((m) => (hi - lo) / (m * 30 * DAY) <= 12)) {
      const at6 = [], first5 = new Date(lo), from4 = first5.getUTCFullYear() * 12 + first5.getUTCMonth();
      for (let m = Math.floor(from4 / months) * months; ; m += months) {
        const t = Date.UTC(Math.floor(m / 12), m % 12, 1);
        if (t > hi) break;
        if (t >= lo) at6.push(t);
      }
      const ticks2 = label2(at6, months * 30 * DAY);
      if (fits2(ticks2)) return ticks2;
    }
    return [];
  }
  function axis(kind, lo, hi, px, wide4) {
    if (!(hi > lo)) {
      const m = kind === "time" ? DAY : Math.abs(lo) * 0.05 || 0.5;
      [lo, hi] = [lo - m, hi + m];
    }
    const at6 = (v) => (v - lo) / (hi - lo) * px;
    const fits2 = (ticks2) => ticks2.every((t, i) => {
      const before4 = ticks2[i - 1];
      return !before4 || at6(t.v) - at6(before4.v) >= (wide4(t.label) + wide4(before4.label)) / 2;
    });
    return { at: at6, from: (p) => lo + p / px * (hi - lo), ticks: kind === "time" ? times(lo, hi, fits2) : numbers(lo, hi, px, fits2) };
  }

  // src/app/filtering.ts
  var isEnds = (r) => Array.isArray(r) && r.length === 2 && r.every((d) => typeof d === "string");
  var isOne = (w) => Array.isArray(w) && w.length === 3 && typeof w[0] === "string" && typeof w[1] === "string";
  var on = (where2, name) => where2.filter(isOne).filter((w) => w[0] === name);
  var text = (v) => typeof v === "string" ? v : JSON.stringify(v);
  var filtered = (where2) => [...new Set(where2.filter(isOne).map((w) => w[0]))];
  function put(where2, name, next2) {
    const at6 = where2.findIndex((w) => isOne(w) && w[0] === name), rest = where2.filter((w) => !isOne(w) || w[0] !== name);
    return at6 < 0 ? [...rest, ...next2] : [...rest.slice(0, at6), ...next2, ...rest.slice(at6)];
  }
  var ofWords = (name, names5) => names5.length ? [[name, "in", names5]] : [];
  var ofEnds = (name, [from4, to], number) => {
    const v = (x) => number ? Number(x) : x;
    return [...from4 ? [[name, ">=", v(from4)]] : [], ...to ? [[name, "<=", v(to)]] : []];
  };
  function kept(where2, name, values) {
    const mine2 = on(where2, name);
    if (!mine2.length) return null;
    if (mine2.every(([, op]) => op === "in" || op === "=")) {
      const sets = mine2.map(([, , v]) => Array.isArray(v) ? v.map(text) : [text(v)]);
      return (sets[0] ?? []).filter((v) => sets.every((s) => s.includes(v)));
    }
    return values.filter((v) => mine2.every(([, op, x]) => {
      const xs = Array.isArray(x) ? x.map(text) : [text(x)], one3 = xs[0] ?? "";
      return op === "!=" ? v !== one3 : op === "<" ? v < one3 : op === "<=" ? v <= one3 : op === ">" ? v > one3 : op === ">=" ? v >= one3 : xs.includes(v);
    }));
  }
  function endsOf(where2, name, high5 = "") {
    const mine2 = on(where2, name), several = spansOf(where2, name), last3 = lastOf(where2, name);
    if (several) return [several[0]?.[0] ?? "", several.at(-1)?.[1] ?? ""];
    if (last3) return [Number.isNaN(at(high5)) ? "" : dayOf(at(high5) - (last3 - 1) * DAY2), ""];
    const end2 = (ops) => {
      const w = mine2.find(([, op]) => ops.split(" ").includes(op));
      return w ? text(Array.isArray(w[2]) ? w[2][0] : w[2]) : "";
    };
    return mine2.length ? [end2(">= > = in"), end2("<= < = in")] : null;
  }
  var DAY2 = 864e5;
  var at = (day3) => Date.parse(day3.slice(0, 10));
  var dayOf = (t) => new Date(t).toISOString().slice(0, 10);
  var since = (v) => v.length > 10 ? Date.parse(v.slice(0, 23).replace(" ", "T") + "Z") : at(v);
  var until2 = (v) => v.length > 10 ? since(v) + 1 : at(v) + DAY2;
  var clocked = (k) => (k?.starts[0]?.length ?? 0) > 10;
  var touches = (k, i, [from4, to]) => (!to || since(k.starts[i] ?? "") < until2(to)) && (!from4 || until2(k.ends[i] ?? "") > since(from4));
  var spansOf = (where2, name) => {
    const [one3, more2] = on(where2, name);
    return one3?.[1] === "within" && !more2 && Array.isArray(one3[2]) ? one3[2].filter(isEnds) : null;
  };
  var lastOf = (where2, name) => {
    const [one3, more2] = on(where2, name);
    return one3?.[1] === "last" && !more2 ? Number(one3[2]) : 0;
  };
  var stretches = (where2, name, high5 = "") => {
    const ends2 = endsOf(where2, name, high5);
    return spansOf(where2, name) ?? (ends2 ? [ends2] : []);
  };
  function toggled(name, had, [from4, to], low, high5) {
    const first5 = at(low), newest = at(high5), a = at(from4), b = at(to), bar = [a, b], all3 = had.map(([f, t]) => [f ? at(f) : first5, t ? at(t) : newest]);
    const cut3 = all3.some(([f, t]) => f <= Math.max(a, first5) && t >= Math.min(b, newest)), now6 = [];
    for (const [f, t] of cut3 ? all3.flatMap(([f2, t2]) => [[f2, Math.min(t2, a - DAY2)], [Math.max(f2, b + DAY2), t2]]) : [...all3, bar].sort((m, n3) => m[0] - n3[0])) {
      const on2 = now6.at(-1);
      if (f > t) continue;
      if (on2 && f <= on2[1] + DAY2) on2[1] = Math.max(on2[1], t);
      else now6.push([f, t]);
    }
    const [one3] = now6;
    return !one3 ? [] : now6.length > 1 ? [[name, "within", now6.map(([f, t]) => [dayOf(f), dayOf(t)])]] : ofEnds(name, [one3[0] <= first5 ? "" : dayOf(one3[0]), one3[1] >= newest ? "" : dayOf(one3[1])], false);
  }
  function days([from4, to], year = "") {
    const one3 = (d) => Number.isNaN(at(d)) ? d : when(at(d), DAY2, d.slice(0, 4) === year ? at(d) : void 0) + (d.length > 10 ? ` ${d.slice(11, 16)}` : "");
    return from4 === to ? one3(from4) : !from4 ? `up to ${one3(to)}` : !to ? `from ${one3(from4)}` : `${one3(from4)} to ${one3(to)}`;
  }
  var figure = (v) => {
    const n3 = Number(v);
    return Number.isFinite(n3) && Math.abs(n3) < 1e15 ? n3.toLocaleString("en", { maximumSignificantDigits: 15 }).replace("-", "−") : v;
  };
  var lastSaid = (n3) => `last ${n3.toLocaleString("en")} day${n3 === 1 ? "" : "s"}`;
  function told(where2, c, name) {
    const mine2 = on(where2, name), ends2 = endsOf(where2, name);
    if (!ends2) return name;
    const several = spansOf(where2, name), last3 = lastOf(where2, name), year = c?.high.slice(0, 4);
    if (last3) return `${name} ${lastSaid(last3)}`;
    if (several) return several.length > 2 ? `${name}: ${several.length} date ranges` : `${name} ${several.map((one3) => days(one3, year)).join(", ")}`;
    const plain4 = mine2.every(([, op]) => op === ">=" || op === "<="), names5 = mine2.every(([, op]) => op === "in" || op === "=") ? kept(where2, name, []) ?? [] : null;
    if (names5) return names5.length > 3 ? `${name}: ${names5.length.toLocaleString("en")} values` : `${name} ${names5.map((v) => v || "(empty)").join(", ")}`;
    if (!plain4) return mine2.map(([, op, v]) => `${name} ${op} ${Array.isArray(v) ? v.map(text).join(", ") : text(v)}`).join(", ");
    if (c?.kind === "time") return `${name} ${days(ends2, c.high.slice(0, 4))}`;
    const [from4, to] = ends2.map((v) => v && figure(v));
    return `${name} ${!from4 ? `up to ${to}` : !to ? `from ${from4}` : `${from4} to ${to}`}`;
  }
  function spots(k, ends2) {
    const share = (v, end2) => {
      if (!v) return end2;
      if ("starts" in k) {
        const n3 = k.starts.length, t = end2 ? until2(v) : since(v), i = k.starts.findLastIndex((d) => since(d) <= t), from4 = since(k.starts[i] ?? "");
        return i < 0 ? 0 : (i + Math.min(1, (t - from4) / (until2(k.ends[i] ?? "") - from4))) / n3;
      }
      const lo = k.edges[0] ?? 0, hi = k.edges.at(-1) ?? 1;
      return Math.min(1, Math.max(0, (Number(v) + (end2 && k.whole ? 1 : 0) - lo) / (hi - lo)));
    };
    return [share(ends2?.[0] ?? "", 0), share(ends2?.[1] ?? "", 1)];
  }
  var fine = (k) => {
    const step2 = (k.edges[1] ?? 1) - (k.edges[0] ?? 0);
    return k.whole ? 0 : Math.min(12, Math.max(0, 1 - Math.floor(Math.log10(step2) + 1e-9)));
  };
  function valueAt(k, share, end2) {
    if ("starts" in k) {
      const n3 = k.starts.length, i = Math.round(share * n3);
      return end2 ? i >= n3 ? "" : k.ends[Math.max(0, i - 1)] ?? "" : i <= 0 ? "" : k.starts[Math.min(n3 - 1, i)] ?? "";
    }
    const lo = k.edges[0] ?? 0, hi = k.edges.at(-1) ?? 1, v = lo + share * (hi - lo) - (end2 && k.whole ? 1 : 0);
    return end2 ? v >= Number(k.high) ? "" : v.toFixed(fine(k)) : v <= Number(k.low) ? "" : v.toFixed(fine(k));
  }
  function nudged(k, ends2, end2, by) {
    const n3 = "starts" in k ? k.starts.length : 2 * (k.edges.length - 1), from4 = spots(k, ends2)[end2] * n3;
    return valueAt(k, Math.min(1, Math.max(0, (by > 0 ? Math.floor(from4 + 1e-6) + 1 : Math.ceil(from4 - 1e-6) - 1) / n3)), end2);
  }
  var inOrder = ([from4, to], number) => !from4 || !to || (number ? Number(from4) <= Number(to) : from4 <= to);
  function typed(k, v, end2) {
    if ("starts" in k) return !v.trim() ? "" : /^\d{4}-\d\d-\d\d$/.test(v.trim()) && !Number.isNaN(at(v.trim())) ? v.trim() : void 0;
    const s = v.trim().replace(/\u2212/g, "-").replace(/,(?=\d{3}(\D|$))/g, "").replace(",", ".");
    if (!s) return "";
    const n3 = Number(s);
    return !Number.isFinite(n3) ? void 0 : end2 ? n3 >= Number(k.high) ? "" : String(n3) : n3 <= Number(k.low) ? "" : String(n3);
  }
  var axisText = (k, v) => said(Number(v), 10 ** -fine(k));

  // src/app/listed.ts
  var valuesOf = (text3) => [...new Set(text3.split(/[\r\n\t,;]+/).map((x) => x.trim()).filter(Boolean))];
  function pasted(e) {
    const list5 = valuesOf(e.clipboardData?.getData("text") ?? "");
    if (list5.length < 2) return [];
    e.preventDefault();
    return list5;
  }

  // src/app/asking.ts
  var noFilter = (table, c) => ({ table, as: c.as, name: c.name, kind: c.kind, not: false, values: [], from: "", to: "", last: "" });
  var lastOf2 = (f) => /^\d{1,4}$/.test(f.last.trim()) ? Number(f.last) : 0;
  var filters = (f) => f.kind === "category" ? f.values.length > 0 : Boolean(f.from.trim() || f.to.trim() || lastOf2(f));
  function picksOf(all3) {
    const out = {};
    for (const f of all3.filter(filters)) (out[f.table] ??= []).push(...f.kind === "category" ? [[f.as, f.not ? "not in" : "in", f.values]] : lastOf2(f) ? [[f.as, ">=", `today-${lastOf2(f) - 1}d`]] : [...f.from.trim() ? [[f.as, ">=", f.from.trim()]] : [], ...f.to.trim() ? [[f.as, "<=", f.to.trim()]] : []]);
    return out;
  }
  var some = (list5) => {
    const [first5 = "", ...more2] = list5.map((v) => v || "(empty)");
    return more2.length > 1 ? `${first5} and ${more2.length.toLocaleString("en")} more` : [first5, ...more2].join(", ");
  };
  function words(f) {
    if (!filters(f)) return "";
    if (f.kind === "category") return (f.not ? "not " : "") + some(f.values);
    const n3 = lastOf2(f), [from4, to] = [f.from.trim(), f.to.trim()];
    if (n3) return `last ${n3} ${n3 === 1 ? "day" : "days"}`;
    return f.kind === "time" ? days([from4, to], String((/* @__PURE__ */ new Date()).getFullYear())) : !from4 ? `up to ${figure(to)}` : !to ? `from ${figure(from4)}` : `${figure(from4)} to ${figure(to)}`;
  }
  var keyOf = (table, as) => `${table}/${as}`;
  function added(all3, whole) {
    return all3.filter(filters).map((f, i) => {
      const c = `${whole ? "" : "q."}${f.name}`, chip = { text: `${f.name}: ${words(f)}`, key: keyOf(f.table, f.as) }, start2 = whole ? "" : i ? "  AND " : ") q WHERE ";
      if (whole) return [{ text: "then mentat keeps " }, chip];
      if (f.kind === "category") return [{ text: `${start2}${c} ${f.not ? "NOT IN" : "IN"} (` }, chip, { text: ")" }];
      return [{ text: `${start2}${c} ${f.to.trim() && !lastOf2(f) ? f.from.trim() ? "BETWEEN" : "<=" : ">="} ` }, chip];
    });
  }
  function pieces(line, says4) {
    return line.split(/(\{[a-z][a-z0-9_]*\})/).filter(Boolean).map((text3) => {
      const name = text3.startsWith("{") ? text3.slice(1, -1) : "", said3 = name && says4(name);
      return said3 ? { text: said3, key: name } : { text: text3 };
    });
  }
  function changed(all3, next2) {
    const same3 = (f) => f.table === next2.table && f.as === next2.as;
    return all3.some(same3) ? all3.map((f) => same3(f) ? next2 : f) : [...all3, next2];
  }
  var plain = (f) => f.kind === "category" && !f.not && f.values.every((v) => valuesOf(v).join() === v && v !== "");

  // src/app/Dialogs.tsx
  var Dialogs_exports = {};
  __export(Dialogs_exports, {
    aside: () => aside2,
    askText: () => askText,
    confirm: () => confirm,
    mountDialogs: () => mountDialogs,
    notice: () => notice,
    pick: () => pick2,
    pickFolder: () => pickFolder,
    show: () => show
  });

  // src/app/dialogBoxes.tsx
  var dialogBoxes_exports = {};
  __export(dialogBoxes_exports, {
    AskBox: () => AskBox,
    ConfirmBox: () => ConfirmBox,
    FolderBox: () => FolderBox,
    PickBox: () => PickBox
  });

  // src/shared/chat/icons.tsx
  var _tmpl$ = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-linecap=round stroke-linejoin=round><path>`);
  var PROMPT = "M3 4.5 6.5 8 3 11.5M8.5 11.5H13";
  var COG = "M6.8 3.4L7 1.8L9 1.8L9.2 3.4L10.4 4L11.7 2.9L13.1 4.3L12 5.6L12.6 6.8L14.2 7L14.2 9L12.6 9.2L12 10.4L13.1 11.7L11.7 13.1L10.4 12L9.2 12.6L9 14.2L7 14.2L6.8 12.6L5.6 12L4.3 13.1L2.9 11.7L4 10.4L3.4 9.2L1.8 9L1.8 7L3.4 6.8L4 5.6L2.9 4.3L4.3 2.9L5.6 4zM10 8a2 2 0 1 1-4 0 2 2 0 0 1 4 0z";
  var ENTER = "M12.6 4v2.6a2 2 0 0 1-2 2H4M6.4 6C5.8 7.4 5 8.2 3.6 8.6 5 9 5.8 9.8 6.4 11.2";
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

  // src/shared/Keycap.tsx
  var _tmpl$2 = /* @__PURE__ */ template(`<kbd class=keys aria-hidden=true>`);
  var _tmpl$22 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.8 stroke-linecap=round stroke-linejoin=round>`);
  var _tmpl$3 = /* @__PURE__ */ template(`<span>`);
  var MAC = navigator.platform.startsWith("Mac");
  var CHORD = MAC ? "Cmd Enter" : "Ctrl Enter";
  var CHORD_NAME = MAC ? "Meta+Enter" : "Control+Enter";
  var isChord = (e) => e.key === "Enter" && !e.shiftKey && !e.altKey && !e.isComposing && (MAC ? e.metaKey && !e.ctrlKey : e.ctrlKey && !e.metaKey);
  var DRAWN = {
    Enter: `<path d="${ENTER}"/>`,
    Shift: '<path d="M8 3 3.4 8h2.4v4.4h4.4V8h2.4z"/>'
  };
  var Keycap = (p) => (() => {
    var _el$ = _tmpl$2();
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
          var _el$3 = _tmpl$3();
          insert(_el$3, k);
          return _el$3;
        })();
      })
    }));
    return _el$;
  })();

  // src/app/dialogIcons.tsx
  var dialogIcons_exports = {};
  __export(dialogIcons_exports, {
    Icon: () => Icon2
  });

  // src/settings/icons.tsx
  var _tmpl$4 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linecap=round stroke-linejoin=round aria-hidden=true>`);
  var FOLDER = '<path d="M2 4.5V12.5a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1H8L6.5 3H3a1 1 0 0 0-1 1.5z"/>';
  var SPARKLES = ["M6.5 3.7c.5 3.2 1.6 4.3 4.8 4.8-3.2.5-4.3 1.6-4.8 4.8-.5-3.2-1.6-4.3-4.8-4.8 3.2-.5 4.3-1.6 4.8-4.8z", "M12.5 1.8v3.4M10.8 3.5h3.4"];
  var P = {
    agent: '<path d="M8 1.5v2M8 12.5v2M1.5 8h2M12.5 8h2"/><rect x="4" y="4" width="8" height="8" rx="2"/>',
    project: FOLDER,
    security: '<path d="M8 1.8 13 3.8v4c0 3-2.2 5.2-5 6.4-2.8-1.2-5-3.4-5-6.4v-4z"/>',
    models: '<path d="M8 1.9 13.2 4.9v6.2L8 14.1 2.8 11.1V4.9z"/><path d="M8 5.2 10.4 8 8 10.8 5.6 8z" fill="currentColor" stroke="none"/>',
    build: '<rect x="2" y="3" width="12" height="10" rx="1.5"/><path d="M2 6h12"/>',
    list: '<path d="M5.5 4h8M5.5 8h8M5.5 12h8"/><path d="M2.5 4h.5M2.5 8h.5M2.5 12h.5"/>',
    folder: FOLDER + '<path d="M8 7.5v4M6 9.5h4"/>',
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
    workspace: FOLDER,
    // the positions of a sliding switch
    reject: '<circle cx="8" cy="8" r="5.6"/><path d="M4.2 11.8 11.8 4.2"/>',
    ask: '<path d="M5.3 6a2.75 2.75 0 1 1 4.3 2.25c-1 .7-1.6 1.15-1.6 2.15M8 13v.01"/>',
    allow: '<path d="M3.2 8.6 6.4 11.7 12.8 4.8"/>',
    dark: '<path d="M13.4 9.6A5.7 5.7 0 1 1 6.4 2.6a4.6 4.6 0 0 0 7 7z"/>',
    light: '<circle cx="8" cy="8" r="2.7"/><path d="M8 1.8v1.4M8 12.8v1.4M1.8 8h1.4M12.8 8h1.4M3.6 3.6l1 1M11.4 11.4l1 1M3.6 12.4l1-1M11.4 4.6l1-1"/>',
    computer: '<rect x="2" y="3" width="12" height="8" rx="1"/><path d="M6 13.6h4M8 11v2.6"/>'
  };
  var Icon = (p) => (() => {
    var _el$ = _tmpl$4();
    effect2(() => P[p.name] || "", (_v$) => {
      _el$.innerHTML = _v$;
    });
    return _el$;
  })();

  // src/app/dialogIcons.tsx
  var _tmpl$5 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linecap=round stroke-linejoin=round aria-hidden=true>`);
  var EYE = '<path d="M1.6 8S4 3.6 8 3.6 14.4 8 14.4 8 12 12.4 8 12.4 1.6 8 1.6 8z"/><circle cx="8" cy="8" r="2"/>';
  var PIN = '<path d="M5.8 2.5h4.4M6.4 2.5v4L4.2 9.2v.6h7.6v-.6L9.6 6.5v-4M8 9.8v3.9"/>';
  var P2 = {
    add: '<path d="M8 3v10M3 8h10"/>',
    close: '<path d="M4 4l8 8M12 4l-8 8"/>',
    search: '<circle cx="7" cy="7" r="4.4"/><path d="m10.3 10.3 3.2 3.2"/>',
    history: '<circle cx="8" cy="8" r="5.7"/><path d="M8 4.8V8l2.2 1.6"/>',
    ghost: '<path d="M3 13.5V7.8a5 5 0 0 1 10 0v5.7c-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0z"/><path d="M6.2 7.6v.4M9.8 7.6v.4"/>',
    stats: '<path d="M1.8 8.5h2.7L6.4 3.4l3 9.2 1.8-4.1h3"/>',
    log: '<path d="M3.5 2.5h9v11h-9z"/><path d="M6 5.5h4M6 8h4M6 10.5h2.5"/>',
    engine: '<rect x="2.5" y="3" width="11" height="4.3" rx="1.2"/><rect x="2.5" y="8.7" width="11" height="4.3" rx="1.2"/><path d="M5 5.2h.01M5 10.9h.01"/>',
    settings: `<path d="${COG}"/>`,
    flask: '<path d="M6 2.3v4L3 12.1a1.2 1.2 0 0 0 1.1 1.7h7.8a1.2 1.2 0 0 0 1.1-1.7L10 6.3v-4M5 2.3h6"/>',
    file: '<path d="M4 2h5l3 3v9H4zM9 2v3h3"/>',
    project: '<path d="M2 3.5h4.5L8 5h6v7.5H2z"/>',
    terminal: '<rect x="2" y="3" width="12" height="10" rx="1.6"/><path d="M4.8 6.2 6.6 8 4.8 9.8M8.2 10h3"/>',
    prompt: `<path d="${PROMPT}"/>`,
    chart: '<path d="M2.5 13.5h11M4.5 11V7.5M8 11V3.5M11.5 11V6"/>',
    copy: '<path d="M5.8 5.8h7.4v7.4H5.8zM10.2 5.8V2.8H2.8v7.4h3"/>',
    starts: '<path d="M2.5 5h11M2.5 8h6M2.5 11h.01M5 11h.01M7.5 11h.01"/>',
    back: '<path d="M12.6 8H3.4M6.8 4.7C6.1 6.4 5 7.5 3.4 8c1.6.5 2.7 1.6 3.4 3.3"/>',
    ticks: '<path d="M2.4 4.6 3.5 5.7 5.6 3.1M2.4 11 3.5 12.1 5.6 9.5M8.2 4.7h5.4M8.2 11.1h5.4"/>',
    redo: `<path d="${REDO}"/>`,
    undo: `<path d="${UNDO}"/>`,
    spark: `<path d="${BURST}"/>`,
    gilb: '<path d="M1.8 13.5h12.4M5 13.5V6a3 3 0 0 1 6 0v7.5M5 8.2h6M5 10.8h6"/><path d="M7.2 5.4h1.6"/>',
    rocket: `<path d="${ROCKET[0]}"/><path d="${ROCKET[1]}"/><circle cx="10.2" cy="5.8" r=".8" fill="currentColor" stroke="none"/>`,
    tick: '<path d="M4.4 8.3 6.9 10.8 11.6 5.4"/>',
    pin: PIN,
    pinned: PIN.replace("<path", '<path fill="currentColor" fill-opacity=".45"'),
    eye: EYE,
    hidden: EYE + '<path d="M3 13 13 3"/>',
    info: '<circle cx="8" cy="8" r="6"/><path d="M8 7.4v3.8M8 4.9v.1"/>',
    warn: '<path d="M8 2.4 14.2 13H1.8z"/><path d="M8 6.4v3.2M8 11.3v.1"/>',
    up: '<path d="M4 10l4-4 4 4"/>',
    down: '<path d="M4 6l4 4 4-4"/>',
    send: '<path d="M8 10.5v-8M4.8 5.5 8 2.5l3.2 3M2.8 10.5v3h10.4v-3"/>',
    commit: '<circle cx="8" cy="8" r="2.6"/><path d="M1.5 8h3.9M10.6 8h3.9"/>',
    label: '<path d="M2.5 2.5h5l6 6-5 5-6-6zM5.2 5.2v.01"/>',
    remove: '<path d="M3 8h10"/>',
    error: '<path d="M5.4 2h5.2L14 5.4v5.2L10.6 14H5.4L2 10.6V5.4z"/><path d="M8 4.9v3.8M8 11v.1"/>'
  };
  var Icon2 = (p) => memo(() => {
    return memo(() => {
      return p.name in P2;
    })() ? (() => {
      var _el$ = _tmpl$5();
      effect2(() => P2[p.name], (_v$) => {
        _el$.innerHTML = _v$;
      });
      return _el$;
    })() : createComponent(Icon, { get name() {
      return p.name;
    } });
  });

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

  // src/app/filetypes.tsx
  var filetypes_exports = {};
  __export(filetypes_exports, {
    FolderIcon: () => FolderIcon,
    TypeIcon: () => TypeIcon
  });
  var _tmpl$6 = /* @__PURE__ */ template(`<svg viewBox="5 5 22 22"fill=currentColor aria-hidden=true><path>`);
  var _tmpl$23 = /* @__PURE__ */ template(`<svg class="ft folder"viewBox="0 0 16 16"fill=currentColor aria-hidden=true><path fill-rule=evenodd>`);
  var ICON = {
    plain: "M9 10.2h14v2H9zm0 4.8h8v2H9zm0 4.8h11v2H9z",
    python: "M15.6 15.5h-2c-1.4 0-2.3 0.9-2.3 2.3v1.8c0 0.2-0.1 0.3-0.3 0.3h-0.9c-0.9 0-1.6-0.4-2-1.2-0.3-0.6-0.5-1.2-0.5-1.8-0.1-1.1-0.1-2.2 0.3-3.3 0.3-0.9 0.9-1.6 1.9-1.8h5.8c0.1 0 0.3 0 0.3-0.1v-0.5s-0.2-0.1-0.3-0.1h-3.4c-0.3 0-0.4-0.1-0.4-0.4v-1.3c0-0.7 0.3-1.2 0.9-1.4 0.5-0.2 1-0.4 1.5-0.5 1.2-0.2 2.4-0.2 3.6 0.1 0.5 0.1 1 0.3 1.4 0.6 0.4 0.4 0.7 0.8 0.6 1.4v3.6c0 1.4-0.8 2.2-2.2 2.2-0.7 0.1-1.4 0.1-2 0.1z m-2.8-6c0 0.4 0.3 0.8 0.8 0.8 0.4 0 0.8-0.4 0.8-0.8s-0.4-0.7-0.8-0.8c-0.5 0-0.8 0.4-0.8 0.8z m3.6 7h2c1.4 0 2.3-0.9 2.3-2.3v-1.8c0-0.2 0.1-0.3 0.3-0.3h0.9c0.9 0 1.6 0.4 2 1.2 0.3 0.6 0.5 1.2 0.5 1.8 0.1 1.1 0.1 2.2-0.3 3.3-0.3 0.9-0.9 1.6-1.9 1.8h-5.8c-0.1 0-0.3 0-0.3 0.1v0.5s0.2 0.1 0.3 0.1h3.4c0.3 0 0.4 0.1 0.4 0.4v1.3c0 0.7-0.3 1.2-0.9 1.4-0.5 0.2-1 0.4-1.5 0.5-1.2 0.2-2.4 0.2-3.6-0.1-0.5-0.1-1-0.3-1.4-0.6-0.4-0.4-0.7-0.8-0.6-1.4v-3.6c0-1.4 0.8-2.2 2.2-2.2 0.7-0.1 1.4-0.1 2-0.1z m2.8 6c0-0.4-0.3-0.8-0.8-0.8-0.4 0-0.8 0.4-0.8 0.8s0.4 0.7 0.8 0.8c0.5 0 0.8-0.4 0.8-0.8z",
    typescript: "M15.6 11.8h-3.4v10.2h-2.5v-10.2h-3.4v-1.8h9.2v1.8z m7.7 7.1c0-0.5-0.2-0.8-0.5-1.1-0.3-0.3-0.9-0.5-1.7-0.8-1.4-0.4-2.5-0.9-3.3-1.5-0.7-0.6-1.1-1.3-1.1-2.3 0-1 0.4-1.8 1.3-2.4 0.8-0.6 1.9-0.9 3.2-0.9 1.3 0 2.4 0.4 3.2 1.1 0.8 0.7 1.2 1.6 1.2 2.6h-2.3c0-0.6-0.2-1-0.6-1.4-0.4-0.3-0.9-0.5-1.6-0.5-0.6 0-1.1 0.1-1.5 0.4-0.4 0.3-0.5 0.7-0.5 1.1 0 0.4 0.2 0.7 0.6 1 0.4 0.3 1 0.5 2 0.8 1.3 0.4 2.3 0.9 3 1.5 0.7 0.6 1 1.4 1 2.4s-0.4 1.9-1.2 2.4c-0.8 0.6-1.9 0.9-3.2 0.9-1.3 0-2.5-0.3-3.4-1s-1.5-1.6-1.4-2.9h2.4c0 0.7 0.2 1.2 0.7 1.6 0.4 0.3 1.1 0.5 1.8 0.5s1.2-0.1 1.5-0.4c0.2-0.3 0.4-0.7 0.4-1.1z",
    javascript: "M11.4 10h2.7v7.6c0 3.4-1.6 4.6-4.3 4.6-0.6 0-1.5-0.1-2-0.3l0.3-2.2c0.4 0.2 0.9 0.3 1.4 0.3 1.1 0 1.9-0.5 1.9-2.4v-7.6z m5.1 9.2c0.7 0.4 1.9 0.8 3 0.8 1.3 0 1.9-0.5 1.9-1.3s-0.6-1.2-2-1.7c-2-0.7-3.3-1.8-3.3-3.6 0-2.1 1.7-3.6 4.6-3.6 1.4 0 2.4 0.3 3.1 0.6l-0.6 2.2c-0.5-0.2-1.3-0.6-2.5-0.6s-1.8 0.5-1.8 1.2c0 0.8 0.7 1.1 2.2 1.7 2.1 0.8 3.1 1.9 3.1 3.6 0 2-1.6 3.7-4.9 3.7-1.4 0-2.7-0.4-3.4-0.7l0.6-2.3z",
    react: "M22 19.4c0.1 1.1 0.2 2.1 0.2 3.2 0 1.3-0.7 2.2-1.7 2.3-0.5 0.1-1.1 0-1.6-0.2-1-0.5-1.9-1.2-2.9-1.8-0.5 0.4-1 0.8-1.6 1.2-0.3 0.2-0.7 0.4-1 0.5-1.8 0.8-3.3-0.1-3.4-2.1 0-1 0.1-2.1 0.2-3.2-0.6-0.2-1.2-0.4-1.8-0.8-0.6-0.3-1.1-0.7-1.6-1.2-0.9-0.9-0.8-2 0.1-2.9 0.8-0.9 1.9-1.3 3-1.7 0.1 0 0.3-0.1 0.4-0.1-0.1-0.7-0.2-1.5-0.3-2.2 0-0.6 0.1-1.3 0.2-1.9 0.3-1.1 1.3-1.6 2.5-1.3 1.2 0.3 2.1 1 2.9 1.7 0.2 0.1 0.3 0.3 0.4 0.4 0.8-0.6 1.6-1.2 2.5-1.7 0.6-0.4 1.3-0.6 2-0.4 1 0.2 1.6 1.1 1.7 2.4v1.6c0 0.5-0.2 1-0.3 1.6 0.6 0.2 1.1 0.4 1.7 0.7 0.8 0.4 1.6 0.8 2.1 1.6 0.5 0.7 0.5 1.5 0 2.2-0.5 0.8-1.3 1.2-2.1 1.6-0.6 0.1-1.1 0.3-1.6 0.5z m-5.8-0.1c0.3 0 0.8-0.1 1.2-0.1 0.3 0 0.5-0.1 0.7-0.4 0.5-0.8 1-1.6 1.4-2.5 0.1-0.2 0.1-0.5 0-0.6-0.5-0.9-1-1.7-1.5-2.5-0.1-0.2-0.3-0.3-0.5-0.3-0.9 0-1.7 0-2.6-0.1-0.5 0-0.9 0.2-1.2 0.7-0.2 0.3-0.4 0.6-0.6 1-1.1 2-1.1 1.2 0 3.2 1.2 1.9 0.6 1.5 3.1 1.6z m-5.8-0.8c0.3-0.8 0.6-1.6 0.9-2.3v-0.4c-0.3-0.8-0.6-1.5-0.9-2.3-1 0.3-2 0.7-2.8 1.3-0.9 0.7-0.9 1.6 0 2.3 0.8 0.8 1.8 1.1 2.8 1.4z m11.3-5.1c-0.4 0.9-0.7 1.7-1 2.5 0 0.1-0.1 0.2 0 0.2 0.3 0.8 0.6 1.6 1 2.6 0.9-0.5 1.9-0.9 2.7-1.4 1.1-0.7 1.1-1.7 0-2.4-0.8-0.7-1.8-1-2.7-1.5z m-10.7-1c0.9-0.1 1.7-0.2 2.5-0.4 0.1 0 0.2-0.1 0.2-0.1 0.5-0.7 1-1.3 1.6-2-0.8-0.7-1.6-1.4-2.6-1.8-1.1-0.4-1.8 0-2 1.2-0.1 1 0.1 2 0.3 3.1z m10 0c0-0.1 0.1-0.3 0.1-0.4 0.2-1 0.4-2.1 0-3.1-0.2-0.7-0.7-1-1.3-0.9-1.3 0.2-2.2 1.1-3.1 1.9 0.5 0.7 1 1.3 1.5 1.9l0.3 0.3c0.8 0.1 1.6 0.2 2.5 0.3z m-10 7.2c-0.2 1.1-0.5 2.1-0.2 3.2 0.2 1 0.9 1.4 1.9 1.1 1.1-0.3 1.9-1.1 2.7-1.8-0.5-0.7-1-1.3-1.6-2-0.1-0.1-0.2-0.2-0.3-0.2-0.8 0-1.6-0.1-2.5-0.3z m5.6 2.5c0.6 0.8 1.8 1.6 2.6 1.9 1 0.3 1.7 0 1.9-1.1 0.2-1.1 0-2.1-0.2-3.2-0.9 0.1-1.8 0.1-2.6 0.4-0.6 0.3-0.9 1-1.3 1.5-0.1 0.2-0.2 0.3-0.4 0.5z m0.6-10.2c-0.4-0.5-0.8-0.9-1.2-1.4-0.4 0.5-0.7 0.9-1.2 1.4h2.4z m0 8.2h-2.3c0.4 0.5 0.8 0.9 1.2 1.4 0.3-0.5 0.7-0.9 1.1-1.4z m-4.1-1c-0.4-0.7-0.8-1.3-1.2-2.1-0.2 0.6-0.4 1.1-0.6 1.7 0.5 0.2 1.1 0.3 1.8 0.4z m7-2.1l-1.2 2.1c0.7-0.1 1.2-0.2 1.8-0.3-0.1-0.6-0.3-1.1-0.6-1.8z m-8.2-2l1.2-2.1c-0.7 0.1-1.2 0.2-1.8 0.3 0.2 0.7 0.3 1.2 0.6 1.8z m7-2.1c0.2 0.4 0.4 0.7 0.6 1 0.2 0.3 0.4 0.6 0.6 1 0.2-0.6 0.4-1.2 0.6-1.7-0.6 0-1.1-0.1-1.8-0.3z",
    json: "M7.5 15.1c1.5 0 1.7-0.8 1.7-1.5 0-0.6-0.1-1.1-0.1-1.7s-0.1-1.2-0.1-1.7c0-2.1 1.3-3 3.4-3h0.8v1.9h-0.4c-1 0-1.3 0.6-1.3 1.6 0 0.4 0.1 0.8 0.1 1.3 0 0.4 0.1 0.9 0.1 1.5 0 1.7-0.7 2.3-1.9 2.6 1.2 0.3 1.9 0.9 1.9 2.6 0 0.6-0.1 1.1-0.1 1.5 0 0.4-0.1 0.9-0.1 1.2 0 1 0.3 1.6 1.3 1.6h0.4v1.9h-0.8c-2 0-3.3-0.8-3.3-3 0-0.6 0-1.1 0.1-1.7 0.1-0.6 0.1-1.2 0.1-1.7 0-0.6-0.2-1.5-1.7-1.5l-0.1-1.9z m17 1.7c-1.5 0-1.7 0.9-1.7 1.5s0.1 1.1 0.1 1.7c0.1 0.6 0.1 1.2 0.1 1.7 0 2.2-1.4 3-3.4 3h-0.8v-1.7h0.4c1 0 1.3-0.6 1.3-1.6 0-0.4 0-0.8-0.1-1.2 0-0.5-0.1-1-0.1-1.5 0-1.7 0.7-2.3 1.9-2.6-1.2-0.3-1.9-0.9-1.9-2.6 0-0.6 0.1-1.1 0.1-1.5 0.1-0.5 0.1-0.9 0.1-1.3 0-1-0.4-1.5-1.3-1.6h-0.4v-1.9h0.8c2.1 0 3.4 0.9 3.4 3 0 0.6-0.1 1.1-0.1 1.7-0.1 0.6-0.1 1.2-0.1 1.7 0 0.7 0.2 1.5 1.7 1.5v1.7z",
    markdown: "M20.7 6.7v9.9h3.8c-2.9 3-5.8 5.9-8.7 8.8-2.7-2.8-5.6-5.8-8.4-8.7h3.5v-10.1c1.3 0.9 4.4 3.1 5 3.1 0.6 0 3.6-2.2 4.8-3z",
    html: "M8 15l6-5.6v2.6l-4.5 4 4.5 4v2.6l-6-5.6v-2z m16 2.1l-6 5.6v-2.7l4.6-4-4.6-4v-2.7l6 5.6v2.2z",
    css: "M10.3 23.3l0.8-4h-2.5v-2.1h3l0.5-2.5h-2.6v-2.1h3.1l0.8-3.9h2.8l-0.8 3.9h2.8l0.8-3.9h2.8l-0.8 3.9h2.5v2.1h-2.9l-0.6 2.5h2.6v2.1h-3l-0.8 4h-2.8l0.8-4h-2.8l-0.8 4h-2.9z m6.9-6.1l0.5-2.5h-2.8l-0.5 2.5h2.8z",
    sass: "M18 17.3c-1.1 0.7-2.4 1.5-3.5 2.2 0.4 0.9 0.4 1.8 0.1 2.7-0.5 1.6-1.7 2.5-3.2 2.7-0.4 0.1-0.8 0-1.1-0.1-0.4-0.1-0.6-0.4-0.7-0.7-0.4-0.9-0.3-1.7 0.3-2.4 0.4-0.4 0.8-0.9 1.3-1.2 0.5-0.4 1.2-0.7 1.8-1.1 0.1-0.1 0.2-0.1 0.4-0.2-0.3-0.2-0.4-0.4-0.6-0.4-0.8-0.5-1.6-1.1-2.3-1.8-0.4-0.4-0.8-0.8-1.1-1.3-0.9-0.7-1-1.7-0.5-2.6 0.4-1 1.1-1.8 1.8-2.5 1.6-1.4 3.4-2.4 5.4-3.1 1.4-0.5 2.8-0.7 4.2-0.5 0.4 0.2 1 0.3 1.4 0.5 1.5 0.6 2.1 1.8 1.6 3.4-0.4 1.3-1.2 2.4-2.4 3.1-1.6 1-3.2 1.4-5.1 1.1-0.6-0.1-1.1-0.4-1.6-0.9-0.1-0.2-0.2-0.4-0.3-0.5 0 0 0-0.1 0.1-0.2 0 0 0.1 0 0.2 0.1 0.8 0.8 1.7 0.9 2.6 0.7 1.7-0.3 3.2-0.9 4.3-2.2 0.4-0.5 0.8-1.1 1-1.8 0.2-0.8-0.2-1.4-0.9-1.8-0.8-0.4-1.6-0.4-2.4-0.3-2 0.3-3.8 1.1-5.4 2.1-0.9 0.5-1.7 1.1-2.3 1.9-0.3 0.4-0.5 0.8-0.7 1.2-0.3 0.8-0.2 1.6 0.4 2.2 0.4 0.4 0.8 0.8 1.2 1.1 0.6 0.5 1.3 1.1 1.9 1.6 0.1 0 0.2 0.1 0.3 0 0.3-0.2 0.5-0.3 0.8-0.4 0.9-0.5 1.8-0.9 2.8-1.1 0 0.4 0.1 0.4 0.2 0.5 0-0.1 0-0.1 0 0z m-4.3 2.5c-0.9 0.5-1.6 1-2.3 1.7-0.4 0.4-0.6 0.8-0.7 1.3-0.1 0.6 0.3 0.9 0.9 0.8 0.8-0.2 1.4-0.7 1.8-1.3 0.5-0.8 0.5-1.5 0.3-2.5z",
    yml: "M17.1 19.3c-0.5 0-0.8 0.1-1.1 0.1h-1.8c0.4-4.3 0.7-8.5 1.1-12.8 1.2 0 2.2-0.1 3.2 0 0.3 0 0.7 0.5 0.6 0.8-0.3 2.3-0.8 4.7-1.2 7-0.2 1.6-0.5 3.2-0.8 4.9z m0.4 4c0.1 1.1-0.8 2.1-2.1 2.2-1.3 0.1-2.5-0.7-2.6-1.8-0.1-1.2 0.8-2.1 2.2-2.2 1.4-0.1 2.4 0.6 2.5 1.8z",
    config: "M24.5 17.3c-0.4-0.1-0.8-0.3-1.1-0.4 0-0.7-0.1-1.3-0.1-2 0-0.1 0.1-0.1 0.1-0.2 0.4-0.2 0.7-0.3 1.1-0.5 0.4-0.2 0.5-0.6 0.4-1-0.3-0.7-0.6-1.3-0.9-2-0.2-0.4-0.6-0.6-1-0.4-0.4 0.2-0.7 0.3-1.1 0.5-0.1 0-0.2 0-0.2-0.1-0.2-0.3-0.5-0.5-0.7-0.7-0.2-0.2-0.5-0.4-0.7-0.6 0.2-0.4 0.3-0.8 0.5-1.2 0.2-0.5 0-0.9-0.5-1.1-0.6-0.1-1.3-0.4-1.9-0.6-0.5-0.2-0.9 0-1.1 0.5-0.1 0.4-0.3 0.8-0.4 1.1-0.7 0-1.3 0.1-2 0.1-0.1 0-0.1-0.1-0.2-0.1-0.2-0.4-0.3-0.7-0.5-1.1-0.2-0.4-0.6-0.5-1-0.4-0.7 0.3-1.3 0.6-2 0.9-0.4 0.2-0.6 0.6-0.4 1 0.2 0.4 0.3 0.7 0.5 1.1 0 0.1 0 0.2-0.1 0.2-0.2 0.2-0.4 0.3-0.5 0.5-0.3 0.3-0.5 0.6-0.8 0.9-0.4-0.1-0.8-0.3-1.1-0.4-0.5-0.2-0.9 0-1.1 0.5-0.2 0.5-0.5 1.2-0.7 1.8-0.2 0.6-0.1 0.9 0.5 1.1 0.4 0.1 0.8 0.3 1.1 0.4 0 0.7 0.1 1.3 0.1 2 0 0.1-0.1 0.1-0.1 0.2-0.4 0.2-0.7 0.3-1.1 0.5-0.4 0.2-0.5 0.6-0.4 1 0.3 0.7 0.6 1.3 0.9 2 0.2 0.4 0.6 0.6 1 0.4 0.4-0.2 0.7-0.3 1.1-0.5 0.1 0 0.2 0 0.2 0.1 0.2 0.3 0.5 0.5 0.7 0.7 0.2 0.2 0.5 0.4 0.7 0.6-0.2 0.4-0.3 0.8-0.5 1.2-0.2 0.5 0 0.9 0.5 1.1 0.6 0.2 1.2 0.5 1.9 0.7 0.6 0.2 0.9 0.1 1.1-0.5 0.1-0.4 0.3-0.8 0.4-1.1 0.7 0 1.3-0.1 2-0.1 0.1 0 0.1 0.1 0.2 0.1 0.2 0.4 0.3 0.7 0.5 1.1 0.2 0.4 0.6 0.5 1 0.4 0.7-0.3 1.3-0.6 2-0.9 0.4-0.2 0.6-0.6 0.4-1-0.2-0.4-0.3-0.7-0.5-1.1 0-0.1 0-0.2 0.1-0.2 0.3-0.2 0.5-0.5 0.7-0.7 0.2-0.2 0.4-0.5 0.6-0.7 0.4 0.1 0.8 0.3 1.1 0.4 0.5 0.2 0.9 0 1.1-0.5 0.2-0.6 0.5-1.2 0.7-1.9 0.2-0.5 0.1-0.9-0.5-1.1z m-7 2.1c-1.9 0.8-4 0-4.9-1.9-0.8-1.9 0-4 1.9-4.9 1.9-0.8 4 0 4.9 1.9 0.8 1.9 0 4-1.9 4.9z",
    shell: "M14.4 9.3c-0.2 0.1-0.6 0.3-0.9 0.5-0.1 0-0.2 0.1-0.4 0.2-0.2 0.2-0.5 0.5-0.7 0.7-0.1 0.1-0.1 0.2-0.2 0.3-0.2 0.3-0.4 0.7-0.4 0.9-0.1 0.2-0.1 0.3-0.1 0.5-0.1 0.2-0.1 0.7 0 1 0 0.2 0 0.4 0.1 0.6 0.1 0.3 0.2 0.7 0.4 0.9 0.1 0.1 0.1 0.2 0.2 0.3 0.2 0.3 0.5 0.6 0.8 0.7 0.1 0.1 0.3 0.2 0.4 0.4 0.3 0.1 0.7 0.3 0.9 0.4 0.3 0.1 0.5 0.3 0.8 0.4 0.3 0.1 0.7 0.2 1 0.3a0.3 0.3 0 0 1 0 0.1c0.7 0.2 1.2 0.5 1.5 1.1 0 0.1 0.2 0.4 0.2 0.7 0 0.1 0.1 0.5-0.1 0.7-0.5 1.1-1.2 1.1-2.3 1.1-1-0.2-1.4-0.8-1.7-1.7 0 0 0-0.1 0-0.1 0-0.3-0.2-0.5-0.5-0.5h-1.6c-0.3 0-0.5 0.2-0.5 0.5 0 0.3 0 0.6 0.1 0.9 0.1 0.3 0.2 0.7 0.4 1 0.1 0.2 0.2 0.3 0.3 0.5 0.2 0.2 0.5 0.5 0.8 0.6 0.1 0.1 0.3 0.2 0.4 0.3 0.3 0.2 0.7 0.3 0.9 0.4 0.1 0.1 0.2 0.1 0.3 0.1 0.2 0.1 0.5 0.3 0.5 0.6v0.8c0 0.3 0.2 0.5 0.5 0.5h1.1c0.3 0 0.5-0.2 0.5-0.5v-0.8c0-0.3 0.2-0.6 0.5-0.6 0.1-0.1 0.2-0.1 0.3-0.2 0.3-0.1 0.7-0.2 0.9-0.4 0.6-0.3 1-0.7 1.3-1.2 0.2-0.3 0.4-0.7 0.5-0.9 0-0.2 0.1-0.4 0.1-0.6 0-0.3 0-0.7 0-1 0-0.2-0.1-0.4-0.1-0.5a3.8 3.8 0 0 0-0.4-1c-0.4-0.6-1-1-1.5-1.4-0.2-0.1-0.6-0.4-0.9-0.5-0.6-0.2-1.1-0.4-1.8-0.7-0.2-0.1-0.6-0.2-0.9-0.4-0.1-0.2-0.4-0.4-0.6-0.7a1.4 1.4 0 0 1-0.1-0.6c0 0 0-0.3 0-0.6 0-0.1 0.2-0.4 0.3-0.6 0-0.1 0.2-0.3 0.5-0.4 0.1 0 0.4-0.1 0.7-0.1 0.1 0 0.5 0 0.8 0 0.1 0 0.4 0.2 0.6 0.4 0.1 0 0.4 0.3 0.5 0.5 0.1 0.2 0.2 0.5 0.2 0.8v0c0 0.3 0.2 0.5 0.5 0.5h1.6c0.3 0 0.5-0.2 0.5-0.5 0-0.2-0.1-0.5-0.1-0.7-0.1-0.3-0.3-0.7-0.4-1a3.5 3.5 0 0 0-0.2-0.4c-0.2-0.2-0.4-0.6-0.6-0.8-0.1-0.1-0.3-0.2-0.4-0.3-0.2-0.1-0.6-0.3-0.8-0.5-0.1 0-0.2-0.1-0.3-0.1-0.3-0.1-0.5-0.4-0.5-0.7v-1c0-0.3-0.2-0.5-0.5-0.5h-1.1c-0.3 0-0.5 0.2-0.5 0.5v1.1c0 0.3-0.2 0.5-0.5 0.6-0.1 0.1-0.2 0.1-0.3 0.1z",
    powershell: "M7.2 19.8l7.3-3.9-7.3-4.4 0-4.7 12.3 7.9 0 2.7-12.3 7.1 0-4.7z m18.6 5.2h-10.7v-2.6h10.7v2.6z",
    go2: "M6.8 14.4c0 0 0 0 0 0l0.2-0.3c0 0 0.1 0 0.1 0h3.8c0 0 0.1 0 0 0l-0.2 0.3c0 0-0.1 0-0.1 0z m-1.6 1c0 0 0-0.1 0-0.1l0.3-0.2c0-0.1 0-0.1 0-0.1h4.8c0.1 0 0.1 0 0.1 0.1l-0.1 0.2c0 0-0.1 0.1-0.1 0.1z m2.6 0.9c-0.1 0-0.1 0-0.1 0l0.2-0.3c0 0 0.1 0 0.1 0h2.1c0 0 0 0 0 0.1l0 0.2c0 0 0 0-0.1 0z m10.9-2.1c-0.7 0.2-1.1 0.3-1.8 0.4-0.2 0.1-0.2 0.1-0.2 0-0.2-0.2-0.4-0.3-0.6-0.5-0.6-0.2-1.3-0.1-1.9 0.2-0.7 0.5-1.1 1.2-1.1 2 0 0.9 0.6 1.6 1.5 1.7 0.7 0.1 1.3-0.2 1.7-0.7 0.2-0.1 0.3-0.2 0.4-0.4h-2.1c-0.2 0-0.3-0.2-0.2-0.3 0.2-0.4 0.4-0.9 0.6-1.1 0-0.1 0.1-0.3 0.2-0.3h3.9c-0.1 0.4-0.1 0.6-0.1 1-0.2 0.7-0.4 1.4-0.9 2-0.8 1-1.7 1.6-3 1.8-1 0.1-2-0.1-2.8-0.8-0.8-0.5-1.2-1.3-1.3-2.3-0.2-1.1 0.1-2.2 0.9-3 0.7-1 1.7-1.6 2.9-1.8 1-0.2 1.9-0.1 2.8 0.5 0.6 0.3 0.9 0.8 1.2 1.5 0 0 0 0.1-0.1 0.1z m3.5 5.8c-1 0-1.9-0.3-2.6-0.9-0.6-0.5-1-1.2-1.1-2-0.3-1.2 0.1-2.3 0.8-3.2 0.8-1 1.7-1.5 3-1.8 1-0.1 2 0 3 0.6 0.8 0.5 1.3 1.4 1.5 2.4 0.1 1.4-0.3 2.5-1.3 3.5-0.7 0.7-1.5 1.1-2.5 1.3-0.2 0.1-0.6 0.1-0.8 0.1z m2.5-4.2c0-0.1 0-0.2 0-0.3-0.3-1.1-1.2-1.7-2.2-1.4-1 0.1-1.6 0.8-1.8 1.8-0.2 0.8 0.1 1.6 0.9 1.9 0.6 0.3 1.2 0.3 1.7 0 0.9-0.4 1.3-1.1 1.4-2z",
    rust: "M21.7 8.4v0.6l0.1 0.1h0.1c0.3-0.1 0.6-0.1 0.9-0.2 0.2-0.1 0.4 0.1 0.3 0.3-0.1 0.3-0.1 0.6-0.2 0.9v0.1l0.1 0.1c0 0.1 0.1 0.1 0.2 0.1h0.9c0.2 0 0.3 0.1 0.3 0.3v0.2c-0.1 0.3-0.3 0.6-0.4 0.8v0.1s0.1 0.1 0.1 0.2h0.1c0.3 0.1 0.6 0.1 0.9 0.2 0.2 0 0.3 0.3 0.2 0.5-0.2 0.3-0.4 0.5-0.5 0.7v0.2c0 0.1 0.1 0.1 0.2 0.2 0.3 0.1 0.5 0.2 0.8 0.3 0.2 0.1 0.3 0.3 0.1 0.5-0.2 0.2-0.4 0.4-0.7 0.6v0.3s0.1 0.1 0.2 0.1c0.2 0.1 0.4 0.3 0.7 0.4 0.2 0.1 0.2 0.4 0 0.5-0.3 0.2-0.5 0.3-0.8 0.5v0.1c0 0.2 0 0.2 0.1 0.3 0.2 0.2 0.4 0.4 0.6 0.5 0.2 0.2 0.1 0.4-0.1 0.5-0.3 0.1-0.6 0.2-0.8 0.3 0 0-0.1 0-0.1 0.1-0.1 0.1 0 0.2 0 0.3 0.2 0.2 0.3 0.4 0.5 0.7 0.1 0.1 0.1 0.3-0.1 0.4-0.1 0-0.1 0-0.2 0.1-0.3 0-0.5 0.1-0.8 0.1h-0.1c0 0.1-0.1 0.1-0.1 0.2s0 0.1 0.1 0.2c0.1 0.2 0.2 0.5 0.3 0.7 0.1 0.1 0 0.3-0.1 0.4h-1.2c-0.1 0.1-0.1 0.2-0.1 0.3 0.1 0.3 0.1 0.5 0.2 0.8 0.1 0.2-0.1 0.4-0.4 0.4-0.3-0.1-0.6-0.1-0.9-0.2h-0.1l-0.1 0.1s-0.1 0.1 0 0.1v0.9c0 0.2-0.1 0.3-0.3 0.3h-0.2c-0.3-0.1-0.5-0.2-0.8-0.4h-0.1c-0.1 0-0.2 0.1-0.2 0.2 0 0.3-0.1 0.5-0.1 0.8 0 0.2-0.3 0.3-0.5 0.2-0.2-0.2-0.5-0.4-0.7-0.5h-0.1c-0.1 0-0.2 0.1-0.2 0.2-0.1 0.3-0.2 0.5-0.3 0.8-0.1 0.2-0.2 0.2-0.3 0.2-0.1 0-0.1-0.1-0.1-0.1-0.2-0.2-0.4-0.4-0.6-0.7h-0.2c-0.1 0-0.2 0.1-0.2 0.2-0.1 0.2-0.3 0.5-0.4 0.7-0.1 0.2-0.4 0.2-0.5 0-0.2-0.3-0.3-0.5-0.5-0.8h-0.2c-0.1 0-0.1 0-0.2 0.1l-0.6 0.6c-0.1 0.1-0.2 0.1-0.4 0.1-0.1 0-0.1-0.1-0.1-0.2l-0.3-0.9s0-0.1-0.1-0.1h-0.3c-0.2 0.2-0.4 0.3-0.7 0.5-0.4-0.2-0.7-0.3-0.7-0.5-0.1-0.3-0.1-0.6-0.1-0.9 0 0 0-0.1-0.1-0.1s-0.1-0.1-0.2-0.1-0.1 0-0.2 0.1c-0.2 0.1-0.5 0.2-0.7 0.3-0.2 0.1-0.4 0-0.4-0.2v-1.1l-0.1-0.1h-0.1c-0.3 0.1-0.6 0.1-0.9 0.2-0.2 0.1-0.4-0.1-0.3-0.3 0.1-0.3 0.1-0.6 0.2-0.9v-0.1l-0.1-0.1h-1c-0.2 0-0.3-0.1-0.3-0.3v-0.2c0.1-0.3 0.3-0.6 0.4-0.8v-0.1s0-0.1-0.1-0.1c0-0.1-0.1-0.1-0.1-0.1-0.3 0-0.6-0.1-0.9-0.1-0.2 0-0.3-0.3-0.2-0.5 0.2-0.2 0.4-0.5 0.5-0.7v-0.1c0-0.1 0-0.1-0.1-0.2 0 0-0.1-0.1-0.2-0.1-0.2-0.1-0.5-0.2-0.7-0.3-0.2-0.1-0.3-0.3-0.1-0.5 0.3-0.1 0.5-0.4 0.8-0.6v-0.2c0-0.1 0-0.2-0.1-0.2-0.2-0.1-0.5-0.3-0.7-0.4-0.2-0.1-0.2-0.4 0-0.5 0.3-0.2 0.5-0.3 0.8-0.5v-0.2l-0.1-0.1-0.6-0.6c-0.1-0.1-0.1-0.3 0-0.4 0 0 0.1 0 0.1-0.1l0.9-0.3v-0.1c0.1-0.1 0-0.2 0-0.3-0.2-0.2-0.3-0.4-0.5-0.6-0.1-0.2 0-0.5 0.2-0.5 0.3-0.1 0.6-0.1 0.9-0.2h0.1c0-0.1 0.1-0.1 0.1-0.2s0-0.1-0.1-0.2c-0.1-0.2-0.2-0.5-0.3-0.7-0.1-0.2 0-0.4 0.2-0.4h1.1s0-0.1 0.1-0.1v-0.1c-0.1-0.3-0.2-0.6-0.2-0.9-0.1-0.2 0.1-0.4 0.3-0.3 0.3 0 0.6 0.1 0.9 0.2h0.1l0.1-0.1s0.1-0.1 0-0.1v-0.9c0-0.2 0.1-0.3 0.3-0.3h0.2c0.3 0.1 0.6 0.3 0.8 0.4h0.1s0.1 0 0.1-0.1c0.1 0 0.1-0.1 0.1-0.1 0-0.3 0.1-0.6 0.1-0.9 0-0.2 0.3-0.3 0.5-0.2 0.2 0.2 0.5 0.4 0.7 0.5h0.1c0.1 0 0.1 0 0.2-0.1 0 0 0-0.1 0.1-0.2 0.1-0.2 0.2-0.5 0.3-0.7 0.1-0.2 0.2-0.2 0.4-0.2l0.1 0.1c0.1 0.3 0.4 0.5 0.6 0.8h0.1c0.1 0 0.2-0.1 0.2-0.1 0.1-0.2 0.3-0.5 0.4-0.7 0.2-0.2 0.4-0.2 0.5-0.1l0.1 0.1c0.2 0.3 0.3 0.5 0.5 0.8h0.3c0.1 0 0.1-0.1 0.1-0.1 0.2-0.2 0.4-0.4 0.5-0.6 0.1-0.1 0.3-0.1 0.4 0v0.1c0.1 0.3 0.2 0.6 0.3 0.8l0.1 0.1h0.2c0.3-0.1 0.6-0.3 0.8-0.5 0.2-0.1 0.5 0 0.5 0.2 0 0.3 0.1 0.6 0.1 0.9 0 0 0 0.1 0.1 0.1h0.1c0.1 0.1 0.2 0.1 0.2 0 0.2-0.1 0.5-0.2 0.8-0.3 0.2-0.1 0.4 0 0.4 0.3v0.4z m-11.1 2.7h7.6c0.3 0 0.6 0 0.9 0.1 0.6 0.2 1.1 0.5 1.4 0.9 0.3 0.3 0.5 0.7 0.5 1.2 0 0.4-0.1 0.8-0.3 1.2-0.2 0.3-0.5 0.6-0.8 0.8-0.1 0.1-0.2 0.2-0.3 0.2 0.1 0.1 0.2 0.1 0.3 0.2 0.2 0.2 0.5 0.4 0.6 0.7 0.2 0.3 0.3 0.7 0.3 1 0 0.1 0.1 0.2 0.2 0.3 0.2 0.2 0.5 0.2 0.8 0.2 0.2 0 0.4-0.1 0.5-0.2 0.2-0.2 0.2-0.4 0.3-0.6v-0.5c0-0.1 0-0.1 0.1-0.1h0.7v-1.3c-0.3-0.1-0.6-0.3-0.9-0.4-0.1-0.1-0.3-0.1-0.4-0.2-0.3-0.1-0.4-0.4-0.3-0.8 0.2-0.5 0.4-1 0.7-1.5v-0.1c-0.4-0.6-0.8-1.2-1.4-1.7-1-0.9-2.2-1.5-3.6-1.8h-0.1c-0.3 0.3-0.6 0.6-1 0.9-0.2 0.2-0.6 0.2-0.8 0l-0.9-0.9h-0.1c-0.4 0.1-0.7 0.2-1 0.3-1.1 0.4-2 1-2.8 1.8-0.1 0.1-0.2 0.2-0.2 0.3z m11.3 9.2h-3c-0.2 0-0.3 0-0.4-0.1-0.4-0.2-0.6-0.6-0.7-1-0.1-0.4-0.2-0.7-0.2-1.1 0-0.2-0.1-0.4-0.2-0.6-0.2-0.5-0.6-0.8-1.1-0.8h-1.8v1.3h1.8c0.1 0 0.1 0 0.1 0.1v2c0 0.1 0 0.1-0.1 0.1h-6c0.2 0.3 0.4 0.5 0.6 0.7h0.1c0.4-0.1 0.8-0.2 1.2-0.2 0.3-0.1 0.6 0.1 0.7 0.4 0.1 0.4 0.2 0.9 0.3 1.3v0.1c0.8 0.3 1.6 0.6 2.4 0.6 0.7 0.1 1.4 0 2.1-0.1 0.5-0.1 1-0.3 1.5-0.5v-0.1c0.1-0.4 0.2-0.9 0.3-1.3 0.1-0.3 0.3-0.5 0.7-0.4l1.2 0.3h0.1c0-0.2 0.2-0.5 0.4-0.7z m-11.9-7l0.3 0.6c0 0.1 0.1 0.2 0 0.3 0 0.2-0.2 0.3-0.3 0.4-0.4 0.2-0.8 0.4-1.2 0.5 0 0-0.1 0-0.1 0.1v0.5c0 0.7 0.1 1.4 0.3 2.2 0 0 0 0.1 0.1 0.1h2.1v-4.7h-1.2z m4.3 1.4c0.1 0 0.1 0 0 0h2.3c0.2 0 0.4 0 0.6-0.1 0.1-0.1 0.2-0.1 0.3-0.3 0.1-0.2 0.1-0.5-0.1-0.7-0.2-0.2-0.5-0.3-0.7-0.3h-2.5c0.1 0.5 0.1 0.9 0.1 1.4z m-6-1c0 0.3 0.3 0.6 0.6 0.6s0.6-0.3 0.6-0.6-0.3-0.6-0.6-0.6-0.6 0.3-0.6 0.6z m12.7 8.4c0-0.3-0.3-0.6-0.6-0.6s-0.6 0.3-0.6 0.6 0.3 0.6 0.6 0.6 0.6-0.2 0.6-0.6z m-9.4-0.6c-0.3 0-0.6 0.3-0.6 0.6s0.3 0.6 0.6 0.6 0.6-0.3 0.6-0.6-0.3-0.6-0.6-0.6z m5-13.1c0-0.3-0.2-0.6-0.6-0.6-0.3 0-0.6 0.2-0.6 0.6 0 0.3 0.2 0.6 0.6 0.6 0.3 0 0.5-0.3 0.6-0.6z m6.5 6c0.3 0 0.6-0.3 0.6-0.6s-0.3-0.6-0.6-0.6-0.6 0.3-0.6 0.6 0.2 0.6 0.6 0.6z",
    java: "M22 18.2c0 0.8 0 1.8-0.3 2.7-0.2 0.8-0.7 1.6-1.3 2.3-0.7 0.6-1.4 1.1-2.2 1.4-0.8 0.3-1.5 0.4-2.6 0.4-1.1 0-2.1-0.1-3.1-0.5-1-0.5-1.8-1.1-2.5-1.9l2-2.6c0.4 0.5 0.9 0.9 1.5 1.2 0.6 0.3 1.3 0.5 2 0.5 0.9 0 1.7-0.3 2.2-0.9 0.5-0.7 0.8-1.6 0.8-2.8v-11h3.5v11.2z",
    c: "M22.3 22.9q-1.1 0.6-2.2 0.9-1.2 0.3-2.4 0.3-3.7 0-5.9-2.2-2.2-2.2-2.2-5.9 0-3.7 2.2-5.9 2.2-2.2 5.9-2.2 1.2 0 2.4 0.3 1.1 0.3 2.2 0.9v3.2q-1.1-0.8-2.1-1.1-1.1-0.4-2.2-0.4-2.1 0-3.2 1.4-1.2 1.4-1.2 3.8 0 2.4 1.2 3.8 1.1 1.4 3.2 1.4 1.1 0 2.2-0.4 1-0.4 2.1-1.1z",
    cpp: "M8.3 15.5c0-1.3 0.2-2.4 0.6-3.4 0.4-1 0.9-1.8 1.6-2.5 0.7-0.7 1.5-1.2 2.4-1.6s1.9-0.5 2.9-0.5 1.9 0.2 2.7 0.6c0.8 0.4 1.5 0.9 2 1.4l-2.2 2.5c-0.4-0.3-0.7-0.6-1.1-0.7s-0.8-0.3-1.4-0.3c-0.5 0-0.9 0.1-1.3 0.3-0.4 0.2-0.8 0.5-1.1 0.9s-0.5 0.8-0.7 1.4c-0.2 0.6-0.3 1.2-0.3 1.9 0 1.5 0.3 2.6 1 3.3 0.7 0.8 1.5 1.2 2.6 1.2 0.5 0 1-0.1 1.4-0.3 0.4-0.2 0.8-0.5 1.1-0.9l2.2 2.5c-0.7 0.8-1.4 1.3-2.2 1.7-0.8 0.4-1.7 0.6-2.7 0.6s-2-0.2-2.9-0.5-1.7-0.8-2.4-1.5-1.1-1.7-1.5-2.7c-0.5-1-0.7-2.1-0.7-3.4zM18.2 12.9h-1.4v1.7h-1.6v1.4h1.6v1.8h1.4v-1.8h1.6v-1.4h-1.6v-1.7z m6 1.6v-2h-1.7v2h-1.9v1.7h1.9v2.1h1.7v-2.1h1.9v-1.7h-1.9z",
    "c-sharp": "M7.1 15.9c0-1.3 0.2-2.4 0.6-3.4 0.4-1 0.9-1.8 1.6-2.5 0.7-0.7 1.5-1.2 2.4-1.6s1.9-0.5 2.9-0.5 1.9 0.2 2.7 0.6c0.8 0.4 1.5 0.9 2 1.4l-2.2 2.5c-0.4-0.3-0.7-0.6-1.1-0.7-0.4-0.1-0.8-0.3-1.4-0.3-0.5 0-0.9 0.1-1.3 0.3-0.4 0.2-0.8 0.5-1.1 0.9s-0.5 0.8-0.7 1.4c-0.2 0.6-0.3 1.2-0.3 1.9 0 1.5 0.3 2.6 1 3.3 0.7 0.8 1.5 1.2 2.6 1.2 0.5 0 1-0.1 1.4-0.3 0.4-0.2 0.8-0.5 1.1-0.9l2.2 2.5c-0.7 0.8-1.4 1.3-2.2 1.7-0.8 0.4-1.7 0.6-2.7 0.6s-2-0.2-2.9-0.5-1.7-0.8-2.4-1.5-1.1-1.7-1.5-2.7c-0.5-0.9-0.7-2.1-0.7-3.4zM21.8 17.1h-1l-0.4 2.4h-1.2l0.4-2.4h-1.2v-1.1h1.5l0.2-1.6h-1.3v-1.1h1.5l0.4-2.4h1.2l-0.4 2.4h1l0.4-2.4h1.2l-0.4 2.4h1.3v1.1h-1.6l-0.2 1.6h1.3v1.1h-1.6l-0.4 2.4h-1.2c0 0.1 0.5-2.4 0.5-2.4z m-0.8-1h1l0.2-1.6h-1l-0.2 1.6z",
    ruby: "M17.8 7.5h4.1c0.1 0 0.2 0.1 0.3 0.1 1.2 0.3 2 1 2.2 2.2 0 0.2 0.1 0.4 0.1 0.6v0.8c0 0.2-0.1 0.4-0.1 0.6-0.1 1.4-0.2 2.9-0.3 4.3-0.2 2.4-0.4 4.7-0.5 7.1 0 0.4-0.1 0.5-0.5 0.5-1.1 0.1-2.1 0.1-3.2 0.2-2.2 0.1-4.4 0.3-6.6 0.4-0.6 0-1.2 0.1-1.8 0.2h-1c-0.1 0-0.2-0.1-0.3-0.1-1.2-0.2-2.1-0.9-2.4-2.1-0.1-0.3-0.1-0.6-0.2-0.9v-0.5c0-0.1 0.1-0.2 0.1-0.4 0-0.8 0.1-1.7 0.1-2.5 0-0.5 0-0.9 0.1-1.3 0.7-1.8 1.5-3.5 2.9-4.9 1.7-1.8 3.6-3.2 6-3.8 0.3-0.2 0.6-0.3 1-0.5z",
    php: "M12.7 19.7c-0.1-0.6-0.4-1.1-1-1.3-0.2-0.1-0.5-0.3-0.7-0.4-0.3-0.1-0.6-0.2-0.8-0.3-0.2-0.1-0.4 0-0.6 0.2-0.1 0.2 0 0.4 0.1 0.5 0.1 0.2 0.2 0.3 0.4 0.5 0.2 0.3 0.4 0.5 0.7 0.8 0.2 0.3 0.4 0.5 0.3 0.9-0.1 0.7-0.4 1.4-0.9 1.9-0.1 0.1-0.2 0.1-0.2 0.1-0.3 0-0.7-0.2-0.9-0.4-0.3-0.3-0.2-0.6 0.1-0.8 0.1 0 0.2-0.1 0.2-0.2 0.2-0.2 0.3-0.4 0.2-0.7-0.1-0.1-0.1-0.2-0.2-0.3-0.4-0.4-0.9-0.8-1.4-1.2-1.3-1-1.9-2.2-2-3.6-0.1-1.6 0.3-3.1 1.1-4.5 0.3-0.5 0.7-1 1.3-1.3 0.4-0.2 0.8-0.3 1.2-0.4 1.1-0.3 2.3-0.5 3.5-0.3 1 0.2 1.8 0.7 2.1 1.7 0.2 0.7 0.3 1.3 0.2 2-0.1 1.4-1.2 2.6-2.5 3-0.6 0.2-0.9 0.1-1.2-0.4-0.2-0.3-0.5-0.7-0.7-1.1v-0.1c0-0.1-0.1-0.1-0.1-0.2 0.1 0.6 0.2 1.2 0.5 1.7 0.2 0.3 0.4 0.5 0.8 0.5 1.3 0.1 2.3-0.3 3.1-1.3 0.8-1.1 1-2.4 0.8-3.8 0-0.3-0.1-0.5-0.2-0.8 0-0.2 0-0.3 0.2-0.4 0.1 0 0.2 0 0.2-0.1 1-0.2 2.1-0.3 3.1-0.2 1.2 0.1 2.3 0.4 3.3 1.1 1.6 1 2.6 2.5 3.1 4.3 0.1 0.3 0.1 0.5 0.1 0.8 0 0.2-0.1 0.2-0.3 0.1-0.2-0.1-0.3-0.3-0.4-0.4-0.1-0.1-0.2-0.3-0.3-0.4-0.1-0.1-0.2-0.1-0.2 0s-0.1 0.2-0.1 0.3c-0.3 1-0.7 1.9-1.4 2.6-0.1 0.1-0.2 0.3-0.2 0.4 0 0.4-0.1 0.8 0 1.2 0.1 0.8 0.2 1.7 0.3 2.5 0.1 0.5-0.1 0.7-0.5 0.9-0.3 0.1-0.6 0.2-1 0.2h-1.6c0-0.6 0-1.2-0.5-1.5 0.1-0.4 0.2-0.8 0.3-1.3 0.1-0.4 0-0.7-0.2-1-0.2-0.3-0.5-0.3-0.8-0.2-0.8 0.5-1.6 0.5-2.5 0.2-0.4-0.1-0.7-0.1-0.9 0.3-0.2 0.4-0.3 0.8-0.3 1.2 0 0.5 0.1 1.1 0.2 1.6 0 0.3 0 0.4-0.3 0.5-0.7 0.2-1.4 0.2-2 0.1h-0.1c0-0.6 0-1.2-0.7-1.5 0.4-0.4 0.4-1.1 0.3-1.7z m-4.1-2.3c0.1-0.1 0.2-0.2 0.2-0.4 0.1-0.3-0.2-0.8-0.5-0.9-0.2-0.1-0.3 0-0.4 0.1-0.3 0.3-0.5 0.6-0.8 0.9 0 0.1-0.1 0.1-0.1 0.2-0.1 0.2 0 0.4 0.2 0.4 0.1 0 0.3 0 0.4 0.1 0.4 0 0.7-0.1 1-0.4z m0-3.3c0-0.2-0.2-0.4-0.4-0.4s-0.5 0.2-0.4 0.5c0 0.2 0.2 0.4 0.5 0.4 0.1-0.1 0.3-0.3 0.3-0.5z",
    R: "M16 21.1c-4.9 0-8.9-2.7-8.9-6s4-6 8.9-6 8.9 2.7 8.9 6-4 6-8.9 6z m1.4-9.7c-3.8 0-6.8 1.9-6.8 4.1s3 4.1 6.8 4.1 6.5-1.2 6.5-4.1-2.8-4.1-6.5-4.1zM20.7 18.4s0.5 0.1 0.8 0.3c0.1 0.1 0.3 0.2 0.5 0.3s0.2 0.3 0.2 0.3l2.1 3.6-3.4 0-1.7-3s-0.3-0.6-0.5-0.8c-0.2-0.1-0.2-0.2-0.4-0.2h-0.8v4l-3.1 0v-10.1h6.2s2.8 0.1 2.8 2.7-2.7 2.9-2.7 2.9z m-1.3-3.4l-1.9 0 0 1.7 1.9 0s0.8 0 0.8-0.9c0-0.8-0.8-0.8-0.8-0.8z",
    swift: "M9.6 11c0-0.1-0.1-0.1-0.1-0.2-0.2-0.3-0.5-0.6-0.7-0.9-0.4-0.4-0.7-0.7-0.9-1.1 0.3 0.3 0.7 0.6 1 0.8 0.2 0.1 0.3 0.3 0.5 0.4 0.4 0.3 0.7 0.6 1.1 0.9 0.4 0.4 0.9 0.7 1.3 1 0.5 0.4 1 0.8 1.5 1.1 0.8 0.6 1.6 1.1 2.4 1.7v-0.1c-0.6-0.7-1.2-1.4-1.9-2.1-0.4-0.5-0.8-1-1.2-1.4-0.3-0.4-0.7-0.9-1-1.3 0-0.1-0.1-0.1-0.1-0.2l-0.9-1.2c-0.1-0.2-0.3-0.4-0.4-0.7 0.5 0.4 0.9 0.9 1.4 1.3 0.5 0.5 1.1 1 1.6 1.5 0.4 0.3 0.8 0.7 1.2 1l1.2 0.9c0.3 0.2 0.5 0.4 0.8 0.6 1.1 0.8 2.2 1.6 3.4 2.4 0.1 0.1 0.2 0.1 0.2-0.1 0.4-1 0.5-2 0.5-3.1 0-0.9-0.2-1.9-0.5-2.7 0-0.2-0.1-0.5-0.2-0.8-0.2-0.4-0.4-0.9-0.7-1.3-0.1-0.4-0.4-0.8-0.7-1.1 0-0.1-0.1-0.1-0.1-0.2 0.4 0.2 0.7 0.4 1 0.6 1.5 1.1 2.7 2.4 3.7 3.9 0.3 0.6 0.7 1.3 0.9 1.9 0.4 1 0.7 2.1 0.7 3.2v0.1c0 0.4 0 0.9-0.1 1.3s-0.1 0.8-0.2 1.2c0 0.1 0 0.2 0.1 0.3 0.8 1 1.3 2.1 1.5 3.3 0.1 0.3 0.1 0.6 0.1 1 0 0.3 0 0.5-0.1 0.8 0 0.1 0 0.1-0.1 0.1s-0.1-0.1-0.1-0.1c-0.4-0.8-1-1.4-1.9-1.5-0.8-0.2-1.5 0-2.2 0.3-0.5 0.2-0.9 0.5-1.3 0.6-1.4 0.6-2.9 0.8-4.4 0.6-1-0.1-2-0.3-3-0.7h-0.1c-0.6-0.3-1.2-0.5-1.8-0.8-2-1.1-3.6-2.6-4.9-4.5l-0.1-0.1c0.1 0 0.1 0 0.2 0.1 0.3 0.2 0.6 0.4 1 0.6 0.4 0.2 0.8 0.5 1.2 0.6 0.5 0.3 1.1 0.5 1.7 0.6 0.1 0.1 0.1 0 0.2 0.1 1 0.3 2.1 0.4 3.2 0.4 1.3-0.1 2.5-0.4 3.6-1 0.2-0.1 0.2-0.1 0-0.2-0.7-0.5-1.3-1.1-2-1.7-0.5-0.4-0.9-0.9-1.4-1.3-0.4-0.3-0.7-0.7-1-1.1-0.2-0.3-0.5-0.5-0.7-0.8-0.4-0.4-0.8-0.9-1.2-1.3-0.3-0.4-0.6-0.7-0.9-1.1 0-0.2-0.2-0.4-0.3-0.5z",
    kotlin: "M7.3 24.7l8.7-8.7 8.7 8.7zM7.3 7.3h8.7l-8.7 9.4zM16 7.3l-8.7 9.2v8.2l8.7-8.7 8.7-8.7z",
    lua: "M14.7 26c-4.8 0-8.7-3.9-8.7-8.7 0-4.8 3.9-8.8 8.9-8.7 4.7 0.1 8.5 3.9 8.5 8.7 0 4.8-3.9 8.7-8.7 8.7z m3.6-14.9c-1.4 0-2.6 1.2-2.6 2.6 0 1.4 1.1 2.6 2.6 2.6 1.4 0 2.6-1.1 2.6-2.6 0-1.4-1.1-2.6-2.6-2.6z m5.1 0c-1.4 0-2.6-1.1-2.5-2.6 0-1.4 1.1-2.5 2.6-2.5 1.4 0 2.5 1.2 2.5 2.6 0 1.4-1.2 2.5-2.6 2.5z",
    vue: "M16 15.9l4.2-7.4h-2.2l-2 3.5-2-3.5h-2.2zM21.2 8.5l-5.2 9-5.2-9h-3.4l8.6 15 8.6-15z",
    xml: "M9.7 9.6c7.2-0.1 12.9 6.2 12.7 12.7h-2.6c-0.1-2.8-1-5.1-2.9-7.1s-4.4-2.9-7.1-2.9c-0.1-0.9-0.1-1.8-0.1-2.7z m8.6 12.8h-2.6c-0.1-0.5-0.2-1.1-0.3-1.6-0.8-2.4-2.3-3.8-4.8-4.3-0.2-0.1-0.4-0.1-0.7-0.1-0.2 0-0.2-0.1-0.2-0.2v-2.5c2.1 0 3.9 0.7 5.5 2 2 1.8 3 4 3.1 6.7z m-5.1-1.8c0 1-0.8 1.8-1.8 1.8s-1.7-0.8-1.8-1.8c0-1 0.8-1.8 1.8-1.8s1.8 0.8 1.8 1.8z",
    db: "M16.4 14c-2.4 0-4.7-0.1-7-0.6-0.6-0.1-1.1-0.4-1.7-0.6-0.3-0.1-0.4-0.3-0.4-0.6v-3.5c0-0.2 0.1-0.4 0.3-0.4 0.7-0.3 1.3-0.6 2-0.7 2.5-0.6 4.9-0.6 7.4-0.6 2 0 4.1 0.2 6 0.7 0.4 0.1 0.9 0.3 1.3 0.5 0.3 0.1 0.4 0.3 0.4 0.6v3.5c0 0.2-0.2 0.4-0.3 0.5-0.4 0.2-0.8 0.4-1.2 0.5-1.4 0.2-2.8 0.5-4.2 0.6-0.9 0.1-1.8 0-2.6 0.1z m8.3 0.2v3.6c0 0.2-0.3 0.5-0.5 0.5-0.6 0.2-1.3 0.5-1.9 0.6-2.8 0.5-5.7 0.6-8.6 0.5-1.6-0.1-3.3-0.2-4.9-0.7-0.4-0.1-0.8-0.3-1.2-0.5-0.2-0.1-0.3-0.3-0.3-0.5v-3.5c2.9 1 5.8 1.1 8.7 1.1 2.9 0.1 5.8-0.1 8.7-1.1z m0 5.6v3.5c0 0.2-0.3 0.5-0.5 0.6-0.8 0.3-1.6 0.6-2.4 0.7-4 0.6-8 0.6-12.1-0.1-0.7-0.1-1.4-0.4-2-0.6-0.3-0.1-0.4-0.3-0.4-0.7v-3.4c2.8 1 5.7 1.1 8.7 1.1 2.9 0 5.8-0.1 8.7-1.1z",
    csv: "M7 7.1v17.8h18v-17.8h-18z m2.9 3.7h5.1v1.3h-5.1v-1.3z m7 0h5.1v1.3h-5.1v-1.3z m-7 3h5.1v1.3h-5.1v-1.3z m7 0h5.1v1.3h-5.1v-1.3z m-7 3h5.1v1.3h-5.1v-1.3z m7 0h5.1v1.3h-5.1v-1.3z m-7 3h5.1v1.3h-5.1v-1.3z m7 0h5.1v1.3h-5.1v-1.3z",
    xls: "M26 9.3v13.6c0 0.1-0.1 0.2-0.1 0.3-0.2 0.3-0.5 0.5-0.8 0.5h-7.7v2c-0.3-0.1-0.7-0.1-1-0.2-0.7-0.1-1.5-0.3-2.2-0.4-0.8-0.1-1.6-0.3-2.4-0.4-0.8-0.1-1.6-0.3-2.4-0.4-0.7-0.1-1.5-0.3-2.2-0.4-0.4-0.1-0.7-0.1-1.1-0.2v-14.7c0.1 0 0.3-0.1 0.4-0.1 0.7-0.5 1.5-0.7 2.3-0.8 0.7-0.1 1.4-0.3 2-0.4 0.6-0.1 1.3-0.2 1.9-0.4 0.7-0.1 1.5-0.3 2.2-0.4 0.8-0.1 1.5-0.3 2.3-0.4h0.1v1.9h7.8c0.4 0 0.8 0.3 0.9 0.7v0.2z m-0.8-0.1h-7.9v1.2h2.7v1.7h-2.7v0.6h2.7v1.7h-2.7v0.6h2.7v1.7h-2.7v0.7h2.8v1.7h-2.8v0.6h2.7v1.7h-2.7v1.2h7.9v-13.4z m-10.5 11.5s0-0.1-0.1-0.1c-0.7-1.4-1.5-2.8-2.2-4.2v-0.2c0.7-1.4 1.4-2.7 2.2-4.1v-0.1h-0.1c-0.2 0-0.5 0-0.7 0.1-0.3 0-0.6 0-1 0.1-0.1 0-0.1 0-0.1 0.1-0.3 0.6-0.5 1.1-0.8 1.7-0.2 0.5-0.4 0.9-0.6 1.4-0.1-0.2-0.1-0.5-0.2-0.7-0.3-0.7-0.6-1.5-0.9-2.2-0.1-0.2-0.1-0.2-0.3-0.2-0.4 0-0.8 0.1-1.2 0.1h-0.4v0.1c0.1 0.2 0.2 0.5 0.3 0.7l1.5 3v0.1c-0.6 1.2-1.3 2.4-1.9 3.6 0 0.1-0.1 0.1-0.1 0.2h0.6c0.4 0 0.7 0.1 1.1 0.1 0.1 0 0.1 0 0.1-0.1 0.3-0.6 0.6-1.2 0.9-1.9 0.1-0.3 0.3-0.6 0.4-0.9 0-0.1 0-0.2 0.1-0.3v0.1c0.1 0.2 0.1 0.4 0.2 0.5 0.4 0.8 0.7 1.6 1.1 2.5 0.1 0.1 0.1 0.2 0.3 0.2 0.5 0 1 0.1 1.5 0.1 0.1 0.3 0.2 0.3 0.3 0.3zM23.9 10.4v1.7h-3.1v-1.7h3.1z m-3.1 11.2v-1.7h3.1v1.7h-3.1z m0-4.7v-1.7h3.1v1.7h-3.1z m3.1-4.1v1.7h-3.1v-1.7h3.1z m0 4.8v1.7h-3.1v-1.7h3.1z",
    notebook: "M19.5 7c1.1 0 2 0.9 2 2v14a2 2 0 0 1-2 2h-9.5a2 2 0 0 1-2-2v-14c0-1.1 0.9-2 2-2h9.5z m2.9 11.7h0.7c0.3 0 0.6 0.3 0.6 0.6l0.1 0.1v1.3a0.7 0.7 0 0 1-0.6 0.7l-0.1 0h-0.7v-2.7h0.7-0.7z m0-3.6h0.7c0.3 0 0.6 0.3 0.6 0.6l0.1 0.1v1.3a0.7 0.7 0 0 1-0.6 0.7l-0.1 0h-0.7v-2.7h0.7-0.7z m0-3.6h0.7c0.3 0 0.6 0.3 0.6 0.6l0.1 0.1v1.3a0.7 0.7 0 0 1-0.6 0.7l-0.1 0h-0.7v-2.7h0.7-0.7z m-4.7-1.4h-5.9a0.7 0.7 0 0 0-0.6 0.6l0 0.1v1.4c0 0.3 0.2 0.6 0.5 0.6l0.1 0.1h5.9a0.7 0.7 0 0 0 0.6-0.6l0.1-0.1v-1.4a0.7 0.7 0 0 0-0.7-0.7z",
    image: "M21.3 17.2c1 0 1.8-0.8 1.8-1.8s-0.8-1.8-1.8-1.8-1.8 0.8-1.8 1.8 0.8 1.8 1.8 1.8z m-11.1-5.5v12.4h15.3v-12.4h-15.3z m0.7 0.7h13.9v10.8l-3.6-4.1-2.2 2.6-4.4-4.7-3.7 4.6v-9.2z m9.8-4.5h-14.2v10.8h1.9v-9.1h12.3v-1.7z",
    svg: "M11.5 11.4h5.5c0-2-2.3-4.9-5.1-4.9s-5.3 2.4-5.3 5.2 2.9 5.2 4.9 5.2v-5.5zM13.6 13.7h11.8v11.8h-11.8z",
    pdf: "M7 22.9c0.1-0.6 0.5-1 0.9-1.4 0.5-0.5 1.1-0.8 1.8-1.2 0.7-0.4 1.4-0.7 2.1-1 0.1 0 0.2-0.1 0.2-0.2 0.6-1.2 1.2-2.4 1.7-3.6 0.3-0.7 0.5-1.4 0.8-2.1v-0.1c-0.3-0.7-0.6-1.5-0.7-2.3-0.2-0.8-0.2-1.6-0.1-2.4 0.1-0.5 0.4-0.9 0.8-1.3 0.1-0.1 0.3-0.1 0.5-0.1h0.8c0.2 0 0.4 0.1 0.5 0.3 0.3 0.2 0.5 0.5 0.7 0.8 0.2 0.4 0.2 0.8 0.3 1.2 0 1.2-0.2 2.3-0.4 3.4-0.1 0.4-0.2 0.7-0.3 1.1v0.1c0.6 1.1 1.4 2.1 2.2 3 0.1 0.1 0.1 0.1 0.3 0.1 1.1-0.2 2.2-0.2 3.2-0.2 0.6 0 1.3 0.1 1.9 0.4 0.3 0.2 0.6 0.4 0.8 0.7 0.1 0.2 0.2 0.4 0.2 0.6v0.7c0 0.2-0.1 0.4-0.3 0.5-0.2 0.2-0.4 0.5-0.8 0.5-0.2 0-0.5 0.1-0.7 0.1-1.6 0.1-2.9-0.4-4.2-1.3-0.2-0.2-0.5-0.4-0.7-0.6-0.1 0-0.1-0.1-0.2-0.1-0.6 0.1-1.2 0.2-1.8 0.4-0.8 0.2-1.6 0.5-2.4 0.7-0.1 0-0.1 0.1-0.2 0.1-0.5 0.9-1.1 1.8-1.7 2.6-0.5 0.6-1.1 1.2-1.7 1.7-0.3 0.2-0.7 0.4-1.1 0.5h-0.8c-0.2 0-0.3 0-0.5-0.1-0.5-0.2-0.9-0.6-1-1.1-0.1 0-0.1-0.2-0.1-0.4z m8.8-7c-0.3 0.8-0.7 1.6-1 2.4l2.4-0.6c-0.5-0.6-1-1.3-1.4-1.8z m4.3 2.6c0.6 0.4 1.3 0.7 2 0.9 0.3 0.1 0.5 0 0.7-0.1 0.2-0.1 0.3-0.4 0.1-0.5 0-0.1-0.1-0.1-0.2-0.1-0.2-0.1-0.5-0.1-0.8-0.2-0.6-0.1-1.2-0.1-1.8 0z m-9.4 2.8s-0.1 0 0 0c-0.6 0.3-1.2 0.7-1.7 1.1-0.3 0.2-0.5 0.5-0.7 0.8v0.2c0.1 0.1 0.1 0.1 0.2 0.1 0.3-0.2 0.5-0.4 0.7-0.5 0.6-0.5 1-1.1 1.5-1.7z m4.3-10.1c0.1 0 0.1 0 0 0 0.2-0.6 0.3-1.2 0.3-1.7 0-0.3 0-0.6-0.1-0.9 0-0.1-0.1-0.1-0.2-0.1s-0.1 0.1-0.2 0.1c-0.2 0.3-0.2 0.6-0.2 1 0 0.3 0 0.5 0.1 0.8 0.2 0.2 0.2 0.5 0.3 0.8z",
    zip: "M22.6 24.4h-13.2c-0.2 0-0.4-0.2-0.4-0.4v-15.9c0-0.2 0.2-0.4 0.4-0.4h13.2c0.2 0 0.4 0.2 0.4 0.4v15.9c0 0.2-0.2 0.4-0.4 0.4zM15.7 7.6h0.6v10.2h-0.6zM15.9 8.3h1.6v0.5h-1.6z m0 1.1h1.6v0.6h-1.6z m0 1.2h1.6v0.5h-1.6z m0 1.1h1.6v0.6h-1.6z m0 1.2h1.6v0.6h-1.6z m0 1.2h1.6v0.5h-1.6z m0 1.1h1.6v0.6h-1.6z m0 1.2h1.6v0.5h-1.6zM14.5 8.8h1.6v0.6h-1.6z m0 1.2h1.6v0.5h-1.6z m0 1.1h1.6v0.6h-1.6z m0 1.2h1.6v0.6h-1.6z m0 1.2h1.6v0.5h-1.6z m0 1.1h1.6v0.6h-1.6z m0 1.2h1.6v0.5h-1.6z m0-8.2h1.6v0.6h-1.6z m0 9.3h1.6v0.6h-1.6z m3.5 4.3c-0.1-0.7-0.3-1.4-0.4-2.1 0 0 0 0 0-0.1-0.2-0.4-0.7-0.5-1.6-0.5-0.9 0-1.4 0.1-1.6 0.5 0 0.1 0 0.1 0 0.1-0.1 0.7-0.3 1.4-0.4 2.1 0 0.5 0.4 0.8 1.1 0.9 0.3 0 0.6 0 0.9 0h0c0.3 0 0.6 0 0.9 0 0.7-0.1 1.1-0.4 1.1-0.9z m-2-0.8h0c-0.5 0-0.9-0.2-0.9-0.6 0-0.4 0.3-0.7 0.9-0.7v0h0v0c0.6 0 0.9 0.3 0.9 0.7 0 0.4-0.4 0.6-0.9 0.6z",
    font: "M21.1 18.3h-3.3l-0.4 0.9c-0.1 0.3-0.2 0.5-0.2 0.7 0 0.3 0.1 0.5 0.3 0.6 0.1 0.1 0.4 0.1 0.9 0.2v0.3h-3.1v-0.3c0.3-0.1 0.6-0.2 0.8-0.4s0.5-0.7 0.8-1.4l3.3-7.4h0.1l3.3 7.6c0.3 0.7 0.6 1.2 0.8 1.4 0.2 0.1 0.4 0.2 0.7 0.2v0.3h-4.5v-0.3h0.4c0.4 0 0.6-0.1 0.8-0.2 0.1-0.1 0.2-0.2 0.2-0.3v-0.3s-0.1-0.2-0.2-0.5l-0.7-1.1z m-0.2-0.6l-1.4-3.2-1.4 3.2h2.8zM6.7 22.4c0.5 0 0.9-0.3 1.2-0.7 0.2-0.3 0.5-0.8 0.8-1.7l4.4-10.9h0.6l4.5 10.5c0.5 1.2 0.9 1.9 1.1 2.3s0.6 0.5 1.1 0.5v0.5h-6.5v-0.5c0.7 0 1.1-0.1 1.3-0.2 0.2-0.1 0.3-0.3 0.3-0.6 0-0.2-0.1-0.4-0.2-0.7-0.1-0.2-0.2-0.4-0.3-0.7l-0.5-1.2h-4.5c-0.3 0.8-0.5 1.3-0.6 1.6-0.2 0.5-0.3 0.9-0.3 1.1 0 0.3 0.2 0.5 0.6 0.6 0.2 0.1 0.6 0.1 1 0.1v0.5h-4v-0.5z m7.5-4.2l-1.9-4.6h-0.2l-1.8 4.6h3.9z",
    docker: "M14.3 9.1h1.9v1.8h-1.9z m0 2.1h1.9v1.9h-1.9z m0 2.3h1.9v1.9h-1.9z m-2.2-2.3h1.9v1.9h-1.9z m0 2.3h1.9v1.9h-1.9z m-2.3-2.3h1.9v1.9h-1.9z m0 2.3h1.9v1.9h-1.9z m-2.1 0h1.8v1.9h-1.8z m8.8 0h1.9v1.9h-1.9z m9.7 0.3c-0.4-0.1-0.9-0.2-1.3-0.2-0.4 0.1-0.7-0.1-0.9-0.6-0.2-0.4-0.5-0.8-0.9-1.1-0.5-0.7-1.1-0.5-1.4 0.3-0.2 0.6-0.2 1.4-0.1 2.1 0.2 0.8 0.1 1-0.7 1.2-1.1 0.3-15.4 0.2-15.4 0.2-0.2 0-0.3 0.4-0.3 0.9s0.1 1.9 0.4 2.6c0.9 2 2.5 3.6 4.9 3.7h4.2c2.8-0.1 5-1.4 6.8-3.4 0.8-0.8 1.5-1.8 1.9-2.8 0.2-0.4 0.5-0.6 0.9-0.7 0.6 0 1.2-0.1 1.7-0.5 0.1-0.2 0.3-0.4 0.4-0.5 0.6-0.5 0.5-1-0.2-1.2z m-14.1 4.8c0.4 0 0.8 0.3 0.8 0.8s-0.3 0.7-0.8 0.7c-0.4 0-0.8-0.3-0.8-0.7s0.4-0.8 0.8-0.8z m-4.6 2.1c0.7-0.1 1.5 0.1 2.1-0.1 0.9-0.3 1.6-0.2 2 0.7 0.3 0.6 1 0.9 1.6 1.3-2 0.2-4.3-0.5-5.7-1.9z",
    terraform: "M13.1 8.9l5.7 3.5v7l-5.7-3.5v-7z m6.4 3.5v7l6.1-3.5v-7l-6.1 3.5z m-13.1-7.2v6.7l6 3.4v-6.8l-6-3.3z m6.7 18.2l5.7 3.4v-6.7 0l-5.7-3.5v6.8z",
    git: "M7 16.2v-0.3c0.1-0.5 0.4-0.7 0.7-1.1l4.8-4.8 0.2-0.2s0.1 0 0.1 0.1l1.8 1.8c0.1 0.1 0.1 0.2 0 0.3-0.1 0.6 0.1 1.2 0.6 1.5 0.2 0.1 0.2 0.2 0.2 0.4v4.4c0 0.2-0.1 0.3-0.2 0.4-0.5 0.3-0.8 0.9-0.6 1.5 0.2 0.6 0.7 1 1.3 1 0.6 0 1.1-0.4 1.3-0.9 0.2-0.6 0-1.2-0.5-1.6-0.2-0.1-0.2-0.2-0.2-0.4v-4.5h0.1l1.6 1.6c0.1 0.1 0.1 0.2 0.1 0.2v0.6c0.1 0.8 0.8 1.3 1.6 1.2 0.8-0.1 1.4-0.9 1.2-1.7-0.1-0.7-0.9-1.2-1.6-1.1-0.1 0-0.2 0-0.4-0.1l-1.7-1.7c-0.1-0.1-0.1-0.2-0.1-0.3 0.2-0.9-0.7-1.8-1.6-1.6-0.1 0-0.3 0-0.3-0.1-0.6-0.6-1.2-1.2-1.8-1.7-0.1-0.1-0.1-0.2 0-0.3 0.5-0.4 0.9-0.9 1.3-1.3 0.6-0.6 1.2-0.6 1.8 0l7.6 7.6c0.6 0.6 0.6 1.2 0 1.8l-7.3 7.3c-0.3 0.3-0.6 0.7-1.1 0.8h-0.2c-0.2-0.1-0.5-0.2-0.7-0.4-0.6-0.6-1.3-1.2-1.9-1.9l-5.5-5.5c-0.1-0.3-0.5-0.6-0.6-1z",
    npm: "M5.2 11.8v7.2h6.1v1.2h4.8v-1.1h10.7v-7.3h-21.6z m5.9 6h-1.1v-3.5h-1.2v3.5h-2.4v-4.8h4.7v4.8z m6 0h-2.4v1.3h-2.5v-6h4.8c0.1 1.5 0.1 3.1 0.1 4.7z m8.4 0h-1.1v-3.5h-1.2v3.5h-1.3v-3.5h-1.1v3.5h-2.5v-4.8h7.2v4.8z m-9.6-3.5h-1.2v2.3h1.2v-2.3z",
    makefile: "M10.2 7l-3.2 0.8v16h4.2v-9.9l3.6 3.9h2.4l3.6-3.9v9.9h4.2v-16l-3.2-0.8-5.8 6.3-5.8-6.3z",
    license: "M18.5 13c-0.1-2-1.7-3.5-3.9-3.6h-1.4c-0.1-1.2 0.3-2.9 2.3-3.1 0.9-0.1 1.6 0.1 2.3 0.8 0.6 0.6 0.7 1.4 0.7 2.3 0 0 0 0.2 0.1 0.3l0.9 0.9c0.3-0.9 0.3-1.7 0.1-2.6-0.5-1.7-1.9-2.7-3.7-2.8-1 0-2 0.2-2.7 0.9-1.3 1.3-1.8 4 0.1 5.8 0.2 0.3 0.6 0.5 1 0.7 0.5 0.1 0.9-0.2 0.9-0.6 0-0.4-0.2-0.7-0.7-0.8-0.1 0-0.2-0.1-0.3-0.2v0c0.4-0.1 0.9 0 1.1 0.2 0.3 0.3 0.4 0.7 0.3 1.2-0.2 0.6-0.7 0.9-1.5 0.7-1-0.3-1.7-0.9-2.2-1.9 0-0.2-0.2-0.5-0.3-0.8-0.7 0.6-1.3 1.3-1.4 2.3-0.4 1.6 0 3.1 1.3 4.2 0.1 0.1 0.2 0.2 0.1 0.4-0.1 0.7-0.2 1.4-0.4 2.1-0.3 1.6-0.5 3.2-0.8 4.8-0.1 0.4-0.1 1 0 1.5 0.1 0.3 0.3 0.6 0.8 0.8 0.1-0.4 0.1-0.7 0.2-1.1 0.3-1.6 0.5-3.1 0.7-4.7 0.2-1 0.3-2 0.5-3 0-0.1 0.1-0.2 0.3-0.2 0.2 0 0.2 0.2 0.2 0.3-0.1 1-0.3 1.9-0.5 2.8-0.3 2-0.7 3.9-0.9 5.9 0 0.1 0.1 0.2 0.1 0.2 0.4 0 0.8 0.1 1.3 0.1 0.4 0 0.8-0.4 1.1-0.8 0.3-0.2 0.3-0.6 0.1-1-0.1-0.1-0.2-0.2-0.2-0.3-0.3-0.4-0.2-0.6 0.2-0.8 0.1-0.1 0.3-0.1 0.4-0.2 0.2-0.1 0.3-0.4 0.1-0.6-0.3-0.3-0.5-0.5-0.8-0.7-0.2-0.2-0.1-0.6 0.1-0.7 0.3-0.2 0.7-0.3 1-0.5 0.1-0.1 0.2-0.2 0.1-0.4-0.1-0.1-0.2-0.2-0.3-0.4-0.3-0.3-0.2-0.8 0.1-1 0.1-0.1 0.2-0.1 0.3-0.1 0.2-0.1 0.3-0.2 0.3-0.4 0-0.3 0.1-0.6 0.1-0.9 0-0.1 0.1-0.3 0.2-0.3 0.3-0.3 0.7-0.5 1-0.7 1.4-1 1.8-2.4 1.6-4z m3.4 10.8c0-0.2-0.1-0.4-0.3-0.4-0.2 0-0.5 0-0.6-0.3-0.1-0.3-0.1-0.5 0-0.8 0.2-0.4 0.1-0.7-0.4-0.8-0.2 0-0.4-0.1-0.6-0.1-0.2 0-0.3-0.1-0.3-0.3 0-0.1-0.1-0.3-0.1-0.5 0-0.3 0.2-0.5 0.4-0.7 0.2-0.3 0.2-0.4-0.1-0.6-0.1 0-0.3-0.1-0.4-0.2-0.4-0.2-0.4-0.4-0.2-0.8 0.1-0.1 0.2-0.2 0.2-0.3 0.2-0.2 0.2-0.3 0.1-0.5-0.1-0.2-0.2-0.5-0.4-0.7-0.1-0.2-0.1-0.4 0-0.6 0.8-1.5 1-3 0.3-4.6-0.5-1-1.3-1.7-2.5-2l-0.1 0.1c0.1 0.1 0.2 0.3 0.3 0.4 1.2 0.9 1.8 2.2 1.8 3.7 0 1.6-0.6 2.9-2.1 3.9-0.1 0.1-0.2 0.3-0.1 0.5 0.3 1 0.6 1.8 1 2.8 0.7 1.7 1.5 3.4 2.3 5.2 0.1 0.1 0.1 0.2 0.2 0.2 1.2-0.5 1.8-1.6 1.6-2.6z m-5.6-5.6c-0.1 0.4-0.1 0.7-0.2 1 0 0.1-0.1 0.3 0 0.5 0.7 1.6 1.3 3.3 2 4.9 0.2 0.5 0.4 1 0.9 1.4 0.2 0 0.4 0.1 0.5 0.2l0.1-0.1c-1.1-2.6-2.2-5.2-3.3-7.9z",
    lock: "M21.8 15v7.8h-11.6v-7.8h1.9v-0.1c0-0.6 0-1.2 0-1.8 0-0.2 0-0.4 0.1-0.6 0.3-2.1 2.3-3.6 4.4-3.2 1.9 0.3 3.3 1.9 3.3 3.8v1.9c0.6 0 1.3 0 1.9 0z m-3.8 0c0 0 0 0 0-0.1 0-0.6 0-1.2 0-1.9 0-0.1-0.1-0.2-0.1-0.3-0.2-1-1.1-1.6-2.1-1.5-1 0.1-1.7 0.9-1.7 1.9v1.9h3.9z"
  };
  var NAMES = {
    "license license.md license.txt copying notice": ["license", "yellow"],
    "dockerfile docker-compose.yml docker-compose.yaml compose.yaml .dockerignore": ["docker", "blue"],
    "makefile gnumakefile cmakelists.txt justfile": ["makefile", "orange"],
    ".gitignore .gitattributes .gitmodules": ["git", "grey"],
    "package.json package-lock.json .npmrc": ["npm", "red"],
    "pom.xml": ["xml", "red"],
    ".editorconfig .env .env.example .gitconfig": ["config", "grey"],
    ".bashrc .zshrc .profile": ["shell", "green"]
  };
  var ENDS = {
    "py pyi pyw": ["python", "blue"],
    "ts mts cts": ["typescript", "blue"],
    "js mjs cjs": ["javascript", "yellow"],
    "tsx jsx": ["react", "blue"],
    "json jsonc jsonl json5": ["json", "yellow"],
    "md mdx markdown": ["markdown", "blue"],
    "html htm": ["html", "orange"],
    "css less": ["css", "blue"],
    "scss sass": ["sass", "pink"],
    "yml yaml": ["yml", "purple"],
    "toml ini cfg conf env properties": ["config", "grey"],
    "sh bash zsh fish": ["shell", "green"],
    "ps1 psm1 bat cmd": ["powershell", "blue"],
    go: ["go2", "blue"],
    rs: ["rust", "grey"],
    "java class jar": ["java", "red"],
    c: ["c", "blue"],
    h: ["c", "purple"],
    "cpp cc cxx": ["cpp", "blue"],
    "hpp hh hxx": ["cpp", "purple"],
    cs: ["c-sharp", "blue"],
    "rb erb": ["ruby", "red"],
    php: ["php", "purple"],
    "r rmd": ["R", "blue"],
    swift: ["swift", "orange"],
    "kt kts": ["kotlin", "orange"],
    lua: ["lua", "blue"],
    vue: ["vue", "green"],
    "xml xsd xsl": ["xml", "orange"],
    "sql db sqlite sqlite3 duckdb": ["db", "pink"],
    "csv tsv parquet": ["csv", "green"],
    "xls xlsx": ["xls", "green"],
    ipynb: ["notebook", "blue"],
    "png jpg jpeg gif webp bmp ico avif": ["image", "purple"],
    svg: ["svg", "purple"],
    pdf: ["pdf", "red"],
    "zip gz tar tgz xz 7z whl": ["zip", "red"],
    "ttf otf woff woff2": ["font", "red"],
    "tf tfvars": ["terraform", "purple"],
    lock: ["lock", "green"]
  };
  var flat = (all3) => new Map(Object.entries(all3).flatMap(([names5, kind]) => names5.split(" ").map((n3) => [n3, kind])));
  var names = flat(NAMES);
  var ends = flat(ENDS);
  var kindOf = (path) => {
    const name = path.slice(path.lastIndexOf("/") + 1).toLowerCase();
    const dot = name.lastIndexOf(".");
    return names.get(name) ?? (dot > 0 ? ends.get(name.slice(dot + 1)) : void 0);
  };
  var TypeIcon = (p) => {
    const kind = () => kindOf(p.path);
    var _el$ = _tmpl$6();
    var _el$2 = _el$.firstChild;
    effect2(() => {
      return {
        e: readShallow(["ft", kind()?.[1] ?? "none"]),
        t: ICON[kind()?.[0] ?? "plain"]
      };
    }, ({ e, t }, _p$) => {
      className(_el$, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$2, "d", t);
    });
    return _el$;
  };
  var FOLDER2 = "M1 3.4c0-.4.3-.7.7-.7h4.2c.2 0 .4.1.6.2L8.2 4.6h6.1c.4 0 .7.3.7.7v7.3c0 .4-.3.7-.7.7H1.7c-.4 0-.7-.3-.7-.7z";
  var OPEN = "M1 3.4c0-.4.3-.7.7-.7h4.2c.2 0 .4.1.6.2L8.2 4.6h5c.4 0 .7.3.7.7v.9H3.9c-.6 0-1.1.4-1.3.9L1 11.2zM4.1 7.3h11.2c.4 0 .7.4.5.8l-1.6 4.7c-.1.3-.4.5-.7.5H1.9c-.4 0-.6-.4-.5-.7l1.9-4.8c.1-.3.4-.5.8-.5z";
  var PLUS = "M7.3 6.4h1.4v2h2v1.4h-2v2H7.3v-2h-2V8.4h2z";
  var FolderIcon = (p) => (() => {
    var _el$3 = _tmpl$23();
    var _el$4 = _el$3.firstChild;
    effect2(() => p.open ? OPEN : p.add ? FOLDER2 + PLUS : FOLDER2, (_v$, _$p) => {
      _v$ !== _$p && setAttribute(_el$4, "d", _v$);
    });
    return _el$3;
  })();

  // src/app/dialogList.tsx
  var _tmpl$7 = /* @__PURE__ */ template(`<div class=dl-find><input type=text role=combobox aria-expanded=true aria-controls=dlRows aria-autocomplete=list spellcheck=false autocomplete=off>`);
  var _tmpl$24 = /* @__PURE__ */ template(`<div class=dl-rows id=dlRows role=listbox>`);
  var _tmpl$32 = /* @__PURE__ */ template(`<div class=dl-none>`);
  var _tmpl$42 = /* @__PURE__ */ template(`<div class=dl-row role=option><!><span class=dl-label></span><span class=dl-about></span><!>`);
  var _tmpl$52 = /* @__PURE__ */ template(`<span class=dl-tick>`);
  var _tmpl$62 = /* @__PURE__ */ template(`<span class=dl-ico>`);
  var _tmpl$72 = /* @__PURE__ */ template(`<span class=dl-btns>`);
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
    const [find2, setFind] = createSignal2(""), [want2, setAt4] = createSignal2(0), [from4, setFrom2] = createSignal2(0);
    const found3 = createMemo2(() => {
      const words3 = find2().toLowerCase().split(/\s+/).filter(Boolean);
      if (!words3.length) return items2();
      const has = (text3) => words3.every((w) => text3.toLowerCase().includes(w));
      const hits = items2().filter((i) => has(`${i.label} ${i.about ?? ""} ${i.value}`));
      return [...hits.filter((i) => has(i.label)), ...hits.filter((i) => !has(i.label))];
    });
    const at6 = () => Math.max(0, Math.min(want2(), found3().length - 1));
    const first5 = () => Math.max(0, Math.min(from4(), found3().length - slots()));
    const shown6 = createMemo2(() => found3().slice(first5(), first5() + slots()));
    const go2 = (to) => {
      const n3 = found3().length, on2 = n3 ? (to + n3) % n3 : 0;
      setFrom2(on2 < first5() ? on2 : on2 >= first5() + slots() ? on2 - slots() + 1 : first5());
      setAt4(on2);
      flush();
    };
    return {
      find: find2,
      found: found3,
      shown: shown6,
      first: first5,
      at: at6,
      go: go2,
      now: () => found3()[at6()],
      more: () => found3().length - shown6().length,
      type: (text3) => {
        setFind(text3);
        setAt4(0);
        setFrom2(0);
        flush();
      },
      /** True: the key was for the list. */
      key: (e) => {
        const step2 = {
          ArrowDown: 1,
          ArrowUp: -1,
          PageDown: slots(),
          PageUp: -slots()
        }[e.key];
        if (!step2) return false;
        e.preventDefault();
        go2(Math.abs(step2) === 1 ? at6() + step2 : Math.max(0, Math.min(at6() + step2, found3().length - 1)));
        return true;
      }
    };
  }
  var Filter = (p) => (() => {
    var _el$ = _tmpl$7();
    var _el$2 = _el$.firstChild;
    insert(_el$, createComponent(Icon2, { name: "search" }), _el$2);
    _el$2.addEventListener("input", (e) => p.rows.type(e.currentTarget.value));
    effect2(() => {
      return {
        e: p.rows.now() ? "dl" + p.rows.at() : void 0,
        t: p.name,
        a: p.hint,
        o: p.rows.find(),
        i: heldRead2()
      };
    }, ({ e, t, a, o, i }, _p$) => {
      e !== _p$?.e && setAttribute(_el$2, "aria-activedescendant", e);
      t !== _p$?.t && setAttribute(_el$2, "aria-label", t);
      a !== _p$?.a && setAttribute(_el$2, "placeholder", a);
      (o !== _p$?.o || !i) && (_el$2.value = o ?? "");
    });
    return _el$;
  })();
  var RowIcon = (p) => memo(() => {
    return memo(() => {
      return p.item.icon === "file";
    })() ? createComponent(TypeIcon, { get path() {
      return p.item.value;
    } }) : createComponent(Show, {
      get when() {
        return p.item.icon === "folder" || p.item.icon === "project";
      },
      get fallback() {
        return createComponent(Icon2, { get name() {
          return p.item.icon ?? "";
        } });
      },
      get children() {
        return createComponent(FolderIcon, { get add() {
          return p.item.icon === "folder";
        } });
      }
    });
  });
  function List(p) {
    const icons = () => p.rows.found().some((i) => i.icon);
    var _el$3 = _tmpl$24();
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
      children: (i, n3) => {
        const at6 = () => p.rows.first() + n3(), on2 = () => at6() === p.rows.at(), ticked2 = () => p.ticked?.(i()) ?? false;
        var _el$5 = _tmpl$42();
        var _el$6 = _el$5.firstChild;
        var _el$7 = _el$6.nextSibling;
        var _el$8 = _el$7.nextSibling;
        var _el$9 = _el$8.nextSibling;
        _el$5.addEventListener("click", () => p.take(i()));
        _el$5.addEventListener("pointermove", () => {
          if (!on2()) p.rows.go(at6());
        });
        insert(_el$5, (() => {
          var _c$ = memo(() => {
            return !!p.ticked;
          });
          return () => {
            return _c$() ? (() => {
              var _el$10 = _tmpl$52();
              insert(_el$10, createComponent(Icon2, { name: "tick" }));
              effect2(() => !!ticked2(), (_v$, _$p) => {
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
              var _el$11 = _tmpl$62();
              insert(_el$11, createComponent(RowIcon, { get item() {
                return i();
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
              var _el$12 = _tmpl$72();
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
                      o: on2() ? "0" : "-1"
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
            e: !!on2(),
            t: "dl" + at6(),
            a: (p.ticked ? ticked2() : on2()) ? "true" : "false",
            o: i().buttons?.length ?? 0,
            i: !!(i().whole === true)
          };
        }, ({ e, t, a, o, i: i2 }, _p$) => {
          e !== _p$?.e && _el$5.classList.toggle("on", e);
          t !== _p$?.t && setAttribute(_el$5, "id", t);
          a !== _p$?.a && setAttribute(_el$5, "aria-selected", a);
          o !== _p$?.o && setStyleProperty(_el$5, "--btns", o);
          i2 !== _p$?.i && _el$8.classList.toggle("whole", i2);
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
  var load = Date.now().toString(36);
  var ids = 0;
  window.mentatPage = { take(m) {
    return (locals.get(m.type) ?? []).some((on2) => on2(m) !== false);
  } };
  function local(type3, on2) {
    locals.set(type3, [on2, ...locals.get(type3) ?? []]);
  }
  function post(m) {
    api.postMessage(m);
  }
  var piece = (word, data) => window.mentatPiece(word, data);
  function ask(m) {
    const id = `p-${load}-${++ids}`;
    return new Promise((done) => {
      waiting.set(id, (got2) => done(got2));
      post({ ...m, id });
    });
  }
  function tell(m) {
    window.dispatchEvent(new MessageEvent("message", { data: m }));
  }
  function hear(type3, on2) {
    heard.set(type3, [...heard.get(type3) ?? [], on2]);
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
    for (const on2 of heard.get(m.type) ?? []) on2(m);
  });
  var loading = /* @__PURE__ */ new Map();
  function packed(name) {
    const now6 = loading.get(name) ?? new Promise((done) => {
      const tag = document.createElement("script");
      tag.nonce = document.querySelector("script[nonce]")?.nonce ?? "";
      tag.src = `/media/${name}.min.js`;
      tag.onload = () => done();
      tag.onerror = () => {
        loading.delete(name);
        tag.remove();
        done();
      };
      document.head.append(tag);
    });
    loading.set(name, now6);
    return now6;
  }

  // src/app/YesNo.tsx
  var YesNo_exports = {};
  __export(YesNo_exports, {
    No: () => No,
    Yes: () => Yes,
    YesNo: () => YesNo,
    keySays: () => keySays
  });

  // src/shared/typing.ts
  var typed2 = 0;
  var words2 = false;
  var keys = false;
  var ended = -Infinity;
  var enter = { words: false, rest: Infinity };
  var types = (e) => (e.key.length === 1 ? !e.ctrlKey && !e.metaKey || e.getModifierState("AltGraph") : ["Backspace", "Delete", "Process", "Dead", "Unidentified"].includes(e.key)) && !(e.key === " " && e.target instanceof Element && e.target.closest("button, [role=button]"));
  window.addEventListener("keydown", (e) => {
    keys = true;
    if (types(e)) {
      typed2 = e.timeStamp;
      words2 = true;
    } else if (e.key === "Enter" && !e.repeat && !e.shiftKey && !e.isComposing) {
      enter = { words: words2, rest: e.timeStamp - ended };
      if (words2) ended = e.timeStamp;
      words2 = false;
    }
  }, true);
  window.addEventListener("pointerdown", () => {
    words2 = keys = false;
  }, true);
  var typedAt = () => typed2;
  var thisKey = (e) => e.key === "Enter" ? enter : { words: words2, rest: e.timeStamp - ended };
  function inSight(b) {
    const r = b.getBoundingClientRect();
    return r.width > 0 && r.top >= 0 && r.left >= 0 && r.bottom <= window.innerHeight && r.right <= window.innerWidth && b.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2));
  }

  // src/app/YesNo.tsx
  var _tmpl$10 = /* @__PURE__ */ template(`<button class="yn yes"><!><!><!>`);
  var _tmpl$25 = /* @__PURE__ */ template(`<span class=yn-word>`);
  var _tmpl$33 = /* @__PURE__ */ template(`<button class=yn aria-keyshortcuts=Escape><!><!>`);
  var _tmpl$43 = /* @__PURE__ */ template(`<span class=yns><!><!>`);
  var WAIT = 600;
  var SLIP = 300;
  function keySays(e, box6, since2) {
    const yes = box6?.querySelector(".yn.yes"), on2 = document.activeElement;
    if (!yes || yes.matches(":disabled") || e.isComposing || e.key !== "Enter" && !(e.key === " " && on2 === yes)) return false;
    if (on2 instanceof HTMLElement && on2.matches(".yn:not(.yes)") && !e.repeat) return false;
    e.preventDefault();
    const red = yes.matches(".danger"), chord = isChord(e);
    if (e.repeat || e.shiftKey || e.altKey || (e.ctrlKey || e.metaKey) && !(red && chord)) return false;
    if (!inSight(yes)) return false;
    const typed5 = typedAt(), { words: words3, rest } = thisKey(e);
    if (!words3 && rest > WAIT && e.timeStamp - since2 > WAIT && e.timeStamp - typed5 > WAIT && (!red || chord || on2 === yes)) return true;
    if (!red) yes.focus();
    return false;
  }
  var Yes = (p) => {
    const keys2 = () => p.chord ? CHORD : "Enter";
    var _el$ = _tmpl$10();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.nextSibling;
    var _el$4 = _el$3.nextSibling;
    _el$.addEventListener("click", (e) => p.press(e));
    insert(_el$, createComponent(Icon2, { get name() {
      return p.icon;
    } }), _el$2);
    insert(_el$, (() => {
      var _c$ = memo(() => {
        return !!p.word;
      });
      return () => {
        return _c$() ? (() => {
          var _el$5 = _tmpl$25();
          insert(_el$5, () => {
            return p.word;
          });
          return _el$5;
        })() : void 0;
      };
    })(), _el$3);
    insert(_el$, createComponent(Keycap, { get keys() {
      return keys2();
    } }), _el$4);
    effect2(() => {
      return {
        e: !!(p.danger === true),
        t: p.disabled,
        a: `${p.tip} (${keys2().replace(" ", "+")})`,
        o: p.tip,
        i: p.chord ? CHORD_NAME : "Enter"
      };
    }, ({ e, t, a, o, i }, _p$) => {
      e !== _p$?.e && _el$.classList.toggle("danger", e);
      t !== _p$?.t && setAttribute(_el$, "disabled", t);
      a !== _p$?.a && setAttribute(_el$, "data-tip", a);
      o !== _p$?.o && setAttribute(_el$, "aria-label", o);
      i !== _p$?.i && setAttribute(_el$, "aria-keyshortcuts", i);
    });
    return _el$;
  };
  var No = (p) => (() => {
    var _el$6 = _tmpl$33();
    var _el$7 = _el$6.firstChild;
    var _el$8 = _el$7.nextSibling;
    _el$6.addEventListener("click", () => p.press());
    insert(_el$6, createComponent(Icon2, { name: "close" }), _el$7);
    insert(_el$6, createComponent(Keycap, { keys: "Esc" }), _el$8);
    effect2(() => {
      return {
        e: `${p.tip ?? "Cancel"} (Esc)`,
        t: p.tip ?? "Cancel"
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && setAttribute(_el$6, "data-tip", e);
      t !== _p$?.t && setAttribute(_el$6, "aria-label", t);
    });
    return _el$6;
  })();
  var YesNo = (p) => {
    const since2 = performance.now();
    const yes = (e) => {
      if (!e.detail || e.detail === 1 && performance.now() - since2 > SLIP) p.answer(true);
    };
    var _el$9 = _tmpl$43();
    var _el$10 = _el$9.firstChild;
    var _el$11 = _el$10.nextSibling;
    _el$9.addEventListener("keyup", (e) => {
      if (e.key === " " && e.target instanceof Element && e.target.matches(".yes")) e.preventDefault();
    });
    insert(_el$9, createComponent(No, {
      get tip() {
        return p.no;
      },
      press: () => p.answer(false)
    }), _el$10);
    insert(_el$9, createComponent(Yes, {
      get tip() {
        return p.yes;
      },
      get icon() {
        return p.icon ?? "tick";
      },
      get danger() {
        return p.danger;
      },
      get chord() {
        return p.danger;
      },
      get disabled() {
        return p.disabled;
      },
      press: yes
    }), _el$11);
    return _el$9;
  };

  // src/app/dialogBoxes.tsx
  var _tmpl$11 = /* @__PURE__ */ template(`<div class="dl-box dl-pick"role=dialog aria-modal=true><div class=dl-head><span class=dl-title></span></div><!><!><!>`);
  var _tmpl$26 = /* @__PURE__ */ template(`<button class=dl-ib>`);
  var _tmpl$34 = /* @__PURE__ */ template(`<div class=dl-foot><!><!>`);
  var _tmpl$44 = /* @__PURE__ */ template(`<div class=dl-end>`);
  var _tmpl$53 = /* @__PURE__ */ template(`<div class="dl-box dl-ask"role=alertdialog aria-modal=true aria-describedby=dlText tabindex=-1 autofocus><p id=dlText></p><div class=dl-foot><span class=dl-more>`);
  var _tmpl$63 = /* @__PURE__ */ template(`<div class="dl-box dl-ask"role=dialog aria-modal=true><div class=dl-head><span class=dl-title></span></div><div class=dl-find><input type=text aria-describedby=dlWhy spellcheck=false autocomplete=off></div><div class=dl-foot><span class="dl-more why"id=dlWhy role=status>`);
  var _tmpl$73 = /* @__PURE__ */ template(`<div class="dl-box dl-pick"role=dialog aria-modal=true><div class=dl-head><span class=dl-title></span></div><div class=dl-path></div><!><div class=dl-foot><!><!><!>`);
  var _tmpl$82 = /* @__PURE__ */ template(`<button class=dl-crumb>`);
  var _tmpl$92 = /* @__PURE__ */ template(`<span class=dl-by aria-hidden=true>/`);
  var inButton = (e) => e.target instanceof HTMLButtonElement;
  function PickBox(p) {
    const o = p.o, [turn5, setTurn] = createSignal2(0), given2 = o.items;
    const all3 = createMemo2(() => {
      turn5();
      return typeof given2 === "function" ? given2() : given2;
    });
    const most2 = createMemo2((last3) => Math.max(last3 ?? 1, all3().length));
    const slots = () => Math.min(room(), most2()), rows2 = useRows(all3, slots);
    const [ticks2, setTicks] = createSignal2(new Set(untrack(all3).filter((i) => i.on).map((i) => i.value)));
    const ticked2 = () => all3().filter((i) => ticks2().has(i.value)).map((i) => i.value);
    let box6;
    const take3 = (i) => {
      if (!i || o.stay) return;
      if (!o.many) {
        p.done([i.value]);
        return;
      }
      setTicks((was) => {
        const now6 = new Set(was);
        if (!now6.delete(i.value)) now6.add(i.value);
        return now6;
      });
      flush();
    };
    const takeAll = () => {
      if (ticked2().length) p.done(ticked2());
    };
    const key4 = (e) => {
      if (rows2.key(e) || e.key !== "Enter" || inButton(e)) return;
      e.preventDefault();
      if (o.many && isChord(e)) takeAll();
      else take3(rows2.now());
    };
    var _el$ = _tmpl$11();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.firstChild;
    var _el$4 = _el$2.nextSibling;
    var _el$5 = _el$4.nextSibling;
    var _el$6 = _el$5.nextSibling;
    _el$.addEventListener("keydown", key4);
    ref(() => {
      return (el) => {
        box6 = el;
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
        var _el$7 = _tmpl$26();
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
      rows: rows2,
      get name() {
        return `Find in ${o.title}`;
      },
      get hint() {
        return o.hint || "Type to find";
      }
    }), _el$4);
    insert(_el$, createComponent(List, {
      rows: rows2,
      get slots() {
        return slots();
      },
      get name() {
        return o.title;
      },
      get none() {
        return memo(() => {
          return !!all3().length;
        })() ? "Nothing found" : o.empty || "Nothing here yet";
      },
      take: take3,
      get ticked() {
        return o.many ? (i) => ticks2().has(i.value) : void 0;
      },
      pressed: () => {
        setTurn((n3) => n3 + 1);
        flush();
        box6?.querySelector("input")?.focus();
      }
    }), _el$5);
    insert(_el$, (() => {
      var _c$ = memo(() => {
        return !!(o.many || o.tools?.length || most2() > slots());
      });
      return () => {
        return _c$() ? (() => {
          var _el$8 = _tmpl$34();
          var _el$9 = _el$8.firstChild;
          var _el$10 = _el$9.nextSibling;
          insert(_el$8, createComponent(More, { rows: rows2 }), _el$9);
          insert(_el$8, createComponent(Show, {
            get when() {
              return o.many;
            },
            children: (verb2) => createComponent(Yes, {
              get tip() {
                return `${verb2()} ${ticked2().length || "nothing"}`;
              },
              get icon() {
                return o.danger ? "trash" : "tick";
              },
              get word() {
                return String(ticked2().length);
              },
              get danger() {
                return o.danger;
              },
              chord: true,
              get disabled() {
                return !ticked2().length;
              },
              press: takeAll
            })
          }), _el$10);
          return _el$8;
        })() : _tmpl$44();
      };
    })(), _el$6);
    effect2(() => o.title, (_v$, _$p) => {
      _v$ !== _$p && setAttribute(_el$, "aria-label", _v$);
    });
    return _el$;
  }
  var ConfirmBox = (p) => {
    const since2 = performance.now();
    var _el$12 = _tmpl$53();
    var _el$13 = _el$12.firstChild;
    var _el$14 = _el$13.nextSibling;
    _el$12.addEventListener("keydown", (e) => {
      if (keySays(e, e.currentTarget, since2)) p.done(true);
    });
    insert(_el$13, () => {
      return p.o.text;
    });
    insert(_el$14, createComponent(YesNo, {
      get yes() {
        return p.o.yes;
      },
      get icon() {
        return p.o.icon;
      },
      get danger() {
        return !p.o.calm;
      },
      answer: (yes) => p.done(yes || null)
    }), null);
    effect2(() => p.o.yes, (_v$, _$p) => {
      _v$ !== _$p && setAttribute(_el$12, "aria-label", _v$);
    });
    return _el$12;
  };
  function AskBox(p) {
    const [why3, setWhy3] = createSignal2("");
    let input2;
    const send = () => {
      const text3 = input2?.value.trim() ?? "", wrong2 = p.o.check?.(text3) || (text3 ? "" : "Type something first");
      if (!wrong2) {
        p.done(text3);
        return;
      }
      setWhy3(wrong2);
      flush();
      input2?.focus();
    };
    var _el$16 = _tmpl$63();
    var _el$17 = _el$16.firstChild;
    var _el$18 = _el$17.firstChild;
    var _el$19 = _el$17.nextSibling;
    var _el$20 = _el$19.firstChild;
    var _el$21 = _el$19.nextSibling;
    var _el$22 = _el$21.firstChild;
    insert(_el$18, () => {
      return p.o.title;
    });
    _el$20.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.isComposing) {
        e.preventDefault();
        if (!e.repeat) send();
      }
    });
    _el$20.addEventListener("input", (e) => {
      setWhy3(e.currentTarget.value.trim() ? p.o.check?.(e.currentTarget.value.trim()) ?? "" : "");
      flush();
    });
    ref(() => {
      return (el) => {
        input2 = el;
      };
    }, _el$20);
    insert(_el$22, why3);
    insert(_el$21, createComponent(YesNo, {
      get yes() {
        return p.o.yes || "OK";
      },
      answer: (yes) => {
        if (yes) send();
        else p.done(null);
      }
    }), null);
    effect2(() => {
      return {
        e: p.o.title,
        t: p.o.title,
        a: why3() ? "true" : void 0,
        o: p.o.hint
      };
    }, ({ e, t, a, o }, _p$) => {
      e !== _p$?.e && setAttribute(_el$16, "aria-label", e);
      t !== _p$?.t && setAttribute(_el$20, "aria-label", t);
      a !== _p$?.a && setAttribute(_el$20, "aria-invalid", a);
      o !== _p$?.o && setAttribute(_el$20, "placeholder", o);
    });
    return _el$16;
  }
  function crumbs(path, chars) {
    const by = path.includes("\\") ? "\\" : "/", names5 = path.split(by).filter(Boolean), root5 = path.startsWith("/") ? "/" : "";
    const all3 = names5.map((name, i) => ({
      name,
      path: root5 + names5.slice(0, i + 1).join(by) + (/:$/.test(name) ? by : "")
    }));
    if (root5) all3.unshift({
      name: "/",
      path: "/"
    });
    let left4 = chars, from4 = all3.length - 1;
    while (from4 > 0 && (left4 -= (all3[from4]?.name.length ?? 0) + 2) > (all3[from4 - 1]?.name.length ?? 0)) from4--;
    const cut3 = all3[from4 - 1];
    return cut3 ? [{
      name: "…",
      path: cut3.path
    }, ...all3.slice(from4)] : all3;
  }
  function FolderBox(p) {
    const [at6, setAt4] = createSignal2({
      path: "",
      up: null,
      names: []
    }), [why3, setWhy3] = createSignal2("");
    const slots = () => Math.min(room(), 10);
    const rows2 = useRows(() => at6().names.map((n3) => ({
      value: n3,
      label: n3,
      icon: "project"
    })), slots);
    const parts2 = createMemo2(() => crumbs(at6().path, (inside() - 56) / 8));
    const yes = () => p.o.yes.includes(" ") ? p.o.yes : `${p.o.yes} ${at6().path.split(/[\\/]/).pop() ?? ""}`.trim();
    let box6, asked5 = 0;
    const open3 = async (path) => {
      const mine2 = ++asked5, got2 = await ask({
        type: "folders",
        ...path ? { path } : {}
      });
      if (mine2 !== asked5) return;
      if (got2.why || !got2.path) setWhy3(got2.why || "That folder can't be opened.");
      else {
        setWhy3("");
        setAt4({
          path: got2.path,
          up: got2.up ?? null,
          names: got2.names ?? []
        });
        const input2 = box6?.querySelector("input");
        if (input2) input2.value = "";
        rows2.type("");
      }
      flush();
      box6?.querySelector("input")?.focus();
    };
    const into = (i) => {
      const { path } = at6(), by = path.includes("\\") ? "\\" : "/";
      if (i) void open3(path.endsWith(by) ? path + i.value : path + by + i.value);
    };
    const up2 = () => {
      const to = at6().up;
      if (to) void open3(to);
    };
    const key4 = (e) => {
      if (rows2.key(e) || inButton(e)) return;
      if (e.key === "Backspace" && !rows2.find()) {
        e.preventDefault();
        up2();
      } else if (e.key === "Enter") {
        e.preventDefault();
        if (isChord(e)) p.done(at6().path || null);
        else into(rows2.now());
      }
    };
    void open3(p.o.from);
    var _el$23 = _tmpl$73();
    var _el$24 = _el$23.firstChild;
    var _el$25 = _el$24.firstChild;
    var _el$26 = _el$24.nextSibling;
    var _el$27 = _el$26.nextSibling;
    var _el$28 = _el$27.nextSibling;
    var _el$29 = _el$28.firstChild;
    var _el$30 = _el$29.nextSibling;
    var _el$31 = _el$30.nextSibling;
    _el$23.addEventListener("keydown", key4);
    ref(() => {
      return (el) => {
        box6 = el;
      };
    }, _el$23);
    insert(_el$25, () => {
      return p.o.title;
    });
    insert(_el$26, createComponent(For, {
      get each() {
        return parts2();
      },
      keyed: false,
      children: (c, i) => [memo(() => {
        return memo(() => {
          return !!(i > 1 || i === 1 && parts2()[0]?.name !== "/");
        })() ? _tmpl$92() : void 0;
      }), (() => {
        var _el$32 = _tmpl$82();
        _el$32.addEventListener("click", () => {
          void open3(c().path);
        });
        insert(_el$32, () => {
          return c().name;
        });
        effect2(() => c().path, (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$32, "aria-label", _v$);
        });
        return _el$32;
      })()]
    }));
    insert(_el$23, createComponent(Filter, {
      rows: rows2,
      name: "Find a folder",
      hint: "Type to find a folder"
    }), _el$27);
    insert(_el$23, createComponent(List, {
      rows: rows2,
      get slots() {
        return slots();
      },
      name: "Folders",
      get none() {
        return memo(() => {
          return !at6().path;
        })() ? "" : at6().names.length ? "Nothing found" : "No folders in here";
      },
      take: into
    }), _el$28);
    insert(_el$28, createComponent(More, {
      rows: rows2,
      get why() {
        return why3();
      }
    }), _el$29);
    insert(_el$28, createComponent(No, { press: () => p.done(null) }), _el$30);
    insert(_el$28, createComponent(Yes, {
      get tip() {
        return yes();
      },
      icon: "project",
      get word() {
        return memo(() => {
          return !!p.o.yes.includes(" ");
        })() ? p.o.yes : at6().path.split(/[\\/]/).pop();
      },
      chord: true,
      get disabled() {
        return !at6().path;
      },
      press: () => p.done(at6().path)
    }), _el$31);
    effect2(() => p.o.title, (_v$, _$p) => {
      _v$ !== _$p && setAttribute(_el$23, "aria-label", _v$);
    });
    return _el$23;
  }

  // src/app/dialogNotices.tsx
  var dialogNotices_exports = {};
  __export(dialogNotices_exports, {
    NewsSign: () => NewsSign,
    Notices: () => Notices,
    newsRead: () => newsRead,
    newsUsed: () => newsUsed,
    notice: () => notice,
    watchChat: () => watchChat
  });

  // src/shared/dom.ts
  function byId(id, kind = HTMLElement) {
    const e = document.getElementById(id);
    if (!(e instanceof kind)) throw new Error("no #" + id + " on this page");
    return e;
  }
  function closest(e, sel) {
    const x = e.target instanceof Element ? e.target.closest(sel) : null;
    return x instanceof HTMLElement ? x : null;
  }
  function watch(value, apply) {
    createRoot2(() => createEffect2(value, (v) => {
      apply(v);
    }));
  }

  // src/shared/gilb.tsx
  var _tmpl$12 = /* @__PURE__ */ template(`<svg height=20 shape-rendering=crispEdges>`);
  var _tmpl$27 = /* @__PURE__ */ template(`<svg><path></svg>`, 2);
  var W = 16;
  var H = 20;
  var LEFT2 = 5;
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
  var blank = () => Array.from({ length: H }, () => Array.from({ length: W }, () => "."));
  var onto = (g) => (left4, y, row) => [...row].forEach((c, i) => {
    const to = g[y];
    if (to && c !== ".") to[left4 + i] = c;
  });
  function heap(more2 = []) {
    const g = blank(), lay2 = onto(g);
    lay2(2, H - 1, "s.ssssss.s");
    lay2(6, H - 2, "sss");
    for (const [x, y, row] of more2) lay2(x, y, row);
    return g;
  }
  function pose(up2, mouth, bend = () => 0, more2 = []) {
    const g = blank(), lay2 = onto(g);
    for (let r = 0; r < up2; r++) {
      lay2(LEFT2 + bend(r), H - up2 + r, r === 0 ? ".lbbb." : r > 4 && r % 2 ? "rrrrrr" : "bbbbbd");
      lay2(LEFT2 + bend(r), H - up2 + r, MOUTH[mouth][r] ?? "");
    }
    lay2(4, H - 2, "s");
    lay2(2, H - 1, "sss");
    lay2(11, H - 1, "s.s");
    for (const [x, y, row] of more2) lay2(x, y, row);
    return g;
  }
  var SPARK = [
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
  var over = (n3) => (row) => Math.max(0, n3 - Math.floor(row / 2));
  var REST2 = pose(5, "shut");
  var STILL = pose(11, "shut");
  var SMILE = pose(11, "smile");
  var NOD = pose(10, "nod");
  var CHEW = [
    pose(11, "half"),
    pose(12, "open", (row) => row < 4 ? 1 : 0, [[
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
    rest: [REST2],
    work: [
      ...CHEW,
      ...CHEW,
      pose(11, "half"),
      ...Array.from({ length: 9 }, () => STILL)
    ],
    needs: [
      pose(10, "open"),
      pose(14, "call"),
      pose(16, "call", void 0, SPARK),
      pose(15, "call", void 0, SPARK)
    ],
    done: [
      SMILE,
      NOD,
      pose(12, "smile"),
      NOD,
      SMILE,
      pose(9, "smile"),
      pose(7, "shut"),
      REST2
    ],
    failed: [
      pose(11, "flat"),
      pose(11, "frown", over(1)),
      pose(10, "frown", over(2)),
      pose(9, "frown", over(3)),
      pose(9, "frown", over(3), CROSS)
    ],
    peek: [
      blank(),
      pose(3, "shut"),
      REST2,
      REST2,
      REST2,
      REST2,
      pose(8, "shut"),
      STILL,
      pose(12, "smile"),
      SMILE
    ],
    puff: [
      heap(),
      heap([[
        7,
        17,
        "ss"
      ]]),
      heap([
        [
          8,
          14,
          "s"
        ],
        [
          6,
          15,
          "s"
        ],
        [
          7,
          16,
          "s.s"
        ]
      ]),
      heap([
        [
          9,
          12,
          "s"
        ],
        [
          7,
          13,
          "s"
        ],
        [
          5,
          14,
          "s....s"
        ],
        [
          8,
          16,
          "s"
        ]
      ]),
      heap([
        [
          6,
          11,
          "s...s"
        ],
        [
          8,
          13,
          "s"
        ],
        [
          4,
          14,
          "s......s"
        ]
      ]),
      heap([
        [
          5,
          13,
          "s.....s"
        ],
        [
          8,
          15,
          "s"
        ],
        [
          3,
          16,
          "s........s"
        ]
      ]),
      heap([[
        4,
        16,
        "s.......s"
      ], [
        3,
        18,
        "s.........s"
      ]]),
      heap([[
        3,
        19,
        "s.........s"
      ]]),
      heap()
    ]
  };
  function paths(frames) {
    const d = /* @__PURE__ */ new Map();
    frames.forEach((g, f) => g.forEach((row, y) => {
      for (let x = 0, e = 0; x < W; x = e) {
        const c = row[x] ?? ".";
        for (e = x + 1; row[e] === c; ) e++;
        if (c !== ".") d.set(c, (d.get(c) ?? "") + `M${f * W + x} ${y}h${e - x}v1h${x - e}z`);
      }
    }));
    return INK.flatMap((ink) => {
      const at6 = d.get(ink);
      return at6 ? [{
        ink,
        d: at6
      }] : [];
    });
  }
  var Strip = (p) => (() => {
    var _el$ = _tmpl$12();
    insert(_el$, createComponent(For, {
      get each() {
        return paths(FRAMES[p.mood]);
      },
      children: (x) => (() => {
        var _el$2 = _tmpl$27();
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
        t: FRAMES[p.mood].length * W,
        a: `0 0 ${FRAMES[p.mood].length * W} ${H}`
      };
    }, ({ e, t, a }, _p$) => {
      className(_el$, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$, "width", t);
      a !== _p$?.a && setAttribute(_el$, "viewBox", a);
    });
    return _el$;
  })();

  // src/app/dialogNotices.tsx
  var _tmpl$13 = /* @__PURE__ */ template(`<span class=dn-bar role=progressbar aria-valuemin=0 aria-valuemax=100><i>`);
  var _tmpl$28 = /* @__PURE__ */ template(`<span class=dn-sign><!><!>`);
  var _tmpl$35 = /* @__PURE__ */ template(`<svg class=dn-shine viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linecap=round stroke-linejoin=round aria-hidden=true>`);
  var _tmpl$45 = /* @__PURE__ */ template(`<svg><path class=dn-lit pathLength=100></svg>`, 2);
  var _tmpl$54 = /* @__PURE__ */ template(`<svg><path class=dn-full></svg>`, 2);
  var _tmpl$64 = /* @__PURE__ */ template(`<button class=dn-news data-tip="What's new"><span class=dn-text>`);
  var _tmpl$74 = /* @__PURE__ */ template(`<button type=button>`);
  var _tmpl$83 = /* @__PURE__ */ template(`<div class="gilb fits"data-mood=peek aria-hidden=true><i data-tip="Gilb has news"><b>`);
  var _tmpl$93 = /* @__PURE__ */ template(`<div class=dn aria-live=polite>`);
  var _tmpl$102 = /* @__PURE__ */ template(`<div><!><!><!><!><button class=dl-ib data-tip=Close aria-label=Close></button><!>`);
  var _tmpl$112 = /* @__PURE__ */ template(`<span class=dn-text>`);
  var _tmpl$122 = /* @__PURE__ */ template(`<span class=dn-pct>%`);
  var _tmpl$132 = /* @__PURE__ */ template(`<button class=dl-ib>`);
  var _tmpl$14 = /* @__PURE__ */ template(`<button class="dl-btn main">`);
  var _tmpl$15 = /* @__PURE__ */ template(`<button class=dl-ib data-tip=Stop aria-label=Stop>`);
  var STAY = 4e3;
  var MOST2 = 4;
  var [lines, setLines] = createSignal2([]);
  var [high2, setHigh2] = createSignal2(false);
  var timers = /* @__PURE__ */ new Map();
  var root;
  var held = false;
  var ids2 = 0;
  var goes = (n3) => (n3.level ?? "info") === "info" && n3.percent === void 0 && !n3.act && !n3.link && !n3.news;
  function drop(id) {
    clearTimeout(timers.get(id));
    timers.delete(id);
    setLines((all3) => all3.filter((n3) => n3.notice !== id));
    flush();
  }
  var [used, setUsed] = createSignal2(false);
  var [calm, setCalm] = createSignal2(true);
  var back = () => used() || lines().some((n3) => n3.news?.tried && !n3.text);
  var lit = () => used() || lines().some((n3) => n3.news);
  var worded = () => lines().some((n3) => n3.news && !n3.news.tried);
  function light() {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setCalm(true);
      return;
    }
    setCalm(document.hidden);
    if (document.hidden) document.addEventListener("visibilitychange", () => {
      setCalm(false);
      flush();
    }, { once: true });
  }
  function newsUsed() {
    if (!lit()) light();
    setUsed(true);
    flush();
  }
  function newsRead() {
    setUsed(false);
    setLines((all3) => all3.filter((n3) => !n3.news));
    flush();
  }
  function close(n3) {
    const its3 = n3.news;
    if (its3) {
      setLines((all3) => all3.map((x) => x === n3 ? {
        ...n3,
        news: {
          ...its3,
          tried: true
        }
      } : x));
      flush();
    } else drop(n3.notice);
    n3.closed?.();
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
  var page = document.body.classList;
  function place() {
    if (!root) return;
    if (page.contains("set-open") || innerWidth < 600 && page.contains("side-open")) {
      setHigh2(false);
      flush();
      return;
    }
    const wide4 = Math.min(340, innerWidth - 24), left4 = innerWidth - 12 - wide4, up2 = innerHeight - 20 - Math.max(root.offsetHeight, 44);
    setHigh2([...document.querySelectorAll(".composer-card, .mode-strip, .model-line")].some((el) => {
      const r = el.getBoundingClientRect();
      return r.width > 0 && r.right > left4 && r.bottom > up2;
    }));
    flush();
  }
  function notice(n3) {
    const id = n3.notice || "n" + ++ids2;
    if (n3.gone) {
      if (id === "now") setUsed(false);
      drop(id);
      return;
    }
    const line = {
      ...n3,
      notice: id
    };
    if (n3.news && !lit()) light();
    setLines((all3) => all3.some((x) => x.notice === id) ? all3.map((x) => x.notice === id ? line : x) : [...all3, line]);
    flush();
    place();
    clearTimeout(timers.get(id));
    if (goes(n3)) wait(id);
  }
  var Bar = (p) => (() => {
    var _el$ = _tmpl$13();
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
  var Sparkles = (p) => (() => {
    var _el$3 = _tmpl$28();
    var _el$4 = _el$3.firstChild;
    var _el$5 = _el$4.nextSibling;
    insert(_el$3, createComponent(Icon2, { name: "news" }), _el$4);
    insert(_el$3, (() => {
      var _c$ = memo(() => {
        return !!(p.run && !calm());
      });
      return () => {
        return _c$() ? (() => {
          var _el$6 = _tmpl$35();
          _el$6.addEventListener("animationend", (e) => {
            if (e.animationName === "dn-swell" && e.target === e.currentTarget.lastElementChild) stop();
          });
          insert(_el$6, createComponent(For, {
            each: SPARKLES,
            children: (d) => [(() => {
              var _el$7 = _tmpl$45();
              setAttribute(_el$7, "d", d);
              return _el$7;
            })(), (() => {
              var _el$8 = _tmpl$54();
              setAttribute(_el$8, "d", d);
              return _el$8;
            })()]
          }));
          return _el$6;
        })() : void 0;
      };
    })(), _el$5);
    return _el$3;
  })();
  var stop = () => {
    setCalm(true);
    flush();
  };
  var News = (p) => (() => {
    var _el$9 = _tmpl$64();
    var _el$10 = _el$9.firstChild;
    _el$9.addEventListener("click", () => p.its.press());
    _el$9.addEventListener("focus", stop);
    _el$9.addEventListener("pointerenter", stop);
    insert(_el$9, createComponent(Sparkles, { run: true }), _el$10);
    insert(_el$10, () => {
      return p.text;
    });
    effect2(() => "What's new: " + p.text, (_v$, _$p) => {
      _v$ !== _$p && setAttribute(_el$9, "aria-label", _v$);
    });
    return _el$9;
  })();
  var NewsSign = (p) => memo(() => {
    return memo(() => {
      return !!(!p.lit || lit());
    })() ? (() => {
      var _el$11 = _tmpl$74();
      _el$11.addEventListener("click", () => {
        p.go?.();
        post({ type: "open_news" });
      });
      _el$11.addEventListener("focus", stop);
      _el$11.addEventListener("pointerenter", stop);
      insert(_el$11, createComponent(Sparkles, { get run() {
        return memo(() => {
          return !!lit();
        })() ? !worded() : lit();
      } }));
      effect2(() => {
        return {
          e: readShallow([
            "nw-sign",
            p.cls,
            { lit: lit() }
          ]),
          t: back() ? "Back to What's new" : "What's new",
          a: back() ? "Back to What's new" : lit() ? "What's new, not read yet" : "What's new"
        };
      }, ({ e, t, a }, _p$) => {
        className(_el$11, e, _p$?.e);
        t !== _p$?.t && setAttribute(_el$11, "data-tip", t);
        a !== _p$?.a && setAttribute(_el$11, "aria-label", a);
      });
      return _el$11;
    })() : void 0;
  });
  var Peek = (p) => (() => {
    var _el$12 = _tmpl$83();
    var _el$13 = _el$12.firstChild;
    var _el$14 = _el$13.firstChild;
    _el$13.addEventListener("click", () => p.press());
    insert(_el$14, createComponent(Strip, { mood: "peek" }));
    return _el$12;
  })();
  var shown = () => lines().filter((n3) => !n3.news?.tried).filter((n3, i, all3) => n3.news || i >= all3.length - MOST2);
  var Notices = () => (() => {
    var _el$15 = _tmpl$93();
    _el$15.addEventListener("pointerleave", () => {
      held = false;
    });
    _el$15.addEventListener("pointerenter", () => {
      held = true;
    });
    ref(() => {
      return (el) => {
        root = el;
      };
    }, _el$15);
    insert(_el$15, createComponent(For, {
      get each() {
        return shown();
      },
      keyed: (n3) => n3.notice,
      children: (n3, i) => [createComponent(Show, {
        get when() {
          return memo(() => {
            return i() === 0;
          })() && n3().news;
        },
        children: (its3) => createComponent(Peek, { press: () => its3().press() })
      }), (() => {
        var _el$16 = _tmpl$102();
        var _el$17 = _el$16.firstChild;
        var _el$18 = _el$17.nextSibling;
        var _el$19 = _el$18.nextSibling;
        var _el$20 = _el$19.nextSibling;
        var _el$21 = _el$20.nextSibling;
        var _el$22 = _el$21.nextSibling;
        insert(_el$16, createComponent(Show, {
          get when() {
            return n3().news;
          },
          get fallback() {
            return [createComponent(Icon2, { get name() {
              return n3().level ?? "info";
            } }), (() => {
              var _el$23 = _tmpl$112();
              insert(_el$23, () => {
                return n3().text;
              });
              return _el$23;
            })()];
          },
          children: (its3) => createComponent(News, {
            get text() {
              return n3().text;
            },
            get its() {
              return its3();
            }
          })
        }), _el$17);
        insert(_el$16, (() => {
          var _c$2 = memo(() => {
            return typeof n3().percent === "number";
          });
          return () => {
            return _c$2() ? (() => {
              var _el$24 = _tmpl$122();
              var _el$25 = _el$24.firstChild;
              insert(_el$24, () => {
                return Math.round(n3().percent ?? 0);
              }, _el$25);
              return _el$24;
            })() : void 0;
          };
        })(), _el$18);
        insert(_el$16, createComponent(Show, {
          get when() {
            return n3().link;
          },
          children: (l) => (() => {
            var _el$26 = _tmpl$132();
            _el$26.addEventListener("click", () => l().press());
            insert(_el$26, createComponent(Icon2, { name: "news" }));
            effect2(() => {
              return {
                e: l().tip,
                t: l().tip
              };
            }, ({ e, t }, _p$) => {
              e !== _p$?.e && setAttribute(_el$26, "data-tip", e);
              t !== _p$?.t && setAttribute(_el$26, "aria-label", t);
            });
            return _el$26;
          })()
        }), _el$19);
        insert(_el$16, createComponent(Show, {
          get when() {
            return n3().act;
          },
          children: (a) => (() => {
            var _el$27 = _tmpl$14();
            _el$27.addEventListener("click", () => {
              a().press();
              if (!a().stays) drop(n3().notice);
            });
            insert(_el$27, createComponent(Show, {
              get when() {
                return a().icon;
              },
              get fallback() {
                return a().label;
              },
              children: (i2) => createComponent(Icon2, { get name() {
                return i2();
              } })
            }));
            effect2(() => {
              return {
                e: !!Boolean(a().icon),
                t: a().icon && a().label,
                a: a().icon && a().label
              };
            }, ({ e, t, a: a2 }, _p$) => {
              e !== _p$?.e && _el$27.classList.toggle("only", e);
              t !== _p$?.t && setAttribute(_el$27, "data-tip", t);
              a2 !== _p$?.a && setAttribute(_el$27, "aria-label", a2);
            });
            return _el$27;
          })()
        }), _el$20);
        insert(_el$16, (() => {
          var _c$3 = memo(() => {
            return !!n3().stop;
          });
          return () => {
            return _c$3() ? (() => {
              var _el$28 = _tmpl$15();
              _el$28.addEventListener("click", () => post({
                type: "notice_stop",
                notice: n3().notice
              }));
              insert(_el$28, createComponent(Icon2, { name: "stop" }));
              return _el$28;
            })() : void 0;
          };
        })(), _el$21);
        _el$21.addEventListener("click", () => close(n3()));
        insert(_el$21, createComponent(Icon2, { name: "close" }));
        insert(_el$16, (() => {
          var _c$4 = memo(() => {
            return n3().percent !== void 0;
          });
          return () => {
            return _c$4() ? createComponent(Bar, { get at() {
              return n3().percent ?? null;
            } }) : void 0;
          };
        })(), _el$22);
        effect2(() => {
          return {
            e: readShallow(["dn-line", n3().level ?? "info"]),
            t: n3().level === "error" ? "alert" : void 0
          };
        }, ({ e, t }, _p$) => {
          className(_el$16, e, _p$?.e);
          t !== _p$?.t && setAttribute(_el$16, "role", t);
        });
        return _el$16;
      })()]
    }));
    effect2(() => !!high2(), (_v$, _$p) => {
      _v$ !== _$p && _el$15.classList.toggle("high", _v$);
    });
    return _el$15;
  })();
  var asked = 0;
  var again = () => {
    if (lines().length) asked ||= requestAnimationFrame(() => {
      asked = 0;
      place();
    });
  };
  window.addEventListener("resize", again);
  new MutationObserver(again).observe(document.body, {
    attributes: true,
    attributeFilter: ["class"]
  });
  function watchChat() {
    const log = document.getElementById("log");
    if (log) new ResizeObserver(again).observe(log);
  }

  // src/app/News.tsx
  var News_exports = {};
  __export(News_exports, {
    mountNews: () => mountNews,
    newsKey: () => newsKey,
    openNews: () => openNews
  });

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
  function names2(e) {
    if (e.code === "Backquote") return [e.key, "`"];
    const typed5 = e.key.toLowerCase().replace(/^arrow/, ""), n3 = e.keyCode;
    const known3 = n3 === 188 ? "," : n3 === 190 ? "." : n3 >= 65 && n3 <= 90 || n3 >= 48 && n3 <= 57 ? String.fromCharCode(n3).toLowerCase() : "";
    if (known3 || /^[ -~]$/.test(typed5)) return [typed5, known3];
    return [typed5, e.code.toLowerCase().replace(/^(key|digit)/, "").replace("period", ".").replace("comma", ",")];
  }
  var isKey = (e, letter) => names2(e).includes(letter);
  function actOf(e, box6, mac) {
    if (e.getModifierState("AltGraph")) return "";
    const called2 = names2(e);
    return KEYS.find((k) => {
      const parts2 = k.keys.split("+"), key4 = parts2.at(-1) ?? "", [main, other2] = mac && !k.ctrl ? [e.metaKey, e.ctrlKey] : [e.ctrlKey, e.metaKey];
      return !other2 && called2.includes(key4) && (box6 || !k.box) && main === parts2.includes("ctrl") && e.altKey === parts2.includes("alt") && e.shiftKey === parts2.includes("shift");
    })?.act ?? "";
  }
  var capOf = (act2, mac) => {
    const k = KEYS.find((x) => x.act === act2);
    return (k?.keys ?? "").split("+").map((p) => p === "ctrl" && mac && !k?.ctrl ? "Cmd" : p.charAt(0).toUpperCase() + p.slice(1)).join(" ");
  };
  function withKey(tip, act2, mac) {
    const k = KEYS.find((x) => x.act === act2);
    if (!k) return tip;
    const parts2 = k.keys.split("+").map((p) => p.charAt(0).toUpperCase() + p.slice(1));
    const signs = { Ctrl: k.ctrl ? "⌃" : "⌘", Alt: "⌥", Shift: "⇧" };
    return `${tip} (${mac ? parts2.map((p) => signs[p] ?? p).join("") : parts2.join("+")})`;
  }

  // src/app/Film.tsx
  var Film_exports = {};
  __export(Film_exports, {
    Film: () => Film,
    fitFilm: () => fitFilm
  });
  var _tmpl$16 = /* @__PURE__ */ template(`<button class=nw-film hidden aria-keyshortcuts=Space><video muted playsinline preload=auto tabindex=-1 aria-hidden=true>`);
  var _tmpl$29 = /* @__PURE__ */ template(`<span class=nw-play><svg viewBox="0 0 16 16"aria-hidden=true><path d="M5.6 3.6v8.8L12.4 8z"></path></svg>0:`);
  var LEAST = 110;
  var GAP = 16;
  function fitFilm(main, room3) {
    const film = main.querySelector(".nw-film");
    if (!film) return;
    film.hidden = true;
    if (!room3) return;
    const last3 = [...main.children].filter((el) => el !== film && !el.matches(".nw-said")).at(-1), pad = getComputedStyle(main);
    const wide4 = main.clientWidth - parseFloat(pad.paddingLeft) - parseFloat(pad.paddingRight);
    const high5 = Math.min(main.getBoundingClientRect().bottom - parseFloat(pad.paddingBottom) - (last3?.getBoundingClientRect().bottom ?? 0) - GAP, wide4 * 9 / 16);
    film.style.width = Math.floor(high5 * 16 / 9) + "px";
    film.hidden = high5 < LEAST;
  }
  var Film = (p) => {
    let video;
    const [got2, setGot2] = createSignal2(null), [gone2, setGone] = createSignal2(false), [plays, setPlays] = createSignal2(false);
    const now6 = (on2) => {
      setPlays(on2);
      flush();
    };
    onSettled(() => {
      let here2 = true;
      void ask({
        type: "news",
        film: p.topic
      }).then(({ film }) => {
        if (!here2) return;
        if (film) setGot2(film);
        else setGone(true);
        flush();
      });
      queueMicrotask(() => {
        if (here2) p.ready();
      });
      return () => {
        here2 = false;
      };
    });
    const press3 = () => {
      if (!video || !got2()) return;
      if (video.paused) void video.play().catch(() => now6(false));
      else video.pause();
    };
    return memo(() => {
      return memo(() => {
        return !gone2();
      })() ? (() => {
        var _el$ = _tmpl$16();
        var _el$2 = _el$.firstChild;
        _el$.addEventListener("click", press3);
        _el$2.addEventListener("pause", () => now6(false));
        _el$2.addEventListener("play", () => now6(true));
        ref(() => {
          return (el) => {
            video = el;
          };
        }, _el$2);
        insert(_el$, (() => {
          var _c$ = memo(() => {
            return !plays();
          });
          return () => {
            return _c$() ? (() => {
              var _el$3 = _tmpl$29();
              insert(_el$3, () => {
                return String(p.seconds).padStart(2, "0");
              }, null);
              return _el$3;
            })() : void 0;
          };
        })(), null);
        effect2(() => {
          return {
            e: plays() ? "Pause the film" : `Play the film, ${p.seconds} seconds`,
            t: got2()?.still,
            a: got2()?.clip
          };
        }, ({ e, t, a }, _p$) => {
          e !== _p$?.e && setAttribute(_el$, "aria-label", e);
          t !== _p$?.t && setAttribute(_el$2, "poster", t);
          a !== _p$?.a && setAttribute(_el$2, "src", a);
        });
        return _el$;
      })() : void 0;
    });
  };

  // src/app/Drop.tsx
  var Drop_exports = {};
  __export(Drop_exports, {
    mountDrop: () => mountDrop,
    showPlaces: () => showPlaces
  });

  // src/app/Copying.tsx
  var Copying_exports = {};
  __export(Copying_exports, {
    COPY: () => COPY,
    CopyPage: () => CopyPage,
    Turning: () => Turning,
    copying: () => copying,
    setCopying: () => setCopying
  });

  // src/shared/chat/Logo.tsx
  var _tmpl$17 = /* @__PURE__ */ template(`<svg><g class=lg-turn><g transform="rotate(-45 12 12)"><path class=lg-a d="M22 7 H10 Q7 7 7 10 V17"></path><path class=lg-b d="M2 17 H14 Q17 17 17 14 V7"></path></g><path class=lg-slash pathLength=1 d="M14 4.5 10 19.5"></svg>`, 2);
  var _tmpl$210 = /* @__PURE__ */ template(`<svg><g class=lg-code><g transform="rotate(-45 12 12)"stroke-dasharray="0 7.4 14 40"><path transform="translate(-2.1 -2.1)"d="M22 7 H10 Q7 7 7 10 V17"></path><path transform="translate(2.1 2.1)"d="M2 17 H14 Q17 17 17 14 V7"></path></g><path d="M14 4.5 10 19.5"></svg>`, 2);
  var LogoShapes = () => [_tmpl$17(), _tmpl$210()];

  // src/app/fileicons.tsx
  var fileicons_exports = {};
  __export(fileicons_exports, {
    FileIcon: () => FileIcon
  });

  // src/shared/charts.ts
  var CHART = "M2 2v12h12M5 6h3v5H5zM6.5 3.5V6M6.5 11v1.5M12 3v2M12 10v2M10.5 5h3v5h-3z";
  var CHART_ICON = CHART;
  function nameOf(c) {
    const { split: split3, by: step2 } = c.what, { long } = c;
    if (long) {
      const of = (v) => v === long.value ? long.name || "parameters" : v;
      return nameOf({ ...c, long: void 0, what: { ...c.what, y: of(c.what.y), x: of(c.what.x), ...!long.name && { split: void 0 } } });
    }
    return typeof split3 === "string" ? `${nameOfOne(c)}, each ${typeof step2 === "string" && step2 ? step2 : split3}` : nameOfOne(c);
  }
  function nameOfOne(c) {
    const { chart: chart2, x, y, group, within } = c.what, by = typeof group === "string" ? ` by ${group}` : "";
    if (!chart2) return "New chart";
    if (chart2 === "control") return `${String(y)}, ${within === "range" ? "XBar/R" : within === "sd" ? "XBar/S" : "control"}`;
    if (chart2 === "histogram") return String(y) + (by && `, histogram${by}`);
    if (chart2 === "scatter") return `${String(y)}, ${String(x)}${by}`;
    if (chart2 === "bar" || chart2 === "heatmap") return `${typeof y === "string" && c.what.stat !== "count" ? y : "rows"} by ${String(x)}${typeof group === "string" ? `${chart2 === "bar" ? "," : " and"} ${group}` : ""}`;
    return `${String(y)}${chart2 === "line" ? " over time" : ""}${by}`;
  }
  var obj = (x) => typeof x === "object" && x && !Array.isArray(x) ? Object.fromEntries(Object.entries(x)) : void 0;
  function chartOf(x) {
    const c = obj(x), what = obj(c?.what), long = obj(c?.long);
    return c && what && typeof c.path === "string" && c.path ? { path: c.path, what, was: c.was, head: typeof c.head === "string" ? c.head : "", ...typeof c.step === "string" ? { step: c.step } : {}, ...c.made === true ? { made: true } : {}, ...long ? { long: { name: String(long.name), column: String(long.column), value: String(long.value) } } : {} } : void 0;
  }

  // src/app/fileicons.tsx
  var _tmpl$18 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linecap=round stroke-linejoin=round aria-hidden=true><path>`);
  var PAGE = "M4 1.8h5.5L12 4.3v9.9H4z";
  var ICON2 = {
    table: "M2.5 3h11v10h-11zM2.5 6.3h11M2.5 9.6h11M6.3 3v10",
    text: "M2.5 4h11M2.5 8h11M2.5 12h6.5",
    whole: PAGE + "M6.2 7h3.6M6.2 9.4h3.6M6.2 11.8h2.2",
    change: "M8 2.6v6M5 5.6h6M5 12.6h6",
    large: "M3.6 3h8.8a1.6 1.6 0 0 1 1.6 1.6v6.8a1.6 1.6 0 0 1-1.6 1.6H3.6A1.6 1.6 0 0 1 2 11.4V4.6A1.6 1.6 0 0 1 3.6 3zM6 3v10",
    editor: "M8.5 3H3v10h10V7.5M6.4 9.6l.5-2.2 5.6-5.6 1.7 1.7-5.6 5.6z",
    terminal: PROMPT,
    out: "M9.5 3H13v3.5M13 3 7.8 8.2M7 3.5H4A1 1 0 0 0 3 4.5V12a1 1 0 0 0 1 1h7.5a1 1 0 0 0 1-1V9",
    push: "M8 10.4V2.6M4.8 5.8 8 2.6l3.2 3.2M3 10.6v2.6h10v-2.6",
    again: "M12.8 8A4.8 4.8 0 1 1 11.2 4.4M11.4 2v2.6H8.8",
    find: "M7 2.8a4.2 4.2 0 1 1 0 8.4 4.2 4.2 0 0 1 0-8.4M10.1 10.1 13.4 13.4",
    copy: "M5.8 5.8h7.4v7.4H5.8zM10.2 5.8V2.8H2.8v7.4h3",
    done: "M3 8.4 6.4 11.8 13 4.8",
    undo: UNDO,
    redo: REDO,
    fold: "M4.5 6.5 8 10l3.5-3.5",
    folded: "M6.5 4.5 10 8l-3.5 3.5",
    tick: "M4.4 8.3 6.9 10.8 11.6 5.4",
    some: "M4.5 8h7",
    funnel: "M2.4 3.2h11.2L9.4 8.4v4.4l-2.8-1.6V8.4z",
    prev: "M9.6 4 5.6 8l4 4",
    next: "M6.4 4l4 4-4 4",
    list: "M6.5 4h7M6.5 8h7M6.5 12h7M2.8 4h.01M2.8 8h.01M2.8 12h.01",
    hide: "M4 11.5h8",
    sort: "M2.5 4h11M2.5 8h7.5M2.5 12h4",
    grow: "M9.5 3H13v3.5M13 3 9 7M6.5 13H3V9.5M3 13l4-4",
    grid: "M2.5 2.5h4v4h-4zM9.5 2.5h4v4h-4zM2.5 9.5h4v4h-4zM9.5 9.5h4v4h-4z",
    chart: CHART_ICON,
    warn: "M8 2.2l6.2 11H1.8zM8 6.6v3.2M8 11.4v.2",
    dots: "M4 11h.01M7 6h.01M11 9h.01M12.5 4h.01M8.5 12.5h.01",
    fit: "M2.5 13.5l11-11M4.6 4.6 8 8M3.9 3.9h.01",
    pen: "M3 13l.7-3L11 2.7l2.3 2.3L6 12.3zM9.5 4.2l2.3 2.3",
    number: "M2.2 13.2h11.6V3z",
    words: "M2.6 2.6h5.2l5.7 5.7-5.2 5.2-5.7-5.7zM5.6 5.6h.01",
    time: "M4.1 3.5h7.8a1.6 1.6 0 0 1 1.6 1.6v6.8a1.6 1.6 0 0 1-1.6 1.6H4.1a1.6 1.6 0 0 1-1.6-1.6V5.1a1.6 1.6 0 0 1 1.6-1.6zM2.5 7h11M5.5 2v2.5M10.5 2v2.5",
    trend: "M2 2v12h12M4.5 10l2-3 2 1.5M10.5 5h3v5h-3zM12 3v2M12 10v2",
    line: "M2 2v12h12M4.5 10.5l2.5-4 2.5 2.5 3.5-5",
    scatter: "M2 2v12h12M5.5 11h.01M7.5 7.5h.01M10 9h.01M11.5 4.5h.01M8.5 4h.01",
    histogram: "M2 14h12M3.5 14v-3h3V6h3v3h3v5M6.5 14v-3M9.5 14V9",
    heatmap: "M2.5 2.5h11v11h-11zM2.5 6.2h11M2.5 9.8h11M6.2 2.5v11M9.8 2.5v11",
    bar: "M2 14h12M3 14V8h2v6M7 14V4h2v10M11 14v-4h2v4",
    control: "M2 3.5h2M7 3.5h2M12 3.5h2M2 12.5h2M7 12.5h2M12 12.5h2M2.5 9l3-2 2.5 2.5 3-3.5 2.5 2",
    run: "M5 3.2v9.6l7.6-4.8z",
    stop: "M4.5 4.5h7v7h-7z",
    into: "M8 2.6v7.8M4.8 7.2 8 10.4l3.2-3.2M3 10.6v2.6h10v-2.6",
    fresh: "M2.5 12.5v-9h4l1.5 2h5.5v7zM8 7.3v3.4M6.3 9h3.4",
    enter: "M9.5 2.8H13v10.4H9.5M2.5 8h7M6.8 5.2 9.6 8l-2.8 2.8",
    eye: "M1.8 8S4 3.8 8 3.8 14.2 8 14.2 8 12 12.2 8 12.2 1.8 8 1.8 8M8 6.3a1.7 1.7 0 1 1 0 3.4 1.7 1.7 0 0 1 0-3.4",
    person: "M8 2.5a2.7 2.7 0 1 1 0 5.4 2.7 2.7 0 0 1 0-5.4M2.8 13.5c.5-2.6 2.5-3.8 5.2-3.8s4.7 1.2 5.2 3.8",
    key: "M5.3 7.2a3 3 0 1 1 0 6 3 3 0 0 1 0-6M7.5 8 13 2.5M10.5 5l2 2",
    typed: ENTER,
    trash: "M2.5 4.5h11M6 4.5V3h4v1.5M4 4.5l.7 9h6.6l.7-9",
    offline: "M3 13 13 3M2.5 8a5.5 5.5 0 0 1 9.4-3.9M13.5 8a5.5 5.5 0 0 1-9.4 3.9",
    close: "M4 4l8 8M12 4l-8 8",
    no: "M8 2.5a5.5 5.5 0 1 1 0 11 5.5 5.5 0 0 1 0-11M4.2 4.2l7.6 7.6"
  };
  var FileIcon = (p) => (() => {
    var _el$ = _tmpl$18();
    var _el$2 = _el$.firstChild;
    effect2(() => ICON2[p.name], (_v$, _$p) => {
      _v$ !== _$p && setAttribute(_el$2, "d", _v$);
    });
    return _el$;
  })();

  // src/app/Copying.tsx
  var _tmpl$19 = /* @__PURE__ */ template(`<svg class=cp-logo aria-hidden=true viewBox="0 0 24 24"fill=none stroke=currentColor stroke-width=2.4 stroke-linecap=butt>`);
  var _tmpl$211 = /* @__PURE__ */ template(`<div class=fv-path><span class=fv-title><b><!><!></b></span><button type=button class=fv-btn aria-label=Stop data-tip=Stop>`);
  var _tmpl$36 = /* @__PURE__ */ template(`<div class=fv-body tabindex=-1><div class=cp-wait><b role=progressbar aria-label=Copied aria-valuemin=0 aria-valuemax=100>%</b><span>`);
  var [now, setNow] = createSignal2(null);
  var copying = now;
  function setCopying(c) {
    setNow(c);
    flush();
  }
  var COPY = "\0copy/";
  var amount = (done, size3) => {
    const [by, unit] = size3 >= 1e9 ? [1e9, "GB"] : [1e6, "MB"];
    return `${(done / by).toFixed(1)} of ${(size3 / by).toFixed(1)} ${unit} copied`;
  };
  var Turning = () => (() => {
    var _el$ = _tmpl$19();
    insert(_el$, createComponent(LogoShapes, {}));
    return _el$;
  })();
  var CopyPage = () => [(() => {
    var _el$2 = _tmpl$211();
    var _el$3 = _el$2.firstChild;
    var _el$4 = _el$3.firstChild;
    var _el$5 = _el$4.firstChild;
    var _el$6 = _el$5.nextSibling;
    var _el$7 = _el$3.nextSibling;
    insert(_el$4, () => {
      return now()?.name;
    }, _el$5);
    insert(_el$4, (() => {
      var _c$ = memo(() => {
        return (now()?.files ?? 0) > 1;
      });
      return () => {
        return _c$() ? ` and ${(now()?.files ?? 0) - 1} more` : "";
      };
    })(), _el$6);
    _el$7.addEventListener("click", () => now()?.stop());
    insert(_el$7, createComponent(FileIcon, { name: "stop" }));
    return _el$2;
  })(), (() => {
    var _el$8 = _tmpl$36();
    var _el$9 = _el$8.firstChild;
    var _el$10 = _el$9.firstChild;
    var _el$11 = _el$10.firstChild;
    var _el$12 = _el$10.nextSibling;
    insert(_el$9, createComponent(Turning, {}), _el$10);
    insert(_el$10, part, _el$11);
    insert(_el$12, () => {
      return amount(now()?.done ?? 0, now()?.size ?? 0);
    });
    effect2(() => part(), (_v$, _$p) => {
      _v$ !== _$p && setAttribute(_el$10, "aria-valuenow", _v$);
    });
    return _el$8;
  })()];
  var part = () => {
    const c = now();
    return c?.size ? Math.floor(100 * c.done / c.size) : 0;
  };

  // src/app/Files.tsx
  var Files_exports = {};
  __export(Files_exports, {
    closeTab: () => closeTab,
    column: () => column2,
    columnUsed: () => columnUsed,
    endCopy: () => endCopy,
    focusFile: () => focusFile,
    keepTab: () => keepTab,
    mountFiles: () => mountFiles,
    nextTab: () => nextTab,
    openChange: () => openChange,
    openFile: () => openFile,
    openPath: () => openPath,
    showCopy: () => showCopy,
    tabAt: () => tabAt,
    tabBack: () => tabBack,
    tabBefore: () => tabBefore,
    turnColumn: () => turnColumn
  });

  // src/app/ChartTab.tsx
  var ChartTab_exports = {};
  __export(ChartTab_exports, {
    ChartTab: () => ChartTab,
    Face: () => Face,
    forget: () => forget,
    forgetAll: () => forgetAll
  });

  // src/chart/paint.ts
  var LEFT3 = 58;
  var FOOT = 26;
  var TOP = 8;
  var GAP2 = 14;
  var LETTER = 6.4;
  function add(to, tag, of, text3 = "") {
    const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(of)) e.setAttribute(k, String(v));
    if (text3) e.textContent = text3;
    to.append(e);
    return e;
  }
  var inOrder2 = (a, b) => a.localeCompare(b, "en", { numeric: true });
  var beside = (marks) => {
    const step2 = (marks[1] ?? 1) - (marks[0] ?? 0);
    return Math.max(LEFT3, 26 + Math.max(0, ...marks.map((m) => said(m, step2).length)) * 6.6);
  };
  function upright(p, key4, r, on2, marks, name, ends2 = [marks[0] ?? 0, marks.at(-1) ?? 1], unit = "") {
    const [lo, hi] = ends2, foot = r.y + r.h, step2 = (marks[1] ?? hi) - (marks[0] ?? lo), y = (v) => foot - (Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo) * r.h, every = Math.max(1, Math.ceil(marks.length * 16 / Math.max(1, r.h))), scale = "y:" + key4;
    p.scales.set(scale, { at: (v) => foot - (v - lo) / (hi - lo) * r.h, from: r.y, to: foot });
    marks.forEach((m, i) => {
      if (y(m) < foot - 0.5) on2.forEach((one3, n3) => p.put(`grid:${key4}:${n3}:${m}`, "line", { x1: one3.x, x2: one3.x + one3.w, y1: y(m), y2: y(m), class: "grid" }, "", { on: { scale, axis: "y", v: m, where: (at6) => ({ y1: at6, y2: at6 }) } }));
      if (i % every === 0) p.put("tick:" + key4, "text", { x: r.x - 8, y: y(m) + 4, class: "tick", "text-anchor": "end" }, said(m, step2) + unit, { on: { scale, axis: "y", v: m, where: (at6) => ({ y: at6 + 4 }) } });
    });
    if (name) p.put("name:" + key4, "text", { x: 0, y: 0, class: "name", "text-anchor": "middle", transform: `translate(${p.x + 11} ${r.y + r.h / 2}) rotate(-90)` }, name);
    return y;
  }
  function tones(names5, apart, whole) {
    const all3 = (whole && whole.length <= 4 && names5.every((n3) => whole.includes(n3)) ? [...whole] : [...names5]).sort(inOrder2), odd = all3.filter((n3) => apart.has(n3)), order2 = ["g2", "g1", "g3", "g4"];
    return new Map(all3.map((n3, i) => [n3, all3.length <= 4 || !odd.length && all3.length === 5 && i < 4 ? "g" + (i + 1) : order2[odd.indexOf(n3)] ?? "g0"]).filter(([n3]) => names5.includes(n3)));
  }
  var cut = (name, room3) => {
    const n3 = Math.floor(room3 / LETTER);
    return name.length <= n3 ? name : n3 < 3 ? "" : name.slice(0, Math.ceil((n3 - 1) / 2)) + "…" + name.slice(name.length - Math.floor((n3 - 1) / 2));
  };
  function paint(p, boxes2, line, dots = false, whole, its3) {
    const { w, h } = p, marks = boxes2?.marks ?? line?.marks ?? [], start2 = beside(marks), head = p.y + TOP;
    const gone2 = (boxes2?.names ?? []).filter((n3) => !boxes2?.boxes.some((b) => b.name === n3)).map((name) => ({ name, n: 0, apart: false, box: null, ends: [0, 0], far: [], below: false, above: false }));
    const all3 = [...boxes2?.boxes ?? [], ...gone2].sort((a, b) => inOrder2(a.name, b.name)), odd = new Set(all3.filter((b) => b.apart).map((b) => b.name));
    const color = its3 ?? tones(boxes2 ? all3.map((b) => b.name) : line?.lines.map((l) => l.name) ?? [], odd, whole), tone = (name) => (color.get(name) ?? "g0") + (odd.has(name) ? " odd" : "");
    const high5 = Math.max(0, h - TOP - FOOT), wide4 = !boxes2 ? 0 : !line ? w - start2 : Math.min(Math.max(all3.length * (w < 520 ? 34 : 52), w < 360 ? 0 : 130), w * 0.42);
    const left4 = { x: p.x + start2, y: head, w: line ? Math.max(0, w - start2 - (boxes2 ? wide4 + GAP2 : 4)) : 0, h: high5 }, right = { x: p.x + w - wide4, y: head, w: wide4, h: high5 };
    const halves = [...line ? [left4] : [], ...boxes2 ? [right] : []], foot = head + high5, yof = boxes2?.y ?? line?.what ?? "", by = boxes2?.group ?? line?.x ?? "";
    const rects = { y: { x: p.x, y: head, w: start2, h: high5 }, x: { x: p.x + start2, y: foot, w: w - start2, h: FOOT }, plot: { x: p.x + start2, y: head, w: w - start2, h: high5 } };
    (halves.length ? halves : [rects.plot]).forEach((r, i) => p.put(`base:${i}`, "line", { x1: r.x, x2: r.x + r.w, y1: foot, y2: foot, class: "base" }));
    const lo = marks[0] ?? 0, hi = marks.at(-1) ?? 1, step2 = (marks[1] ?? hi) - lo;
    const y = upright(p, yof, rects.plot, halves, marks, yof);
    const out = (name, m, up2, t) => {
      p.put(`out:${name}:${up2 ? "up" : "down"}`, "path", { d: up2 ? `M${m - 4} ${head + 5}l4 -5l4 5z` : `M${m - 4} ${foot - 6}l4 5l4 -5z`, class: "dot out " + t });
    };
    const spots2 = /* @__PURE__ */ new Map();
    let x = (_) => 0;
    if (line) {
      const k = line.along === "time" ? 1e3 : 1, half = line.long / 2, last3 = Math.max(line.ends[1] + line.long, ...line.dots?.points.map((p2) => p2[0]) ?? []), a = axis(line.along === "time" ? "time" : "number", line.ends[0] * k, last3 * k, left4.w, (l) => l.length * 6 + 16);
      x = (v) => left4.x + a.at((v + half) * k);
      const scale = "x:" + line.x;
      p.scales.set(scale, { at: (v) => left4.x + a.at(v), from: left4.x, to: left4.x + left4.w });
      const ends2 = a.ticks.length > 1 || k === 1 ? void 0 : [line.ends[0] * k, last3 * k], tight = left4.w < 140, side2 = ends2 ? tight ? 18 : 32 : k === 1 ? 6 : 14;
      for (const t of ends2?.slice(0, left4.w < 80 ? 1 : 2).map((v) => ({ v, label: when(v, 864e5, tight ? v : void 0) })) ?? a.ticks) p.put("along:" + line.x, "text", { x: Math.min(left4.x + left4.w - (ends2 ? side2 : 6), Math.max(left4.x + side2, left4.x + a.at(t.v))), y: foot + 18, class: "tick", "text-anchor": "middle" }, t.label, { on: { scale, axis: "x", v: t.v, where: (at7) => ({ x: at7 }) } });
      if (dots) line.dots?.points.forEach(([at7, v, g, id], i) => p.put(`row:${id ?? i}`, "circle", { cx: left4.x + a.at(at7 * k), cy: y(v), r: 1.8, class: "dot one " + (color.get(boxes2?.boxes[g]?.name ?? "") ?? "g0") }, "", { from: { r: 0 }, crowd: true }));
      for (const one3 of [...line.lines].sort((m, n3) => Number(tone(m.name) !== "g0") - Number(tone(n3.name) !== "g0"))) {
        const inside4 = (q) => q !== void 0 && q[1] >= lo && q[1] <= hi, pts = one3.points;
        const stops = pts.map((q) => [q[0], x(q[0]), y(q[1]), inside4(q)]), its4 = `${line.x}:${one3.name}`;
        p.put("halo:" + its4, "path", { class: "halo" }, "", { stops, ...one3.name && { par: `halo:${line.x}:` } });
        p.put("line:" + its4, "path", { class: "line " + tone(one3.name), "data-name": one3.name }, "", { stops, ...one3.name && { par: `line:${line.x}:` } });
        pts.forEach((q, i) => {
          if (!inside4(q)) out(`${its4}:${q[0]}`, x(q[0]), q[1] > hi, tone(one3.name));
          else if (!inside4(pts[i - 1]) && !inside4(pts[i + 1])) p.put(`lone:${its4}:${q[0]}`, "circle", { cx: x(q[0]), cy: y(q[1]), r: 2.5, class: "dot " + tone(one3.name) });
        });
        for (const [at7, v] of one3.points) spots2.set(at7, [...spots2.get(at7) ?? [], { name: one3.name, v }]);
      }
    }
    const slot = Math.min(110, right.w / Math.max(1, all3.length)), from4 = right.x + (right.w - slot * all3.length) / 2, middle2 = (i) => from4 + slot * (i + 0.5);
    all3.forEach((b, i) => {
      const m = middle2(i), half = Math.min(15, slot * 0.32), t = tone(b.name), its4 = `${by}:${b.name}`;
      if (b.box) {
        const [low = 0, q1 = 0, mid = 0, q3 = 0, top3 = 0] = b.box.map(y);
        p.put("whisker:" + its4, "path", { d: `M${m} ${low}V${q1}M${m} ${q3}V${top3}M${m - half / 2} ${low}h${half}M${m - half / 2} ${top3}h${half}`, class: "box " + t });
        p.put("box:" + its4, "rect", { x: m - half, y: q3, width: half * 2, height: q1 - q3, class: "box fill " + t, "data-name": b.name });
        p.put("mid:" + its4, "path", { d: `M${m - half} ${mid}h${half * 2}`, class: "mid " + t });
      }
      for (const v of b.far) p.put(`far:${its4}:${v}`, "circle", { cx: m, cy: y(v), r: 2.2, class: "dot " + t });
      if (b.above) out(its4, m, true, t);
      if (b.below) out(its4, m, false, t);
      p.put("under:" + its4, "text", { x: m, y: foot + 18, class: b.apart ? "tick on" : "tick", "text-anchor": "middle" }, cut(b.name, slot - 4));
    });
    const cross = p.over;
    const at6 = (px, py) => {
      cross.replaceChildren();
      if (py < head || py > foot + FOOT) return null;
      if (line && px >= left4.x - 6 && px <= left4.x + left4.w + 6 && spots2.size) {
        const near2 = [...spots2.keys()].reduce((m, n3) => Math.abs(x(n3) - px) < Math.abs(x(m) - px) ? n3 : m), its4 = [...spots2.get(near2) ?? []].sort((m, n3) => n3.v - m.v);
        add(cross, "line", { x1: x(near2), x2: x(near2), y1: head, y2: foot, class: "cross" });
        for (const s of its4) add(cross, "circle", { cx: x(near2), cy: y(s.v), r: 4, class: "at " + tone(s.name) });
        const day3 = when(near2 * 1e3, line.per === "month" || line.per === "quarter" ? 30 * 864e5 : line.per === "week" || line.per === "day" ? 864e5 : 6e4);
        return { x: x(near2), y: head + 14, head: line.along !== "time" ? `${line.x} ${near2}` : [line.what.startsWith("mean") ? "Mean" : "", line.per === "week" || line.per === "quarter" ? `${line.per} from ${day3}` : day3].filter(Boolean).join(", "), rows: its4.map((s) => ({ name: s.name || line.what, tone: tone(s.name), says: said(s.v, step2 / 100) })) };
      }
      const i = Math.floor((px - from4) / slot), b = boxes2 && px >= from4 ? all3[i] : void 0;
      if (!b) return null;
      const box6 = b.box, rows2 = box6 ? [["highest", b.ends[1]], ["upper quarter", box6[3]], ["median", box6[2]], ["lower quarter", box6[1]], ["lowest", b.ends[0]]] : [];
      return { x: middle2(i), y: head + 14, head: `${b.name}, ${b.n.toLocaleString("en")} reading${b.n === 1 ? "" : "s"}`, rows: rows2.map(([name, v]) => ({ name, tone: "", says: said(v ?? 0, step2 / 100) })) };
    };
    return { rects, ...line && boxes2 && { mid: left4.x + left4.w / 2 }, at: at6, places: new Map(all3.map((b, i) => [b.name, middle2(i)])) };
  }

  // src/chart/control.ts
  var HEAD = 24;
  var PHASE = 18;
  var SIDE = 6;
  var BETWEEN = 22;
  var NAMES2 = { means: "mean", ranges: "range", "standard deviations": "SD" };
  var outside = (p) => p.planes.reduce((n3, q) => n3 + q.out, 0).toLocaleString("en");
  var unjudged = (q) => q.what ? `${q.what} too few to judge` : "too few points to judge";
  var thinned = (q) => q.points.length < q.of ? `${q.points.length.toLocaleString("en")} of ${q.of.toLocaleString("en")}${q.what ? ` ${q.what}` : " points"} drawn` : "";
  var own = (q, p) => q.limits[p[3] ?? 0] ?? [null, null, null];
  function plane(on2, scale, its3, r, q, name, x, parts2) {
    const [lo, hi] = q.ends, foot = r.y + r.h, y = (v) => foot - (Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo) * r.h;
    const slack = (hi - lo) * 1e-5, within = (v) => v !== null && v >= lo - slack && v <= hi + slack;
    on2.scales.set(scale, { at: (v) => foot - (v - lo) / (hi - lo) * r.h, from: r.y, to: foot });
    const label2 = (v, step2) => {
      on2.put("tick:" + scale, "text", { x: r.x - 8, y: y(v) + 4, class: "tick", "text-anchor": "end" }, said(v, step2), { on: { scale, axis: "y", v, where: (at6) => ({ y: at6 + 4 }) } });
    };
    if (q.limits.length === 1) {
      const step2 = 10 ** Math.floor(Math.log10((hi - lo) / 50)), [low = null, center = null, high5 = null] = q.limits[0] ?? [], ends2 = [high5, low].filter((v) => within(v));
      ends2.forEach((v, i) => {
        if (!i || Math.abs(y(v) - y(ends2[0] ?? v)) >= 12) label2(v, step2);
      });
      if (center !== null && within(center) && ends2.every((v) => Math.abs(y(v) - y(center)) >= 12)) label2(center, step2);
    } else {
      const ticks2 = axis("number", lo, hi, r.h, () => 26).ticks, step2 = (ticks2[1]?.v ?? hi) - (ticks2[0]?.v ?? lo);
      for (const t of ticks2) label2(t.v, step2);
    }
    [0, 1, 2].forEach((k) => {
      let d = "", was = null;
      q.points.forEach((p, i) => {
        const line = (one3) => {
          const v2 = own(q, one3)[k] ?? null;
          return within(v2) ? v2 : null;
        };
        const before4 = q.points[i - 1], after = q.points[i + 1], v = line(p), part5 = (one3) => parts2.findLast((at6) => at6 <= one3[0]) ?? 0;
        if (before4 && part5(before4) !== part5(p)) was = null;
        const edge2 = (a, b) => {
          const at6 = part5(b);
          return part5(a) === at6 ? (x(a[0]) + x(b[0])) / 2 : (x(at6 - 1) + x(at6)) / 2;
        };
        if (v !== was && v !== null) d += `${was === null ? "M" : "V"}${was === null ? `${before4 ? edge2(before4, p) : r.x} ` : ""}${y(v)}`;
        if (v !== null && (!after || line(after) !== v || part5(after) !== part5(p))) d += `H${after ? edge2(p, after) : r.x + r.w}`;
        was = v;
      });
      if (d) on2.put(`limit:${its3}:${k}`, "path", { d, class: k === 1 ? "center" : "limit" });
    });
    on2.put("base:" + scale, "line", { x1: r.x, x2: r.x + r.w, y1: foot, y2: foot, class: "base" });
    const inside4 = (p) => p !== void 0 && within(p[1]);
    on2.put("run:" + its3, "path", { class: "run" }, "", { stops: q.points.map((p) => [p[0], x(p[0]), y(p[1]), inside4(p)]) });
    for (const p of [...q.points].sort((a, b) => Math.abs(a[2]) - Math.abs(b[2]))) {
      const at6 = x(p[0]), v = y(p[1]), name2 = `point:${its3}:${p[0]}`;
      if (!inside4(p)) on2.put(name2 + ":out", "path", { d: p[1] > hi ? `M${at6 - 4} ${v + 6}l4 -5l4 5z` : `M${at6 - 4} ${v - 6}l4 5l4 -5z`, class: p[2] ? "wrong" : "point" });
      else if (p[2]) on2.put(name2 + ":wrong", "path", { d: `M${at6 - 4} ${v - 4}l8 8m0 -8l-8 8`, class: "wrong" });
      else on2.put(name2, "circle", { cx: at6, cy: v, r: q.points.length > 150 ? 1.6 : 2.3, class: "point" });
    }
    if (name) on2.put("name:" + scale, "text", { x: 0, y: 0, class: "name", "text-anchor": "middle", transform: `translate(${on2.x + 11} ${r.y + r.h / 2}) rotate(-90)` }, name);
    return y;
  }
  function places(on2, r, p, x) {
    const last3 = p.n - 1, wide4 = Math.max(...p.places.map(([, t]) => t.length)) * 6.6, even = (v) => {
      const n3 = Math.floor(v + 0.5);
      return n3 - v === 0.5 && n3 % 2 ? n3 - 1 : n3;
    };
    const all3 = last3 < 1 ? p.places.slice(0, 1) : last3 < 4 || r.w < 2 * wide4 + 80 ? [p.places[0], p.places[4]] : r.w < 6 * wide4 + 40 ? [p.places[0], p.places[2], p.places[4]] : p.places;
    all3.forEach((one3, i) => {
      if (one3) on2.put(`place:${p.name}:${one3[0]}`, "text", { x: x(even(one3[0] * last3)), y: r.y + r.h + 18, class: "tick", "text-anchor": last3 < 1 ? "middle" : i === 0 ? "start" : i === all3.length - 1 ? "end" : "middle" }, cut(one3[1], r.w / all3.length - 8));
    });
  }
  function phases(on2, p, r, x) {
    const all3 = p.phases ?? [], from4 = all3.map((ph) => ph.at ? (x(ph.at - 1) + x(ph.at)) / 2 : r.x);
    all3.forEach((ph, i) => {
      const at6 = from4[i] ?? r.x, room3 = (from4[i + 1] ?? r.x + r.w) - at6 - 10;
      if (i) on2.put(`phase:${p.name}:${ph.at}`, "line", { x1: at6, x2: at6, y1: r.y - PHASE + 4, y2: r.y + r.h, class: "phase" });
      const name = cut(ph.says, room3), wide4 = on2.wide(name, "part");
      if (name) on2.put(`part:${p.name}:${ph.at}`, "text", { x: at6 + (i ? 6 : 0), y: r.y - 6, class: "part" }, name);
      if (ph.limits && wide4 && wide4 + 10 + ph.limits.length * 6.2 <= room3) on2.put(`limits:${p.name}:${ph.at}`, "text", { x: at6 + (i ? 6 : 0) + wide4 + 10, y: r.y - 6, class: "tick" }, ph.limits);
    });
  }
  function controls(on2, c, pick3) {
    const { w, h } = on2, shown6 = pick3 < 0 ? c.panels : c.panels.slice(pick3, pick3 + 1), each = h / Math.max(1, shown6.length), wide4 = Math.max(0, w - LEFT3 - 4), head = pick3 < 0 && c.group ? HEAD : 8, top3 = head + (shown6.some((p) => p.phases) ? PHASE : 0);
    const rows2 = shown6.map((p, i) => {
      const y = on2.y + i * each, room3 = Math.max(0, each - top3 - FOOT - (shown6.length > 1 ? SIDE : 0)), first5 = p.planes.length > 1 ? (room3 - BETWEEN) * 0.62 : room3, x = (k) => on2.x + LEFT3 + SIDE + (p.n > 1 ? k / (p.n - 1) : 0.5) * (wide4 - 2 * SIDE);
      if (head === HEAD) {
        const name = cut(p.name, wide4 * 0.6), q = p.planes[0];
        on2.put(`head:${p.name}`, "text", { x: on2.x + LEFT3, y: y + 13, class: "head" }, name);
        if (q) on2.put(`many:${p.name}`, "text", { x: on2.x + LEFT3 + on2.wide(name, "head") + 12, y: y + 13, class: "tick" }, q.judged ? `${q.out.toLocaleString("en")} of ${q.of.toLocaleString("en")} outside${thinned(q) && `, ${q.points.length.toLocaleString("en")} drawn`}` : unjudged(q));
      }
      const planes = p.planes.map((q, k) => {
        const r = { x: on2.x + LEFT3, y: y + top3 + (k ? first5 + BETWEEN : 0), w: wide4, h: Math.max(1, k ? room3 - BETWEEN - first5 : first5) };
        return { q, r, y: plane(on2, `y:${c.y}:${q.what}${pick3 < 0 ? ":" + p.name : ""}`, `${c.y}:${p.name}:${q.what}`, r, q, NAMES2[q.what] ?? (shown6.length > 1 ? "" : c.y), x, p.phases?.map((ph) => ph.at) ?? []) };
      });
      const over6 = planes[0]?.r, under2 = planes.at(-1)?.r;
      if (under2) places(on2, under2, p, x);
      if (over6 && under2) phases(on2, p, { ...over6, h: under2.y + under2.h - over6.y }, x);
      return { p, x, planes, y, foot: y + top3 + room3 };
    });
    const cross = on2.over;
    const at6 = (px, py) => {
      cross.replaceChildren();
      const row = rows2.find((r) => py >= r.y && py < r.y + each), all3 = row?.planes.flatMap((l) => l.q.points.map((p) => p[0])) ?? [];
      if (!row || !all3.length || px < on2.x + LEFT3 - SIDE || px > on2.x + w) return null;
      const near2 = all3.reduce((a, b) => Math.abs(row.x(b) - px) < Math.abs(row.x(a) - px) ? b : a), x = row.x(near2);
      add(cross, "line", { x1: x, x2: x, y1: row.y + top3, y2: row.foot, class: "cross" });
      const says4 = row.planes.flatMap(({ q, y }) => {
        const p = q.points.find((one3) => one3[0] === near2), step2 = (q.ends[1] - q.ends[0]) / 500;
        if (!p) return [];
        add(cross, "circle", { cx: x, cy: y(p[1]), r: 6, class: "ring" });
        const [low, , high5] = own(q, p), line = (name, v) => q.limits.length > 1 && v !== null ? [{ name, tone: "", says: said(v, step2) }] : [];
        return [...line("upper limit", high5), { name: (NAMES2[q.what] ?? c.y) + (p[2] > 0 ? ", above its limit" : p[2] < 0 ? ", below its limit" : ""), tone: "", says: said(p[1], step2) }, ...line("lower limit", low)];
      });
      const part5 = row.p.phases?.findLast((ph) => ph.at <= near2)?.says;
      return { x, y: Math.min(row.y + top3 + 6, Math.max(on2.y, on2.y + h - 34 - says4.length * 20)), head: `${row.p.at[near2] ?? `Point ${(near2 + 1).toLocaleString("en")}`}${pick3 < 0 && row.p.name ? `, ${row.p.name}` : ""}${part5 ? `, ${part5}` : ""}`, rows: says4 };
    };
    return { rects: { y: { x: on2.x, y: on2.y + top3, w: LEFT3, h: Math.max(0, h - top3 - FOOT) }, x: { x: on2.x + LEFT3, y: on2.y + h - FOOT, w: wide4, h: FOOT }, plot: { x: on2.x + LEFT3, y: on2.y + top3, w: wide4, h: Math.max(0, h - top3 - FOOT) } }, at: at6 };
  }

  // src/chart/heat.ts
  var LETTER2 = 6.4;
  var LONG = 16;
  var LINE = 12;
  var SIDE2 = 12;
  var CROWD = 600;
  var wide2 = (names5) => Math.max(0, ...names5.map((n3) => cut(n3, LONG * LETTER2).length)) * LETTER2;
  var named = (p) => 36 + wide2(p.down);
  function heat(on2, p) {
    const count3 = p.cells.every((c) => c[3] === null), says4 = (n3, v) => (v === null ? n3.toLocaleString("en") : v.toLocaleString("en", { minimumFractionDigits: p.digits, maximumFractionDigits: p.digits })).replace("-", "−");
    const left4 = named(p), rim = on2.w > 420 && p.side.length > 0, across2 = Math.max(1, p.across.length), down = Math.max(1, p.down.length);
    const longest = Math.max(0, ...p.cells.map((c) => says4(c[2], c[3]).length)) * 6.6, sides = Math.max(44, ...p.side.map((c) => says4(c[1], c[2]).length * 6.6 + 12)), right = rim ? sides + SIDE2 : 4;
    const w = Math.max(1, on2.w - left4 - right), slot = w / across2, lying = wide2(p.heads) + 8 <= slot, names5 = lying ? 22 : Math.min(wide2(p.heads) + 10, on2.h * 0.3), top3 = on2.y + TOP + (rim ? 16 : 0);
    const room3 = on2.h - (top3 - on2.y) - names5 - 22, low = rim && p.foot.length > 0 && room3 > 180 ? Math.min(26, room3 / (down + 1)) : 0, h = Math.max(1, room3 - (low ? low + SIDE2 : 0)), high5 = h / down;
    const plot = { x: on2.x + left4, y: top3, w, h }, gap2 = Math.min(2, slot * 0.1, high5 * 0.1), numbers3 = longest + 8 <= slot && high5 >= 15, skip = Math.max(1, Math.ceil(LINE / high5)), every = lying ? 1 : Math.max(1, Math.ceil(LINE / slot)), crowd = p.cells.length > CROWD;
    const cell = (name, at7, n3, v, color, says_ = true) => {
      if (color !== null) on2.put(`cell:${name}`, "rect", { x: at7.x + gap2 / 2, y: at7.y + gap2 / 2, width: Math.max(0.5, at7.w - gap2), height: Math.max(0.5, at7.h - gap2), rx: Math.min(3, at7.w / 6, at7.h / 6), class: color < 0 || !p.key.two ? "cell low" : "cell high", style: `--t: ${Math.abs(color).toFixed(3)}`, "data-name": name }, "", { crowd });
      if (says_) on2.put(`cellsays:${name}`, "text", { x: at7.x + at7.w / 2, y: at7.y + at7.h / 2 + 4, class: color === null ? "tick" : "in", "text-anchor": "middle" }, says4(n3, v), { crowd });
    };
    const places4 = /* @__PURE__ */ new Map(), keep3 = (i, j, r, head, c) => {
      places4.set(`${i}:${j}`, [r, head, c]);
    };
    const called2 = (i) => p.heads[i] ?? "", row = (j) => p.down[j] ?? "";
    for (const [i, j, ...c] of p.cells) {
      const r = { x: plot.x + i * slot, y: plot.y + j * high5, w: slot, h: high5 };
      cell(`${p.across[i] ?? ""}|${row(j)}`, r, c[0], c[1], c[2], numbers3);
      keep3(i, j, r, `${row(j)}, ${called2(i)}`, c);
    }
    const edge2 = plot.x + w + SIDE2, under2 = plot.y + h + SIDE2;
    if (rim) {
      on2.put("all:side", "text", { x: edge2 + sides / 2, y: plot.y - 7, class: "tick on", "text-anchor": "middle" }, "All");
      for (const [j, ...c] of p.side) {
        const r = { x: edge2, y: plot.y + j * high5, w: sides, h: high5 };
        cell(`|${row(j)}`, r, c[0], c[1], c[2], high5 >= 11 || j % skip === 0);
        keep3(across2, j, r, `${row(j)}, all`, c);
      }
    }
    if (low) {
      on2.put("all:foot", "text", { x: plot.x - 10, y: under2 + low / 2 + 4, class: "tick on", "text-anchor": "end" }, "All");
      for (const [i, ...c] of p.foot) {
        const r = { x: plot.x + i * slot, y: under2, w: slot, h: low };
        cell(`${p.across[i] ?? ""}|`, r, c[0], c[1], c[2], says4(c[0], c[1]).length * 6.6 + 8 <= slot && low >= 15);
        keep3(i, down, r, `All, ${called2(i)}`, c);
      }
    }
    p.down.forEach((n3, j) => {
      if (j % skip === 0) on2.put(`tick:${p.group}:${n3}`, "text", { x: plot.x - 10, y: plot.y + (j + 0.5) * high5 + 4, class: "tick", "text-anchor": "end" }, cut(n3, LONG * LETTER2));
    });
    const foot = plot.y + h + (low ? low + SIDE2 : 0);
    p.heads.forEach((n3, i) => {
      if (i % every) return;
      const x = plot.x + (i + 0.5) * slot, name = cut(n3, lying ? LONG * LETTER2 : names5 - 8);
      on2.put(`under:${p.x}:${p.across[i] ?? ""}`, "text", lying ? { x, y: foot + 16, class: "tick", "text-anchor": "middle" } : { x: 0, y: 0, class: "tick", "text-anchor": "end", transform: `translate(${x + 4} ${foot + 6}) rotate(-90)` }, name);
    });
    on2.put("name:x", "text", { x: plot.x + w / 2, y: on2.y + on2.h - 8, class: "name", "text-anchor": "middle" }, cut(p.x, w));
    on2.put("name:y", "text", { x: 0, y: 0, class: "name", "text-anchor": "middle", transform: `translate(${on2.x + 11} ${plot.y + h / 2}) rotate(-90)` }, cut(p.group, h));
    const totals = new Map(p.side.map(([j, n3]) => [j, n3])), cross = on2.over;
    const at6 = (px, py) => {
      cross.replaceChildren();
      const i = px >= edge2 && rim ? across2 : Math.floor((px - plot.x) / slot), j = py >= under2 && low ? down : Math.floor((py - plot.y) / high5), hit = places4.get(`${i}:${j}`);
      if (!hit || px < plot.x || py < plot.y) return null;
      const [r, head, [n3, v]] = hit, of = totals.get(j);
      if (px > r.x + r.w || py > r.y + r.h) return null;
      add(cross, "rect", { x: r.x + gap2 / 2, y: r.y + gap2 / 2, width: Math.max(1, r.w - gap2), height: Math.max(1, r.h - gap2), rx: 3, class: "ring" });
      return { x: r.x + r.w / 2, y: Math.min(r.y + 8, plot.y + h - 60), head, rows: [...v === null ? [] : [{ name: p.what, tone: "", says: says4(n3, v) }], { name: count3 ? "rows" : "readings", tone: "", says: n3.toLocaleString("en") }, ...count3 && of && i < across2 ? [{ name: "of its row", tone: "", says: `${(100 * n3 / of).toFixed(1)}%` }] : []] };
    };
    return { rects: { y: { x: on2.x, y: plot.y, w: left4, h }, x: { x: plot.x, y: foot, w, h: on2.y + on2.h - foot }, plot }, at: at6 };
  }

  // src/chart/plain.ts
  var FOOT2 = 44;
  var HEAD2 = 20;
  var NEAR = 24;
  function frame(p, name, left4 = LEFT3) {
    const { w, h } = p, plot = { x: p.x + left4, y: p.y + TOP, w: Math.max(1, w - left4 - 4), h: Math.max(1, h - TOP - FOOT2) }, foot = plot.y + plot.h;
    p.put("name:x", "text", { x: plot.x + plot.w / 2, y: foot + 36, class: "name", "text-anchor": "middle" }, cut(name, plot.w));
    return { plot, rects: { y: { x: p.x, y: plot.y, w: left4, h: plot.h }, x: { x: plot.x, y: foot, w: plot.w, h: FOOT2 }, plot } };
  }
  var base = (on2, r, y = r.y + r.h, i = 0) => {
    on2.put(`base:${i}`, "line", { x1: r.x, x2: r.x + r.w, y1: y, y2: y, class: "base" });
  };
  var round = (lo, hi, px, whole) => axis("number", lo, hi, px, () => 26).ticks.map((t) => t.v).filter((v) => !whole || Math.abs(v - Math.round(v)) < 1e-9);
  var plainly = (v, step2) => {
    const t = said(v, step2);
    return t.includes(".") && !t.includes("e") ? t.replace(/\.?0+$/, "") : t;
  };
  var exact = (v, step2) => {
    let fine2 = 10 ** Math.floor(Math.log10(step2) + 1e-9);
    for (let i = 0; i < 4 && Math.abs(v / fine2 - Math.round(v / fine2)) > 1e-3; i++) fine2 /= 10;
    return said(v, fine2);
  };
  var count = (n3, one3) => `${n3.toLocaleString("en")} ${one3}${n3 === 1 ? "" : "s"}`;
  function histogram(on2, p) {
    const { plot, rects } = frame(on2, p.y), bins = p.groups[0]?.counts.length ?? 1, end2 = p.start + p.width * bins, each = plot.h / Math.max(1, p.groups.length), many3 = p.group !== null, step2 = p.marks.length > 1 ? (p.marks[1] ?? 1) - (p.marks[0] ?? 0) : p.width;
    const x = (v) => plot.x + (v - p.start) / (end2 - p.start) * plot.w, tall = (g) => many3 ? g.share : g.counts, top3 = p.most ?? Math.max(...p.groups.flatMap(tall), many3 ? 0.1 : 1);
    on2.scales.set("x:" + p.y, { at: x, from: plot.x, to: plot.x + plot.w });
    const rows2 = p.groups.map((g, i) => {
      const r = { x: plot.x, y: plot.y + i * each + (many3 ? HEAD2 : 0), w: plot.w, h: Math.max(1, each - (many3 ? HEAD2 + 4 : 0)) }, y = upright(on2, `readings:${g.name}`, r, [r], round(0, top3, r.h, !many3), many3 ? "" : "readings", [0, top3 * 1.04], many3 ? "%" : "");
      if (many3) {
        const name = cut(g.name, r.w * 0.6);
        on2.put(`head:${g.name}`, "text", { x: r.x, y: r.y - 6, class: "head" }, name);
        on2.put(`many:${g.name}`, "text", { x: r.x + on2.wide(name, "head") + 12, y: r.y - 6, class: "tick" }, count(g.n, "reading"));
      }
      base(on2, r, r.y + r.h, i);
      tall(g).forEach((n3, k) => {
        if (n3) {
          const from4 = x(p.start + k * p.width), wide5 = x(p.start + (k + 1) * p.width) - from4, gap2 = wide5 > 5 ? 1 : 0;
          on2.put(`column:${p.y}:${g.name}:${k}`, "rect", { x: from4 + gap2, y: y(n3), width: wide5 - 2 * gap2, height: r.y + r.h - y(n3), rx: gap2 * 1.5, class: "bar", "data-name": `${g.name} ${k}` }, "", { from: { y: r.y + r.h, height: 0 }, ...g.name && { par: `column:${p.y}::${k}` } });
        }
      });
      return { g, r, y };
    });
    const wide4 = Math.max(...p.marks.map((m) => said(m, step2).length)) * 6.4 + 10, every = Math.max(1, Math.ceil(p.marks.length * wide4 / plot.w));
    p.marks.forEach((m, i) => {
      if (i % every === 0) {
        const at6 = x(m);
        on2.put("along:" + p.y, "text", { x: Math.min(plot.x + plot.w, at6), y: plot.y + plot.h + 18, class: "tick", "text-anchor": at6 > plot.x + plot.w - wide4 / 2 ? "end" : "middle" }, said(m, step2), { on: { scale: "x:" + p.y, axis: "x", v: m, where: (to) => ({ x: to }) } });
      }
    });
    const cross = on2.over;
    return { rects, at: (px, py) => {
      cross.replaceChildren();
      const k = Math.floor((px - plot.x) / plot.w * bins), row = rows2[Math.floor((py - plot.y) / each)], n3 = row?.g.counts[k];
      if (!row || n3 === void 0) return null;
      const from4 = p.start + k * p.width, to = from4 + p.width, fine2 = Math.min(step2, p.width), middle2 = x(from4 + p.width / 2), first5 = exact(from4 + p.step / 2, p.step || 1), last3 = exact(to - p.step / 2, p.step || 1), says4 = !p.step ? `${said(from4, fine2)} to ${said(to, fine2)}` : first5 === last3 ? first5 : `${first5} to ${last3}`;
      add(cross, "line", { x1: middle2, x2: middle2, y1: row.r.y, y2: row.r.y + row.r.h, class: "cross" });
      return { x: middle2, y: row.r.y + 8, head: [says4, row.g.name].filter(Boolean).join(", "), rows: [{ name: "readings", tone: "", says: n3.toLocaleString("en") }, { name: "share", tone: "", says: `${(row.g.share[k] ?? 0).toFixed(1)}%` }] };
    } };
  }
  function brief(names5, slot) {
    if (names5.length < 2 || names5.every((n3) => cut(n3, slot - 8) === n3)) return names5.map((n3) => cut(n3, slot - 8));
    const [first5 = "", ...rest] = names5;
    let same3 = 0;
    while (same3 < first5.length && rest.every((n3) => n3[same3] === first5[same3])) same3++;
    while (same3 && /[\p{L}\p{N}]/u.test(first5[same3 - 1] ?? "")) same3--;
    const some3 = names5.map((n3) => n3.slice(same3)), every = Math.max(1, Math.ceil(Math.min(48, Math.max(...some3.map((n3) => n3.length)) * 6.4 + 9) / slot));
    return some3.map((n3, i) => i % every ? "" : cut(n3, slot * every - 8));
  }
  function bars(on2, p) {
    const { plot, rects } = frame(on2, p.x), values = p.bars.map((b) => b.v), whole = values.every(Number.isInteger), [low, high5] = p.ends ?? [Math.min(0, ...values), Math.max(0, ...values)], order2 = p.names ?? p.bars.map((b) => b.name), room3 = (high5 - low || 1) * 0.1, lo = low < 0 ? low - room3 : 0, hi = high5 > 0 || !low ? high5 + room3 : 0;
    const marks = round(lo, hi, plot.h, whole), step2 = (marks[1] ?? hi) - (marks[0] ?? lo), y = upright(on2, p.what, plot, [plot], marks, p.what, [lo, hi]), slot = plot.w / Math.max(1, order2.length), half = Math.min(32, slot * 0.3), zero = y(0), middle2 = (i) => plot.x + slot * (i + 0.5);
    const says4 = (v) => whole ? v.toLocaleString("en").replace("-", "−") : said(v, step2 / 100), fits2 = Math.max(...values.map((v) => says4(v).length)) * 6.6 + 4 <= slot;
    const names5 = brief(order2, slot);
    base(on2, plot, zero);
    p.bars.forEach((b) => {
      const m = middle2(order2.indexOf(b.name)), to = y(b.v), up2 = b.v >= 0, round2 = Math.min(3, Math.abs(zero - to), half), turn5 = up2 ? round2 : -round2;
      on2.put(`bar:${p.x}:${b.name}`, "path", { d: `M${m - half} ${zero}V${to + turn5}q0 ${-turn5} ${round2} ${-turn5}h${2 * (half - round2)}q${round2} 0 ${round2} ${turn5}V${zero}z`, class: "bar", "data-name": b.name }, "", { from: { d: `M${m - half} ${zero}V${zero}q0 0 0 0h${2 * half}q0 0 0 0V${zero}z` } });
      if (fits2) on2.put(`value:${p.x}:${b.name}`, "text", { x: m, y: up2 ? to - 7 : to + 15, class: "tick on", "text-anchor": "middle" }, says4(b.v));
    });
    names5.forEach((name, i) => {
      if (name) on2.put(`under:${p.x}:${order2[i] ?? ""}`, "text", { x: middle2(i), y: plot.y + plot.h + 18, class: "tick", "text-anchor": "middle" }, name);
    });
    return { rects, at: (px, py) => {
      const i = Math.floor((px - plot.x) / slot), b = py < plot.y ? void 0 : p.bars.find((one3) => one3.name === order2[i]);
      return b ? { x: middle2(i), y: plot.y + 6, head: b.name, rows: [{ name: p.what, tone: "", says: says4(b.v) }] } : null;
    } };
  }
  function scatter(on2, p, whole) {
    const { plot, rects } = frame(on2, p.x, beside(p.marks)), y = upright(on2, p.y, plot, [plot], p.marks, p.y), color = tones(p.names.slice(0, 4), /* @__PURE__ */ new Set(), whole), timed = p.along === "time", k = timed ? 1e3 : 1, lo = (p.across[0] ?? 0) * k, hi = (p.across.at(-1) ?? 1) * k;
    const a = axis(p.along, lo, hi, plot.w, (l) => l.length * 6 + 16), x = (v) => plot.x + a.at(v * k), ends2 = timed && a.ticks.length < 2, tight = plot.w < 140, side2 = ends2 ? tight ? 18 : 32 : timed ? 14 : 0, tone = (g) => p.group === null ? "g1" : color.get(p.names[g] ?? "") ?? "g0";
    base(on2, plot);
    on2.scales.set("x:" + p.x, { at: (v) => plot.x + a.at(v), from: plot.x, to: plot.x + plot.w });
    for (const t of ends2 ? [lo, hi].map((v) => ({ v, label: when(v, 864e5, tight ? v : void 0) })) : a.ticks) on2.put("along:" + p.x, "text", { x: Math.min(plot.x + plot.w + 4 - t.label.length * 3.1, Math.max(plot.x + side2, plot.x + a.at(t.v))), y: plot.y + plot.h + 18, class: "tick", "text-anchor": "middle" }, t.label, { on: { scale: "x:" + p.x, axis: "x", v: t.v, where: (to) => ({ x: to }) } });
    const path = (all3) => "M" + all3.map(([at6, v]) => `${x(at6)} ${y(v)}`).join("L"), its3 = (name) => p.group === null ? "g1" : color.get(name) ?? "g0", lines3 = (p.fit?.lines ?? []).filter((l) => p.group === null || color.has(l.name));
    for (const l of lines3) if (l.band) on2.put(`band:${l.name}`, "path", { d: path([...l.band.map(([at6, low]) => [at6, low]), ...l.band.map(([at6, , high5]) => [at6, high5]).reverse()]) + "z", class: "band " + its3(l.name) });
    const spots2 = p.dots.points.map(([at6, v, g, id], i) => ({ i, id, at: at6, v, g, x: x(at6), y: y(v) })), r = spots2.length > 1500 ? 1.8 : 2.6;
    for (const s of [...spots2].sort((m, n3) => Number(tone(m.g) !== "g0") - Number(tone(n3.g) !== "g0"))) on2.put(`row:${s.id ?? s.i}`, "circle", { cx: s.x, cy: s.y, r, class: "dot one " + tone(s.g) }, "", { from: { r: 0 }, crowd: true });
    if (p.fit?.equal) {
      const m = Math.max(lo, p.marks[0] ?? 0), n3 = Math.min(hi, p.marks.at(-1) ?? 1);
      if (m < n3) on2.put("equal", "path", { d: path([[m, m], [n3, n3]]), class: "equal" });
    }
    for (const l of lines3) for (const c of ["halo", "line fit " + its3(l.name)]) on2.put(`${c.slice(0, 4)}:${l.name}`, "path", { d: path(l.ends), class: c });
    const cross = on2.over, fine2 = Math.abs((p.marks[1] ?? 1) - (p.marks[0] ?? 0)) / 1e3, across2 = (hi - lo) / k / 1e4;
    return { rects, at: (px, py) => {
      cross.replaceChildren();
      const far = (s) => Math.hypot(s.x - px, s.y - py), near2 = spots2.reduce((m, s) => !m || far(s) < far(m) ? s : m, void 0);
      if (!near2 || far(near2) > NEAR) return null;
      add(cross, "circle", { cx: near2.x, cy: near2.y, r: 6, class: "ring" });
      const name = p.group === null ? "" : p.names[near2.g] ?? "another group", place2 = timed ? when(near2.at * 1e3, 6e4) : plainly(near2.at, across2);
      return { x: near2.x, y: Math.min(near2.y, plot.y + plot.h - 60), head: name || (timed ? place2 : "Reading"), rows: [...name || !timed ? [{ name: p.x, tone: "", says: place2 }] : [], { name: p.y, tone: name ? tone(near2.g) : "", says: plainly(near2.v, fine2) }] };
    } };
  }

  // src/chart/note.ts
  var NOTE = 26;
  var BASE = 14;
  var GAP3 = 14;
  var DOT = " · ";
  function note(on2, its3, names5, below) {
    const y = on2.y + BASE, { x: from4 } = below.rects.plot, edge2 = on2.x + on2.w;
    let left4 = from4, right = edge2, zone = null;
    for (const [name, tone] of names5) {
      const says4 = [cut(name, 110), its3.r[name]].filter(Boolean).join(" "), wide5 = on2.wide(says4, "head");
      if (left4 + wide5 > from4 + (edge2 - from4) * 0.85) break;
      if (its3.why) zone = { x: from4 - GAP3, y: on2.y, w: left4 + wide5 + 2 * GAP3 - from4, h: NOTE };
      on2.put(`note:${name}`, "text", { x: left4, y, class: `head of ${tone}` }, says4);
      left4 += wide5 + 12;
    }
    const parts2 = its3.parts ?? [], star = its3.sure || its3.star ? ["* below 0.05"] : [], words3 = [its3.test, ...parts2, its3.of, ...its3.filters].filter(Boolean), wide4 = (all3) => on2.wide(all3.join(DOT), "tick");
    if (its3.key) {
      const long = on2.wide(its3.key, its3.sure ? "sure" : "tick on"), xs = its3.pair.flatMap((name) => below.places?.get(name) ?? []).sort((a2, b2) => a2 - b2), [a] = xs, b = xs.at(-1);
      let middle2 = edge2 - long / 2;
      if (a !== void 0 && b !== void 0 && a < b) {
        const over6 = (a + b) / 2;
        middle2 = Math.min(edge2 - long / 2, left4 + wide4([its3.file, ...words3, ...star]) + GAP3 <= over6 - long / 2 ? over6 : Math.max(over6, b));
        on2.put("span", "line", { x1: a, x2: b, y1: on2.y + 21, y2: on2.y + 21, class: "span" });
        for (const name of its3.pair) {
          const x = below.places?.get(name);
          if (x !== void 0) on2.put(`span:${name}`, "line", { x1: x, x2: x, y1: on2.y + 21, y2: on2.y + 26, class: "span" });
        }
      }
      on2.put("key", "text", { x: middle2, y, class: its3.sure ? "sure" : "tick on", "text-anchor": "middle" }, its3.key);
      right = middle2 - long / 2 - GAP3;
      zone = { x: right, y: on2.y, w: long + 2 * GAP3, h: NOTE };
    }
    const room3 = right - left4, sifted = its3.filters.length > 1 ? [`${its3.filters.length} filters`] : its3.filters, few = (of, test = "") => [test, ...parts2, of, ...sifted].filter(Boolean);
    const line = [[its3.file, ...words3, ...star], ...parts2.length ? [[...words3, ...star]] : [], [its3.file, ...words3], words3, few(its3.of, its3.test), few(its3.of), few(""), parts2.length ? [...parts2.slice(0, 1), ...sifted] : []].find((all3) => wide4(all3) <= room3)?.join(DOT);
    if (line) on2.put("note", "text", { x: left4, y, class: "tick" }, line);
    return (px, py) => {
      if (!zone || !its3.why || px < zone.x || px > zone.x + zone.w || py < zone.y || py >= zone.y + zone.h) return null;
      add(on2.over, "path", { d: `M${zone.x + GAP3} ${y + 3}h${zone.w - 2 * GAP3}`, class: "cross" });
      return { x: zone.x + GAP3, y: on2.y + NOTE + 4, head: its3.why, rows: [] };
    };
  }

  // src/chart/split.ts
  var HEAD3 = 22;
  var GAP4 = 18;
  var WORDS = 26;
  var OWN = 58;
  var ROOM = 150;
  var NAMED = 44;
  function grid(n3, w, h, each) {
    const cols = Math.min(n3 <= 4 && n3 !== 3 ? Math.min(n3, 2) : 3, w < 480 ? 1 : w < 640 ? 2 : 3);
    return { cols, rows: Math.min(Math.ceil(n3 / cols), 3, Math.max(1, Math.floor((h - TOP - FOOT) / each))) };
  }
  var called = (t, i, room3) => `${i % room3}:${t.name}`;
  var layout = ({ tiles }, w, h) => grid(tiles.length, w, h, Math.max(ROOM, HEAD3 + 56 * (tiles[0]?.histogram?.groups.length ?? 0)));
  function part2(all3, name, at6, quiet, named3) {
    const scales = /* @__PURE__ */ new Map(), pre = name + "/", set2 = scales.set.bind(scales);
    scales.set = (key4, scale) => {
      all3.scales.set(pre + key4, scale);
      return set2(key4, scale);
    };
    return { ...all3, ...at6, scales, put: (mark4, tag, of, text3 = "", more2 = {}) => {
      if (named3 && mark4.startsWith("name:")) {
        named3(mark4 === "name:x" ? "x" : "y", text3);
        return;
      }
      if (quiet?.test(mark4)) return;
      const par = text3 ? [] : [...more2.par === void 0 ? [] : typeof more2.par === "string" ? [pre + more2.par] : more2.par.map((p) => pre + p), mark4];
      all3.put(pre + mark4, tag, of, text3, { ...more2, par, ...more2.on && { on: { ...more2.on, scale: pre + more2.on.scale } } });
    } };
  }
  function one(all3, s, t, paint2) {
    const { cols, rows: rows2 } = layout(s, all3.w, all3.h - NOTE);
    return paint2(part2(all3, called(t, s.tiles.indexOf(t), cols * rows2), all3, null));
  }
  function many(on2, s, page5, paint2) {
    const { tiles } = s, [first5] = tiles, { cols, rows: rows2 } = layout(s, on2.w, on2.h), room3 = cols * rows2, of = Math.max(1, Math.ceil(tiles.length / room3)), now6 = Math.max(0, Math.min(page5, of - 1)), shown6 = tiles.slice(now6 * room3, (now6 + 1) * room3);
    const marksOf2 = (t) => t?.compare?.marks ?? t?.line?.marks ?? t?.scatter?.marks, marks = marksOf2(first5), plain4 = Boolean(first5?.histogram ?? first5?.bars ?? first5?.scatter ?? first5?.heat), apart = Boolean(s.own && (first5?.histogram || tiles.some((t) => String(t.scatter?.across) !== String(first5?.scatter?.across)))), own3 = Boolean(first5?.control || s.own) || tiles.some((t) => String(marksOf2(t)) !== String(marks));
    const leftOf = (t) => {
      const its3 = marksOf2(t);
      return t.heat ? named(t.heat) : its3 ? beside(its3) : LEFT3;
    }, left4 = Math.max(...shown6.map(leftOf), LEFT3), foot = plain4 ? NAMED : FOOT, deep2 = apart && rows2 > 1 ? 24 : 0, gap2 = own3 ? OWN : plain4 ? WORDS : GAP4, rest = plain4 || own3 || first5?.line && !first5.compare ? 4 : 0, wide4 = Math.max(1, (on2.w - left4 - rest - gap2 * (cols - 1)) / cols), high5 = (on2.h - TOP - foot) / rows2;
    const isIts = (axis2) => apart ? axis2 === "x" || Boolean(first5?.scatter) : axis2 === "y";
    const names5 = { x: "", y: "" }, fits2 = (t, says4) => on2.wide(cut(t.name, wide4 * 0.5), "head") + 12 + on2.wide(says4, "tick") + (t.say ? 14 + on2.wide(t.say, t.sure ? "sure" : "tick on") : 0) <= wide4, long = shown6.every((t) => fits2(t, t.n));
    const all3 = shown6.map((t, i) => {
      const col = i % cols, pre = called(t, i, room3), r = { x: on2.x + left4 + col * (wide4 + gap2), y: on2.y + TOP + Math.floor(i / cols) * high5 + HEAD3, w: wide4, h: Math.max(1, high5 - HEAD3 - (rows2 > 1 ? 10 + deep2 : 0)) }, name = cut(t.name, wide4 * 0.5), y = r.y - 7;
      const quiet = [...own3 || !col ? [] : ["tick"], ...i + cols < shown6.length && !apart ? ["along", "under", "place"] : []];
      const its3 = paint2(part2(on2, pre, { x: r.x - leftOf(t), y: r.y - TOP, w: r.w + leftOf(t) + rest, h: r.h + TOP + foot }, quiet.length ? new RegExp(`^(${quiet.join("|")}):`) : null, (axis2, text3) => {
        if (!s.own || !isIts(axis2)) names5[axis2] = text3;
      }), t);
      on2.put(`${pre}/head`, "text", { x: r.x, y, class: "head" }, name);
      const says4 = long ? t.n : t.few && fits2(t, t.few) ? t.few : t.few || !fits2(t, t.n) ? "" : t.n, far = t.say ? on2.wide(t.say, t.sure ? "sure" : "tick on") : 0;
      if (says4) on2.put(`${pre}/many`, "text", { x: r.x + on2.wide(name, "head") + 12, y, class: "tick" }, says4);
      if (t.say) on2.put(`${pre}/key`, "text", { x: r.x + r.w - far / 2, y, class: t.sure ? "sure" : t.because ? "tick on" : "tick", "text-anchor": "middle" }, t.say);
      return { t, r, its: its3, far, cell: { name: t.name, x: r.x - 6, y: r.y - HEAD3, w: r.w + 12, h: r.h + HEAD3 + 4 } };
    });
    const top3 = on2.y + TOP + HEAD3, plot = { x: on2.x + left4, y: top3, w: Math.max(1, on2.w - left4), h: Math.max(1, on2.h - TOP - HEAD3 - foot) };
    if (names5.y) on2.put("name:y", "text", { x: 0, y: 0, class: "name", "text-anchor": "middle", transform: `translate(${on2.x + 11} ${plot.y + plot.h / 2}) rotate(-90)` }, names5.y);
    if (names5.x) on2.put("name:x", "text", { x: plot.x + plot.w / 2, y: on2.y + on2.h - 8, class: "name", "text-anchor": "middle" }, cut(names5.x, plot.w));
    const at6 = (x, y) => {
      on2.over.replaceChildren();
      const hit = all3.find(({ cell: c }) => x >= c.x && x <= c.x + c.w && y >= c.y && y <= c.y + c.h);
      if (!hit) return null;
      const { t, r, far } = hit, tip = hit.its.at(x, y);
      if (y >= r.y) return tip && { ...tip, head: `${t.name}, ${tip.head}` };
      on2.over.replaceChildren();
      if (!t.say || !t.because || x < r.x + r.w - far - 8) return null;
      add(on2.over, "path", { d: `M${r.x + r.w - far} ${r.y - 4}h${far}`, class: "cross" });
      return { x: r.x + r.w - far, y: r.y, head: t.because, rows: [] };
    };
    return { rects: { y: { ...plot, x: on2.x, w: left4 }, x: { ...plot, y: plot.y + plot.h, h: foot }, plot }, at: at6, page: { at: now6, of, room: room3, cells: all3.map((a) => a.cell) } };
  }

  // src/chart/view.ts
  var some2 = (n3, one3) => `${n3.toLocaleString("en")} ${one3}${n3 === 1 ? "" : "s"}`;
  var picked = (its3) => its3.control && paired(its3.control) ? Math.max(0, its3.control.panels.findIndex((q) => q.name === its3.pick)) : -1;
  var paired = (c) => c.panels.some((q) => q.planes[0]?.what);
  var turned = (its3) => its3.control?.group && paired(its3.control) ? its3.control : void 0;
  var left = (c) => `${c.left_out.toLocaleString("en")} not drawn${c.left_outside ? `, ${c.left_outside.toLocaleString("en")} beyond limits` : ""}`;
  var beyond = (planes) => {
    const n3 = planes.reduce((sum, q) => sum + q.beyond, 0);
    return n3 ? [`${some2(n3, "point")} beyond the axis`] : [];
  };
  function about(c) {
    return [...c.left_out ? [`${some2(c.left_out, "more group")} not drawn${c.left_outside ? `, ${c.left_outside.toLocaleString("en")} with points outside` : ""}`] : [], ...beyond(c.panels.flatMap((q) => q.planes))];
  }
  function first(its3) {
    const c = its3.control, pick3 = picked(its3), all3 = !c || pick3 < 0 && c.group ? [] : c.panels[Math.max(0, pick3)]?.planes ?? [], few = all3.filter((q) => !q.judged);
    return [...few.length && few.length === all3.length ? ["too few to judge"] : few.map(unjudged), ...pick3 < 0 ? [] : beyond(all3), ...all3.map(thinned)].filter(Boolean).map((x) => x.charAt(0).toUpperCase() + x.slice(1) + ". ").join("");
  }
  var thin = (d) => d && d.points.length < d.of ? [`${d.points.length.toLocaleString("en")} of ${d.of.toLocaleString("en")} readings drawn`] : [];
  var outOf = (c, pick3) => {
    const planes = (pick3 < 0 ? c.panels : c.panels.slice(pick3, pick3 + 1)).flatMap((q) => q.planes).filter((q) => q.judged), sum = (some3, of) => some3.reduce((n3, q) => n3 + of(q), 0).toLocaleString("en");
    const each = [...new Set(planes.map((q) => q.what))].map((what) => {
      const some3 = planes.filter((q) => q.what === what);
      return `${sum(some3, (q) => q.out)} of ${sum(some3, (q) => q.of)}${what && ` ${what}`}`;
    });
    return each.length ? `${each.join(", ")} outside` : "too few points to judge";
  };
  var colors = (compare3, line, whole) => tones((compare3?.boxes ?? line?.lines ?? []).map((x) => x.name), new Set((compare3?.boxes ?? []).filter((b) => b.apart).map((b) => b.name)), whole);
  function legend(its3) {
    if (its3.split) return legend(together(its3));
    if (its3.heat) return { names: [], more: its3.heat.key.plain ? [`Plain: ${its3.heat.key.plain}`] : [], key: its3.heat.key };
    if (its3.control) return { names: [], more: picked(its3) < 0 ? about(its3.control) : [] };
    const plain4 = its3.histogram ?? its3.bars ?? its3.scatter;
    if (plain4) {
      const out2 = "beyond" in plain4 ? plain4.beyond : 0, g = its3.scatter, names6 = g?.group ? g.names : [], color2 = [...tones(names6.slice(0, 4), /* @__PURE__ */ new Set(), its3.whole)], grey = [...names6.slice(4), ...g?.left_out ? [some2(g.left_out, "more group")] : []];
      return {
        names: [...color2, ...grey.length ? [[grey.join(", "), "g0"]] : []],
        more: [...plain4.left_out && !g ? [its3.bars ? `${some2(plain4.left_out, "bar")} in the middle not drawn` : `${some2(plain4.left_out, "more group")} not drawn`] : [], ...out2 ? [`${some2(out2, "reading")} beyond the axis`] : [], ...thin(g?.dots)]
      };
    }
    const { compare: compare3, line } = its3, all3 = compare3?.boxes ?? line?.lines ?? [], color = colors(compare3, line, its3.whole);
    const names5 = all3.length > 1 ? [...color].filter(([, t]) => t !== "g0").sort(([a], [b]) => inOrder2(a, b)) : [], rest = all3.length - names5.length, without = compare3 && line ? line.left_out : 0;
    const beyond2 = [...compare3?.beyond ? [some2(compare3.beyond, "reading")] : [], ...line?.beyond ? [some2(line.beyond, "point")] : []], out = compare3?.left_out ?? line?.left_out ?? 0;
    if (all3.length > 1 && rest) names5.push([(!names5.length ? some2(rest, "group") : rest > 1 ? "the others" : [...color].find(([, t]) => t === "g0")?.[0] ?? "") + (without ? `, ${without} without a line` : ""), "g0"]);
    return { names: names5, more: [...out ? [`${some2(out, "more group")} not drawn`] : [], ...beyond2.length ? [`${beyond2.join(", ")} beyond the axis`] : [], ...its3.dots ? [...thin(line?.dots), ...line?.dots?.aside ? [`${some2(line.dots.aside, "reading")} before or after the lines`] : []] : []] };
  }
  var chart = (on2, now6) => now6.histogram ? histogram(on2, now6.histogram) : now6.bars ? bars(on2, now6.bars) : now6.scatter ? scatter(on2, now6.scatter, now6.whole) : now6.heat ? heat(on2, now6.heat) : now6.control ? controls(on2, now6.control, picked(now6)) : now6.compare ?? now6.line ? paint(on2, now6.compare, now6.line, now6.dots, now6.whole, now6.tone) : nothing(on2);
  var nothing = (on2) => {
    const r = { x: on2.x, y: on2.y, w: on2.w, h: on2.h };
    return { rects: { x: r, y: r, plot: r }, at: () => null };
  };
  var large = (its3) => its3.split?.tiles.find((t) => t.name === its3.at?.big);
  function together(its3) {
    const tiles = its3.split?.tiles ?? [], [first5] = tiles, unique = (all3) => [...new Map(all3.map((x) => [x.name, x])).values()], sum = (of) => tiles.reduce((n3, t) => n3 + (of(t) ?? 0), 0);
    if (!first5) return its3;
    const boxes2 = tiles.flatMap((t) => t.compare?.boxes ?? []), apart = new Set(boxes2.filter((b) => b.apart).map((b) => b.name));
    return {
      whole: its3.whole,
      dots: its3.dots,
      ...first5.heat && !its3.split?.own && { heat: first5.heat },
      ...first5.control && { control: { ...first5.control, panels: tiles.flatMap((t) => t.control?.panels ?? []) } },
      ...first5.compare && { compare: { ...first5.compare, boxes: unique(boxes2).map((b) => ({ ...b, apart: apart.has(b.name) })), beyond: sum((t) => t.compare?.beyond) } },
      ...first5.line && { line: { ...first5.line, lines: unique(tiles.flatMap((t) => t.line?.lines ?? [])), beyond: sum((t) => t.line?.beyond), ...first5.line.dots && { dots: { points: tiles.flatMap((t) => t.line?.dots?.points ?? []), of: sum((t) => t.line?.dots?.of), aside: sum((t) => t.line?.dots?.aside) } } } },
      ...first5.scatter && { scatter: { ...first5.scatter, beyond: sum((t) => t.scatter?.beyond), dots: { points: tiles.flatMap((t) => t.scatter?.dots.points ?? []), of: sum((t) => t.scatter?.dots.of), aside: 0 } } }
    };
  }
  function draw(all3, now6) {
    if (now6.split) {
      const shared = together(now6), tone = colors(shared.compare, shared.line, shared.whole), big = large(now6), its4 = (t) => ({ ...t, whole: now6.whole, dots: now6.dots, tone });
      if (big) return one(all3, now6.split, big, (on4) => draw(on4, its4(big)));
      const on3 = { ...all3, y: NOTE, h: Math.max(0, all3.h - NOTE) }, grid2 = many(on3, now6.split, now6.at?.page ?? 0, (part5, t) => chart(part5, its4(t)));
      const page5 = grid2.page && grid2.page.of > 1 ? [`page ${grid2.page.at + 1} of ${grid2.page.of}`] : [];
      if (!now6.inside) return grid2;
      const over7 = note(all3, { ...now6.inside, parts: [...now6.inside.parts ?? [], ...page5] }, now6.split.tiles[0]?.compare ? [] : legend(shared).names.filter(([, t]) => t !== "g0"), grid2);
      return { ...grid2, at: (x, y) => {
        grid2.at(-1, -1);
        return over7(x, y) ?? grid2.at(x, y);
      } };
    }
    const on2 = { ...all3, y: all3.y + NOTE, h: Math.max(0, all3.h - NOTE) }, its3 = chart(on2, now6);
    if (!now6.inside) return its3;
    const out = now6.control && outOf(now6.control, picked(now6)), over6 = note(all3, out === void 0 ? now6.inside : { ...now6.inside, key: out, ...out.startsWith("too") ? { test: "" } : {} }, now6.compare ? [] : legend(now6).names.filter(([, tone]) => tone !== "g0"), its3);
    return { ...its3, at: (x, y) => {
      its3.at(-1, -1);
      return over6(x, y) ?? its3.at(x, y);
    } };
  }

  // src/app/Builder.tsx
  var Builder_exports = {};
  __export(Builder_exports, {
    Builder: () => Builder,
    Ramp: () => Ramp,
    forgetDraft: () => forgetDraft,
    forgetDrafts: () => forgetDrafts,
    hasDraft: () => hasDraft
  });

  // src/chart/glide.ts
  var GLIDE = 220;
  var MOVES = 1500;
  var NS = "http://www.w3.org/2000/svg";
  var NUMBER = /-?\d*\.?\d+(?:e-?\d+)?/g;
  var element = (tag) => document.createElementNS(NS, tag);
  var calm2 = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  var short = (v) => String(Math.round(v * 100) / 100);
  var pathOf = (stops) => stops.map((p, i) => p[3] ? `${stops[i - 1]?.[3] ? "L" : "M"}${p[1].toFixed(1)} ${p[2].toFixed(1)}` : "").join("");
  function paired2(a, b) {
    const places4 = [...new Set([...a, ...b].map((p) => p[0]))].sort((p, q) => p - q);
    const cut3 = (all3) => {
      let i = 0;
      return places4.flatMap((at6) => {
        while ((all3[i + 1]?.[0] ?? Infinity) <= at6) i++;
        const p = all3[i], q = all3[i + 1];
        if (!p) return [];
        if (at6 <= p[0] || !q) return [[at6, p[1], p[2], p[3]]];
        const t = (at6 - p[0]) / (q[0] - p[0]);
        return [[at6, p[1] + (q[1] - p[1]) * t, p[2] + (q[2] - p[2]) * t, p[3] && q[3]]];
      });
    };
    return [cut3(a), cut3(b)];
  }
  function between(a, b, t) {
    const out = {};
    for (const [k, to] of Object.entries(b)) {
      const from4 = a[k] ?? to;
      if (typeof to === "number") out[k] = typeof from4 === "number" ? from4 + (to - from4) * t : to;
      else if (k === "d" && typeof from4 === "string" && from4 !== to && from4.replace(NUMBER, "") === to.replace(NUMBER, "")) {
        const was = from4.match(NUMBER) ?? [];
        let i = 0;
        out[k] = to.replace(NUMBER, (n3) => {
          const p = Number(was[i++] ?? n3);
          return short(p + (Number(n3) - p) * t);
        });
      } else out[k] = to;
    }
    return out;
  }
  var numbers2 = (of) => Object.fromEntries(Object.entries(of).filter(([, v]) => typeof v === "number"));
  var above = (m, all3) => {
    const { par = [] } = m.more;
    for (const one3 of typeof par === "string" ? [par] : par) {
      const up2 = all3.get(one3);
      if (up2) return up2;
    }
    return void 0;
  };
  var moved = (a, b) => Object.entries(b).some(([k, v]) => a[k] !== v);
  function glider(host) {
    const svg = element("svg"), over6 = element("g"), ruler = element("text"), live = /* @__PURE__ */ new Map();
    let frame2 = 0, began2 = 0, scales = /* @__PURE__ */ new Map(), crowds = [];
    svg.setAttribute("role", "img");
    svg.append(over6);
    host.replaceChildren(svg);
    const fade = (e, seen4) => {
      e.style.opacity = seen4 >= 1 ? "" : seen4.toFixed(3);
    };
    const write = (l) => {
      for (const [k, v] of Object.entries(l.now)) {
        const said3 = typeof v === "number" ? short(v) : v;
        if (l.e.getAttribute(k) !== said3) l.e.setAttribute(k, said3);
      }
      if (l.m.more.stops) l.e.setAttribute("d", pathOf(l.stops));
    };
    const place2 = (l, t) => {
      if (!l.still) {
        l.now = between(l.a, l.b, t);
        if (l.pair) {
          const [a, b] = l.pair;
          l.stops = b.map((q, i) => {
            const p = a[i] ?? q;
            return [q[0], p[1] + (q[1] - p[1]) * t, p[2] + (q[2] - p[2]) * t, q[3]];
          });
        }
        if (t >= 1 && !l.gone) {
          l.now = l.m.of;
          l.stops = l.m.more.stops ?? [];
        }
        write(l);
        if (t >= 1) l.still = true;
      }
      const on2 = l.m.more.on, its3 = on2 && scales.get(on2.scale), at6 = on2 ? Number(l.now[on2.axis] ?? l.now[on2.axis + "1"]) : 0;
      fade(l.e, its3 && (at6 < its3.from - 7 || at6 > its3.to + 7) ? 0 : l.seen);
    };
    const step2 = (now6) => {
      const p = now6 < 0 ? 1 : Math.min(1, Math.max(0, (now6 - began2) / GLIDE)), t = 1 - (1 - p) ** 3;
      for (const [name, l] of live) {
        const late3 = l.m.tag === "text" ? 0.45 : 0.15;
        l.seen = p >= 1 ? Number(!l.gone) : l.gone ? l.seen0 * Math.max(0, 1 - p / (l.m.tag === "text" ? 0.45 : 0.7)) : l.seen0 + (1 - l.seen0) * Math.min(1, Math.max(0, p - late3) / (0.9 - late3));
        if (l.gone && l.seen <= 0) {
          l.e.remove();
          live.delete(name);
        } else if (p >= 1 || !l.still || l.seen0 < 1) place2(l, t);
      }
      for (const c of crowds) {
        c.now = c.from + (c.to - c.from) * p;
        fade(c.g, c.now);
        if (p >= 1 && !c.to) c.g.remove();
      }
      crowds = crowds.filter((c) => c.g.parentNode);
      frame2 = p < 1 ? requestAnimationFrame(step2) : 0;
    };
    return {
      show: (label2, paint2, glide = true) => {
        const w = host.clientWidth, h = host.clientHeight, marks = /* @__PURE__ */ new Map(), was = scales;
        if (!w || !h) return void 0;
        const quick = !glide || calm2() || !live.size;
        over6.replaceChildren();
        for (const [k, v] of [["width", w], ["height", h], ["aria-label", label2]]) svg.setAttribute(k, String(v));
        scales = /* @__PURE__ */ new Map();
        const done = paint2({
          x: 0,
          y: 0,
          w,
          h,
          over: over6,
          scales,
          put: (name, tag, of, text3 = "", more2 = {}) => {
            let key4 = text3 ? `${name}:${text3}` : name;
            while (marks.has(key4)) key4 += "'";
            marks.set(key4, { tag, of, text: text3, more: more2 });
          },
          wide: (text3, of) => {
            ruler.setAttribute("class", of);
            ruler.textContent = text3;
            svg.append(ruler);
            const n3 = ruler instanceof SVGTextElement ? ruler.getComputedTextLength() : 0;
            ruler.remove();
            return n3;
          }
        });
        const before4 = (m, on2) => {
          const its3 = m.more.on && on2.get(m.more.on.scale);
          return its3 && m.more.on ? { ...m.of, ...m.more.on.where(its3.at(m.more.on.v)) } : void 0;
        };
        const changes2 = [...marks].filter(([k, m]) => {
          const l = live.get(k);
          return !l || moved(l.now, m.of);
        }).length + [...live.keys()].filter((k) => !marks.has(k)).length;
        const many3 = !quick && changes2 > MOVES, old2 = element("g"), fresh3 = element("g"), stood = crowds.find((c) => c.to)?.now ?? 1;
        for (const [name, l] of live) {
          const m = marks.get(name);
          if (many3 && l.m.more.crowd) {
            old2.append(l.e);
            live.delete(name);
            continue;
          }
          if (m?.tag === l.m.tag) continue;
          if (m) {
            l.e.remove();
            live.delete(name);
            continue;
          }
          const up2 = above(l.m, marks);
          Object.assign(l, { gone: true, still: false, seen0: l.seen, a: l.now, b: up2 ? { ...l.now, ...numbers2(up2.of) } : before4(l.m, scales) ?? l.now, pair: up2?.more.stops ? paired2(l.stops, up2.more.stops) : null });
        }
        for (const [name, m] of marks) {
          let l = live.get(name);
          const stops = m.more.stops ?? [], crowd = many3 && Boolean(m.more.crowd);
          if (l) {
            for (const k of Object.keys(l.now)) if (!(k in m.of)) l.e.removeAttribute(k);
            const group = crowds.find((c) => c.g === l?.e.parentNode), still2 = !moved(l.now, m.of) && pathOf(l.stops) === pathOf(stops);
            Object.assign(l, { m, gone: false, seen0: group?.now ?? l.seen, a: l.now, b: m.of, pair: stops.length && !still2 ? paired2(l.stops, stops) : null, still: still2 });
          } else {
            const up2 = above(m, live), a = up2 ? { ...m.of, ...numbers2(up2.now) } : crowd ? m.of : before4(m, was) ?? { ...m.of, ...m.more.from };
            l = { e: element(m.tag), m, now: a, a, b: m.of, stops, pair: up2 && stops.length ? paired2(up2.stops, stops) : null, seen: crowd ? 1 : 0, seen0: crowd ? 1 : 0, gone: false, still: false };
            if (m.text) l.e.textContent = m.text;
            live.set(name, l);
          }
          if (crowd) {
            if (!fresh3.parentNode) over6.before(fresh3);
            fresh3.append(l.e);
          } else over6.before(l.e);
        }
        for (const c of crowds) {
          c.from = c.now;
          if (!c.g.childNodes.length) c.g.remove();
        }
        if (old2.childNodes.length) {
          svg.prepend(old2);
          crowds.push({ g: old2, from: stood, to: 0, now: stood });
        }
        if (fresh3.parentNode) crowds.push({ g: fresh3, from: 0, to: 1, now: 0 });
        cancelAnimationFrame(frame2);
        began2 = performance.now();
        step2(quick ? -1 : began2);
        return done;
      },
      end: () => {
        cancelAnimationFrame(frame2);
        frame2 = 0;
      }
    };
  }

  // src/app/building.ts
  var PLACES = ["y", "x", "group", "split"];
  var TAKES = { y: "a number", x: "a date, a number or text", group: "text, such as a machine", split: "one chart per value" };
  var KINDS = { trend: "Trend and boxes", line: "Line", scatter: "Scatter", histogram: "Histogram", bar: "Bars", control: "Control chart", heatmap: "Heatmap" };
  var ORDER = ["trend", "line", "scatter", "histogram", "bar", "heatmap", "control"];
  var text2 = (x) => typeof x === "string" ? x : "";
  function asListed(what, { name, column: column3, value }) {
    const { where: where2, ...rest } = what, of = (x) => x === value ? name : x, all3 = Array.isArray(where2) ? where2 : [];
    return { ...rest, y: of(rest.y), x: of(rest.x), where: name ? all3.filter((w) => !(Array.isArray(w) && w[0] === column3)).map((w) => Array.isArray(w) ? [of(w[0]), ...w.slice(1)] : w) : all3 };
  }
  function stateOf(c, its3) {
    const { long } = its3, w = long ? asListed(c.what, long) : c.what, kind = w.chart === "compare" ? "trend" : text2(w.chart), at6 = {}, { line } = its3.split?.tiles[0] ?? its3;
    const x = text2(w.x) || (kind === "trend" ? line?.x ?? "" : "");
    for (const [p, name] of [["y", text2(w.y)], ["x", x], ["group", text2(w.group)], ["split", text2(w.split)]]) if (name) at6[p] = name;
    const per = c.step ?? (text2(w.per) || (kind === "trend" && line ? line.per || "reading" : kind === "line" || kind === "control" ? "reading" : ""));
    return { at: at6, kind, per, by: text2(w.by), sort: text2(w.sort), fit: w.fit === "orthogonal" ? w.fit : "", dots: its3.dots ?? false, where: Array.isArray(w.where) ? w.where : [], course: kind === "trend" && !w.x && Boolean(x) };
  }
  var same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  var empty = (s) => !PLACES.some((p) => s.at[p]);
  var held2 = (s, name) => PLACES.find((p) => s.at[p] === name);
  var isOf = (all3, name) => Boolean(name && all3.find((c) => c.name === name)?.of);
  var param = (s, all3) => PLACES.find((p) => isOf(all3, s.at[p]));
  var instead = (s, c, all3) => c.of === "one" ? [param(s, all3)].find((p) => p && !c.no[p]) : void 0;
  var first2 = (s, c, all3) => instead(s, c, all3) ?? c.first.find((p) => !s.at[p]) ?? c.first[0];
  function put2(s, all3, name, p) {
    const from4 = held2(s, name), was = s.at[p], at6 = { ...s.at, [p]: name };
    if (from4 && from4 !== p) {
      if (was && !all3.find((c) => c.name === was)?.no[from4]) at6[from4] = was;
      else delete at6[from4];
    }
    if (isOf(all3, name)) {
      for (const q of PLACES) if (q !== p && isOf(all3, at6[q])) delete at6[q];
    }
    return inPlaces({ ...s, at: at6 }, s, all3);
  }
  function route(s, c, p, all3) {
    const to = p === "group" && c.no.group && !held2(s, c.name) ? instead(s, c, all3) ?? c.first.find((q) => !s.at[q]) : void 0;
    return to ?? p;
  }
  function says(s, all3, c, p) {
    const no = c.no[p], from4 = held2(s, c.name), other2 = c.of ? param(s, all3) : void 0, goes2 = other2 && other2 !== p && s.at[other2] !== c.name ? s.at[other2] : void 0, was = s.at[p] ?? goes2;
    if (no) return { no: true, what: no, more: "" };
    if (was === c.name) return { no: false, what: `${was} stays`, more: "" };
    const what = { y: `${c.name} as y`, x: `${c.name} along x`, group: `group by ${c.name}`, split: `one chart per ${c.name}` }[p], swaps = from4 && was && !all3.find((o) => o.name === was)?.no[from4];
    return { no: false, what, more: was ? `${swaps ? "swaps with" : "in place of"} ${was}${goes2 && goes2 !== was ? ` and ${goes2}` : ""}` : "" };
  }
  function off(s, p, all3) {
    const at6 = { ...s.at };
    delete at6[p];
    return inPlaces({ ...s, at: at6 }, s, all3);
  }
  var inPlaces = (s, was, all3) => ({ ...s, where: s.where.filter((w) => !Array.isArray(w) || !isOf(all3, String(w[0])) || PLACES.some((p) => s.at[p] === w[0])), course: s.course && Boolean(s.at.x) && s.at.x === was.at.x, at: Object.fromEntries(PLACES.flatMap((p) => s.at[p] ? [[p, s.at[p]]] : [])) });
  var num = (v) => Number(v).toLocaleString("en", { maximumSignificantDigits: 5 }).replace("-", "−");
  var day = (v, last3) => {
    const t = Date.parse(v.slice(0, 10));
    return Number.isNaN(t) ? v : when(t, 864e5, last3);
  };
  function inside2(c) {
    if (!c.different) return "empty";
    if (c.kind === "words") return `${c.different.toLocaleString("en")} ${c.different === 1 ? "value" : "values"}`;
    if (c.low === c.high) return c.kind === "time" ? day(c.low) : num(c.low);
    if (c.kind === "number") return `${num(c.low)} to ${num(c.high)}`;
    const from4 = Date.parse(c.low.slice(0, 10)), one3 = c.low.slice(0, 4) === c.high.slice(0, 4);
    return `${day(c.low, one3 ? from4 : void 0)} to ${day(c.high, one3 ? from4 : void 0)}`;
  }
  function found(name, sought2) {
    const low = name.toLowerCase(), on2 = /* @__PURE__ */ new Set();
    for (const part5 of sought2.toLowerCase().split(/\s+/).filter(Boolean)) {
      const i = low.indexOf(part5);
      if (i < 0) return null;
      for (let n3 = 0; n3 < part5.length; n3++) on2.add(i + n3);
    }
    return on2;
  }
  var NUMBERED = /(^|[^a-z])(id|no|nr|num|index|row)$/i;
  function ideas(all3) {
    const numbers3 = all3.filter((c) => c.kind === "number" && !c.no.y && c.different > 2 && !NUMBERED.test(c.name)), y = numbers3[0]?.name, other2 = numbers3.find((c) => c.name !== y && !(c.of && numbers3[0]?.of))?.name;
    const group = all3.find((c) => c.kind === "words" && !c.of && !c.no.group && c.different > 1 && c.different <= 12)?.name, time = all3.find((c) => c.kind === "time" && !c.no.x)?.name;
    if (!y) return group ? [{ kind: "bar", says: `rows by ${group}`, at: { x: group } }] : [];
    return [
      ...group ? [{ kind: "trend", says: `${y} by ${group}`, at: { y, group } }] : [],
      ...time ? [{ kind: "line", says: `${y} over time`, at: { y, x: time } }] : [],
      ...other2 ? [{ kind: "scatter", says: `${y} against ${other2}`, at: { y, x: other2 } }] : [{ kind: "histogram", says: `how ${y} is spread`, at: { y } }]
    ];
  }

  // src/app/carry.ts
  var middle = (r) => [r.left + r.width / 2, r.top + r.height / 2];
  var moved2 = ([x, y], turn5) => `translate(${x}px, ${y}px) translate(-50%, -50%) rotate(${turn5}deg)`;
  var FAR = 4;
  var LEAVE = 120;
  function carrier(o) {
    let pressed2 = null, c = null, to = [0, 0], wide4 = 0, began2 = 0, was = false;
    const follow = () => {
      if (!c) return;
      const k = calm2() ? 0 : (1 - Math.min(1, Math.max(0, performance.now() - began2) / LEAVE)) ** 3, [x, y] = to, [hx, hy] = c.home;
      c.at = [x + (hx - x) * k, y + (hy - y) * k];
      c.tilt = c.turn * k;
      c.e.style.transform = moved2(c.at, c.tilt);
    };
    const step2 = () => {
      follow();
      if (c && performance.now() - began2 < LEAVE) requestAnimationFrame(step2);
    };
    const end2 = (drop4) => {
      const all3 = c;
      if (all3 && pressed2 && o.root.hasPointerCapture(pressed2.id)) o.root.releasePointerCapture(pressed2.id);
      pressed2 = null;
      c = null;
      if (!all3) return;
      document.body.classList.remove("cb-carry");
      setTimeout(() => {
        was = false;
      });
      o.end(all3, drop4);
    };
    const down = (e) => {
      const s = e.button || !e.isPrimary || c || !(e.target instanceof Element) ? void 0 : o.source(e.target);
      if (s) pressed2 = { s, x: e.clientX, y: e.clientY, id: e.pointerId };
    };
    const move2 = (e) => {
      if (!pressed2 || e.pointerId !== pressed2.id) return;
      if (!e.buttons) {
        end2(false);
        return;
      }
      if (!c) {
        if (Math.hypot(e.clientX - pressed2.x, e.clientY - pressed2.y) <= FAR) return;
        const { name, from: from4, chip, turn: turn5 } = pressed2.s, home2 = middle(from4.getBoundingClientRect());
        o.begin(name);
        c = { name, chip, e: o.ghost(name), at: home2, tilt: turn5, home: home2, turn: turn5 };
        wide4 = c.e.offsetWidth;
        began2 = performance.now();
        was = true;
        document.body.classList.add("cb-carry");
        try {
          o.root.setPointerCapture(pressed2.id);
        } catch {
        }
        requestAnimationFrame(step2);
      }
      to = [e.clientX + 14 + wide4 / 2, e.clientY - 22];
      follow();
      o.over(e.clientX, e.clientY);
    };
    const up2 = (e) => {
      if (e.pointerId !== pressed2?.id) return;
      if (c) o.over(e.clientX, e.clientY);
      end2(true);
    };
    const lost2 = (e) => {
      if (e.pointerId === pressed2?.id) end2(false);
    };
    const cancel = () => end2(false);
    const click = (e) => {
      if (!was) return;
      was = false;
      e.preventDefault();
      e.stopImmediatePropagation();
    };
    o.root.addEventListener("pointerdown", down);
    window.addEventListener("pointermove", move2);
    window.addEventListener("pointerup", up2);
    window.addEventListener("pointercancel", lost2);
    window.addEventListener("blur", cancel);
    window.addEventListener("click", click, true);
    return { on: () => c !== null, cancel, stop: () => {
      c?.e.remove();
      c = null;
      pressed2 = null;
      document.body.classList.remove("cb-carry");
      o.root.removeEventListener("pointerdown", down);
      window.removeEventListener("pointermove", move2);
      window.removeEventListener("pointerup", up2);
      window.removeEventListener("pointercancel", lost2);
      window.removeEventListener("blur", cancel);
      window.removeEventListener("click", click, true);
    } };
  }

  // src/app/Filters.tsx
  var Filters_exports = {};
  __export(Filters_exports, {
    filters: () => filters2
  });
  var _tmpl$20 = /* @__PURE__ */ template(`<div class=cb-vals role=group>`);
  var _tmpl$212 = /* @__PURE__ */ template(`<label class=cb-term><input type=text spellcheck=false autocomplete=off placeholder="Find, or paste a list">`);
  var _tmpl$37 = /* @__PURE__ */ template(`<p class=cb-miss role=status>`);
  var _tmpl$46 = /* @__PURE__ */ template(`<div class=cb-val><button type=button class=cb-box role=checkbox></button><button type=button class=cb-only><span></span><em>`);
  var _tmpl$55 = /* @__PURE__ */ template(`<i>`);
  var _tmpl$65 = /* @__PURE__ */ template(`<div class=cb-range><div class=cb-bars>`);
  var _tmpl$75 = /* @__PURE__ */ template(`<div class=cb-foot>`);
  var _tmpl$84 = /* @__PURE__ */ template(`<button type=button tabindex=-1><i>`);
  var _tmpl$94 = /* @__PURE__ */ template(`<button type=button class=cb-knob role=slider aria-valuemin=0 aria-valuemax=100>`);
  var _tmpl$103 = /* @__PURE__ */ template(`<input type=text autocomplete=off>`);
  var _tmpl$113 = /* @__PURE__ */ template(`<span>to`);
  var _tmpl$123 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$133 = /* @__PURE__ */ template(`<label>last <input type=text inputmode=numeric autocomplete=off> days`);
  var _tmpl$142 = /* @__PURE__ */ template(`<div class=cb-card><header><button type=button class=cb-name><b></b><em></em></button><button type=button class=cb-mini data-tip="Remove filter"></button></header><div class=cb-body>`);
  var _tmpl$152 = /* @__PURE__ */ template(`<button type=button class=cb-mini>`);
  var _tmpl$162 = /* @__PURE__ */ template(`<span class=cb-units role=group aria-label="Bars by">`);
  var _tmpl$172 = /* @__PURE__ */ template(`<button type=button class=cb-mini data-tip="One back"aria-label="One back">`);
  var _tmpl$182 = /* @__PURE__ */ template(`<button type=button class=cb-mini data-tip="One further"aria-label="One further">`);
  var _tmpl$192 = /* @__PURE__ */ template(`<button type=button>`);
  var _tmpl$202 = /* @__PURE__ */ template(`<section class=cb-filters aria-label=Filters><header><b>Filters</b><span role=status></span><button type=button class=cb-mini data-tip="Clear all filters"aria-label="Clear all filters"></button></header><button type=button class=cb-fplace><b>filter</b><span></span></button><div class=cb-cards>`);
  var _tmpl$21 = /* @__PURE__ */ template(`<span class="cb-chip cb-fchip"><button type=button class=cb-open data-tip="Show filter"><span></span></button><button type=button class=cb-off data-tip="Remove filter">`);
  var _tmpl$222 = /* @__PURE__ */ template(`<div class=cb-fchips>`);
  var TYPED = 180;
  var UNIT = {
    day: "D",
    week: "W",
    month: "M",
    year: "Y"
  };
  var isWords = (k) => Boolean(k && "values" in k);
  function filters2(o) {
    const [opened2, setOpened2] = createSignal2([]), [folded, setFolded] = createSignal2([]), [newest, setNewest] = createSignal2(""), [tight, setTight] = createSignal2(false);
    const [counts, setCounts] = createSignal2({}), [units, setUnits] = createSignal2({}), [finds, setFinds] = createSignal2({}), [seeking, setSeeking] = createSignal2([]), [full, setFull] = createSignal2([]);
    const [held4, setHeld] = createSignal2(null);
    let box6, spot, row, next2 = "", busy2 = false, gone2 = false, mine2 = "";
    const pending = /* @__PURE__ */ new Set(), waits4 = /* @__PURE__ */ new Map();
    const known3 = createMemo2(() => {
      const now6 = filtered(o.where());
      return [...opened2(), ...now6.filter((n3) => !opened2().includes(n3))].filter((n3) => o.columns().some((c) => c.name === n3));
    });
    const col = (name) => o.columns().find((c) => c.name === name), many3 = (name) => col(name)?.kind === "words" && (col(name)?.different ?? 0) > 53;
    const on2 = (name) => filtered(o.where()).includes(name), shut2 = (name) => folded().includes(name) || tight() && name !== (known3().includes(newest()) ? newest() : known3().at(-1));
    const card2 = (name) => [...box6?.querySelectorAll(".cb-card") ?? []].find((e) => e.dataset.card === name);
    const asked5 = createMemo2(() => JSON.stringify({
      where: o.where(),
      take: o.take(),
      cards: known3().map((n3) => ({
        column: n3,
        ...units()[n3] && { unit: units()[n3] },
        ...finds()[n3] && { find: finds()[n3] }
      }))
    }));
    async function count3() {
      if (busy2 || gone2) return;
      busy2 = true;
      for (let now6 = next2; now6 && !gone2; now6 = next2 === now6 ? "" : next2) {
        const q = JSON.parse(now6), got2 = await ask({
          type: "chart_filter",
          path: o.path,
          ...q
        });
        if (gone2 || got2.dropped || got2.why) continue;
        setCounts((was) => ({
          ...got2,
          cards: {
            ...was.cards,
            ...got2.cards
          }
        }));
        flush();
        if (now6 === next2) for (const name of [...pending]) {
          const k = got2.cards?.[name];
          if (isWords(k) && pending.delete(name)) {
            change2(put(untrack(o.where), name, ofWords(name, k.keep ?? [])), "find:" + name);
            flush();
          }
        }
      }
      busy2 = false;
    }
    const change2 = (where2, same3) => {
      mine2 = JSON.stringify(where2);
      o.change(where2, same3);
    }, look4 = (where2, back3 = []) => {
      mine2 = JSON.stringify(where2 ?? back3);
      o.look(where2);
    };
    createEffect2(() => JSON.stringify(o.where()), (now6) => {
      if (now6 !== mine2) {
        mine2 = now6;
        for (const t of waits4.values()) clearTimeout(t);
        pending.clear();
        setFinds({});
        setFull([]);
      }
    });
    createEffect2(() => known3().length ? asked5() : "", (now6) => {
      next2 = now6;
      if (now6) void count3();
    });
    const fit3 = () => {
      if (!box6) return;
      setTight(false);
      flush();
      if (box6.scrollHeight > box6.clientHeight + 1) {
        setTight(true);
        flush();
      }
    };
    createEffect2(() => [
      known3().join("\n"),
      newest(),
      folded().length,
      known3().filter((n3) => counts().cards?.[n3]).length,
      seeking().length
    ], () => queueMicrotask(() => {
      if (!gone2) fit3();
    }));
    const set2 = (name, next3, same3) => {
      setFull((x) => x.filter((n3) => n3 !== name));
      change2(put(untrack(o.where), name, next3), same3);
    };
    const forget3 = (name) => {
      setFinds(({ [name]: _, ...rest }) => rest);
      pending.delete(name);
      clearTimeout(waits4.get(name));
    };
    function open3(name) {
      setOpened2((x) => x.includes(name) ? x : [...untrack(known3), name].filter((n3, i, all3) => all3.indexOf(n3) === i));
      setFolded((x) => x.filter((n3) => n3 !== name));
      setNewest(name);
      flush();
      queueMicrotask(() => {
        const e = card2(name);
        e?.scrollIntoView({ block: "nearest" });
        if (!calm2()) e?.animate([{ opacity: 0.3 }, { opacity: 1 }], {
          duration: 220,
          easing: "ease-out"
        });
      });
    }
    function drop4(name) {
      forget3(name);
      setOpened2((x) => x.filter((n3) => n3 !== name));
      setSeeking((x) => x.filter((n3) => n3 !== name));
      if (untrack(() => on2(name))) set2(name, []);
      flush();
      spot?.focus({ preventScroll: true });
    }
    function clear() {
      pending.clear();
      for (const t of waits4.values()) clearTimeout(t);
      setFinds({});
      setOpened2([]);
      setFolded([]);
      setSeeking([]);
      setFull([]);
      if (untrack(o.where).length) change2([]);
      flush();
    }
    const wordsOf2 = (name) => {
      const k = counts().cards?.[name];
      return isWords(k) ? k : void 0;
    };
    function pick3(name, v, add3) {
      const all3 = untrack(() => wordsOf2(name)?.values.map(([x]) => x) ?? []), had = untrack(() => kept(o.where(), name, all3) ?? (full().includes(name) ? all3 : [])), whole = !untrack(() => many3(name)) && !untrack(finds)[name];
      const now6 = !add3 ? had.length === 1 && had[0] === v ? [] : [v] : had.includes(v) ? had.filter((x) => x !== v) : [...all3.filter((x) => had.includes(x) || x === v), ...had.filter((x) => !all3.includes(x))], every = whole && now6.length === all3.length;
      set2(name, every ? [] : ofWords(name, now6));
      if (every && add3) setFull((x) => [...x, name]);
      flush();
    }
    function type3(name, v, at6 = TYPED) {
      clearTimeout(waits4.get(name));
      setFinds((x) => ({
        ...x,
        [name]: v
      }));
      if (v.trim()) pending.add(name);
      else pending.delete(name);
      if (!v.trim()) waits4.set(name, window.setTimeout(() => {
        forget3(name);
        set2(name, [], "find:" + name);
        flush();
      }, at6));
      flush();
    }
    function stepped(name, by) {
      const k = untrack(counts).cards?.[name];
      if (k && "starts" in k) {
        const ends2 = endsOf(untrack(o.where), name, k.high), [a, b] = spots(k, ends2), n3 = k.starts.length, i = ends2 ? (by > 0 ? Math.ceil(b * n3 - 1e-6) - 1 : Math.floor(a * n3 + 1e-6)) + by : by > 0 ? 0 : n3 - 1, from4 = k.starts[i], to = k.ends[i];
        if (from4 && to) set2(name, ofEnds(name, [from4, to], false));
      } else if (isWords(k)) {
        const all3 = k.values.map(([v2]) => v2), had = kept(untrack(o.where), name, all3) ?? [], last3 = (by > 0 ? had.at(-1) : had[0]) ?? "", v = had.length ? all3[all3.indexOf(last3) + by] : all3.at(by > 0 ? 0 : -1);
        if (v !== void 0) set2(name, ofWords(name, [v]));
      }
      flush();
    }
    const Choice = (p) => {
      const name = untrack(() => p.name), k = createMemo2(() => wordsOf2(name)), some3 = createMemo2(() => k()?.values ?? []), stay = createMemo2(() => kept(o.where(), name, some3().map(([v]) => v))), all3 = createMemo2(() => full().includes(name) && !stay());
      const color = createMemo2(() => o.group() === name && !many3(name) && some3().length <= 4 && !finds()[name] ? tones(some3().map(([v]) => v), /* @__PURE__ */ new Set()) : /* @__PURE__ */ new Map()), search = () => many3(name) || seeking().includes(name);
      const says4 = createMemo2(() => {
        const w = k(), q = finds()[name]?.trim();
        if (!w) return "";
        const no = w.missing ?? [];
        return [!q ? `${w.different.toLocaleString("en")} values` : w.keep === null ? "More than 500, type more" : `${w.found.toLocaleString("en")} found`, ...q && no.length && w.found ? [`not ${no.slice(0, 2).join(", ")}${no.length > 2 ? ` and ${no.length - 2} more` : ""}`] : []].join(", ");
      });
      return [memo(() => {
        return memo(() => {
          return !!search();
        })() ? [(() => {
          var _el$2 = _tmpl$212();
          var _el$3 = _el$2.firstChild;
          insert(_el$2, createComponent(FileIcon, { name: "find" }), _el$3);
          _el$3.addEventListener("paste", (e) => {
            const list5 = pasted(e);
            if (list5.length) {
              e.currentTarget.value = list5.join(", ");
              type3(name, list5.join(", "));
            }
          });
          _el$3.addEventListener("input", (e) => type3(name, e.currentTarget.value));
          setAttribute(_el$3, "aria-label", `Find in ${name}`);
          effect2(() => finds()[name] ?? "", (_v$) => {
            _el$3.value = _v$ ?? "";
          });
          return _el$2;
        })(), (() => {
          var _el$4 = _tmpl$37();
          insert(_el$4, says4);
          return _el$4;
        })()] : void 0;
      }), (() => {
        var _el$ = _tmpl$20();
        setAttribute(_el$, "aria-label", name);
        insert(_el$, createComponent(For, {
          get each() {
            return some3();
          },
          keyed: ([v]) => v,
          children: (one3) => {
            const v = untrack(() => one3()[0]), ticked2 = () => all3() || (stay()?.includes(v) ?? false);
            var _el$5 = _tmpl$46();
            var _el$6 = _el$5.firstChild;
            var _el$7 = _el$6.nextSibling;
            var _el$8 = _el$7.firstChild;
            var _el$9 = _el$8.nextSibling;
            setAttribute(_el$5, "data-val", v);
            _el$6.addEventListener("click", () => pick3(name, v, true));
            setAttribute(_el$6, "aria-label", v || "(empty)");
            insert(_el$6, createComponent(FileIcon, { name: "tick" }));
            _el$7.addEventListener("keydown", (e) => {
              const by = e.key === "ArrowDown" ? 1 : e.key === "ArrowUp" ? -1 : 0;
              if (!by) return;
              e.preventDefault();
              e.stopPropagation();
              stepped(name, by);
              const now6 = kept(untrack(o.where), name, []) ?? [];
              [...card2(name)?.querySelectorAll(".cb-val") ?? []].find((x) => x.dataset.val === now6[0])?.querySelector(".cb-only")?.focus();
            });
            _el$7.addEventListener("click", (e) => pick3(name, v, e.ctrlKey || e.metaKey));
            setAttribute(_el$7, "data-tip", `Only ${v || "(empty)"}`);
            insert(_el$7, (() => {
              var _c$ = memo(() => {
                return !!color().get(v);
              });
              return () => {
                return _c$() ? (() => {
                  var _el$10 = _tmpl$55();
                  effect2(() => readShallow(color().get(v)), (_v$, _$p) => {
                    className(_el$10, _v$, _$p);
                  });
                  return _el$10;
                })() : void 0;
              };
            })(), _el$8);
            insert(_el$8, v || "(empty)");
            insert(_el$9, () => {
              return one3()[1].toLocaleString("en");
            });
            effect2(() => {
              return {
                e: !!ticked2(),
                t: !one3()[1],
                a: !!(Boolean(stay()) && !ticked2()),
                o: ticked2() ? "true" : "false",
                i: `Only ${v || "(empty)"}, ${one3()[1]} rows`
              };
            }, ({ e, t, a, o: o2, i }, _p$) => {
              e !== _p$?.e && _el$5.classList.toggle("on", e);
              t !== _p$?.t && _el$5.classList.toggle("none", t);
              a !== _p$?.a && _el$5.classList.toggle("out", a);
              o2 !== _p$?.o && setAttribute(_el$6, "aria-checked", o2);
              i !== _p$?.i && setAttribute(_el$7, "aria-label", i);
            });
            return _el$5;
          }
        }));
        effect2(() => String(search() ? 0 : col(name)?.different ?? 0), (_v$) => {
          setStyleProperty(_el$, "--n", _v$);
        });
        return _el$;
      })()];
    };
    let start2 = [];
    function release(drop5) {
      const h = untrack(held4);
      if (!h) return;
      setHeld(null);
      if (drop5 && h.before.join("\n") !== h.ends.join("\n")) {
        setFull((x) => x.filter((n3) => n3 !== h.name));
        change2(put(start2, h.name, ofEnds(h.name, h.ends, untrack(() => col(h.name)?.kind === "number"))));
      } else look4(null, start2);
      flush();
    }
    const letGo = () => {
      const was = Boolean(untrack(held4));
      release(false);
      return was;
    };
    const Range = (p) => {
      const name = untrack(() => p.name), number = untrack(() => col(name)?.kind === "number"), k = createMemo2(() => {
        const c = counts().cards?.[name];
        return c && !isWords(c) ? c : void 0;
      }), ends2 = createMemo2(() => {
        const h = held4();
        return h?.name === name ? h.ends : endsOf(o.where(), name, k()?.high);
      });
      const stands = () => endsOf(untrack(o.where), name, untrack(k)?.high) ?? ["", ""], parts2 = createMemo2(() => {
        const h = held4();
        return h?.name === name ? [h.ends] : stretches(o.where(), name, k()?.high);
      }), last3 = () => held4()?.name === name ? 0 : lastOf(o.where(), name);
      const at6 = createMemo2(() => {
        const c = k();
        return c ? spots(c, ends2()) : [0, 1];
      }), most2 = createMemo2(() => Math.max(1, ...k()?.counts ?? []));
      const numbers3 = () => {
        const c = k();
        return c && "edges" in c ? c : void 0;
      }, times2 = () => {
        const c = k();
        return c && "starts" in c ? c : void 0;
      };
      const shownAt = (end2) => {
        const c = numbers3(), v = ends2()?.[end2];
        return c ? v ? figure(v) : axisText(c, end2 ? c.high : c.low) : v || (end2 ? k()?.high : k()?.low)?.slice(0, 10) || "";
      };
      const says4 = (end2) => {
        const c = k(), v = ends2()?.[end2] || (end2 ? c?.high : c?.low) || "";
        return number ? shownAt(end2) : days([v, v], year());
      };
      const year = () => times2()?.high.slice(0, 4) ?? "";
      let bars2;
      const take3 = (e, end2) => {
        if (e.button || !untrack(k)) return;
        e.preventDefault();
        e.currentTarget.focus();
        e.currentTarget.setPointerCapture(e.pointerId);
        const ends3 = stands();
        start2 = untrack(o.where);
        setHeld({
          name,
          end: end2,
          ends: ends3,
          before: ends3
        });
        flush();
      };
      const move2 = (e) => {
        const h = untrack(held4), c = untrack(k), r = bars2?.getBoundingClientRect();
        if (!h || h.name !== name || !c || !r) return;
        const v = valueAt(c, Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), h.end), now6 = h.end ? [h.ends[0], v] : [v, h.ends[1]];
        if (v === h.ends[h.end] || !inOrder(now6, number)) return;
        setHeld({
          ...h,
          ends: now6
        });
        flush();
        look4(put(untrack(o.where), name, ofEnds(name, now6, number)));
      };
      const key4 = (e, end2) => {
        const by = e.key === "ArrowRight" || e.key === "ArrowUp" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowDown" ? -1 : 0, c = untrack(k), was = stands();
        if (c && (e.key === "Home" || e.key === "End")) {
          e.preventDefault();
          if (e.key === "End" === Boolean(end2)) {
            set2(name, ofEnds(name, end2 ? [was[0], ""] : ["", was[1]], number), `knob:${name}:${end2}`);
            flush();
          }
          return;
        }
        if (!by || !c) return;
        e.preventDefault();
        e.stopPropagation();
        const v = nudged(c, was, end2, by), now6 = end2 ? [was[0], v] : [v, was[1]];
        if (inOrder(now6, number)) {
          set2(name, ofEnds(name, now6, number), `knob:${name}:${end2}`);
          flush();
        }
      };
      const enter2 = (e, end2) => {
        const c = untrack(k), was = stands(), v = c && e.value !== untrack(() => shownAt(end2)) ? typed(c, e.value, end2) : was[end2];
        if (v !== void 0 && v !== was[end2]) {
          const now6 = end2 ? [was[0], v] : [v, was[1]];
          set2(name, ofEnds(name, inOrder(now6, number) ? now6 : [v, v], number));
          flush();
        }
        e.value = untrack(() => shownAt(end2));
      };
      const only = (i, add3) => {
        const c = untrack(times2), from4 = c?.starts[i], to = c?.ends[i], had = stretches(untrack(o.where), name, c?.high), [was] = had;
        if (!c || !from4 || !to) return;
        set2(name, add3 && !clocked(c) ? toggled(name, had, [from4, to], c.low, c.high) : had.length === 1 && was?.[0] === from4 && was[1] === to ? [] : ofEnds(name, [from4, to], false));
        flush();
      };
      const back3 = (e) => {
        const n3 = Number(e.value.trim() || 0), was = untrack(last3);
        if (Number.isInteger(n3) && n3 >= 0 && n3 <= 36525 && n3 !== was) {
          set2(name, n3 ? [[
            name,
            "last",
            n3
          ]] : []);
          flush();
        }
        e.value = String(untrack(last3) || "");
      };
      return [(() => {
        var _el$11 = _tmpl$65();
        var _el$12 = _el$11.firstChild;
        _el$11.addEventListener("pointercancel", () => release(false));
        _el$11.addEventListener("pointerup", () => release(true));
        _el$11.addEventListener("pointermove", move2);
        _el$11.classList.toggle("dated", !!!number);
        ref(() => {
          return (el) => {
            bars2 = el;
          };
        }, _el$12);
        insert(_el$12, createComponent(For, {
          get each() {
            return k()?.counts ?? [];
          },
          keyed: false,
          children: (n3, i) => {
            const out = () => {
              const d = times2();
              if (d) return parts2().length > 0 && !parts2().some((one3) => touches(d, i, one3));
              const all3 = k()?.counts.length ?? 1;
              return (i + 1) / all3 <= at6()[0] + 1e-6 || i / all3 >= at6()[1] - 1e-6;
            }, day3 = () => {
              const c = times2();
              return c ? days([c.starts[i] ?? "", c.ends[i] ?? ""], year()) : "";
            };
            var _el$14 = _tmpl$84();
            var _el$15 = _el$14.firstChild;
            _el$14.addEventListener("click", (e) => only(i, e.ctrlKey || e.metaKey));
            setAttribute(_el$14, "aria-hidden", number ? "true" : void 0);
            effect2(() => {
              return {
                e: !!out(),
                t: day3() ? `Only ${day3()}` : void 0,
                a: day3() || void 0,
                o: n3() / most2() * 100 + "%"
              };
            }, ({ e, t, a, o: o2 }, _p$) => {
              e !== _p$?.e && _el$14.classList.toggle("out", e);
              t !== _p$?.t && setAttribute(_el$14, "data-tip", t);
              a !== _p$?.a && setAttribute(_el$14, "aria-label", a);
              o2 !== _p$?.o && setStyleProperty(_el$15, "height", o2);
            });
            return _el$14;
          }
        }));
        insert(_el$11, createComponent(For, {
          get each() {
            return k()?.counts.length === 0 ? [] : [0, 1];
          },
          children: (end2) => (() => {
            var _el$16 = _tmpl$94();
            _el$16.addEventListener("keydown", (e) => key4(e, end2));
            _el$16.addEventListener("pointerdown", (e) => take3(e, end2));
            setAttribute(_el$16, "data-end", end2);
            setAttribute(_el$16, "aria-label", `${name} ${end2 ? "to" : "from"}`);
            effect2(() => {
              return {
                e: at6()[end2] * 100 + "%",
                t: says4(end2),
                a: Math.round(at6()[end2] * 100)
              };
            }, ({ e, t, a }, _p$) => {
              e !== _p$?.e && setStyleProperty(_el$16, "left", e);
              t !== _p$?.t && setAttribute(_el$16, "aria-valuetext", t);
              a !== _p$?.a && setAttribute(_el$16, "aria-valuenow", a);
            });
            return _el$16;
          })()
        }), null);
        effect2(() => !!(k()?.counts.length === 0), (_v$, _$p) => {
          _v$ !== _$p && _el$11.classList.toggle("bare", _v$);
        });
        return _el$11;
      })(), (() => {
        var _el$13 = _tmpl$75();
        insert(_el$13, (() => {
          var _c$2 = memo(() => {
            return !!(number || times2()?.units.length === 0);
          });
          return () => {
            return _c$2() ? [
              (() => {
                var _el$17 = _tmpl$103();
                _el$17.addEventListener("blur", (e) => enter2(e.currentTarget, 0));
                _el$17.addEventListener("keydown", (e) => {
                  if (e.key === "Enter") enter2(e.currentTarget, 0);
                });
                setAttribute(_el$17, "inputmode", number ? "decimal" : "text");
                setAttribute(_el$17, "aria-label", `${name} at least`);
                effect2(() => shownAt(0), (_v$) => {
                  _el$17.value = _v$ ?? "";
                });
                return _el$17;
              })(),
              _tmpl$113(),
              (() => {
                var _el$19 = _tmpl$103();
                _el$19.addEventListener("blur", (e) => enter2(e.currentTarget, 1));
                _el$19.addEventListener("keydown", (e) => {
                  if (e.key === "Enter") enter2(e.currentTarget, 1);
                });
                setAttribute(_el$19, "inputmode", number ? "decimal" : "text");
                setAttribute(_el$19, "aria-label", `${name} at most`);
                effect2(() => shownAt(1), (_v$) => {
                  _el$19.value = _v$ ?? "";
                });
                return _el$19;
              })()
            ] : [(() => {
              var _el$20 = _tmpl$123();
              insert(_el$20, (() => {
                var _c$3 = memo(() => {
                  return !k();
                });
                return () => {
                  return _c$3() ? "" : memo(() => {
                    return parts2().length > 1;
                  })() ? `${parts2().length} date ranges` : `${says4(0)} to ${says4(1)}`;
                };
              })());
              return _el$20;
            })(), memo(() => {
              return memo(() => {
                return !clocked(times2());
              })() ? (() => {
                var _el$21 = _tmpl$133();
                var _el$22 = _el$21.firstChild;
                var _el$23 = _el$22.nextSibling;
                _el$23.addEventListener("blur", (e) => back3(e.currentTarget));
                _el$23.addEventListener("keydown", (e) => {
                  if (e.key === "Enter") back3(e.currentTarget);
                });
                setAttribute(_el$23, "aria-label", `${name}, last days`);
                effect2(() => last3() || "", (_v$) => {
                  _el$23.value = _v$ ?? "";
                });
                return _el$21;
              })() : void 0;
            })];
          };
        })());
        return _el$13;
      })()];
    };
    const Card = (p) => {
      const name = untrack(() => p.name), kind = untrack(() => col(name)?.kind ?? "words"), times2 = () => {
        const c = counts().cards?.[name];
        return c && "starts" in c ? c : void 0;
      };
      var _el$24 = _tmpl$142();
      var _el$25 = _el$24.firstChild;
      var _el$26 = _el$25.firstChild;
      var _el$27 = _el$26.firstChild;
      var _el$28 = _el$27.nextSibling;
      var _el$29 = _el$26.nextSibling;
      var _el$30 = _el$25.nextSibling;
      setAttribute(_el$24, "data-card", name);
      _el$26.addEventListener("click", () => {
        if (untrack(() => shut2(name))) {
          setFolded((x) => x.filter((n3) => n3 !== name));
          setNewest(name);
        } else setFolded((x) => [...x, name]);
        flush();
      });
      insert(_el$26, createComponent(FileIcon, { name: kind }), _el$27);
      insert(_el$27, name);
      insert(_el$28, (() => {
        var _c$4 = memo(() => {
          return !!shut2(name);
        });
        return () => {
          return _c$4() ? memo(() => {
            return !!on2(name);
          })() ? told(o.where(), col(name), name).slice(name.length).replace(/^[: ]+/, "") : "all" : "";
        };
      })());
      insert(_el$25, (() => {
        var _c$5 = memo(() => {
          return !shut2(name);
        });
        return () => {
          return _c$5() ? [
            createComponent(Show, {
              get when() {
                return kind === "words" && !many3(name);
              },
              get children() {
                var _el$31 = _tmpl$152();
                _el$31.addEventListener("click", () => {
                  const was = untrack(seeking).includes(name);
                  forget3(name);
                  setSeeking((x) => was ? x.filter((n3) => n3 !== name) : [...x, name]);
                  flush();
                  if (!was) card2(name)?.querySelector("input")?.focus();
                });
                insert(_el$31, createComponent(FileIcon, { get name() {
                  return seeking().includes(name) ? "list" : "find";
                } }));
                effect2(() => {
                  return {
                    e: seeking().includes(name) ? "Pick instead" : "Search instead",
                    t: seeking().includes(name) ? "Pick instead" : "Search instead"
                  };
                }, ({ e, t }, _p$) => {
                  e !== _p$?.e && setAttribute(_el$31, "data-tip", e);
                  t !== _p$?.t && setAttribute(_el$31, "aria-label", t);
                });
                return _el$31;
              }
            }),
            createComponent(Show, {
              get when() {
                return (times2()?.units.length ?? 0) > 1;
              },
              get children() {
                var _el$32 = _tmpl$162();
                insert(_el$32, createComponent(For, {
                  get each() {
                    return times2()?.units ?? [];
                  },
                  children: (u) => (() => {
                    var _el$35 = _tmpl$192();
                    _el$35.addEventListener("click", () => {
                      setUnits((x) => ({
                        ...x,
                        [name]: u
                      }));
                      flush();
                    });
                    setAttribute(_el$35, "data-tip", `By ${u}`);
                    setAttribute(_el$35, "aria-label", `By ${u}`);
                    insert(_el$35, () => {
                      return UNIT[u];
                    });
                    effect2(() => times2()?.unit === u ? "true" : "false", (_v$, _$p) => {
                      _v$ !== _$p && setAttribute(_el$35, "aria-pressed", _v$);
                    });
                    return _el$35;
                  })()
                }));
                return _el$32;
              }
            }),
            createComponent(Show, {
              get when() {
                return kind !== "number" && !many3(name);
              },
              get children() {
                return [(() => {
                  var _el$33 = _tmpl$172();
                  _el$33.addEventListener("click", () => stepped(name, -1));
                  insert(_el$33, createComponent(FileIcon, { name: "prev" }));
                  return _el$33;
                })(), (() => {
                  var _el$34 = _tmpl$182();
                  _el$34.addEventListener("click", () => stepped(name, 1));
                  insert(_el$34, createComponent(FileIcon, { name: "next" }));
                  return _el$34;
                })()];
              }
            })
          ] : void 0;
        };
      })(), _el$29);
      _el$29.addEventListener("click", () => drop4(name));
      setAttribute(_el$29, "aria-label", `Remove the filter on ${name}`);
      insert(_el$29, createComponent(FileIcon, { name: "close" }));
      insert(_el$30, kind === "words" ? createComponent(Choice, { name }) : createComponent(Range, { name }));
      effect2(() => {
        return {
          e: !!on2(name),
          t: !!shut2(name),
          a: shut2(name) ? "false" : "true"
        };
      }, ({ e, t, a }, _p$) => {
        e !== _p$?.e && _el$24.classList.toggle("on", e);
        t !== _p$?.t && _el$24.classList.toggle("shut", t);
        a !== _p$?.a && setAttribute(_el$26, "aria-expanded", a);
      });
      return _el$24;
    };
    const Side = () => {
      onSettled(() => {
        const watch2 = new ResizeObserver(() => fit3());
        if (box6) watch2.observe(box6);
        return () => {
          gone2 = true;
          for (const t of waits4.values()) clearTimeout(t);
          watch2.disconnect();
        };
      });
      var _el$36 = _tmpl$202();
      var _el$37 = _el$36.firstChild;
      var _el$38 = _el$37.firstChild;
      var _el$39 = _el$38.nextSibling;
      var _el$40 = _el$39.nextSibling;
      var _el$41 = _el$37.nextSibling;
      var _el$42 = _el$41.firstChild;
      var _el$43 = _el$42.nextSibling;
      var _el$44 = _el$41.nextSibling;
      insert(_el$37, createComponent(FileIcon, { name: "funnel" }), _el$38);
      insert(_el$39, (() => {
        var _c$6 = memo(() => {
          return !!(filtered(o.where()).length && counts().of !== void 0);
        });
        return () => {
          return _c$6() ? `${(counts().rows ?? 0).toLocaleString("en")} of ${(counts().of ?? 0).toLocaleString("en")} rows` : "";
        };
      })());
      _el$40.addEventListener("click", clear);
      insert(_el$40, createComponent(FileIcon, { name: "close" }));
      addEvent(_el$41, "click", o.aim);
      ref(() => {
        return (el) => {
          spot = el;
        };
      }, _el$41);
      insert(_el$43, (() => {
        var _c$7 = memo(() => {
          return !!o.hot();
        });
        return () => {
          return _c$7() ? `by ${o.hot()}` : "any column";
        };
      })());
      ref(() => {
        return (el) => {
          box6 = el;
        };
      }, _el$44);
      insert(_el$44, createComponent(For, {
        get each() {
          return known3();
        },
        children: (name) => createComponent(Card, { name })
      }));
      effect2(() => {
        return {
          e: !known3().length,
          t: !!o.aimed(),
          a: !!Boolean(o.hot())
        };
      }, ({ e, t, a }, _p$) => {
        e !== _p$?.e && _el$40.classList.toggle("gone", e);
        t !== _p$?.t && _el$41.classList.toggle("aim", t);
        a !== _p$?.a && _el$41.classList.toggle("hot", a);
      });
      return _el$36;
    };
    const Chips = () => {
      const [few, setFew] = createSignal2(false), all3 = createMemo2(() => filtered(o.where()));
      const measure = () => {
        if (!row || gone2) return;
        setFew(false);
        flush();
        if (row.scrollWidth > row.clientWidth + 1) {
          setFew(true);
          flush();
        }
      };
      createEffect2(() => all3().map((n3) => told(o.where(), col(n3), n3)).join("\n"), () => queueMicrotask(measure));
      onSettled(() => {
        const watch2 = new ResizeObserver(measure);
        if (row) watch2.observe(row);
        return () => watch2.disconnect();
      });
      const Chip = (c) => (() => {
        var _el$45 = _tmpl$21();
        var _el$46 = _el$45.firstChild;
        var _el$47 = _el$46.firstChild;
        var _el$48 = _el$46.nextSibling;
        addEvent(_el$46, "click", c.open);
        insert(_el$46, createComponent(FileIcon, { name: "funnel" }), _el$47);
        insert(_el$47, () => {
          return c.says;
        });
        addEvent(_el$48, "click", c.off);
        insert(_el$48, createComponent(FileIcon, { name: "close" }));
        effect2(() => {
          return {
            e: `Show filter ${c.says}`,
            t: `Remove filter ${c.says}`
          };
        }, ({ e, t }, _p$) => {
          e !== _p$?.e && setAttribute(_el$46, "aria-label", e);
          t !== _p$?.t && setAttribute(_el$48, "aria-label", t);
        });
        return _el$45;
      })();
      var _el$49 = _tmpl$222();
      ref(() => {
        return (el) => {
          row = el;
        };
      }, _el$49);
      insert(_el$49, (() => {
        var _c$8 = memo(() => {
          return !few();
        });
        return () => {
          return _c$8() ? createComponent(For, {
            get each() {
              return all3();
            },
            children: (n3) => createComponent(Chip, {
              get says() {
                return told(o.where(), col(n3), n3);
              },
              open: () => open3(n3),
              off: () => drop4(n3)
            })
          }) : createComponent(Chip, {
            get says() {
              return `${all3().length} ${all3().length === 1 ? "filter" : "filters"}`;
            },
            open: () => open3(all3().at(-1) ?? ""),
            off: clear
          });
        };
      })());
      return _el$49;
    };
    return {
      open: open3,
      on: on2,
      letGo,
      Side,
      Chips,
      place: () => spot
    };
  }

  // src/app/Many.tsx
  var Many_exports = {};
  __export(Many_exports, {
    many: () => many2
  });
  var _tmpl$30 = /* @__PURE__ */ template(`<button type=button class=ch-nav>`);
  var _tmpl$213 = /* @__PURE__ */ template(`<output>`);
  var _tmpl$38 = /* @__PURE__ */ template(`<button type=button class="ch-nav ch-big">`);
  function many2(of) {
    const [look4, setLook2] = createSignal2({
      of: "",
      page: 0,
      big: null
    }), [page5, setPage] = createSignal2(null);
    const split3 = createMemo2(() => of().split), key4 = () => JSON.stringify([split3()?.of, split3()?.by]), at6 = createMemo2(() => look4().of === key4() ? look4() : {
      page: 0,
      big: null
    });
    const its3 = createMemo2(() => split3() ? {
      ...of(),
      at: at6()
    } : of()), big = createMemo2(() => large(its3())), tiles = createMemo2(() => split3()?.tiles ?? []), place2 = createMemo2(() => tiles().findIndex((t) => t === big()));
    const show5 = (to) => {
      setLook2({
        ...at6(),
        ...to,
        of: key4()
      });
      flush();
    };
    const now6 = () => Math.min(at6().page, Math.max(0, (page5()?.of ?? 1) - 1));
    const can2 = (by) => big() ? Boolean(tiles()[place2() + by]) : now6() + by >= 0 && now6() + by < (page5()?.of ?? 1);
    const go2 = (by) => {
      if (!split3()) return false;
      if (can2(by)) show5(big() ? { big: tiles()[place2() + by]?.name ?? null } : { page: now6() + by });
      return true;
    };
    const all3 = () => {
      if (!big()) return false;
      show5({
        big: null,
        page: Math.floor(place2() / Math.max(1, page5()?.room ?? 1))
      });
      return true;
    };
    const says4 = () => {
      const n3 = tiles().length, room3 = page5()?.room ?? n3, from4 = now6() * room3;
      return big()?.name ?? (n3 > room3 ? `${from4 + 1} to ${Math.min(n3, from4 + room3)} of ${n3}` : `${n3} ${n3 === 1 ? "chart" : "charts"}`);
    };
    const Turn2 = (p) => (() => {
      var _el$ = _tmpl$30();
      _el$.addEventListener("click", () => go2(p.by));
      insert(_el$, createComponent(FileIcon, { get name() {
        return p.icon;
      } }));
      effect2(() => {
        return {
          e: `${p.name} ${big() ? "chart" : "page"}`,
          t: can2(p.by) ? "false" : "true"
        };
      }, ({ e, t }, _p$) => {
        e !== _p$?.e && setAttribute(_el$, "aria-label", e);
        t !== _p$?.t && setAttribute(_el$, "aria-disabled", t);
      });
      return _el$;
    })();
    return {
      its: its3,
      go: go2,
      all: all3,
      first: () => show5({ page: 0 }),
      drawn: (p) => {
        const q = p.page, old2 = page5();
        if (q && (q.room !== old2?.room || q.of !== old2.of)) {
          setPage(q);
          flush();
        }
      },
      pick: (name) => show5({ big: name }),
      Bar: (p) => memo(() => {
        return memo(() => {
          return !!split3();
        })() ? [
          createComponent(Turn2, {
            by: -1,
            name: "Previous",
            icon: "prev"
          }),
          (() => {
            var _el$2 = _tmpl$213();
            insert(_el$2, says4);
            return _el$2;
          })(),
          createComponent(Turn2, {
            by: 1,
            name: "Next",
            icon: "next"
          }),
          memo(() => {
            return p.children;
          }),
          (() => {
            var _el$3 = _tmpl$38();
            _el$3.addEventListener("click", () => {
              if (!all3()) show5({ big: tiles()[now6() * (page5()?.room ?? 0)]?.name ?? null });
            });
            insert(_el$3, createComponent(FileIcon, { get name() {
              return big() ? "grid" : "grow";
            } }));
            effect2(() => {
              return {
                e: big() ? "All charts" : "Make one large",
                t: big() ? "All charts" : "Make one large"
              };
            }, ({ e, t }, _p$) => {
              e !== _p$?.e && setAttribute(_el$3, "data-tip", e);
              t !== _p$?.t && setAttribute(_el$3, "aria-label", t);
            });
            return _el$3;
          })()
        ] : void 0;
      })
    };
  }

  // src/app/FitSwitch.tsx
  var FitSwitch_exports = {};
  __export(FitSwitch_exports, {
    FitSwitch: () => FitSwitch,
    fitOf: () => fitOf
  });
  var _tmpl$31 = /* @__PURE__ */ template(`<button type=button class="fv-btn ch-dots ch-fit"aria-label="Orthogonal fit">`);
  function fitOf(its3) {
    const all3 = (its3.split?.tiles ?? [its3]).flatMap((t) => t.scatter?.fit ?? []);
    return all3.find((f) => !f.no) ?? all3[0];
  }
  function FitSwitch(p) {
    const fit3 = createMemo2(() => fitOf(p.its)), on2 = () => fit3()?.kind === "orthogonal", no = () => on2() ? "" : fit3()?.no ?? "Needs a scatter of numbers";
    return memo(() => {
      return memo(() => {
        return !!(p.always || fit3());
      })() ? (() => {
        var _el$ = _tmpl$31();
        _el$.addEventListener("click", () => {
          if (!no()) p.set(on2() ? "" : "orthogonal");
        });
        insert(_el$, createComponent(FileIcon, { name: "fit" }));
        effect2(() => {
          return {
            e: on2() ? "true" : "false",
            t: no() ? "true" : "false",
            a: no() || (on2() ? "Least squares fit" : "Orthogonal fit")
          };
        }, ({ e, t, a }, _p$) => {
          e !== _p$?.e && setAttribute(_el$, "aria-pressed", e);
          t !== _p$?.t && setAttribute(_el$, "aria-disabled", t);
          a !== _p$?.a && setAttribute(_el$, "data-tip", a);
        });
        return _el$;
      })() : void 0;
    });
  }

  // src/app/Plot.tsx
  var Plot_exports = {};
  __export(Plot_exports, {
    Plot: () => Plot
  });
  var _tmpl$39 = /* @__PURE__ */ template(`<div class=ch-plot><div class=ch-box>`);
  var _tmpl$214 = /* @__PURE__ */ template(`<div class=ch-tip><b>`);
  var _tmpl$310 = /* @__PURE__ */ template(`<span><!><em>`);
  var _tmpl$47 = /* @__PURE__ */ template(`<i>`);
  function Plot(p) {
    const [tip, setTip] = createSignal2(null), [cell, setCell] = createSignal2("");
    let box6, seen4, glide, drawn3 = "";
    const size3 = () => `${box6?.clientWidth} ${box6?.clientHeight}`;
    const show5 = (now6, smooth) => {
      setTip(null);
      flush();
      drawn3 = size3();
      seen4 = glide?.show(large(now6)?.title ?? now6.title ?? untrack(() => p.label), (on2) => draw(on2, now6), smooth) ?? seen4;
      if (seen4) p.drawn?.(seen4);
    };
    createEffect2(() => p.its, (now6) => {
      queueMicrotask(() => show5(now6, true));
    });
    onSettled(() => {
      const watch2 = new ResizeObserver(() => {
        if (size3() !== drawn3) show5(untrack(() => p.its), false);
      });
      if (box6) watch2.observe(box6);
      return () => {
        watch2.disconnect();
        glide?.end();
        glide = void 0;
      };
    });
    const over6 = (e) => {
      const r = e.currentTarget.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
      return seen4?.page?.cells.find((c) => x >= c.x && x <= c.x + c.w && y >= c.y && y <= c.y + c.h)?.name ?? "";
    };
    const move2 = (e) => {
      const r = e.currentTarget.getBoundingClientRect();
      setCell(over6(e));
      setTip(seen4?.at(e.clientX - r.left, e.clientY - r.top) ?? null);
      flush();
    };
    var _el$ = _tmpl$39();
    var _el$2 = _el$.firstChild;
    _el$.addEventListener("pointerleave", () => {
      seen4?.at(-1, -1);
      setTip(null);
      setCell("");
      flush();
    });
    _el$.addEventListener("click", (e) => {
      const name = over6(e);
      if (name) {
        setCell("");
        setTip(null);
        p.pick?.(name);
      }
    });
    _el$.addEventListener("pointermove", move2);
    ref(() => {
      return (el) => {
        glide?.end();
        box6 = el;
        glide = glider(el);
      };
    }, _el$2);
    insert(_el$, (() => {
      var _c$ = memo(() => {
        return !!tip();
      });
      return () => {
        return _c$() ? (() => {
          var _el$3 = _tmpl$214();
          var _el$4 = _el$3.firstChild;
          insert(_el$4, () => {
            return tip().head;
          });
          insert(_el$3, createComponent(For, {
            get each() {
              return tip().rows;
            },
            children: (r) => (() => {
              var _el$5 = _tmpl$310();
              var _el$6 = _el$5.firstChild;
              var _el$7 = _el$6.nextSibling;
              insert(_el$5, (() => {
                var _c$2 = memo(() => {
                  return !!r.tone;
                });
                return () => {
                  return _c$2() ? (() => {
                    var _el$8 = _tmpl$47();
                    effect2(() => readShallow(r.tone), (_v$, _$p) => {
                      className(_el$8, _v$, _$p);
                    });
                    return _el$8;
                  })() : void 0;
                };
              })(), _el$6);
              insert(_el$5, () => {
                return r.name;
              }, _el$7);
              insert(_el$7, () => {
                return r.says;
              });
              return _el$5;
            })()
          }), null);
          effect2(() => {
            return {
              e: !tip().rows.length,
              t: !!(tip().x > (box6?.clientWidth ?? 0) / 2),
              a: tip().x + "px",
              o: tip().y + "px"
            };
          }, ({ e, t, a, o }, _p$) => {
            e !== _p$?.e && _el$3.classList.toggle("says", e);
            t !== _p$?.t && _el$3.classList.toggle("left", t);
            a !== _p$?.a && setStyleProperty(_el$3, "--x", a);
            o !== _p$?.o && setStyleProperty(_el$3, "--y", o);
          });
          return _el$3;
        })() : void 0;
      };
    })(), null);
    effect2(() => !!(cell() !== ""), (_v$, _$p) => {
      _v$ !== _$p && _el$.classList.toggle("opens", _v$);
    });
    return _el$;
  }

  // src/app/leftRows.ts
  var [waiting2, setWaiting] = createSignal2(false);
  function asRows(m) {
    const rows2 = [];
    for (const r of Array.isArray(m.rows) ? m.rows : [])
      rows2.push({ id: String(r.id), title: String(r.title), on: r.on === true, head: String(r.head) });
    return { rows: rows2, waiting: m.waiting === true, busy: m.busy === true, ghost: m.ghost === true, faded: m.faded === true };
  }

  // src/app/Terminal.tsx
  var Terminal_exports = {};
  __export(Terminal_exports, {
    TerminalPane: () => TerminalPane,
    coversFile: () => coversFile,
    focusTerminal: () => focusTerminal,
    hideTerminal: () => hideTerminal,
    inTerminal: () => inTerminal,
    mountTerminal: () => mountTerminal,
    openTerminal: () => openTerminal,
    terminalOn: () => terminalOn,
    terminalRuns: () => terminalRuns,
    turnTerminal: () => turnTerminal
  });

  // src/app/GhBox.tsx
  var GhBox_exports = {};
  __export(GhBox_exports, {
    GhBox: () => GhBox,
    isGhCard: () => isGhCard
  });
  var _tmpl$40 = /* @__PURE__ */ template(`<div class="dl-box dl-ask dl-gh"role=alertdialog aria-modal=true aria-label=GitHub aria-describedby=dlText tabindex=-1 autofocus><p id=dlText></p><!><!><div class=dl-foot><div class=gh-page>`);
  var _tmpl$215 = /* @__PURE__ */ template(`<code>`);
  var _tmpl$311 = /* @__PURE__ */ template(`<div class=gh-of>“<!>”`);
  var _tmpl$48 = /* @__PURE__ */ template(`<div class=gh-facts><span><!><!>`);
  var _tmpl$56 = /* @__PURE__ */ template(`<span><!><!>`);
  var _tmpl$66 = /* @__PURE__ */ template(`<div class=gh-out><!><!><!>`);
  var _tmpl$76 = /* @__PURE__ */ template(`<div><!><!>`);
  var _tmpl$85 = /* @__PURE__ */ template(`<del>`);
  var _tmpl$95 = /* @__PURE__ */ template(`<div class=gh-text><div><div><!><!>`);
  var _tmpl$104 = /* @__PURE__ */ template(`<div class=gh-chips>`);
  var _tmpl$114 = /* @__PURE__ */ template(`<span><!><!><!>`);
  var _tmpl$124 = /* @__PURE__ */ template(`<button class=dl-ib data-tip="Page up"aria-label="Page up">`);
  var _tmpl$134 = /* @__PURE__ */ template(`<button class=dl-ib data-tip="Page down"aria-label="Page down">`);
  var _tmpl$143 = /* @__PURE__ */ template(`<span role=status> of <!>`);
  var MOST3 = 18;
  var isGhCard = (m) => "id" in m && typeof m.id === "string" && "say" in m && Array.isArray(m.say);
  function GhBox(p) {
    const o = p.o, LINE5 = o.chips?.length ? 22 : 18, sign2 = {
      good: "tick",
      bad: "close",
      open: "history"
    };
    const [page5, setPage] = createSignal2(0), [pages, setPages] = createSignal2(1), [read2, setRead] = createSignal2(false);
    let box6, text3, all3, since2 = performance.now(), last3 = 0, high5 = 0;
    const go2 = (to) => {
      const at6 = Math.max(0, Math.min(to, last3));
      setPage(at6);
      flush();
      if (text3) text3.scrollTop = at6 * text3.clientHeight;
      if (at6 === last3 && !read2()) {
        since2 = performance.now();
        setRead(true);
        flush();
      }
      if (document.activeElement === document.body) box6?.focus();
    };
    const fit3 = () => {
      if (box6 && text3 && all3) {
        text3.style.height = all3.style.height = "";
        const labels = [...all3.querySelectorAll(".gh-chips > span")];
        for (const l of labels) l.style.marginTop = "";
        const room3 = Math.floor((window.innerHeight - box6.offsetTop - 8 - (box6.offsetHeight - text3.offsetHeight)) / LINE5), each = Math.max(3, Math.min(MOST3, room3)), tall = each * LINE5;
        for (const l of labels) {
          const top3 = l.getBoundingClientRect().top - all3.getBoundingClientRect().top, edge2 = Math.ceil((top3 + 1) / tall) * tall;
          if (top3 + l.offsetHeight > edge2 + 1 && l.offsetHeight <= tall) l.style.marginTop = `${edge2 - top3}px`;
        }
        const rows2 = Math.ceil(text3.scrollHeight / LINE5);
        text3.style.height = `${Math.min(rows2, each) * LINE5}px`;
        all3.style.height = `${Math.ceil(rows2 / each) * Math.min(rows2, each) * LINE5}px`;
        last3 = Math.ceil(rows2 / each) - 1;
        setPages(last3 + 1);
        flush();
      }
      const was = high5;
      high5 = text3?.clientHeight ?? 0;
      go2(high5 === was ? page5() : 0);
    };
    onSettled(() => {
      queueMicrotask(fit3);
      window.addEventListener("resize", fit3);
      return () => window.removeEventListener("resize", fit3);
    });
    const key4 = (e) => {
      const by = e.key === "ArrowDown" || e.key === "PageDown" ? 1 : e.key === "ArrowUp" || e.key === "PageUp" ? -1 : 0;
      if (by) {
        e.preventDefault();
        if (!e.repeat) go2(page5() + by);
      } else if (keySays(e, box6, since2)) p.done(true);
    };
    var _el$ = _tmpl$40();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.nextSibling;
    var _el$4 = _el$3.nextSibling;
    var _el$5 = _el$4.nextSibling;
    var _el$6 = _el$5.firstChild;
    _el$.addEventListener("keydown", key4);
    ref(() => {
      return (el) => {
        box6 = el;
      };
    }, _el$);
    insert(_el$2, createComponent(For, {
      get each() {
        return o.say;
      },
      children: (s) => typeof s === "string" ? s : (() => {
        var _el$7 = _tmpl$215();
        insert(_el$7, () => {
          return s[0];
        });
        return _el$7;
      })()
    }));
    insert(_el$, (() => {
      var _c$ = memo(() => {
        return !!o.of;
      });
      return () => {
        return _c$() ? (() => {
          var _el$8 = _tmpl$311();
          var _el$9 = _el$8.firstChild;
          var _el$10 = _el$9.nextSibling;
          insert(_el$8, () => {
            return o.of;
          }, _el$10);
          return _el$8;
        })() : void 0;
      };
    })(), _el$3);
    insert(_el$, (() => {
      var _c$2 = memo(() => {
        return !!o.commits;
      });
      return () => {
        return _c$2() ? (() => {
          var _el$12 = _tmpl$48();
          var _el$13 = _el$12.firstChild;
          var _el$14 = _el$13.firstChild;
          var _el$15 = _el$14.nextSibling;
          insert(_el$13, createComponent(Icon2, { name: "commit" }), _el$14);
          insert(_el$13, () => {
            return o.commits;
          }, _el$15);
          insert(_el$12, (() => {
            var _c$5 = memo(() => {
              return !!o.checks;
            });
            return () => {
              return _c$5() ? (() => {
                var _el$16 = _tmpl$56();
                var _el$17 = _el$16.firstChild;
                var _el$18 = _el$17.nextSibling;
                insert(_el$16, createComponent(Icon2, { get name() {
                  return sign2[o.state ?? ""] ?? "close";
                } }), _el$17);
                insert(_el$16, () => {
                  return o.checks;
                }, _el$18);
                effect2(() => readShallow(o.state), (_v$, _$p) => {
                  className(_el$16, _v$, _$p);
                });
                return _el$16;
              })() : void 0;
            };
          })(), null);
          return _el$12;
        })() : void 0;
      };
    })(), _el$4);
    insert(_el$, (() => {
      var _c$3 = memo(() => {
        return !!(o.title || o.body || o.chips?.length);
      });
      return () => {
        return _c$3() ? (() => {
          var _el$19 = _tmpl$66();
          var _el$20 = _el$19.firstChild;
          var _el$21 = _el$20.nextSibling;
          var _el$22 = _el$21.nextSibling;
          insert(_el$19, createComponent(Icon2, { name: "send" }), _el$20);
          insert(_el$19, (() => {
            var _c$6 = memo(() => {
              return !!o.title;
            });
            return () => {
              return _c$6() ? (() => {
                var _el$23 = _tmpl$76();
                var _el$24 = _el$23.firstChild;
                var _el$25 = _el$24.nextSibling;
                insert(_el$23, (() => {
                  var _c$8 = memo(() => {
                    return !!o.old;
                  });
                  return () => {
                    return _c$8() ? [(() => {
                      var _el$26 = _tmpl$85();
                      insert(_el$26, () => {
                        return o.old;
                      });
                      return _el$26;
                    })(), "\n"] : void 0;
                  };
                })(), _el$24);
                insert(_el$23, () => {
                  return o.title;
                }, _el$25);
                return _el$23;
              })() : void 0;
            };
          })(), _el$21);
          insert(_el$19, (() => {
            var _c$7 = memo(() => {
              return !!(o.body || o.chips?.length);
            });
            return () => {
              return _c$7() ? (() => {
                var _el$27 = _tmpl$95();
                var _el$28 = _el$27.firstChild;
                var _el$29 = _el$28.firstChild;
                var _el$30 = _el$29.firstChild;
                var _el$31 = _el$30.nextSibling;
                ref(() => {
                  return (el) => {
                    text3 = el;
                  };
                }, _el$28);
                ref(() => {
                  return (el) => {
                    all3 = el;
                  };
                }, _el$29);
                insert(_el$29, () => {
                  return o.body;
                }, _el$30);
                insert(_el$29, (() => {
                  var _c$9 = memo(() => {
                    return !!o.chips?.length;
                  });
                  return () => {
                    return _c$9() ? (() => {
                      var _el$32 = _tmpl$104();
                      insert(_el$32, createComponent(For, {
                        get each() {
                          return o.chips;
                        },
                        children: (c) => (() => {
                          var _el$33 = _tmpl$114();
                          var _el$34 = _el$33.firstChild;
                          var _el$35 = _el$34.nextSibling;
                          var _el$36 = _el$35.nextSibling;
                          insert(_el$33, (() => {
                            var _c$10 = memo(() => {
                              return !!c.sign;
                            });
                            return () => {
                              return _c$10() ? createComponent(Icon2, { get name() {
                                return c.sign;
                              } }) : void 0;
                            };
                          })(), _el$34);
                          insert(_el$33, (() => {
                            var _c$11 = memo(() => {
                              return !!(!c.sign || c.kind !== "label");
                            });
                            return () => {
                              return _c$11() ? createComponent(Icon2, { get name() {
                                return memo(() => {
                                  return c.kind === "label";
                                })() ? "label" : c.kind === "reviewer" ? "eye" : "person";
                              } }) : void 0;
                            };
                          })(), _el$35);
                          insert(_el$33, () => {
                            return c.text;
                          }, _el$36);
                          effect2(() => `${c.sign} ${c.kind} ${c.text}`, (_v$, _$p) => {
                            _v$ !== _$p && setAttribute(_el$33, "aria-label", _v$);
                          });
                          return _el$33;
                        })()
                      }));
                      effect2(() => !!o.body, (_v$, _$p) => {
                        _v$ !== _$p && _el$32.classList.toggle("under", _v$);
                      });
                      return _el$32;
                    })() : void 0;
                  };
                })(), _el$31);
                effect2(() => !!o.chips?.length, (_v$, _$p) => {
                  _v$ !== _$p && _el$27.classList.toggle("chips", _v$);
                });
                return _el$27;
              })() : void 0;
            };
          })(), _el$22);
          return _el$19;
        })() : void 0;
      };
    })(), _el$5);
    insert(_el$6, (() => {
      var _c$4 = memo(() => {
        return pages() > 1;
      });
      return () => {
        return _c$4() ? [
          (() => {
            var _el$37 = _tmpl$124();
            _el$37.addEventListener("click", () => go2(page5() - 1));
            insert(_el$37, createComponent(Icon2, { name: "up" }));
            effect2(() => !page5(), (_v$, _$p) => {
              _v$ !== _$p && setAttribute(_el$37, "disabled", _v$);
            });
            return _el$37;
          })(),
          (() => {
            var _el$38 = _tmpl$134();
            _el$38.addEventListener("click", () => go2(page5() + 1));
            insert(_el$38, createComponent(Icon2, { name: "down" }));
            effect2(() => page5() === pages() - 1, (_v$, _$p) => {
              _v$ !== _$p && setAttribute(_el$38, "disabled", _v$);
            });
            return _el$38;
          })(),
          (() => {
            var _el$39 = _tmpl$143();
            var _el$40 = _el$39.firstChild;
            var _el$41 = _el$40.nextSibling;
            insert(_el$39, () => {
              return page5() + 1;
            }, _el$40);
            insert(_el$39, pages, _el$41);
            return _el$39;
          })()
        ] : void 0;
      };
    })());
    insert(_el$5, createComponent(YesNo, {
      yes: "Send to GitHub",
      get danger() {
        return o.red;
      },
      get disabled() {
        return !read2();
      },
      answer: (yes) => p.done(yes || null)
    }), null);
    return _el$;
  }

  // src/app/RunPage.tsx
  var RunPage_exports = {};
  __export(RunPage_exports, {
    RunPage: () => RunPage,
    closeRun: () => closeRun,
    mountRun: () => mountRun,
    runOpen: () => runOpen
  });

  // src/shared/linediff.ts
  var PLACES2 = 3;
  var PIECE = 24;
  var STRUCK = 40;
  var NEW = 40;
  var ALL = 80;
  var WORDS2 = 200;
  var AHEAD = 6;
  var RUN = 100;
  var LEFT4 = 3;
  var WORK = 2e7;
  var TOKEN = /(?:===|!==|\*\*=|\/\/=|\?\?=|\.\.\.|==|!=|<=|>=|=>|->|&&|\|\||\?\?|\?\.|\+=|-=|\*=|\/=|\*\*|\/\/|<<|>>|:=|::|\+\+|--|\d+(?:\.\d+)+|[\p{L}\p{N}_][\p{L}\p{M}\p{N}_]*|\s+|[^\p{L}\p{N}_\s])\p{M}*/gu;
  var split = (s) => s.match(TOKEN) ?? [];
  var letters = (s) => s.replace(/[^\p{L}\p{M}\p{N}_]/gu, "").length;
  var solid = (all3) => all3.filter((w) => w.trim()).length;
  function places2(a, b, spent) {
    let top3 = 0, end2 = 0;
    while (top3 < a.length && top3 < b.length && a[top3] === b[top3]) top3++;
    while (end2 < a.length - top3 && end2 < b.length - top3 && a[a.length - 1 - end2] === b[b.length - 1 - end2]) end2++;
    const x = a.slice(top3, a.length - end2), y = b.slice(top3, b.length - end2);
    if (x.length > WORDS2 || y.length > WORDS2) return null;
    spent.work += x.length * y.length;
    const best = Array.from({ length: x.length + 1 }, () => new Uint16Array(y.length + 1));
    const at6 = (i, j) => best[i]?.[j] ?? 0;
    for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--) {
      const row = best[i];
      if (row) row[j] = x[i] === y[j] ? at6(i + 1, j + 1) + 1 : Math.max(at6(i + 1, j), at6(i, j + 1));
    }
    const out = [];
    const same3 = (s) => {
      if (s) {
        if (typeof out.at(-1) === "string") out[out.length - 1] += s;
        else out.push(s);
      }
    };
    const differ = (old2, now6) => {
      const between2 = out.at(-1), last3 = typeof between2 === "string" ? out.at(-2) : between2;
      if (typeof last3 !== "object" || typeof between2 === "string" && !/^\s{1,2}$/.test(between2)) {
        out.push({ old: old2, now: now6 });
        return;
      }
      if (typeof between2 === "string") {
        last3.old += between2;
        last3.now += between2;
        out.pop();
      }
      last3.old += old2;
      last3.now += now6;
    };
    same3(a.slice(0, top3).join(""));
    for (let i = 0, j = 0; i < x.length || j < y.length; ) {
      if (i < x.length && j < y.length && x[i] === y[j]) {
        same3(x[i++] ?? "");
        j++;
      } else if (j >= y.length || i < x.length && at6(i + 1, j) >= at6(i, j + 1)) differ(x[i++] ?? "", "");
      else differ("", y[j++] ?? "");
    }
    same3(a.slice(a.length - end2).join(""));
    return out;
  }
  function settled(all3) {
    const out = [];
    all3.forEach((c, i) => {
      const before4 = all3[i - 1], after = all3[i + 1];
      if (c === "") return;
      if (typeof c !== "string" && !(c.old + c.now).trim()) {
        let n3 = 0;
        while (n3 < c.old.length && c.old[n3] === c.now[n3]) n3++;
        if (n3) out.push(c.now.slice(0, n3));
        c.old = c.old.slice(n3);
        c.now = c.now.slice(n3);
      }
      out.push(c);
      if (typeof c === "string" || typeof after !== "string" || !(c.old === "-" && !c.now || c.now === "-" && !c.old) || /[\p{L}\p{N}_)\]]$/u.test(typeof before4 === "string" ? before4 : "")) return;
      const its3 = /^[\p{L}\p{N}_]+(?:\.\d+)*/u.exec(after)?.[0] ?? "";
      c.old += its3;
      c.now += its3;
      all3[i + 1] = after.slice(its3.length);
    });
    return out;
  }
  function spacing(old2, now6) {
    const text3 = now6.trim(), [a = "", c = ""] = old2.split(text3), [b = "", d = ""] = now6.split(text3);
    const ends2 = (was, is) => {
      let n3 = 0;
      while (n3 < was.length && was[n3] === is[n3]) n3++;
      return [{ as: "same", text: is.slice(0, n3) }, { as: "cut", text: was.slice(n3) }, { as: "now", text: is.slice(n3) }];
    };
    return tidy([...ends2(a, b), { as: "same", text: text3 }, ...ends2(c, d)]);
  }
  function tidy(bits) {
    const out = [];
    for (const b of bits) {
      const last3 = out.at(-1);
      if (!b.text) continue;
      if (last3?.as === b.as) last3.text += b.text;
      else out.push(b);
    }
    return out;
  }
  var shown2 = (bits) => bits.some((b) => b.as !== "same" && /^\p{M}|^\p{DI}+$|[^\P{C}\t]|[^\P{Z} ]/u.test(b.text)) ? null : bits;
  function small(all3) {
    const its3 = all3.filter((c) => typeof c !== "string"), sum = (of) => its3.reduce((n3, c) => n3 + c[of].length, 0);
    return its3.length > 0 && its3.length <= PLACES2 && its3.every((c) => c.old.length <= PIECE) && sum("old") <= STRUCK && (its3.length === 1 || sum("now") <= ALL && its3.reduce((n3, c) => n3 + (c.old ? c.now.length : 0), 0) <= NEW);
  }
  function spans(all3, of) {
    const out = [];
    let at6 = 0;
    for (const c of all3) {
      const n3 = typeof c === "string" ? c.length : c[of].length;
      if (typeof c !== "string" && n3) out.push([at6, at6 + n3]);
      at6 += n3;
    }
    return out;
  }
  function compare2(old2, now6, spent, alone) {
    const text3 = old2.trim();
    if (text3 && old2 !== now6 && text3 === now6.trim()) return { bits: shown2(spacing(old2, now6)), share: 1, old: [], now: [] };
    const a = split(old2), b = split(now6), raw = places2(a, b, spent);
    if (!raw) return null;
    const kept5 = raw.filter((c) => typeof c === "string").join(""), n3 = letters(kept5), least = Math.min(letters(old2), letters(now6));
    const all3 = settled(raw), few = small(all3), signs = solid(split(kept5));
    const like = least > 0 && (n3 * 5 >= least * 2 || n3 >= 2 && signs * 5 >= Math.max(solid(a), solid(b)) * 3);
    if (!like && !(alone && few && signs)) return null;
    const bits = few ? shown2(tidy(all3.flatMap((c) => typeof c === "string" ? [{ as: "same", text: c }] : [{ as: "old", text: c.old }, { as: "now", text: c.now }]))) : null;
    return { bits, share: n3 / Math.max(1, letters(old2), letters(now6)), old: spans(all3, "old"), now: spans(all3, "now") };
  }
  function pairs(gone2, come, spent = { work: 0 }) {
    const like = [], out = [];
    if (gone2.length > RUN || come.length > RUN) return out;
    let i = 0, j = 0;
    gone2.forEach((old2, g) => {
      let best = null;
      for (let k = j; k < Math.min(come.length, j + AHEAD) && spent.work < WORK; k++) {
        const got2 = compare2(old2, come[k] ?? "", spent, false);
        if (got2 && got2.share > (best?.share ?? 0)) best = { ...got2, gone: g, come: k };
      }
      if (best) {
        like.push(best);
        j = best.come + 1;
      }
    });
    j = 0;
    for (const p of [...like, null]) {
      const left4 = (p?.gone ?? gone2.length) - i;
      if (left4 > 0 && left4 <= LEFT4 && left4 === (p?.come ?? come.length) - j && spent.work < WORK) {
        const its3 = gone2.slice(i, i + left4).flatMap((old2, k) => {
          const got2 = compare2(old2, come[j + k] ?? "", spent, true);
          return got2 ? [{ ...got2, gone: i + k, come: j + k }] : [];
        });
        if (its3.length === left4) out.push(...its3);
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
  function parseDiff(diff) {
    const rows2 = [], lines3 = diff.split(/\r?\n/);
    if (lines3.at(-1) === "") lines3.pop();
    let old2 = 1, now6 = 1;
    const plain4 = !lines3.some((l) => /^(@@|diff --git )/.test(l));
    let inside4 = plain4;
    for (const line of lines3) {
      const hunk = /^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)/.exec(line);
      if (hunk) {
        old2 = Number(hunk[1]) + (hunk[2] === "0" ? 1 : 0);
        now6 = Number(hunk[3]) + (hunk[4] === "0" ? 1 : 0);
        if (rows2.length) rows2.push({ kind: "gap", old: 0, now: now6, text: hunk[5] ?? "" });
        inside4 = true;
        continue;
      }
      if (!inside4 || line.startsWith("\\") || plain4 && !rows2.length && /^(--- |\+\+\+ )/.test(line)) continue;
      const text3 = line.slice(1);
      if (line[0] === "-") rows2.push({ kind: "del", old: old2++, now: now6, text: text3 });
      else if (line[0] === "+") rows2.push({ kind: "add", old: old2, now: now6++, text: text3 });
      else rows2.push({ kind: "same", old: old2++, now: now6++, text: text3 });
    }
    return rows2;
  }
  function drawn(rows2) {
    const out = [], spent = { work: 0 };
    let gone2 = [], come = [];
    const put3 = () => {
      let i = 0, j = 0;
      const first5 = gone2[0]?.now ?? 0;
      const upTo = (a, b) => {
        out.push(...gone2.slice(i, a).map((r) => ({ ...r, now: first5 + j })), ...come.slice(j, b));
        i = a;
        j = b;
      };
      for (const p of pairs(gone2.map((r) => r.text), come.map((r) => r.text), spent)) {
        upTo(p.gone, p.come);
        const old2 = gone2[i++]?.old ?? 0, now6 = first5 + j, text3 = come[j++]?.text ?? "";
        if (p.bits) out.push({ kind: "edit", old: old2, now: now6, text: p.bits.map((b) => b.as === "cut" ? "" : b.text).join(""), bits: p.bits });
        else out.push({ kind: "del", old: old2, now: now6, text: gone2[p.gone]?.text ?? "", words: p.old }, { kind: "add", old: old2, now: now6, text: text3, words: p.now });
      }
      upTo(gone2.length, come.length);
      gone2 = [];
      come = [];
    };
    for (const r of rows2) {
      if (r.kind === "del") {
        if (come.length) put3();
        gone2.push(r);
      } else if (r.kind === "add") come.push(r);
      else {
        put3();
        out.push(r);
      }
    }
    put3();
    return out;
  }

  // src/app/filecode.ts
  var NUM = String.raw`\b(?:0[xXbBoO][\da-fA-F_]+|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?)n?\b`;
  var DQ = String.raw`"[^"\\]*(?:\\.[^"\\]*)*"?`;
  var SQ = String.raw`'[^'\\]*(?:\\.[^'\\]*)*'?`;
  var WORD = String.raw`[A-Za-z_$][\w$]*`;
  var set = (s) => new Set(s.split(" "));
  function lang(p, words3 = "", anyCase = false) {
    const groups = Object.entries({ c: p.c, o: p.o, k: p.k, s: p.s, w: words3 && WORD }).filter(([, r]) => r).map(([n3, r]) => `(?<${n3}>${r})`);
    return { token: new RegExp(groups.join("|"), "g"), words: set(words3), anyCase };
  }
  var ENDS2 = {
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
  for (const [ends2, its3] of [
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
  ]) for (const e of ends2.split(" ")) BY_END.set(e, its3);
  function langOf(path) {
    const parts2 = (path.split(/[\\/]/).pop() ?? "").toLowerCase().split(".");
    return BY_END.get(parts2.at(-1) ?? "") ?? BY_END.get(parts2[0] ?? "");
  }
  var LONG2 = 3e3;
  function colour(line, open3, by) {
    const pieces2 = [];
    const put3 = (t, look4) => {
      const last3 = pieces2.at(-1);
      if (!t) return;
      if (last3 && last3[1] === look4) last3[0] += t;
      else pieces2.push([t, look4]);
    };
    let at6 = 0;
    const through = (opener, from4) => {
      const how = ENDS2[opener];
      if (!how) return true;
      how.end.lastIndex = from4;
      const hit = how.end.exec(line), to = hit ? hit.index + hit[0].length : line.length;
      put3(line.slice(at6, to), how.look);
      at6 = to;
      return hit !== null;
    };
    if (open3 && !through(open3, 0)) return { pieces: pieces2, open: open3 };
    for (; ; ) {
      by.token.lastIndex = at6;
      const m = by.token.exec(line), g = m?.groups;
      if (!m || !g || !m[0]) break;
      put3(line.slice(at6, m.index), "");
      at6 = m.index;
      if (g.o) {
        if (!through(g.o, at6 + g.o.length)) return { pieces: pieces2, open: g.o };
        continue;
      }
      put3(m[0], g.c ? "c" : g.s ? "s" : g.k || line[m.index - 1] !== "." && by.words.has(by.anyCase ? m[0].toLowerCase() : m[0]) ? "k" : "");
      at6 += m[0].length;
    }
    put3(line.slice(at6), "");
    return { pieces: pieces2, open: "" };
  }
  function colours(lines3, by, fresh3 = /* @__PURE__ */ new Set()) {
    if (!by) return (i) => [[lines3[i] ?? "", ""]];
    const open3 = [""];
    const look4 = (i) => {
      const line = lines3[i] ?? "", before4 = fresh3.has(i) ? "" : open3[i] ?? "";
      const got2 = line.length > LONG2 ? { pieces: [[line, ""]], open: before4 } : colour(line, before4, by);
      open3[i + 1] = got2.open;
      return got2.pieces;
    };
    return (i) => {
      for (let k = open3.length - 1; k < i; k++) look4(k);
      return look4(i);
    };
  }
  function over2(pieces2, spans2, look4) {
    if (!spans2.length) return pieces2;
    const out = [];
    let at6 = 0, k = 0;
    for (const [text3, was] of pieces2) {
      for (let from4 = 0; from4 < text3.length; ) {
        while (k < spans2.length && (spans2[k]?.[1] ?? 0) <= at6 + from4) k++;
        const [a, b] = spans2[k] ?? [Infinity, Infinity], inside4 = a <= at6 + from4, to = Math.min(text3.length, (inside4 ? b : a) - at6);
        out.push([text3.slice(from4, to), inside4 ? (was + " " + look4).trim() : was]);
        from4 = to;
      }
      at6 += text3.length;
    }
    return out;
  }
  function part3(pieces2, from4, to) {
    const out = [];
    let at6 = 0;
    for (const [text3, look4] of pieces2) {
      const its3 = text3.slice(Math.max(0, from4 - at6), Math.max(0, to - at6));
      if (its3) out.push([its3, look4]);
      at6 += text3.length;
    }
    return out;
  }

  // src/app/filesheet.ts
  var columns = (s) => /[\t\u1100-\uffff]/.test(s) ? [...s].reduce((n3, c) => n3 + (c === "	" ? 4 : c >= "ᄀ" ? 2 : 1), 0) : s.length;
  var widest = (all3) => all3.reduce((n3, l) => l.length * 4 <= n3 ? n3 : Math.max(n3, columns(l)), 0);
  function sideOf(bits, not) {
    const at6 = [];
    let text3 = "", n3 = 0;
    for (const b of bits) {
      if (b.as === "cut") continue;
      if (b.as !== not) {
        text3 += b.text;
        for (let k = 0; k < b.text.length; k++) at6.push(n3 + k);
      }
      n3 += b.text.length;
    }
    return { text: text3, at: at6 };
  }
  function partsOf(bits) {
    let at6 = 0;
    return bits.map((b) => {
      const from4 = at6;
      if (b.as !== "cut") at6 += b.text.length;
      return { as: b.as, from: from4, to: at6 };
    });
  }
  function diffSheet(all3, path) {
    const rows2 = drawn(all3);
    const side2 = (not) => {
      const its3 = [], at6 = /* @__PURE__ */ new Map(), fresh3 = /* @__PURE__ */ new Set();
      for (const r of rows2) if (r.kind === "gap") fresh3.add(its3.length);
      else if (r.kind !== not) {
        at6.set(r, its3.length);
        its3.push(r.kind === "edit" ? sideOf(r.bits, not === "add" ? "now" : "old").text : r.text);
      }
      const look4 = colours(its3, langOf(path), fresh3);
      return (r) => look4(at6.get(r) ?? 0);
    };
    const old2 = side2("add"), now6 = side2("del"), last3 = all3.at(-1);
    const pieces2 = (r) => {
      if (r.kind === "gap") return [[r.text, "c"]];
      if (r.kind !== "edit") return r.kind === "del" ? old2(r) : now6(r);
      const was = old2(r), is = now6(r);
      let i = 0, j = 0;
      return r.bits.flatMap((b) => {
        const n3 = b.text.length;
        if (b.as === "cut") return [];
        if (b.as !== "now") i += n3;
        if (b.as === "old") return part3(was, i - n3, i);
        j += n3;
        return part3(is, j - n3, j);
      });
    };
    const texts2 = rows2.map((r) => r.text), none = { kind: "", old: 0, now: 0, text: "", pieces: [], words: [], parts: [] };
    return {
      texts: texts2,
      wide: widest(texts2) + (rows2.some((r) => r.kind === "edit") ? 5 : 0),
      // and the gaps in an edited line (files.css)
      digits: Math.max(3, String(Math.max(last3?.old ?? 0, last3?.now ?? 0)).length),
      line: (i) => {
        const r = rows2[i];
        return r ? { ...r, pieces: pieces2(r), words: r.kind === "edit" ? [] : r.words ?? [], parts: r.kind === "edit" ? partsOf(r.bits) : [] } : none;
      },
      changed: (i) => {
        const r = rows2[i];
        return r?.kind === "edit" ? partsOf(r.bits).flatMap((b) => b.as === "old" || b.as === "now" ? [[b.from, b.to]] : []) : r?.words ?? [];
      },
      row: (line) => {
        const i = rows2.findIndex((r) => r.now >= line && r.kind !== "gap");
        return i < 0 ? Math.max(0, rows2.length - 1) : i;
      },
      copy: () => rows2.map((r) => (r.kind === "edit" ? sideOf(r.bits, "old").text : r.text) + "\n").join(""),
      find: (what, most2) => {
        const out = [];
        for (const [row, r] of rows2.entries()) {
          const its3 = r.kind === "edit" ? [sideOf(r.bits, "old"), sideOf(r.bits, "now")] : [{ text: r.text, at: null }], here2 = /* @__PURE__ */ new Map();
          for (const { text: text3, at: at6 } of its3) for (const m of text3.matchAll(what)) {
            const a = m.index, b = a + m[0].length, span = at6 ? [at6[a] ?? 0, (at6[b - 1] ?? 0) + 1] : [a, b];
            here2.set(String(span), span);
          }
          for (const span of [...here2.values()].sort((a, b) => a[0] - b[0])) {
            if (out.length >= most2) return out;
            out.push({ row, span });
          }
        }
        return out;
      }
    };
  }
  function moved3(was, is, i) {
    const a = was.texts, b = is.texts;
    let top3 = 0, end2 = 0;
    while (top3 < a.length && top3 < b.length && a[top3] === b[top3]) top3++;
    if (i < top3) return i;
    while (end2 < a.length - top3 && end2 < b.length - top3 && a[a.length - 1 - end2] === b[b.length - 1 - end2]) end2++;
    return a.length - i <= end2 ? i + b.length - a.length : Math.min(i, Math.max(0, b.length - 1));
  }

  // src/app/FileText.tsx
  var FileText_exports = {};
  __export(FileText_exports, {
    FileText: () => FileText,
    Row: () => Row,
    SHORT: () => SHORT2,
    closeFind: () => closeFind,
    focusText: () => focusText,
    openFind: () => openFind,
    startAt: () => startAt,
    stayAt: () => stayAt,
    topLine: () => topLine
  });

  // src/shared/Struck.tsx
  var _tmpl$41 = /* @__PURE__ */ template(`<del>`);
  var _tmpl$216 = /* @__PURE__ */ template(`<del class=sign>-`);
  var Struck = (p) => {
    const minus = () => /^-[\p{L}\p{N}]/u.test(p.text) ? 1 : 0;
    return [memo(() => {
      return memo(() => {
        return !!minus();
      })() ? _tmpl$216() : void 0;
    }), (() => {
      var _el$ = _tmpl$41();
      insert(_el$, () => {
        return p.rest(minus());
      });
      effect2(() => !/[\p{L}\p{N}]/u.test(p.text), (_v$, _$p) => {
        _v$ !== _$p && _el$.classList.toggle("sign", _v$);
      });
      return _el$;
    })()];
  };

  // src/app/filewrap.ts
  var MOST4 = 4;
  var SPARE = 5;
  var LEAST2 = 30;
  var indent = (text3) => /^\s*/.exec(text3)?.[0] ?? "";
  var inset = (text3, fit3) => {
    const n3 = columns(indent(text3)) + 2;
    return n3 * 2 <= fit3 ? n3 : Math.min(n3, 16);
  };
  function reach(text3, from4, room3) {
    let n3 = 0, i = from4;
    for (const c of text3.slice(from4, from4 + room3)) {
      n3 += columns(c);
      if (n3 > room3) break;
      i += c.length;
    }
    return i;
  }
  function breaksOf(text3, edits, fit3) {
    const end2 = edits.at(-1)?.[1] ?? 0;
    if (!end2 || fit3 < LEAST2 || text3.length > LONG2 || columns(text3.slice(0, end2)) + SPARE <= fit3) return null;
    const out = [], begin = indent(text3).length, later = fit3 - SPARE - inset(text3, fit3);
    const whole = [...edits.flatMap(([a, b], i) => edits[i + 1]?.[0] === b ? [[a, edits[i + 1]?.[1] ?? b]] : []), ...edits];
    for (let from4 = 0, room3 = fit3 - SPARE; ; room3 = later) {
      let to = reach(text3, from4, room3);
      if (to >= end2) return out;
      if (out.length === MOST4 - 1) return null;
      const space = text3.lastIndexOf(" ", to - 1) + 1;
      if (space > Math.max(begin, from4 + (to - from4) / 2)) to = space;
      to = whole.find(([a, b]) => a > Math.max(begin, from4) && a < to && b > to && columns(text3.slice(a, b)) <= later)?.[0] ?? to;
      out.push(to);
      from4 = to;
    }
  }
  function flow(sheet, fit3) {
    const breaks = /* @__PURE__ */ new Map(), tops = [0];
    let wide4 = 0;
    sheet.texts.forEach((text3, i) => {
      const its3 = text3.length + SPARE > fit3 || /[^ -~]/.test(text3) ? breaksOf(text3, sheet.changed(i), fit3) : null;
      if (its3) {
        breaks.set(i, its3);
        wide4 = Math.max(wide4, inset(text3, fit3) + columns(text3.slice(its3.at(-1))));
      }
      tops.push((tops[i] ?? 0) + 1 + (its3?.length ?? 0));
    });
    return { fit: fit3, breaks, tops, wide: breaks.size ? Math.max(wide4, widest(sheet.texts.filter((_, i) => !breaks.has(i)))) + SPARE : sheet.wide };
  }
  function across(f, row, text3, at6) {
    const from4 = f.breaks.get(row)?.filter((b) => b <= at6).at(-1) ?? 0;
    return at6 - from4 + (from4 ? inset(text3, f.fit) : 0);
  }
  function rowAt(f, line) {
    let a = 0, b = f.tops.length - 1;
    while (b - a > 1) {
      const m = a + b >> 1;
      if ((f.tops[m] ?? 0) <= line) a = m;
      else b = m;
    }
    return a;
  }

  // src/app/FileText.tsx
  var _tmpl$49 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$217 = /* @__PURE__ */ template(`<del class=cut role=img aria-label="spaces removed">`);
  var _tmpl$312 = /* @__PURE__ */ template(`<ins>`);
  var _tmpl$410 = /* @__PURE__ */ template(`<div><span class=fv-g><b></b><b></b><i class=fv-s></i></span><span class="fv-t edit-bits">
`);
  var _tmpl$57 = /* @__PURE__ */ template(`<div class=fv-text tabindex=0 role=region><span class=fv-zeros aria-hidden=true></span><div class=fv-all><div class=fv-in>`);
  var _tmpl$67 = /* @__PURE__ */ template(`<div class=fv-find><input type=text spellcheck=false autocomplete=off placeholder=Find aria-label="Find in this file"><span data-tip="Enter: next, Shift+Enter: back"aria-live=polite>`);
  var ROW2 = 19;
  var MORE = 25;
  var STEP = 500;
  var SHORT2 = 1e3;
  var HITS = 5e3;
  var KEEP = 3e3;
  var NONE = [];
  var GAP5 = 26;
  var [top2, setTop] = createSignal2(0);
  var [left2, setLeft] = createSignal2(0);
  var [box, setBox] = createSignal2({
    w: 0,
    h: 0,
    ch: 8
  });
  var [query, setQuery] = createSignal2(null);
  var [picked2, setPicked] = createSignal2(0);
  var area;
  var all = false;
  var focusText = () => area?.focus({ preventScroll: true });
  var known;
  function lie(sheet) {
    const { w, ch } = box(), fit3 = Math.max(0, Math.floor((w - GAP5 - 14) / ch) - 2 * sheet.digits);
    if (known?.sheet !== sheet || known.fit !== fit3) known = {
      sheet,
      fit: fit3,
      is: flow(sheet, fit3)
    };
    return known.is;
  }
  var yOf = (f, row) => (f.tops[Math.min(row, f.tops.length - 1)] ?? 0) * ROW2;
  var atTop = (f) => {
    const y = area?.scrollTop ?? 0, row = rowAt(f, Math.floor(y / ROW2));
    return {
      row,
      past: y - yOf(f, row)
    };
  };
  var topLine = (sheet) => {
    const { row, past: past2 } = atTop(lie(sheet));
    return sheet.line(row + (past2 > 0 ? 1 : 0)).now;
  };
  var inView = (f, row) => {
    const y = area?.scrollTop ?? 0;
    return yOf(f, row) >= y && yOf(f, row + 1) <= y + (area?.clientHeight ?? 0);
  };
  var scrollTo = (y, x) => {
    if (!area) return;
    area.scrollTop = Math.max(0, y);
    if (x !== void 0) area.scrollLeft = x;
    setTop(area.scrollTop);
    setLeft(area.scrollLeft);
  };
  function startAt(sheet, row) {
    setQuery(null);
    flush();
    scrollTo(row ? yOf(lie(sheet), row) - Math.round((area?.clientHeight ?? 0) / 3) : 0, 0);
    flush();
  }
  function stayAt(was, is) {
    const { row, past: past2 } = atTop(lie(was));
    scrollTo(yOf(lie(is), moved3(was, is, row)) + past2);
    flush();
  }
  function openFind() {
    const chosen3 = String(getSelection() ?? "");
    setQuery((q) => chosen3 && !chosen3.includes("\n") ? chosen3 : q ?? "");
    flush();
    const input2 = area?.parentElement?.querySelector(".fv-find input");
    input2?.focus();
    input2?.select();
  }
  function closeFind() {
    if (query() === null) return false;
    setQuery(null);
    flush();
    focusText();
    return true;
  }
  var Pieces = (p) => createComponent(For, {
    get each() {
      return p.of;
    },
    children: ([text3, look4]) => look4 ? (() => {
      var _el$ = _tmpl$49();
      insert(_el$, text3);
      effect2(() => readShallow(look4), (_v$, _$p) => {
        className(_el$, _v$, _$p);
      });
      return _el$;
    })() : text3
  });
  var here = (all3, from4, to) => all3.filter((b) => b.as === "cut" ? b.from >= from4 && b.to <= to : b.to > from4 && b.from < to);
  var Bits = (p) => createComponent(For, {
    get each() {
      return here(p.parts, p.from, p.of.reduce((n3, [t]) => n3 + t.length, p.from));
    },
    children: (b) => {
      const its3 = () => part3(p.of, b.from - p.from, b.to - p.from);
      return b.as === "cut" ? _tmpl$217() : b.as === "old" ? createComponent(Struck, {
        get text() {
          return its3().map(([t]) => t).join("");
        },
        rest: (n3) => createComponent(Pieces, { get of() {
          return part3(its3(), n3, Infinity);
        } })
      }) : b.as === "now" ? (() => {
        var _el$3 = _tmpl$312();
        insert(_el$3, createComponent(Pieces, { get of() {
          return its3();
        } }));
        return _el$3;
      })() : createComponent(Pieces, { get of() {
        return its3();
      } });
    }
  });
  var SIGN = {
    add: "added",
    del: "removed",
    edit: "changed"
  };
  var Row = (p) => {
    const line = createMemo2(() => p.sheet.line(p.i));
    const from4 = createMemo2(() => line().text.length > LONG2 && !p.flat ? Math.max(0, Math.floor(left2() / box().ch / STEP) - 1) * STEP : 0);
    const pieces2 = createMemo2(() => {
      const l = line(), a = from4(), b = a + (p.flat ? SHORT2 : Math.ceil(box().w / box().ch / STEP + 3) * STEP);
      const cut3 = (s) => a ? s.map(([x, y]) => [Math.max(0, x - a), y - a]).filter(([, y]) => y > 0) : [...s];
      const base3 = l.text.length > LONG2 ? [[l.text.slice(a, b), ""]] : l.pieces;
      return over2(over2(over2(base3, cut3(l.words), "w"), cut3(p.hits), "f"), p.now ? cut3([p.now]) : [], "f-now");
    });
    const text3 = (a, b) => memo(() => {
      return memo(() => {
        return !!line().parts.length;
      })() ? createComponent(Bits, {
        get of() {
          return part3(pieces2(), a, b);
        },
        get parts() {
          return line().parts;
        },
        get from() {
          return from4() + a;
        }
      }) : createComponent(Pieces, { get of() {
        return part3(pieces2(), a, b);
      } });
    });
    var _el$4 = _tmpl$410();
    var _el$5 = _el$4.firstChild;
    var _el$6 = _el$5.firstChild;
    var _el$7 = _el$6.nextSibling;
    var _el$8 = _el$7.nextSibling;
    var _el$9 = _el$5.nextSibling;
    var _el$10 = _el$9.firstChild;
    insert(_el$6, (() => {
      var _c$ = memo(() => {
        return !!(line().kind === "add" || line().kind === "gap");
      });
      return () => {
        return _c$() ? "" : line().old;
      };
    })());
    insert(_el$7, (() => {
      var _c$2 = memo(() => {
        return !!(line().kind === "del" || line().kind === "gap");
      });
      return () => {
        return _c$2() ? "" : line().now;
      };
    })());
    insert(_el$9, (() => {
      var _c$3 = memo(() => {
        return !!p.breaks.length;
      });
      return () => {
        return _c$3() ? createComponent(For, {
          get each() {
            return [0, ...p.breaks];
          },
          children: (a, n3) => (() => {
            var _el$11 = _tmpl$49();
            insert(_el$11, () => {
              return text3(a, p.breaks[n3()] ?? Infinity);
            });
            effect2(() => readShallow(n3() ? { "padding-left": inset(line().text, p.fit) + "ch" } : {}), (_v$, _$p) => {
              style(_el$11, _v$, _$p);
            });
            return _el$11;
          })()
        }) : text3(0, Infinity);
      };
    })(), _el$10);
    effect2(() => {
      return {
        e: readShallow(["fv-l", line().kind]),
        t: readShallow(p.breaks.length ? { height: (p.breaks.length + 1) * ROW2 + "px" } : {}),
        a: SIGN[line().kind] ? "img" : void 0,
        o: SIGN[line().kind],
        i: !!(p.breaks.length > 0),
        n: from4() + "ch"
      };
    }, ({ e, t, a, o, i, n: n3 }, _p$) => {
      className(_el$4, e, _p$?.e);
      style(_el$4, t, _p$?.t);
      a !== _p$?.a && setAttribute(_el$8, "role", a);
      o !== _p$?.o && setAttribute(_el$8, "aria-label", o);
      i !== _p$?.i && _el$9.classList.toggle("wrap", i);
      n3 !== _p$?.n && setStyleProperty(_el$9, "margin-left", n3);
    });
    return _el$4;
  };
  var FileText = (p) => {
    let zeros;
    const lies = createMemo2(() => lie(p.sheet));
    const rows2 = createMemo2((last3) => {
      const count3 = p.sheet.texts.length;
      let from4 = Math.max(0, rowAt(lies(), Math.floor(top2() / ROW2)) - MORE), to = Math.min(count3, rowAt(lies(), Math.ceil((top2() + box().h) / ROW2)) + 1 + MORE);
      const chosen3 = getSelection();
      const held4 = last3?.length && chosen3 && !chosen3.isCollapsed && area?.contains(chosen3.anchorNode) ? last3 : null;
      if (held4 && Math.max(to, (held4.at(-1) ?? 0) + 1) - Math.min(from4, held4[0] ?? 0) < KEEP) {
        from4 = Math.min(from4, held4[0] ?? 0);
        to = Math.min(count3, Math.max(to, (held4.at(-1) ?? 0) + 1));
      }
      return Array.from({ length: Math.max(0, to - from4) }, (_, k) => from4 + k);
    });
    const hits = createMemo2(() => {
      const q = query();
      return q ? p.sheet.find(new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "giu"), HITS) : [];
    });
    const byRow = createMemo2(() => {
      const out = /* @__PURE__ */ new Map();
      for (const h of hits()) {
        const its3 = out.get(h.row);
        if (its3) its3.push(h.span);
        else out.set(h.row, [h.span]);
      }
      return out;
    });
    const now6 = () => hits()[picked2()];
    function go2(to) {
      const n3 = hits().length;
      if (!n3) return;
      setPicked((to + n3) % n3);
      flush();
      const h = now6();
      if (!h) return;
      const f = lies(), x = across(f, h.row, p.sheet.texts[h.row] ?? "", h.span[0]) * box().ch, seen4 = x >= left2() && x < left2() + box().w - 160;
      scrollTo(inView(f, h.row) ? area?.scrollTop ?? 0 : yOf(f, h.row) - Math.round(box().h / 3), seen4 ? void 0 : Math.max(0, x - box().w / 3));
    }
    function typed5(q) {
      setQuery(q);
      flush();
      const from4 = rowAt(lies(), Math.floor(top2() / ROW2)), i = hits().findIndex((h) => h.row >= from4);
      go2(Math.max(0, i));
    }
    function key4(e) {
      all = (e.ctrlKey || e.metaKey) && isKey(e, "a") || all && (e.ctrlKey || e.metaKey);
      if (!all || !isKey(e, "a") || !area) return;
      e.preventDefault();
      getSelection()?.selectAllChildren(area);
    }
    function copy2(e) {
      if (!all) return;
      e.preventDefault();
      e.clipboardData?.setData("text/plain", untrack(() => p.sheet).copy());
    }
    onSettled(() => {
      const el = area;
      if (!el) return;
      const measure = () => {
        const f = untrack(() => p.sheet), { row, past: past2 } = atTop(untrack(() => lie(f)));
        setBox({
          w: el.clientWidth,
          h: el.clientHeight,
          ch: (zeros?.offsetWidth ?? 800) / 100 || 8
        });
        flush();
        const is = untrack(() => lie(f)), y = Math.min(yOf(is, row) + past2, yOf(is, row + 1) - 1);
        if (y !== el.scrollTop) {
          scrollTo(y);
          flush();
        }
      };
      const size3 = new ResizeObserver(measure);
      size3.observe(el);
      return () => size3.disconnect();
    });
    onCleanup(() => {
      area = void 0;
    });
    return [(() => {
      var _el$12 = _tmpl$57();
      var _el$13 = _el$12.firstChild;
      var _el$14 = _el$13.nextSibling;
      var _el$15 = _el$14.firstChild;
      _el$12.addEventListener("pointerdown", () => {
        all = false;
      });
      _el$12.addEventListener("copy", copy2);
      _el$12.addEventListener("keydown", key4);
      _el$12.addEventListener("scroll", () => {
        if (area) {
          setTop(area.scrollTop);
          setLeft(area.scrollLeft);
        }
      });
      ref(() => {
        return (el) => {
          area = el;
        };
      }, _el$12);
      ref(() => {
        return (el) => {
          zeros = el;
        };
      }, _el$13);
      insert(_el$13, () => {
        return "0".repeat(100);
      });
      insert(_el$15, createComponent(For, {
        get each() {
          return rows2();
        },
        children: (i) => createComponent(Row, {
          i,
          get breaks() {
            return lies().breaks.get(i) ?? NONE;
          },
          get fit() {
            return lies().fit;
          },
          get hits() {
            return byRow().get(i) ?? [];
          },
          get now() {
            return memo(() => {
              return now6()?.row === i;
            })() ? now6()?.span : void 0;
          },
          get sheet() {
            return p.sheet;
          },
          get name() {
            return p.name;
          }
        })
      }));
      effect2(() => {
        return {
          e: p.name,
          t: p.sheet.digits + "ch",
          a: Math.max(0, box().w - GAP5 - 14) + "px",
          o: yOf(lies(), Infinity) + "px",
          i: `calc(${2 * p.sheet.digits + lies().wide}ch + ${GAP5 * 2 + 20}px)`,
          n: yOf(lies(), rows2()[0] ?? 0) + "px"
        };
      }, ({ e, t, a, o, i, n: n3 }, _p$) => {
        e !== _p$?.e && setAttribute(_el$12, "aria-label", e);
        t !== _p$?.t && setStyleProperty(_el$12, "--digits", t);
        a !== _p$?.a && setStyleProperty(_el$12, "--text-w", a);
        o !== _p$?.o && setStyleProperty(_el$14, "height", o);
        i !== _p$?.i && setStyleProperty(_el$14, "width", i);
        n3 !== _p$?.n && setStyleProperty(_el$15, "top", n3);
      });
      return _el$12;
    })(), memo(() => {
      return memo(() => {
        return query() !== null;
      })() ? (() => {
        var _el$16 = _tmpl$67();
        var _el$17 = _el$16.firstChild;
        var _el$18 = _el$17.nextSibling;
        _el$17.addEventListener("keydown", (e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            go2(picked2() + (e.shiftKey ? -1 : 1));
          }
        });
        _el$17.addEventListener("input", (e) => typed5(e.currentTarget.value));
        insert(_el$18, (() => {
          var _c$4 = memo(() => {
            return !!query();
          });
          return () => {
            return _c$4() ? memo(() => {
              return !!hits().length;
            })() ? `${picked2() + 1} of ${hits().length}${hits().length >= HITS ? "+" : ""}` : "none" : "";
          };
        })());
        effect2(() => query() ?? "", (_v$) => {
          _el$17.value = _v$ ?? "";
        });
        return _el$16;
      })() : void 0;
    })];
  };

  // src/app/RunPage.tsx
  var _tmpl$50 = /* @__PURE__ */ template(`<button type=button role=checkbox>`);
  var _tmpl$218 = /* @__PURE__ */ template(`<span class=fv-stats><!><!>`);
  var _tmpl$313 = /* @__PURE__ */ template(`<span class=stat-add>+`);
  var _tmpl$411 = /* @__PURE__ */ template(`<span class=stat-del>−`);
  var _tmpl$58 = /* @__PURE__ */ template(`<div class=pc-rows>`);
  var _tmpl$68 = /* @__PURE__ */ template(`<div>`);
  var _tmpl$77 = /* @__PURE__ */ template(`<div class=pc-file><button type=button class=pc-name><span></span><em><bdi></bdi></em><i class=pc-fold>`);
  var _tmpl$86 = /* @__PURE__ */ template(`<span class=pc-says>`);
  var _tmpl$96 = /* @__PURE__ */ template(`<section class=pc><div class=fv-head><div class=fv-tabs><h2 class=fv-tab aria-selected=true><span> run</span></h2></div><button type=button class="fv-btn pc-turn"></button><button type=button class=fv-btn aria-label=Close data-tip="Close (Esc)"></button></div><div class=pc-top></div><div class=pc-page tabindex=0 role=region aria-label="Changed files"><div class=pc-all><!><!></div></div><div class=pc-foot><span class=pc-why role=alert></span><span class=yns><!><!>`);
  var _tmpl$105 = /* @__PURE__ */ template(`<span> <!> of <!>`);
  var _tmpl$115 = /* @__PURE__ */ template(`<div class="pc-file stays"><span class=pc-says>Some changes by commands weren't kept`);
  var FEW = 10;
  var PIECE2 = 60;
  var LINE2 = 19;
  var [run, setRun] = createSignal2("");
  var [again2, setAgain] = createSignal2(false);
  var [files, setFiles] = createSignal2(null);
  var [gap, setGap] = createSignal2(false);
  var [why, setWhy] = createSignal2("");
  var [off2, setOff] = createSignal2(/* @__PURE__ */ new Set());
  var [turned2, setTurned] = createSignal2(/* @__PURE__ */ new Set());
  var [waits, setWaits] = createSignal2([]);
  var box2;
  var page2;
  var before = null;
  var moved4 = () => {
  };
  var column = () => {
  };
  var runOpen = () => Boolean(run());
  var can = (f) => f.at === (again2() ? "was" : "now");
  var ticked = (f) => can(f) && !off2().has(f.path);
  var chosen = () => (files() ?? []).filter(ticked);
  var either = () => {
    const all3 = files() ?? [];
    return all3.some((f) => f.at === "now") && all3.some((f) => f.at === "was");
  };
  var verb = () => again2() ? "Redo" : "Undo";
  var count2 = (n3) => n3 === 1 ? "1 file" : n3 + " files";
  var ask2 = () => post({
    type: "run_changes",
    mid: run()
  });
  function open(mid) {
    if (!mid || mid === run()) {
      closeRun();
      return;
    }
    if (!run()) before = document.activeElement;
    setRun(mid);
    setFiles(null);
    setGap(false);
    setWhy("");
    setOff(/* @__PURE__ */ new Set());
    setTurned(/* @__PURE__ */ new Set());
    setWaits([]);
    flush();
    column();
    tell({
      type: "run_shown",
      mid
    });
    page2?.focus({ preventScroll: true });
    ask2();
  }
  function closeRun(back3 = true) {
    if (!run()) return;
    setRun("");
    setFiles(null);
    flush();
    column();
    tell({
      type: "run_shown",
      mid: ""
    });
    if (back3) (before instanceof HTMLElement && before !== document.body && before.isConnected && before.offsetParent ? before : document.getElementById("input"))?.focus({ preventScroll: true });
  }
  var str = (x) => typeof x === "string" ? x : "";
  var num2 = (x) => typeof x === "number" ? x : 0;
  var list2 = (x) => Array.isArray(x) ? x : [];
  function fileOf(x) {
    const f = Object.fromEntries(Object.entries(typeof x === "object" && x ? x : {})), at6 = str(f.at);
    return {
      path: str(f.path),
      state: str(f.state),
      at: at6 === "now" || at6 === "was" || at6 === "big" ? at6 : "other",
      diff: str(f.diff),
      added: num2(f.added),
      removed: num2(f.removed),
      sizes: list2(f.sizes).map(num2),
      hidden: f.hidden === true
    };
  }
  function answered(m) {
    if (m.done) moved4();
    if (!run() || m.mid !== run() || m.brief) return;
    const is = list2(m.files).map(fileOf), asked5 = waits(), first5 = !files();
    if (asked5.length && !m.why && asked5.every((p) => list2(m.done).includes(p))) {
      closeRun();
      return;
    }
    if (asked5.length && !m.done && !m.why) return;
    if (first5) setAgain(is.some((f) => f.at === "was"));
    setFiles(is);
    setGap(m.gap === true);
    setWhy(str(m.why));
    setWaits([]);
    flush();
  }
  function move() {
    const paths2 = chosen().map((f) => f.path);
    if (!paths2.length || waits().length) return;
    setWaits(paths2);
    setWhy("");
    flush();
    post({
      type: "run_undo",
      mid: run(),
      paths: paths2,
      forward: again2()
    });
  }
  function turn() {
    setAgain((x) => !x);
    setOff(/* @__PURE__ */ new Set());
    flush();
  }
  var flip = (all3, path) => {
    const to = new Set(all3);
    if (!to.delete(path)) to.add(path);
    return to;
  };
  var nameOf2 = (path) => path.split("/").pop() || path;
  var folderOf = (path) => path.split("/").slice(0, -1).join("/");
  var size = (n3) => n3 < 1e3 ? n3 + " B" : n3 < 1e6 ? (n3 / 1e3).toFixed(1) + " KB" : (n3 / 1e6).toFixed(1) + " MB";
  function says2(f) {
    if (f.at === "big") return "Too big";
    if (f.at === "other") return "Changed after the run";
    if (!can(f)) return again2() ? "Not undone" : "Undone already";
    if (f.hidden) return "Holds keys";
    return f.diff || !f.sizes.some(Boolean) ? "" : f.state === "new" ? size(f.sizes[1] ?? 0) : f.state === "deleted" ? size(f.sizes[0] ?? 0) : f.sizes.map(size).join(" → ");
  }
  var Tick = (p) => (() => {
    var _el$ = _tmpl$50();
    _el$.addEventListener("click", () => p.press());
    insert(_el$, createComponent(FileIcon, { get name() {
      return p.is === "some" ? "some" : "tick";
    } }));
    effect2(() => {
      return {
        e: readShallow([
          "pc-tick",
          p.is,
          { none: !p.can }
        ]),
        t: p.is === "on" ? "true" : p.is === "some" ? "mixed" : "false",
        a: p.name,
        o: !p.can
      };
    }, ({ e, t, a, o }, _p$) => {
      className(_el$, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$, "aria-checked", t);
      a !== _p$?.a && setAttribute(_el$, "aria-label", a);
      o !== _p$?.o && setAttribute(_el$, "disabled", o);
    });
    return _el$;
  })();
  var Stats = (p) => (() => {
    var _el$2 = _tmpl$218();
    var _el$3 = _el$2.firstChild;
    var _el$4 = _el$3.nextSibling;
    insert(_el$2, (() => {
      var _c$ = memo(() => {
        return !!p.added;
      });
      return () => {
        return _c$() ? (() => {
          var _el$5 = _tmpl$313();
          insert(_el$5, () => {
            return p.added;
          }, null);
          return _el$5;
        })() : void 0;
      };
    })(), _el$3);
    insert(_el$2, (() => {
      var _c$2 = memo(() => {
        return !!p.removed;
      });
      return () => {
        return _c$2() ? (() => {
          var _el$7 = _tmpl$411();
          insert(_el$7, () => {
            return p.removed;
          }, null);
          return _el$7;
        })() : void 0;
      };
    })(), _el$4);
    return _el$2;
  })();
  var Lines = (p) => {
    const sheet = createMemo2(() => diffSheet(parseDiff(p.f.diff), p.f.path));
    const pieces2 = createMemo2(() => Array.from({ length: Math.ceil(sheet().texts.length / PIECE2) }, (_, i) => i));
    var _el$9 = _tmpl$58();
    insert(_el$9, createComponent(For, {
      get each() {
        return pieces2();
      },
      children: (i) => {
        let el;
        const [near2, setNear] = createSignal2(i === 0), from4 = i * PIECE2, to = () => Math.min(from4 + PIECE2, sheet().texts.length);
        onSettled(() => {
          if (!el || untrack(near2)) return void 0;
          const seen4 = new IntersectionObserver((all3) => {
            if (all3.some((e) => e.isIntersecting)) {
              seen4.disconnect();
              setNear(true);
              flush();
            }
          }, {
            root: page2 ?? null,
            rootMargin: "800px"
          });
          seen4.observe(el);
          return () => seen4.disconnect();
        });
        var _el$10 = _tmpl$68();
        ref(() => {
          return (e) => {
            el = e;
          };
        }, _el$10);
        insert(_el$10, (() => {
          var _c$3 = memo(() => {
            return !!near2();
          });
          return () => {
            return _c$3() ? createComponent(For, {
              get each() {
                return Array.from({ length: to() - from4 }, (_, n3) => from4 + n3);
              },
              children: (n3) => createComponent(Row, {
                i: n3,
                hits: [],
                now: void 0,
                breaks: [],
                fit: 0,
                flat: true,
                get sheet() {
                  return sheet();
                },
                get name() {
                  return p.f.path;
                }
              })
            }) : void 0;
          };
        })());
        effect2(() => (to() - from4) * LINE2 + "px", (_v$) => {
          setStyleProperty(_el$10, "height", _v$);
        });
        return _el$10;
      }
    }));
    effect2(() => {
      return {
        e: sheet().digits + "ch",
        t: `calc(${2 * sheet().digits + Math.min(sheet().wide, SHORT2)}ch + 72px)`
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && setStyleProperty(_el$9, "--digits", e);
      t !== _p$?.t && setStyleProperty(_el$9, "min-width", t);
    });
    return _el$9;
  };
  var File = (p) => {
    const lines3 = () => Boolean(p.f.diff) && p.f.at !== "big" && p.f.added + p.f.removed > 0;
    const shown6 = () => lines3() && (can(p.f) && (files()?.length ?? 0) <= FEW) !== turned2().has(p.f.path);
    const fold = () => {
      setTurned((x) => flip(x, p.f.path));
      flush();
    };
    return [(() => {
      var _el$11 = _tmpl$77();
      var _el$12 = _el$11.firstChild;
      var _el$13 = _el$12.firstChild;
      var _el$14 = _el$13.nextSibling;
      var _el$15 = _el$14.firstChild;
      var _el$16 = _el$14.nextSibling;
      insert(_el$11, createComponent(Tick, {
        get is() {
          return ticked(p.f) ? "on" : "off";
        },
        get can() {
          return can(p.f);
        },
        get name() {
          return p.f.path;
        },
        press: () => {
          setOff((x) => flip(x, p.f.path));
          flush();
        }
      }), _el$12);
      _el$12.addEventListener("click", fold);
      insert(_el$12, createComponent(TypeIcon, { get path() {
        return p.f.path;
      } }), _el$13);
      insert(_el$13, () => {
        return nameOf2(p.f.path);
      });
      insert(_el$15, () => {
        return folderOf(p.f.path);
      });
      insert(_el$12, createComponent(Show, {
        get when() {
          return says2(p.f);
        },
        get fallback() {
          return createComponent(Stats, {
            get added() {
              return p.f.added;
            },
            get removed() {
              return p.f.removed;
            }
          });
        },
        children: (it) => (() => {
          var _el$17 = _tmpl$86();
          insert(_el$17, it);
          return _el$17;
        })()
      }), _el$16);
      insert(_el$16, (() => {
        var _c$4 = memo(() => {
          return !!lines3();
        });
        return () => {
          return _c$4() ? createComponent(FileIcon, { get name() {
            return shown6() ? "fold" : "folded";
          } }) : void 0;
        };
      })());
      effect2(() => {
        return {
          e: !can(p.f),
          t: !lines3(),
          a: lines3() ? shown6() ? "true" : "false" : void 0,
          o: readShallow(["pc-file-name", p.f.state])
        };
      }, ({ e, t, a, o }, _p$) => {
        e !== _p$?.e && _el$11.classList.toggle("stays", e);
        t !== _p$?.t && setAttribute(_el$12, "disabled", t);
        a !== _p$?.a && setAttribute(_el$12, "aria-expanded", a);
        className(_el$13, o, _p$?.o);
      });
      return _el$11;
    })(), memo(() => {
      return memo(() => {
        return !!shown6();
      })() ? createComponent(Lines, { get f() {
        return p.f;
      } }) : void 0;
    })];
  };
  var RunPage = (p) => memo(() => {
    return memo(() => {
      return !!run();
    })() ? (() => {
      var _el$18 = _tmpl$96();
      var _el$19 = _el$18.firstChild;
      var _el$20 = _el$19.firstChild;
      var _el$21 = _el$20.firstChild;
      var _el$22 = _el$21.firstChild;
      var _el$23 = _el$22.firstChild;
      var _el$24 = _el$20.nextSibling;
      var _el$25 = _el$24.nextSibling;
      var _el$26 = _el$19.nextSibling;
      var _el$27 = _el$26.nextSibling;
      var _el$28 = _el$27.firstChild;
      var _el$29 = _el$28.firstChild;
      var _el$30 = _el$29.nextSibling;
      var _el$31 = _el$27.nextSibling;
      var _el$32 = _el$31.firstChild;
      var _el$33 = _el$32.nextSibling;
      var _el$34 = _el$33.firstChild;
      var _el$35 = _el$34.nextSibling;
      ref(() => {
        return (el) => {
          box2 = el;
        };
      }, _el$18);
      insert(_el$21, createComponent(FileIcon, { get name() {
        return again2() ? "redo" : "undo";
      } }), _el$22);
      insert(_el$22, verb, _el$23);
      _el$24.addEventListener("click", turn);
      insert(_el$24, createComponent(FileIcon, { get name() {
        return again2() ? "undo" : "redo";
      } }));
      insert(_el$19, () => {
        return p.children;
      }, _el$25);
      _el$25.addEventListener("click", () => closeRun());
      insert(_el$25, createComponent(FileIcon, { name: "close" }));
      insert(_el$26, createComponent(Show, {
        get when() {
          return files();
        },
        children: (all3) => {
          const some3 = () => all3().some(can), full = () => all3().filter(can).length === chosen().length;
          return [
            createComponent(Tick, {
              get is() {
                return memo(() => {
                  return !chosen().length;
                })() ? "off" : chosen().length === all3().length ? "on" : "some";
              },
              get can() {
                return some3();
              },
              name: "All files",
              press: () => {
                setOff(full() ? new Set(all3().map((f) => f.path)) : /* @__PURE__ */ new Set());
                flush();
              }
            }),
            (() => {
              var _el$36 = _tmpl$105();
              var _el$37 = _el$36.firstChild;
              var _el$38 = _el$37.nextSibling;
              var _el$39 = _el$38.nextSibling;
              var _el$40 = _el$39.nextSibling;
              insert(_el$36, verb, _el$37);
              insert(_el$36, () => {
                return chosen().length;
              }, _el$38);
              insert(_el$36, () => {
                return count2(all3().length);
              }, _el$40);
              return _el$36;
            })(),
            createComponent(Stats, {
              get added() {
                return chosen().reduce((n3, f) => n3 + f.added, 0);
              },
              get removed() {
                return chosen().reduce((n3, f) => n3 + f.removed, 0);
              }
            })
          ];
        }
      }));
      ref(() => {
        return (el) => {
          page2 = el;
        };
      }, _el$27);
      insert(_el$28, (() => {
        var _c$5 = memo(() => {
          return !!gap();
        });
        return () => {
          return _c$5() ? _tmpl$115() : void 0;
        };
      })(), _el$29);
      insert(_el$28, createComponent(For, {
        get each() {
          return files() ?? [];
        },
        keyed: (f) => f.path,
        children: (f) => createComponent(File, { get f() {
          return f();
        } })
      }), _el$30);
      insert(_el$32, why);
      insert(_el$33, createComponent(No, {
        tip: "Close",
        press: closeRun
      }), _el$34);
      insert(_el$33, createComponent(Yes, {
        get tip() {
          return `${verb()} the ticked files`;
        },
        get icon() {
          return again2() ? "redo" : "undo";
        },
        chord: true,
        get word() {
          return count2(chosen().length);
        },
        get disabled() {
          return !chosen().length || waits().length > 0;
        },
        press: move
      }), _el$35);
      effect2(() => {
        return {
          e: verb() + " a run",
          t: !either(),
          a: !either(),
          o: again2() ? "Undo instead" : "Redo instead",
          i: again2() ? "Undo the others" : "Redo what is undone"
        };
      }, ({ e, t, a, o, i }, _p$) => {
        e !== _p$?.e && setAttribute(_el$18, "aria-label", e);
        t !== _p$?.t && _el$24.classList.toggle("none", t);
        a !== _p$?.a && setAttribute(_el$24, "disabled", a);
        o !== _p$?.o && setAttribute(_el$24, "aria-label", o);
        i !== _p$?.i && setAttribute(_el$24, "data-tip", i);
      });
      return _el$18;
    })() : void 0;
  });
  function key(e) {
    const mine2 = e.target instanceof Node && Boolean(box2?.isConnected && box2.contains(e.target)), css = document.body.classList;
    if (!run() || e.defaultPrevented || css.contains("set-open") || !(mine2 || e.target === document.body)) return;
    if (e.key === "Escape") closeRun();
    else if (mine2 && isChord(e)) {
      if (!e.repeat) move();
    } else return;
    e.preventDefault();
    e.stopImmediatePropagation();
  }
  function mountRun(on2) {
    moved4 = on2.moved;
    column = on2.column;
    document.addEventListener("keydown", key, true);
    local("open_run", (m) => open(str(m.mid)));
    hear("run_changes", answered);
    for (const type3 of [
      "restored",
      "cleared",
      "rewound",
      "project"
    ]) hear(type3, () => closeRun(false));
    const fresh3 = () => {
      if (run() && files() && !waits().length) ask2();
    };
    for (const type3 of [
      "done",
      "cancelled",
      "file_saved"
    ]) hear(type3, fresh3);
    window.addEventListener("focus", fresh3);
  }

  // src/app/Terminal.tsx
  var _tmpl$51 = /* @__PURE__ */ template(`<button type=button>`);
  var _tmpl$219 = /* @__PURE__ */ template(`<div class=tm-next role=listbox aria-label=Suggestions>`);
  var _tmpl$314 = /* @__PURE__ */ template(`<div role=option><span></span><i>`);
  var _tmpl$412 = /* @__PURE__ */ template(`<kbd>Tab`);
  var _tmpl$59 = /* @__PURE__ */ template(`<b>`);
  var _tmpl$69 = /* @__PURE__ */ template(`<section id=term aria-label=Terminal><div class=tm-head><span class=tm-where></span><!><!><!><!><!><!><!></div><div class=tm-body><div class=tm-in></div><!><!><!><!>`);
  var _tmpl$78 = /* @__PURE__ */ template(`<div class=fv-find><input type=text spellcheck=false autocomplete=off placeholder="Find in terminal"aria-label="Find in the terminal"><span data-tip="Enter: older, Shift+Enter: newer"aria-live=polite>`);
  var _tmpl$87 = /* @__PURE__ */ template(`<i class=tm-run>`);
  var _tmpl$97 = /* @__PURE__ */ template(`<div class=tm-copy>`);
  var _tmpl$106 = /* @__PURE__ */ template(`<div class=fv-why><p>`);
  var _tmpl$116 = /* @__PURE__ */ template(`<p class=fv-foot role=status>`);
  var PIECE3 = 64e3;
  var UNSEEN = 64e3;
  var SHOWN = "mentat-terminal";
  var MAC2 = navigator.platform.startsWith("Mac");
  var covers = matchMedia("(max-width: 599px), (max-height: 460px)");
  var [shown3, setShown] = createSignal2(false);
  var [runs, setRuns] = createSignal2(false);
  var [says3, setSays] = createSignal2({
    folder: "",
    own: false,
    push: false,
    note: "",
    why: ""
  });
  var [mark, setMark] = createSignal2(null);
  var [copied, setCopied] = createSignal2(false);
  var [sought, setSought] = createSignal2(null);
  var [list3, setList] = createSignal2(null);
  var [found2, setFound] = createSignal2("");
  var pane;
  var box3;
  var screen = null;
  var typed3 = 0;
  var seen = 0;
  var asking = false;
  var ticks = 0;
  var its = 0;
  var early = "";
  var terminalOn = shown3;
  var terminalRuns = runs;
  var coversFile = () => shown3() && covers.matches;
  var inTerminal = () => Boolean(pane?.contains(document.activeElement));
  function focusTerminal() {
    if (says3().why) pane?.querySelector(".fv-why button")?.focus();
    else screen?.focus();
  }
  var say = (now6) => {
    setSays((was) => ({
      ...was,
      ...now6
    }));
    flush();
  };
  function turn2(on2) {
    const had = inTerminal();
    if (on2) closeRun(false);
    setShown(on2);
    flush();
    sessionStorage.setItem(SHOWN, on2 ? "1" : "0");
    column2();
    if (!on2 && had) document.getElementById("input")?.focus({ preventScroll: true });
  }
  function hideTerminal() {
    if (shown3()) turn2(false);
  }
  function turnTerminal(away4 = false) {
    if (shown3() && (away4 || inTerminal())) {
      hideTerminal();
      return;
    }
    openTerminal();
  }
  function openTerminal(keys2 = true) {
    if (!shown3()) turn2(true);
    void open2().then(() => {
      if (keys2) focusTerminal();
    });
  }
  async function open2() {
    if (!screen) {
      await packed("term");
      if (!box3 || !shown3()) return;
      if (!window.mentatTerm) {
        say({ why: "The terminal didn't load." });
        return;
      }
      screen ??= new window.mentatTerm.Screen(box3, {
        onKeys: type,
        onSize: (rows2, cols) => {
          if (runs()) post({
            type: "term_size",
            turn: its,
            rows: rows2,
            cols
          });
        },
        onLink: link2,
        onMark: (now6) => {
          setMark(now6);
          flush();
        },
        onFound: (now6) => {
          setFound(now6);
          flush();
        },
        onAsk: (line) => post({
          type: "term_ask",
          turn: its,
          line
        }),
        onList: (now6) => {
          setList(now6);
          flush();
        },
        onCopied: () => {
          tick(true);
          clearTimeout(ticks);
          ticks = window.setTimeout(() => tick(false), 1200);
        }
      });
    } else if (runs()) {
      screen.fit();
      return;
    }
    say({ why: "" });
    screen.fit();
    post({
      type: "term_open",
      rows: screen.rows,
      cols: screen.cols
    });
  }
  function link2(url, meant2) {
    if (meant2) window.mentatLink?.(url);
    else say({ note: `${MAC2 ? "Cmd" : "Ctrl"}+click opens the address.` });
  }
  var tick = (on2) => {
    setCopied(on2);
    flush();
  };
  function seek(text3) {
    setSought(text3);
    flush();
    screen?.find(text3);
  }
  function openFind2() {
    if (!runs() || !screen) return;
    if (sought() === null) seek(screen.chosen);
    const input2 = pane?.querySelector(".fv-find input");
    input2?.focus();
    input2?.select();
  }
  function closeFind2() {
    if (sought() === null) return;
    setSought(null);
    setFound("");
    flush();
    screen?.stopFind();
    screen?.focus();
  }
  function findKeys(e) {
    if (e.isComposing) return;
    if (e.key === "Enter") screen?.find(sought() ?? "", e.shiftKey ? 1 : -1);
    else if (e.key === "Escape") closeFind2();
    else return;
    e.preventDefault();
  }
  function type(text3) {
    if (says3().why) return;
    if (says3().note) say({ note: "" });
    if (!runs()) {
      early = (early + text3).slice(0, PIECE3);
      return;
    }
    for (let at6 = 0; at6 < text3.length; at6 += PIECE3) post({
      type: "term_keys",
      turn: its,
      n: ++typed3,
      text: text3.slice(at6, at6 + PIECE3)
    });
  }
  async function paste(e) {
    if (e.target instanceof HTMLInputElement) return;
    const text3 = e.clipboardData?.getData("text/plain") ?? "";
    e.preventDefault();
    e.stopPropagation();
    if (!text3 || !screen || !runs()) return;
    const lines3 = text3.replace(/(\r\n?|\n)$/, "").split(/\r\n?|\n/).length;
    if (/[\r\n]/.test(text3) && !screen.holds && !await confirm(lines3 > 1 ? `Paste ${lines3} lines? This shell runs each one at once.` : "Paste this line? This shell runs it at once.", "Paste", "tick")) return;
    screen.paste(text3);
  }
  function drawn2(n3) {
    if (n3 - seen < UNSEEN) return;
    seen = n3;
    post({
      type: "term_seen",
      turn: its,
      n: n3
    });
  }
  function started(text3, n3) {
    setRuns(true);
    seen = n3;
    if (!screen) {
      if (shown3()) void open2();
      return;
    }
    screen.clear();
    if (!text3) return;
    const { rows: rows2, cols } = screen;
    screen.write(text3, () => {
      post({
        type: "term_size",
        turn: its,
        rows: rows2 - 1,
        cols
      });
      post({
        type: "term_size",
        turn: its,
        rows: rows2,
        cols
      });
    }, true);
  }
  function ended2(said3) {
    const why3 = said3.replace(/[^.!?]$/, "$&.");
    early = "";
    if (!why3 && !runs()) return;
    setRuns(false);
    setSought(null);
    setFound("");
    screen?.stopFind();
    if (why3) say({
      why: why3,
      note: ""
    });
    else {
      say({ note: "" });
      hideTerminal();
    }
  }
  async function end() {
    if (runs()) post({
      type: "term_close",
      turn: its
    });
    else hideTerminal();
  }
  var onCopy = (e) => e.target instanceof Element && e.target.closest(".tm-copy") !== null;
  function moved5(e) {
    if (e.pointerType === "touch") return;
    if (onCopy(e)) screen?.stay();
    else screen?.over(e.buttons ? null : e.clientY);
  }
  var Button = (p) => (() => {
    var _el$ = _tmpl$51();
    _el$.addEventListener("click", () => p.press());
    insert(_el$, createComponent(FileIcon, { get name() {
      return p.icon;
    } }));
    effect2(() => {
      return {
        e: readShallow(["fv-btn", p.cls]),
        t: p.tip,
        a: p.tip
      };
    }, ({ e, t, a }, _p$) => {
      className(_el$, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$, "aria-label", t);
      a !== _p$?.a && setAttribute(_el$, "data-tip", a);
    });
    return _el$;
  })();
  var isRow = (r) => Array.isArray(r) && r.length === 3 && r.every((x) => typeof x === "string");
  var Next = (p) => (() => {
    var _el$2 = _tmpl$219();
    _el$2.addEventListener("pointerdown", (e) => e.preventDefault());
    insert(_el$2, createComponent(For, {
      get each() {
        return p.its.rows;
      },
      children: (row, i) => (() => {
        var _el$3 = _tmpl$314();
        var _el$4 = _el$3.firstChild;
        var _el$5 = _el$4.nextSibling;
        _el$3.addEventListener("click", () => {
          screen?.press(i());
          screen?.focus();
        });
        insert(_el$4, createComponent(Name, {
          get name() {
            return row[1];
          },
          get word() {
            return p.its.word;
          }
        }));
        insert(_el$5, () => {
          return row[2];
        });
        insert(_el$3, (() => {
          var _c$ = memo(() => {
            return i() === p.its.lit;
          });
          return () => {
            return _c$() ? _tmpl$412() : void 0;
          };
        })(), null);
        effect2(() => i() === p.its.lit ? "true" : "false", (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$3, "aria-selected", _v$);
        });
        return _el$3;
      })()
    }));
    effect2(() => {
      return {
        e: p.its.top + "px",
        t: `max(8px, min(${p.its.left - 1}px, 100% - 408px))`
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && setStyleProperty(_el$2, "top", e);
      t !== _p$?.t && setStyleProperty(_el$2, "left", t);
    });
    return _el$2;
  })();
  var Name = (p) => {
    const at6 = () => p.word ? p.name.indexOf(p.word) : -1;
    return memo(() => {
      return memo(() => {
        return at6() >= 0;
      })() ? [
        memo(() => {
          return p.name.slice(0, at6());
        }),
        (() => {
          var _el$7 = _tmpl$59();
          insert(_el$7, () => {
            return p.word;
          });
          return _el$7;
        })(),
        memo(() => {
          return p.name.slice(at6() + p.word.length);
        })
      ] : p.name;
    });
  };
  var TerminalPane = (p) => {
    onSettled(() => {
      pane?.addEventListener("paste", (e) => void paste(e), true);
      pane?.addEventListener("keydown", (e) => {
        if (!isKey(e, "f") || e.altKey || (MAC2 ? !e.metaKey || e.ctrlKey || e.shiftKey : !e.ctrlKey || !e.shiftKey || e.metaKey)) return;
        e.preventDefault();
        e.stopPropagation();
        openFind2();
      }, true);
      pane?.addEventListener("keydown", (e) => e.stopPropagation());
    });
    var _el$8 = _tmpl$69();
    var _el$9 = _el$8.firstChild;
    var _el$10 = _el$9.firstChild;
    var _el$11 = _el$10.nextSibling;
    var _el$12 = _el$11.nextSibling;
    var _el$13 = _el$12.nextSibling;
    var _el$14 = _el$13.nextSibling;
    var _el$15 = _el$14.nextSibling;
    var _el$16 = _el$15.nextSibling;
    var _el$17 = _el$16.nextSibling;
    var _el$18 = _el$9.nextSibling;
    var _el$19 = _el$18.firstChild;
    var _el$20 = _el$19.nextSibling;
    var _el$21 = _el$20.nextSibling;
    var _el$22 = _el$21.nextSibling;
    var _el$23 = _el$22.nextSibling;
    ref(() => {
      return (el) => {
        pane = el;
      };
    }, _el$8);
    insert(_el$9, createComponent(FileIcon, { name: "terminal" }), _el$10);
    insert(_el$10, () => {
      return says3().folder;
    });
    insert(_el$9, () => {
      return p.children;
    }, _el$11);
    insert(_el$9, (() => {
      var _c$2 = memo(() => {
        return sought() !== null;
      });
      return () => {
        return _c$2() ? (() => {
          var _el$24 = _tmpl$78();
          var _el$25 = _el$24.firstChild;
          var _el$26 = _el$25.nextSibling;
          _el$25.addEventListener("keydown", findKeys);
          _el$25.addEventListener("input", (e) => seek(e.currentTarget.value));
          insert(_el$26, found2);
          effect2(() => sought() ?? "", (_v$) => {
            _el$25.value = _v$ ?? "";
          });
          return _el$24;
        })() : void 0;
      };
    })(), _el$12);
    insert(_el$9, (() => {
      var _c$3 = memo(() => {
        return !!runs();
      });
      return () => {
        return _c$3() ? createComponent(Button, {
          icon: "find",
          tip: `Find (${MAC2 ? "⌘F" : "Ctrl+Shift+F"})`,
          press: openFind2
        }) : void 0;
      };
    })(), _el$13);
    insert(_el$9, (() => {
      var _c$4 = memo(() => {
        return !!(runs() && says3().push);
      });
      return () => {
        return _c$4() ? createComponent(Button, {
          icon: "push",
          tip: "Push commits",
          press: () => post({
            type: "term_push",
            turn: its
          })
        }) : void 0;
      };
    })(), _el$14);
    insert(_el$9, (() => {
      var _c$5 = memo(() => {
        return !!says3().own;
      });
      return () => {
        return _c$5() ? createComponent(Button, {
          icon: "out",
          tip: "Own terminal, outside Sietch",
          press: () => post({ type: "term_own" })
        }) : void 0;
      };
    })(), _el$15);
    insert(_el$9, createComponent(Button, {
      icon: "hide",
      tip: "Hide",
      cls: "tm-hide",
      press: hideTerminal
    }), _el$16);
    insert(_el$9, createComponent(Button, {
      icon: "close",
      get tip() {
        return runs() ? "End shell" : "Close";
      },
      press: () => void end()
    }), _el$17);
    _el$18.addEventListener("pointerup", (e) => {
      if (e.pointerType === "touch" && !onCopy(e)) screen?.over(e.clientY, true);
    });
    _el$18.addEventListener("pointerleave", (e) => {
      if (e.pointerType !== "touch") screen?.over(null);
    });
    _el$18.addEventListener("pointermove", moved5);
    ref(() => {
      return (el) => {
        box3 = el;
      };
    }, _el$19);
    insert(_el$18, (() => {
      var _c$6 = memo(() => {
        return !!mark();
      });
      return () => {
        return _c$6() ? [(() => {
          var _el$27 = _tmpl$87();
          effect2(() => {
            return {
              e: mark().top + "px",
              t: mark().height + "px"
            };
          }, ({ e, t }, _p$) => {
            e !== _p$?.e && setStyleProperty(_el$27, "top", e);
            t !== _p$?.t && setStyleProperty(_el$27, "height", t);
          });
          return _el$27;
        })(), memo(() => {
          return memo(() => {
            return !!mark().copies;
          })() ? (() => {
            var _el$28 = _tmpl$97();
            insert(_el$28, createComponent(Button, {
              get icon() {
                return copied() ? "done" : "copy";
              },
              get tip() {
                return copied() ? "Copied" : "Copy output";
              },
              press: () => {
                screen?.copy();
                screen?.focus();
              }
            }));
            effect2(() => mark().top + "px", (_v$) => {
              setStyleProperty(_el$28, "top", _v$);
            });
            return _el$28;
          })() : void 0;
        })] : void 0;
      };
    })(), _el$20);
    insert(_el$18, (() => {
      var _c$7 = memo(() => {
        return !!list3();
      });
      return () => {
        return _c$7() ? createComponent(Next, { get its() {
          return list3();
        } }) : void 0;
      };
    })(), _el$21);
    insert(_el$18, createComponent(Show, {
      get when() {
        return says3().why;
      },
      children: (why3) => (() => {
        var _el$29 = _tmpl$106();
        var _el$30 = _el$29.firstChild;
        insert(_el$30, why3);
        insert(_el$29, createComponent(Button, {
          icon: "again",
          tip: "New shell",
          press: () => void open2().then(focusTerminal)
        }), null);
        return _el$29;
      })()
    }), _el$22);
    insert(_el$18, createComponent(Show, {
      get when() {
        return says3().note;
      },
      children: (note2) => (() => {
        var _el$31 = _tmpl$116();
        insert(_el$31, note2);
        return _el$31;
      })()
    }), _el$23);
    effect2(() => !!shown3(), (_v$, _$p) => {
      _v$ !== _$p && _el$8.classList.toggle("on", _v$);
    });
    return _el$8;
  };
  function mountTerminal() {
    hear("term", (m) => {
      if (m.on !== true) {
        ended2(typeof m.why === "string" ? m.why : "");
        return;
      }
      say({
        folder: typeof m.folder === "string" ? m.folder : "",
        own: m.own === true,
        push: m.push === true,
        why: ""
      });
      if (!runs() && !shown3() && sessionStorage.getItem(SHOWN) === "1") turn2(true);
      its = typeof m.turn === "number" ? m.turn : 0;
      started(typeof m.text === "string" ? m.text : "", typeof m.n === "number" ? m.n : 0);
      flush();
      if (early) {
        const text3 = early;
        early = "";
        type(text3);
      }
    });
    hear("term_out", (m) => {
      const n3 = typeof m.n === "number" ? m.n : 0;
      if (screen && typeof m.text === "string") screen.write(m.text, () => drawn2(n3));
      else drawn2(n3);
    });
    hear("term_rows", (m) => {
      if (typeof m.line === "string" && Array.isArray(m.rows)) screen?.next(m.line, m.rows.filter(isRow));
    });
    hear("term_note", (m) => {
      if (typeof m.text === "string") say({ note: m.text });
    });
    hear("term_push", (m) => {
      const answer = (yes) => post({
        type: "term_push",
        turn: its,
        yes: yes ? m.id : ""
      });
      if (asking || typeof m.text !== "string") {
        answer(false);
        return;
      }
      asking = true;
      void confirm(m.text, "Push", "tick", m.calm === true).then((yes) => {
        asking = false;
        answer(yes);
        focusTerminal();
      });
    });
    hear("term_gh", (m) => {
      if (asking || !isGhCard(m)) {
        post({
          type: "term_push",
          turn: its,
          yes: ""
        });
        return;
      }
      asking = true;
      void show((done) => createComponent(GhBox, {
        o: m,
        done
      })).then((yes) => {
        asking = false;
        post({
          type: "term_push",
          turn: its,
          yes: yes ? m.id : ""
        });
        focusTerminal();
      });
    });
    hear("term_runs", (m) => {
      if (asking || typeof m.text !== "string") return;
      asking = true;
      void confirm(`${m.text} End the shell with it?`, "End it", "trash").then((yes) => {
        asking = false;
        if (yes) post({
          type: "term_close",
          turn: its,
          sure: true
        });
        else focusTerminal();
      });
    });
  }

  // src/app/Builder.tsx
  var _tmpl$60 = /* @__PURE__ */ template(`<span class=ch-ramp><i></i><!>`);
  var _tmpl$220 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$315 = /* @__PURE__ */ template(`<b>`);
  var _tmpl$413 = /* @__PURE__ */ template(`<span><button type=button class="cb-chip free"><b></b><span></span></button><span class="cb-chip held"><!><span></span><!><!><button type=button class=cb-off data-tip="Take off"></button></span><!><!>`);
  var _tmpl$510 = /* @__PURE__ */ template(`<small>color`);
  var _tmpl$610 = /* @__PURE__ */ template(`<small>mean`);
  var _tmpl$79 = /* @__PURE__ */ template(`<button type=button class=cb-per aria-haspopup=menu>`);
  var _tmpl$88 = /* @__PURE__ */ template(`<button type=button class="ch-nav cb-sort">`);
  var _tmpl$98 = /* @__PURE__ */ template(`<span class=cb-pop role=menu>`);
  var _tmpl$107 = /* @__PURE__ */ template(`<button type=button role=menuitemradio>`);
  var _tmpl$117 = /* @__PURE__ */ template(`<span class=cb-word>`);
  var _tmpl$125 = /* @__PURE__ */ template(`<div class=cb tabindex=-1 role=region aria-label="Chart Builder"><aside class=cb-side><p class=cb-kname role=status></p><span class="fv-turn cb-kinds"role=group aria-label="Chart type"></span><label class=cb-find><input type=text spellcheck=false autocomplete=off aria-label="Find a column"></label><div class=cb-list role=group aria-label=Columns><!><!><!></div></aside><section class=ch aria-label=Chart><div class=ch-top><div><h2 aria-live=polite></h2><p></p></div><span class=cb-wait role=status></span><button type=button class="fv-btn cb-undo"data-tip="Undo (Ctrl+Z)"aria-label=Undo></button><button type=button class="fv-btn ch-dots"aria-label="Single readings"></button><button type=button class="fv-btn ch-pen"data-tip="Back to the chat (Esc)"aria-label="Back to the chat"aria-pressed=true></button></div><div class=ch-legend><div class=cb-lead><!><!></div><em></em><!></div><div class=cb-stage><div class=cb-zones><div class=cb-start><p>Click a column, or drag it onto a place</p><div></div></div></div><!><!></div><p class=cb-line role=status>`);
  var _tmpl$135 = /* @__PURE__ */ template(`<button type=button class=fv-btn>`);
  var _tmpl$144 = /* @__PURE__ */ template(`<button type=button class=cb-col><span></span><em></em><i class=cb-keys aria-hidden=true><!><!>`);
  var _tmpl$153 = /* @__PURE__ */ template(`<kbd>`);
  var _tmpl$163 = /* @__PURE__ */ template(`<kbd data-place=filter>`);
  var _tmpl$173 = /* @__PURE__ */ template(`<p class=cb-none>`);
  var _tmpl$183 = /* @__PURE__ */ template(`<p class=cb-none> more, type to find them`);
  var _tmpl$193 = /* @__PURE__ */ template(`<span><i>`);
  var _tmpl$203 = /* @__PURE__ */ template(`<button type=button>`);
  var _tmpl$2110 = /* @__PURE__ */ template(`<svg aria-hidden=true><path>`);
  var _tmpl$223 = /* @__PURE__ */ template(`<span class=cb-say>`);
  var _tmpl$232 = /* @__PURE__ */ template(`<button type=button class=cb-idea><span>`);
  var Ramp = (p) => createComponent(Show, {
    get when() {
      return p.of;
    },
    children: (k) => (() => {
      var _el$ = _tmpl$60();
      var _el$2 = _el$.firstChild;
      var _el$3 = _el$2.nextSibling;
      insert(_el$, () => {
        return k().low;
      }, _el$2);
      insert(_el$, () => {
        return k().high;
      }, _el$3);
      effect2(() => readShallow(k().two ? "two" : ""), (_v$, _$p) => {
        className(_el$2, _v$, _$p);
      });
      return _el$;
    })()
  });
  var drafts = /* @__PURE__ */ new Map();
  var forgetDrafts = () => {
    drafts = /* @__PURE__ */ new Map();
  };
  var forgetDraft = (key4, good) => {
    const d = drafts.get(key4);
    if (d && (good || same(d.s, d.start))) drafts.delete(key4);
  };
  var hasDraft = (key4) => drafts.has(key4);
  var aside = () => void 0;
  for (const type3 of ["restored", "cleared"]) hear(type3, () => aside());
  var ROWS = 200;
  var SLOW = 300;
  var FLY = 220;
  var LOOK = 150;
  var GONE = 90;
  var EDGE = 10;
  var EASE = "cubic-bezier(.2,.7,.2,1)";
  var asked2 = (s) => JSON.stringify([
    s.at,
    s.kind,
    s.per,
    s.by,
    s.sort,
    s.fit,
    s.where,
    s.course
  ]);
  function Say(p) {
    let e, was;
    createEffect2(() => p.text, (now6) => {
      if (was !== void 0 && was !== now6 && !calm2()) e?.animate([{ opacity: 0.15 }, { opacity: 1 }], {
        duration: 180,
        easing: "ease-out"
      });
      was = now6;
    });
    var _el$4 = _tmpl$220();
    ref(() => {
      return (el) => {
        e = el;
      };
    }, _el$4);
    insert(_el$4, () => {
      return p.text;
    });
    return _el$4;
  }
  function Builder(p) {
    const { id, chart: chart2, its: its3, leave: leave3 } = untrack(() => ({
      id: p.id,
      chart: p.chart,
      its: p.its,
      leave: p.leave
    })), name = chart2.path.split("/").pop() ?? chart2.path;
    const start2 = stateOf(chart2, its3), kept5 = drafts.get(id) ?? {
      s: start2,
      past: [],
      start: start2,
      now: its3,
      of: asked2(start2),
      seen: /* @__PURE__ */ new Map()
    };
    drafts.set(id, kept5);
    const [s, setS] = createSignal2(kept5.s), [now6, setNow4] = createSignal2(kept5.now), [file, setFile] = createSignal2(kept5.file), [past2, setPast2] = createSignal2(kept5.past);
    const [aimed, setAimed] = createSignal2(null), [sought2, setSought2] = createSignal2(""), [line, setLine] = createSignal2(""), [lost2, setLost2] = createSignal2(""), [slow, setSlow] = createSignal2(false), [menu, setMenu] = createSignal2(null);
    const [over6, setOver2] = createSignal2(null), [row, setRow] = createSignal2(""), [flying, setFlying] = createSignal2([]), [spot, setSpot] = createSignal2({
      x: 0,
      y: 0
    }), [size3, setSize3] = createSignal2({
      w: 0,
      h: 0,
      up: 0
    });
    const [carried, setCarried] = createSignal2(null), [onto2, setOnto] = createSignal2(null), [trial, setTrial] = createSignal2(null), [sifting, setSifting] = createSignal2(false);
    let root5, stage, turn5 = 0, lineTimer = 0, slowTimer = 0, leaving = false, counting = false, owed2 = false, trying = null, tryTimer = 0, asking2 = null, drag, last3 = "", sliding = false, slideTo = null, heldOn = false;
    const flights = /* @__PURE__ */ new Map();
    const all3 = createMemo2(() => file()?.columns ?? []), look4 = createMemo2(() => trial()?.s ?? s()), answer = createMemo2(() => trial()?.its ?? now6()), bare = createMemo2(() => empty(look4()));
    const kinds = createMemo2(() => bare() ? file()?.kinds : answer().kinds), kind = createMemo2(() => bare() ? null : answer().kind ?? (answer().kinds ? null : look4().kind));
    const nameOf6 = (k) => k === "trend" && all3().find((c) => c.name === look4().at.x)?.kind !== "time" ? "Boxes" : KINDS[k];
    const says4 = (k) => {
      const no = kinds()?.[k];
      return no ? `${k === "trend" ? "Trend" : KINDS[k]}: ${no}` : nameOf6(k);
    };
    const called2 = createMemo2(() => {
      const o = over6(), k = kind();
      const mine2 = ORDER.find((one3) => one3 === k);
      return o ? says4(o) : mine2 ? nameOf6(mine2) : "Chart type";
    });
    const shown6 = createMemo2(() => bare() || answer().why ? {} : {
      ...answer(),
      dots: s().dots
    });
    const side2 = many2(shown6), face = createMemo2(() => (bare() ? void 0 : large(side2.its())) ?? answer()), chosen3 = createMemo2(() => now6().split);
    const turnedOver = createMemo2(() => !empty(s()) && (now6().kind ?? ((now6().split?.tiles[0] ?? now6()).heat ? "heatmap" : "")) === "heatmap"), leftOne = () => turnedOver() ? "group" : "y", wideOne = () => turnedOver() ? "y" : "group";
    const key4 = createMemo2(() => legend(shown6()));
    const steps = createMemo2(() => now6().steps ?? []);
    const hits = createMemo2(() => all3().flatMap((c) => {
      const on2 = found(c.name, sought2());
      return on2 ? [{
        c,
        on: on2
      }] : [];
    }));
    const tab3 = createMemo2(() => {
      const some3 = hits().slice(0, ROWS);
      return (some3.find((h) => h.c.name === row()) ?? some3[0])?.c.name;
    });
    const dots = createMemo2(() => answer().kind === "trend" && Boolean((answer().split?.tiles[0] ?? answer()).line?.dots));
    const title2 = createMemo2(() => bare() ? "New chart" : answer().why ?? face().title ?? (answer().kind === null ? "No chart fits these columns" : `Reading ${name}`));
    const about2 = createMemo2(() => bare() || answer().why || !answer().title ? file() ? `${name}, ${(file()?.rows ?? 0).toLocaleString("en")} rows${file()?.long ? ", one per reading" : ` and ${all3().length.toLocaleString("en")} columns`}` : lost2() : face().about ?? "");
    const cant = (c) => {
      const a = aimed();
      return a === "filter" ? !c.different || Boolean(c.of) : Boolean(a && c.no[a]);
    };
    const words3 = (q) => {
      const c = carried();
      return c ? says(s(), all3(), c, q) : {
        no: false,
        what: q,
        more: TAKES[q]
      };
    };
    const tell3 = (text3) => {
      clearTimeout(lineTimer);
      setLine(text3);
      if (text3) lineTimer = window.setTimeout(() => {
        setLine("");
        flush();
      }, 5e3);
    };
    const store = () => {
      Object.assign(kept5, {
        s: untrack(s),
        past: untrack(past2),
        now: untrack(now6),
        file: untrack(file)
      });
    };
    const wait2 = (on2) => {
      clearTimeout(slowTimer);
      if (on2) slowTimer = window.setTimeout(() => {
        setSlow(true);
        flush();
      }, SLOW);
      else setSlow(false);
    };
    function request(want2) {
      const key5 = asked2(want2);
      if (asking2?.key === key5) return asking2.got;
      const got2 = ask({
        type: "chart_build",
        path: chart2.path,
        at: want2.at,
        ...want2.kind && { kind: want2.kind },
        ...want2.per && { per: want2.per },
        ...want2.by && { by: want2.by },
        ...want2.sort && { sort: want2.sort },
        ...want2.fit && { fit: want2.fit },
        where: want2.where,
        course: want2.course
      });
      const mine2 = {
        key: key5,
        got: got2
      };
      asking2 = mine2;
      void got2.finally(() => {
        if (asking2 === mine2) asking2 = null;
      });
      return got2;
    }
    function keep3(want2, next2) {
      if (next2.why) return {
        ...next2,
        kinds: next2.kinds ?? untrack(now6).kinds
      };
      kept5.seen.set(asked2(want2), next2);
      for (const old2 of [...kept5.seen.keys()].slice(0, -20)) kept5.seen.delete(old2);
      return next2;
    }
    const seenThrough = (want2) => {
      setTrial((t) => t?.s === want2 ? null : t);
    };
    async function numbers3() {
      const mine2 = ++turn5, want2 = untrack(s), had = kept5.seen.get(asked2(want2)), begin2 = same(want2, start2) && !untrack(now6).kinds;
      counting = owed2 = false;
      if (empty(want2) || had) {
        wait2(false);
        seenThrough(want2);
        if (had) {
          setNow4(had);
          kept5.of = asked2(want2);
        }
        store();
        flush();
        return;
      }
      wait2(true);
      counting = true;
      const got2 = await request(want2);
      if (mine2 !== turn5 || got2.dropped) return;
      counting = owed2 = false;
      if (!trying) wait2(false);
      seenThrough(want2);
      setNow4(keep3(want2, begin2 && !got2.why && untrack(now6).title && !its3.long?.name ? {
        ...got2,
        ...untrack(now6)
      } : got2));
      kept5.of = asked2(want2);
      store();
      flush();
      if (leaving) back3();
    }
    function ghost2(c) {
      const e = document.createElement("div"), sign2 = (rowOf(c)?.parentElement ?? PLACES.map(chip).find((x) => x?.dataset.col === c))?.querySelector("svg")?.cloneNode(true);
      e.className = "cb-ghost";
      e.append(...sign2 ? [sign2] : [], c);
      document.body.append(e);
      return e;
    }
    function fly(c, from4, to, turnFrom, turnTo2, fade = false, e = ghost2(c)) {
      flights.get(c)?.();
      e.classList.add("flying");
      const a = e.animate([{
        transform: moved2(from4, turnFrom),
        opacity: 1
      }, {
        transform: moved2(to, turnTo2),
        opacity: fade ? 0 : 1
      }], {
        duration: FLY,
        easing: EASE,
        fill: "both"
      });
      const end2 = () => {
        if (flights.get(c) !== end2) return;
        flights.delete(c);
        a.cancel();
        e.remove();
        setFlying((x) => x.filter((n3) => n3 !== c));
        flush();
      };
      flights.set(c, end2);
      a.onfinish = end2;
      if (!fade) setFlying((x) => [...x, c]);
    }
    const rest = /* @__PURE__ */ new Map();
    function slide(smooth) {
      for (const q of PLACES) {
        const e = root5?.querySelector(`.cb-slot.${q}`);
        if (!e) continue;
        const old2 = rest.get(q), from4 = middle(e.getBoundingClientRect());
        for (const a of e.getAnimations()) a.cancel();
        const to = middle(e.getBoundingClientRect()), edge2 = !e.matches(".x, .left") ? e.offsetWidth / 2 : 0;
        rest.set(q, [to[0] - edge2, to[1]]);
        const x = (e.dataset.runs ? from4[0] - edge2 : old2?.[0] ?? to[0]) - to[0] + edge2, y = (old2?.[1] ?? to[1]) - to[1];
        if (!smooth || !old2 || calm2() || Math.abs(x) + Math.abs(y) < 1) continue;
        e.dataset.runs = "1";
        e.animate([{ translate: `${x}px ${y}px` }, { translate: "0 0" }], {
          duration: FLY,
          easing: EASE
        }).onfinish = () => {
          delete e.dataset.runs;
        };
      }
    }
    const lies = (e) => e?.closest(".cb-slot.left") ? -90 : 0;
    const chip = (q) => root5?.querySelector(`.cb-slot.${q} .held`) ?? null;
    const rowOf = (c) => [...root5?.querySelectorAll(".cb-col") ?? []].find((e) => e.dataset.col === c)?.querySelector("span") ?? null;
    const appear = () => {
      if (!calm2()) {
        for (const q of PLACES) if (!untrack(flying).includes(untrack(s).at[q] ?? "")) chip(q)?.animate([{ opacity: 0 }, { opacity: 1 }], {
          duration: 160,
          easing: "ease-out"
        });
      }
    };
    function commit(next2, back4 = false, by, part5 = "") {
      const was = untrack(s);
      if (same(next2, was)) return;
      for (const end2 of [...flights.values()]) end2();
      const spots2 = new Map(PLACES.flatMap((q) => {
        const c = was.at[q], e = chip(q);
        return c && e ? [[c, {
          q,
          r: e.getBoundingClientRect(),
          t: lies(e)
        }]] : [];
      }));
      const on2 = untrack(past2).at(-1), goes2 = !back4 && part5 && part5 === last3 && on2;
      if (goes2 && same(on2, next2)) {
        setPast2((x) => x.slice(0, -1));
        part5 = "";
      } else if (!back4 && !goes2) setPast2((x) => [...x, was]);
      last3 = part5;
      const had = kept5.seen.get(asked2(next2));
      if (had) {
        setNow4(had);
        kept5.of = asked2(next2);
      }
      leaving = false;
      setS(next2);
      setAimed(null);
      setMenu(null);
      setTrial((t) => (by || heldOn) && t && !had ? {
        s: next2,
        its: t.its
      } : null);
      setCarried(null);
      tell3("");
      flush();
      if (calm2()) by?.e.remove();
      else {
        const turned4 = (q) => lies(chip(q));
        for (const q of PLACES) {
          const c = next2.at[q], old2 = c === void 0 ? void 0 : spots2.get(c), to = chip(q)?.getBoundingClientRect(), from4 = old2?.r ?? (c === void 0 ? void 0 : rowOf(c)?.getBoundingClientRect());
          if (by && c === by.name) {
            if (to) fly(c, by.at, middle(to), by.tilt, turned4(q), false, by.e);
            else by.e.remove();
          } else if (c !== void 0 && old2?.q !== q && to && from4) fly(c, middle(from4), middle(to), old2?.t ?? 0, turned4(q));
        }
        for (const [c, { r, t }] of spots2) {
          const to = held2(next2, c) ? void 0 : rowOf(c)?.getBoundingClientRect();
          if (to) fly(c, middle(r), middle(to), t, 0, true);
        }
        flush();
      }
      store();
      if (asked2(next2) !== asked2(was)) void numbers3();
    }
    function inPlace(next2) {
      const old2 = untrack(now6).split?.tiles.map((t) => t.name), { split: split3 } = next2, at6 = (name2) => {
        const i = old2?.indexOf(name2) ?? -1;
        return i < 0 ? Infinity : i;
      };
      return split3 && old2 ? {
        ...next2,
        split: {
          ...split3,
          tiles: [...split3.tiles].sort((a, b) => at6(a.name) === at6(b.name) ? 0 : at6(a.name) - at6(b.name))
        }
      } : next2;
    }
    async function follow() {
      if (sliding) return;
      sliding = true;
      for (let want2 = slideTo; want2; want2 = slideTo === want2 ? null : slideTo) {
        const had = kept5.seen.get(asked2(want2)), got2 = had ?? await request(want2);
        if (got2.dropped) continue;
        const its4 = had ?? keep3(want2, got2);
        if (slideTo) {
          setTrial({
            s: want2,
            its: inPlace(its4)
          });
          flush();
        }
      }
      sliding = false;
    }
    const sift = filters2({
      path: chart2.path,
      where: () => look4().where,
      columns: all3,
      group: () => look4().at.group,
      take: () => PLACES.map((q) => look4().at[q]).find((name2) => all3().some((c) => c.of === "one" && c.name === name2)),
      aimed: () => aimed() === "filter",
      hot: () => sifting() ? carried()?.name ?? null : null,
      aim: () => aim("filter"),
      change: (where2, part5) => {
        heldOn = Boolean(slideTo);
        slideTo = null;
        leaving = false;
        if (same({
          ...untrack(s),
          where: where2
        }, untrack(s))) setTrial(null);
        else commit({
          ...untrack(s),
          where: where2
        }, false, void 0, part5);
        heldOn = false;
      },
      look: (where2) => {
        slideTo = where2 && {
          ...untrack(s),
          where: where2
        };
        if (slideTo) {
          owed2 ||= counting;
          counting = false;
        }
        if (slideTo) void follow();
        else {
          setTrial(null);
          if (owed2) void numbers3();
        }
      }
    });
    function source(on2) {
      if (on2.closest(".cb-off, .cb-per, kbd")) return void 0;
      const e = on2.closest(".cb-col, .cb-chip.held"), name2 = e?.dataset.col, isChip = e?.matches(".held") ?? false;
      if (!e || !name2 || !untrack(all3).some((c) => c.name === name2)) return void 0;
      return {
        name: name2,
        from: isChip ? e : rowOf(name2) ?? e,
        chip: isChip,
        turn: isChip ? lies(e) : 0
      };
    }
    function begin(name2) {
      for (const end2 of [...flights.values()]) end2();
      leaving = false;
      setAimed(null);
      setMenu(null);
      setOver2(null);
      tell3("");
      setCarried(untrack(all3).find((c) => c.name === name2) ?? null);
      flush();
    }
    const under2 = (x, y) => [
      untrack(leftOne),
      "x",
      "split",
      untrack(wideOne)
    ].find((q) => {
      const r = root5?.querySelector(`.cb-zone.${q}`)?.getBoundingClientRect();
      return r && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
    });
    function hover(x, y) {
      const r = sift.place()?.getBoundingClientRect(), on2 = Boolean(r && x >= r.left && x <= r.right && y >= r.top - EDGE && y <= r.bottom + EDGE);
      if (on2 !== untrack(sifting)) {
        setSifting(on2);
        flush();
      }
      const c = untrack(carried), st = untrack(s), at6 = on2 ? void 0 : under2(x, y), q = c && at6 ? route(st, c, at6, untrack(all3)) : null;
      if (!c || q === untrack(onto2)) return;
      const want2 = q && !c.no[q] && st.at[q] !== c.name ? put2(st, untrack(all3), c.name, q) : null;
      clearTimeout(tryTimer);
      trying = want2;
      if (!counting) wait2(false);
      setOnto(q);
      flush();
      tryTimer = window.setTimeout(() => void preview(want2), want2 ? LOOK : GONE);
    }
    async function preview(want2) {
      const show5 = (to) => {
        setTrial(to);
        flush();
      }, had = want2 && kept5.seen.get(asked2(want2));
      if (!want2 || had) {
        show5(want2 && had ? {
          s: want2,
          its: had
        } : null);
        if (owed2 && !want2) void numbers3();
        return;
      }
      owed2 ||= counting;
      counting = false;
      wait2(true);
      tryTimer = window.setTimeout(() => show5(null), SLOW);
      const got2 = await request(want2);
      if (got2.dropped) return;
      const its4 = keep3(want2, got2);
      if (trying !== want2) return;
      clearTimeout(tryTimer);
      wait2(false);
      show5({
        s: want2,
        its: its4
      });
    }
    function letGo(c, drop4) {
      const q = untrack(onto2), st = untrack(s), filter = drop4 && untrack(sifting), at6 = sift.place()?.getBoundingClientRect(), no = q ? untrack(carried)?.no[q] : void 0;
      clearTimeout(tryTimer);
      trying = null;
      if (!counting) wait2(false);
      setOnto(null);
      setSifting(false);
      if (drop4 && q && !no && st.at[q] !== c.name) {
        commit(put2(st, untrack(all3), c.name, q), false, c);
        appear();
        return;
      }
      setTrial(null);
      setCarried(null);
      flush();
      if (calm2()) c.e.remove();
      else if (filter && at6) fly(c.name, c.at, middle(at6), c.tilt, 0, true, c.e);
      else fly(c.name, c.at, c.home, c.tilt, c.turn, !c.chip, c.e);
      flush();
      appear();
      if (filter) place2(untrack(all3).find((x) => x.name === c.name), "filter");
      if (drop4 && no) {
        tell3(`${c.name}: ${no}`);
        flush();
      }
      if (owed2) void numbers3();
    }
    const undo = () => {
      const last4 = untrack(past2).at(-1);
      if (!last4) return;
      setPast2((x) => x.slice(0, -1));
      commit(last4, true);
    };
    const takeOff = (q) => {
      const c = untrack(s).at[q];
      commit(off(untrack(s), q, untrack(all3)));
      setRow(c ?? "");
      flush();
      (rowOf(c ?? "")?.closest("button") ?? root5)?.focus();
    };
    function place2(c, to) {
      const st = untrack(s), at6 = held2(st, c.name), want2 = to ?? untrack(aimed);
      if (want2 === "filter") {
        setAimed(null);
        tell3(c.of ? `${c.name}: filter by another column` : c.different ? "" : `${c.name}: it is empty`);
        if (c.different && !c.of) sift.open(c.name);
        flush();
        return;
      }
      const q = want2 ?? (at6 ? void 0 : first2(st, c, untrack(all3)));
      if (!q && at6) {
        if (!calm2()) chip(at6)?.animate([
          { scale: 1 },
          { scale: 1.07 },
          { scale: 1 }
        ], { duration: 240 });
        return;
      }
      const no = q ? c.no[q] : c.no.x ?? c.no.group ?? c.no.y ?? "fits no place";
      if (!q || no) tell3(`${c.name}: ${no}`);
      else if (at6 === q) {
        setAimed(null);
        tell3("");
      } else commit(put2(st, untrack(all3), c.name, q));
      flush();
    }
    const aim = (q) => {
      const on2 = untrack(aimed) !== q;
      setAimed(on2 ? q : null);
      tell3(on2 ? q === "filter" ? "Now choose a column to filter by" : `Now choose a column for ${q}` : "");
      flush();
      if (on2) root5?.querySelector(".cb-find input")?.focus();
    };
    function pickKind(k) {
      const no = untrack(kinds)?.[k];
      if (no) tell3(says4(k));
      else if (k !== untrack(kind) && !untrack(bare)) commit({
        ...untrack(s),
        kind: k
      });
      flush();
    }
    const closeMenu = () => {
      const q = untrack(menu);
      setMenu(null);
      flush();
      root5?.querySelector(`.cb-slot.${q} .cb-per`)?.focus();
    };
    function openMenu(q) {
      setMenu(untrack(menu) === q ? null : q);
      flush();
      root5?.querySelector('.cb-pop [aria-checked="true"]')?.focus();
    }
    function back3() {
      const made = untrack(now6), st = untrack(s);
      if (!leaving && !same(st, kept5.start) && !empty(st) && kept5.of !== asked2(st)) {
        leaving = true;
        return;
      }
      drafts.delete(id);
      if (same(st, kept5.start) || empty(st) || kept5.of !== asked2(st) || !made.what || !made.title) {
        leave3();
        return;
      }
      leave3({
        chart: {
          path: chart2.path,
          what: made.what,
          head: made.title,
          made: true,
          ...made.long && { long: made.long },
          ...made.what.chart === "compare" ? { step: made.per ?? "" } : {}
        },
        its: {
          ...made,
          dots: st.dots
        }
      });
    }
    function keys2(e) {
      const at6 = e.target instanceof HTMLElement ? e.target : document.body, mine2 = root5?.contains(at6) ?? false;
      if (!root5 || e.isComposing || inTerminal() || document.body.classList.contains("set-open") || !(mine2 || at6 === document.body || at6.closest("#fileView") && e.key === "Escape")) return;
      if (drag?.on()) {
        if (e.key === "Escape" || (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") drag.cancel();
        else if (e.ctrlKey || e.metaKey || e.altKey || /^F\d/.test(e.key)) return;
        e.preventDefault();
        e.stopImmediatePropagation();
        return;
      }
      if (e.key === "Escape" && sift.letGo()) {
        e.preventDefault();
        e.stopImmediatePropagation();
        return;
      }
      const typed5 = at6 instanceof HTMLInputElement ? at6.value : "", sifted = at6.closest(".cb-filters, .cb-fchips");
      if (e.key === "Escape") {
        if (untrack(menu)) closeMenu();
        else if (untrack(aimed)) {
          setAimed(null);
          tell3("");
        } else if (sifted && at6 instanceof HTMLInputElement) root5.focus({ preventScroll: true });
        else if (typed5 && !sifted) setSought2("");
        else if (!side2.all()) back3();
      } else if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "z" && !typed5) undo();
      else if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && !e.ctrlKey && !e.metaKey && !e.altKey && !at6.closest("input, .cb-filters, .cb-pop, [role=slider]") && side2.go(e.key === "ArrowRight" ? 1 : -1)) {
      } else return;
      flush();
      e.preventDefault();
      e.stopImmediatePropagation();
    }
    const step2 = (e, of, by) => {
      const rows2 = [...root5?.querySelectorAll(of) ?? []];
      e.preventDefault();
      rows2[rows2.findIndex((x) => x === document.activeElement) + by]?.focus();
    };
    function rowKey(e, c) {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const to = {
        y: "y",
        x: "x",
        g: "group",
        s: "split",
        f: "filter"
      }[e.key.toLowerCase()], at6 = held2(untrack(s), c.name);
      if (e.key === "ArrowDown" || e.key === "ArrowUp") step2(e, ".cb-col", e.key === "ArrowDown" ? 1 : -1);
      else if (to) {
        e.preventDefault();
        place2(c, to);
      } else if ((e.key === "Delete" || e.key === "Backspace") && at6) {
        e.preventDefault();
        takeOff(at6);
      }
    }
    function findKey(e) {
      const only = untrack(hits);
      if (e.key === "ArrowDown") step2(e, ".cb-col", 1);
      else if (e.key === "Enter" && only.length === 1 && only[0]) place2(only[0].c);
    }
    const asks = (on2) => queueMicrotask(() => {
      const sign2 = {
        notice: "chart-asks",
        text: "mentat is waiting for your answer"
      };
      notice(on2 && root5?.isConnected ? {
        ...sign2,
        act: {
          label: "Back to the chat",
          icon: "back",
          press: back3
        }
      } : {
        ...sign2,
        gone: true
      });
    });
    createEffect2(waiting2, asks);
    onSettled(() => {
      document.body.classList.add("cb-on");
      window.addEventListener("keydown", keys2, true);
      if (root5) drag = carrier({
        root: root5,
        source,
        ghost: ghost2,
        begin,
        over: hover,
        end: letGo
      });
      const fit3 = new ResizeObserver(() => {
        if (stage) {
          setSize3({
            w: stage.clientWidth,
            h: stage.clientHeight,
            up: stage.offsetTop - (root5?.querySelector(".ch-legend")?.offsetTop ?? 0)
          });
          flush();
          slide(false);
        }
      });
      if (stage) fit3.observe(stage);
      root5?.focus({ preventScroll: true });
      if (!untrack(file)) void ask({
        type: "chart_file",
        path: chart2.path
      }).then((got2) => {
        if (got2.why) setLost2(got2.why);
        else setFile(got2);
        store();
        flush();
      });
      if (!empty(untrack(s)) && !untrack(now6).kinds || kept5.of !== asked2(untrack(s))) void numbers3();
      aside = () => {
        store();
        leave3();
      };
      return () => {
        aside = () => void 0;
        asks(false);
        drag?.stop();
        trying = null;
        clearTimeout(tryTimer);
        turn5++;
        clearTimeout(lineTimer);
        clearTimeout(slowTimer);
        fit3.disconnect();
        for (const end2 of [...flights.values()]) end2();
        window.removeEventListener("keydown", keys2, true);
        document.body.classList.remove("cb-on");
      };
    });
    const areas = createMemo2(() => {
      const { w: inner, h, up: up2 } = size3(), w = inner + 2 * EDGE, yw = Math.min(240, w * 0.2), xh = Math.min(120, h * 0.2), gap2 = 8, sw = Math.min(190, inner * 0.18), R = 12, right = w - sw - gap2, foot = h - xh - gap2 + up2, a = up2 - 4, b = yw + gap2;
      return {
        w,
        yw,
        xh,
        sw,
        gap: gap2,
        up: up2,
        high: foot,
        d: `M${R} 1H${right - R - 1}a${R} ${R} 0 0 1 ${R} ${R}V${foot - R - 1}a${R} ${R} 0 0 1 -${R} ${R}H${b + R}a${R} ${R} 0 0 1 -${R} -${R}V${a + R}a${R} ${R} 0 0 0 -${R} -${R}H${R}a${R} ${R} 0 0 1 -${R - 1} -${R}V${R + 1}a${R} ${R} 0 0 1 ${R - 1} -${R}z`
      };
    });
    const box6 = (q) => {
      const a = areas();
      return q === "split" ? {
        right: -EDGE + "px",
        top: -a.up + "px",
        width: a.sw + "px",
        height: a.high + "px"
      } : q === leftOne() ? {
        left: -EDGE + "px",
        top: 0,
        width: a.yw + "px",
        height: a.high - a.up + "px"
      } : q === "x" ? {
        left: -EDGE + "px",
        bottom: 0,
        width: a.w + "px",
        height: a.xh + "px"
      } : {
        left: -EDGE + "px",
        top: -a.up + "px",
        width: a.w - a.sw - a.gap + "px",
        height: a.high + "px"
      };
    };
    const Words2 = (q) => [
      memo(() => {
        return memo(() => {
          return !!words3(q.of).no;
        })() ? createComponent(FileIcon, { name: "no" }) : void 0;
      }),
      (() => {
        var _el$5 = _tmpl$315();
        insert(_el$5, () => {
          return words3(q.of).what;
        });
        return _el$5;
      })(),
      memo(() => {
        return memo(() => {
          return !!words3(q.of).more;
        })() ? (() => {
          var _el$6 = _tmpl$220();
          insert(_el$6, () => {
            return words3(q.of).more;
          });
          return _el$6;
        })() : void 0;
      })
    ];
    const Slot = (q) => {
      const at6 = untrack(() => q.of), last4 = createMemo2((was) => s().at[at6] ?? was ?? ""), col = createMemo2(() => all3().find((c) => c.name === last4()));
      const grains = createMemo2(() => at6 === "x" ? steps() : at6 === "split" ? chosen3()?.units ?? [] : []), grain = () => (at6 === "x" ? now6().per : chosen3()?.by) ?? "", each = at6 === "x" ? "One point" : "One chart";
      var _el$7 = _tmpl$413();
      var _el$8 = _el$7.firstChild;
      var _el$9 = _el$8.firstChild;
      var _el$10 = _el$9.nextSibling;
      var _el$11 = _el$8.nextSibling;
      var _el$12 = _el$11.firstChild;
      var _el$13 = _el$12.nextSibling;
      var _el$14 = _el$13.nextSibling;
      var _el$15 = _el$14.nextSibling;
      var _el$16 = _el$15.nextSibling;
      var _el$17 = _el$11.nextSibling;
      var _el$18 = _el$17.nextSibling;
      _el$8.addEventListener("click", () => aim(at6));
      setAttribute(_el$8, "aria-label", `Choose a column for ${at6}`);
      insert(_el$9, () => {
        return at6 === "y" && !q.left ? "color" : at6;
      });
      insert(_el$10, () => {
        return TAKES[at6];
      });
      insert(_el$11, createComponent(FileIcon, { get name() {
        return col()?.kind ?? "words";
      } }), _el$12);
      insert(_el$11, (() => {
        var _c$ = memo(() => {
          return !!(at6 === "y" && !q.left);
        });
        return () => {
          return _c$() ? _tmpl$510() : void 0;
        };
      })(), _el$13);
      insert(_el$13, last4);
      insert(_el$11, (() => {
        var _c$2 = memo(() => {
          return !!(at6 === "y" && !q.left);
        });
        return () => {
          return _c$2() ? _tmpl$610() : void 0;
        };
      })(), _el$14);
      insert(_el$11, (() => {
        var _c$3 = memo(() => {
          return grains().length > 1;
        });
        return () => {
          return _c$3() ? (() => {
            var _el$21 = _tmpl$79();
            _el$21.addEventListener("click", () => openMenu(at6));
            insert(_el$21, grain);
            effect2(() => {
              return {
                e: menu() === at6 ? "true" : "false",
                t: `${each} per ${grain()}`
              };
            }, ({ e, t }, _p$) => {
              e !== _p$?.e && setAttribute(_el$21, "aria-expanded", e);
              t !== _p$?.t && setAttribute(_el$21, "aria-label", t);
            });
            return _el$21;
          })() : void 0;
        };
      })(), _el$15);
      insert(_el$11, at6 === "split" ? createComponent(side2.Bar, { get children() {
        return memo(() => {
          return memo(() => {
            return !!(chosen3() && !chosen3()?.sort.own);
          })() ? (() => {
            var _el$22 = _tmpl$88();
            _el$22.addEventListener("click", () => {
              const sort = chosen3()?.sort;
              if (sort?.can) {
                commit({
                  ...untrack(s),
                  sort: sort.on ? "own" : ""
                });
                side2.first();
              }
            });
            insert(_el$22, createComponent(FileIcon, { name: "sort" }));
            effect2(() => {
              return {
                e: chosen3()?.sort.says,
                t: chosen3()?.sort.says ?? "",
                a: chosen3()?.sort.can ? "false" : "true",
                o: chosen3()?.sort.on ? "true" : "false"
              };
            }, ({ e, t, a, o }, _p$) => {
              e !== _p$?.e && setAttribute(_el$22, "data-tip", e);
              t !== _p$?.t && setAttribute(_el$22, "aria-label", t);
              a !== _p$?.a && setAttribute(_el$22, "aria-disabled", a);
              o !== _p$?.o && setAttribute(_el$22, "aria-pressed", o);
            });
            return _el$22;
          })() : void 0;
        });
      } }) : void 0, _el$16);
      _el$16.addEventListener("click", () => takeOff(at6));
      insert(_el$16, createComponent(FileIcon, { name: "close" }));
      insert(_el$7, (() => {
        var _c$4 = memo(() => {
          return menu() === at6;
        });
        return () => {
          return _c$4() ? (() => {
            var _el$23 = _tmpl$98();
            setAttribute(_el$23, "aria-label", `${each} per`);
            insert(_el$23, createComponent(For, {
              get each() {
                return grains();
              },
              children: (one3) => (() => {
                var _el$24 = _tmpl$107();
                _el$24.addEventListener("keydown", (e) => {
                  if (e.key === "ArrowRight" || e.key === "ArrowDown") step2(e, ".cb-pop button", 1);
                  else if (e.key === "ArrowLeft" || e.key === "ArrowUp") step2(e, ".cb-pop button", -1);
                });
                _el$24.addEventListener("click", () => {
                  closeMenu();
                  commit({
                    ...untrack(s),
                    [at6 === "x" ? "per" : "by"]: one3
                  });
                });
                insert(_el$24, one3);
                effect2(() => one3 === grain() ? "true" : "false", (_v$, _$p) => {
                  _v$ !== _$p && setAttribute(_el$24, "aria-checked", _v$);
                });
                return _el$24;
              })()
            }));
            return _el$23;
          })() : void 0;
        };
      })(), _el$17);
      insert(_el$7, (() => {
        var _c$5 = memo(() => {
          return at6 === wideOne();
        });
        return () => {
          return _c$5() ? (() => {
            var _el$25 = _tmpl$117();
            insert(_el$25, createComponent(Words2, { of: at6 }));
            effect2(() => {
              return {
                e: !!words3(at6).no,
                t: !!(onto2() === at6)
              };
            }, ({ e, t }, _p$) => {
              e !== _p$?.e && _el$25.classList.toggle("no", e);
              t !== _p$?.t && _el$25.classList.toggle("hot", t);
            });
            return _el$25;
          })() : void 0;
        };
      })(), _el$18);
      effect2(() => {
        return {
          e: readShallow([
            "cb-slot",
            at6,
            { left: q.left }
          ]),
          t: readShallow(at6 === "x" ? { left: spot().x + "px" } : q.left ? { top: spot().y + "px" } : {}),
          a: !!(Boolean(s().at[at6]) || bare() || at6 === "y" && answer().split?.own === true),
          o: !!(aimed() === at6),
          i: last4(),
          n: !s().at[at6],
          s: !!flying().includes(last4()),
          h: `Take ${last4()} off ${at6}`
        };
      }, ({ e, t, a, o, i, n: n3, s: s2, h }, _p$) => {
        className(_el$7, e, _p$?.e);
        style(_el$7, t, _p$?.t);
        a !== _p$?.a && _el$8.classList.toggle("gone", a);
        o !== _p$?.o && _el$8.classList.toggle("aim", o);
        i !== _p$?.i && setAttribute(_el$11, "data-col", i);
        n3 !== _p$?.n && _el$11.classList.toggle("gone", n3);
        s2 !== _p$?.s && _el$11.classList.toggle("coming", s2);
        h !== _p$?.h && setAttribute(_el$16, "aria-label", h);
      });
      return _el$7;
    };
    var _el$26 = _tmpl$125();
    var _el$27 = _el$26.firstChild;
    var _el$28 = _el$27.firstChild;
    var _el$29 = _el$28.nextSibling;
    var _el$30 = _el$29.nextSibling;
    var _el$31 = _el$30.firstChild;
    var _el$32 = _el$30.nextSibling;
    var _el$33 = _el$32.firstChild;
    var _el$34 = _el$33.nextSibling;
    var _el$35 = _el$34.nextSibling;
    var _el$36 = _el$27.nextSibling;
    var _el$37 = _el$36.firstChild;
    var _el$38 = _el$37.firstChild;
    var _el$39 = _el$38.firstChild;
    var _el$40 = _el$39.nextSibling;
    var _el$41 = _el$38.nextSibling;
    var _el$42 = _el$41.nextSibling;
    var _el$43 = _el$42.nextSibling;
    var _el$44 = _el$43.nextSibling;
    var _el$45 = _el$37.nextSibling;
    var _el$46 = _el$45.firstChild;
    var _el$47 = _el$46.firstChild;
    var _el$48 = _el$47.nextSibling;
    var _el$49 = _el$46.nextSibling;
    var _el$50 = _el$49.nextSibling;
    var _el$51 = _el$45.nextSibling;
    var _el$52 = _el$51.firstChild;
    var _el$53 = _el$52.firstChild;
    var _el$54 = _el$53.firstChild;
    var _el$55 = _el$54.nextSibling;
    var _el$56 = _el$52.nextSibling;
    var _el$57 = _el$56.nextSibling;
    var _el$58 = _el$51.nextSibling;
    _el$26.addEventListener("pointerdown", (e) => {
      if (menu() && e.target instanceof Element && !e.target.closest(".cb-pop, .cb-per")) {
        setMenu(null);
        flush();
      }
    });
    ref(() => {
      return (el) => {
        root5 = el;
      };
    }, _el$26);
    insert(_el$28, called2);
    _el$29.addEventListener("focusout", () => {
      setOver2(null);
      flush();
    });
    _el$29.addEventListener("pointerleave", () => {
      setOver2(null);
      flush();
    });
    insert(_el$29, createComponent(For, {
      each: ORDER,
      children: (k) => (() => {
        var _el$59 = _tmpl$135();
        _el$59.addEventListener("click", () => pickKind(k));
        _el$59.addEventListener("focus", () => {
          setOver2(k);
          flush();
        });
        _el$59.addEventListener("pointerenter", () => {
          setOver2(k);
          flush();
        });
        setAttribute(_el$59, "data-kind", k);
        insert(_el$59, createComponent(FileIcon, { name: k }));
        effect2(() => {
          return {
            e: kind() === k ? "true" : "false",
            t: kinds()?.[k] ? "true" : "false",
            a: says4(k)
          };
        }, ({ e, t, a }, _p$) => {
          e !== _p$?.e && setAttribute(_el$59, "aria-pressed", e);
          t !== _p$?.t && setAttribute(_el$59, "aria-disabled", t);
          a !== _p$?.a && setAttribute(_el$59, "aria-label", a);
        });
        return _el$59;
      })()
    }));
    insert(_el$30, createComponent(FileIcon, { name: "find" }), _el$31);
    _el$31.addEventListener("keydown", findKey);
    _el$31.addEventListener("input", (e) => {
      setSought2(e.currentTarget.value);
      flush();
    });
    insert(_el$32, createComponent(For, {
      get each() {
        return hits().slice(0, ROWS);
      },
      keyed: (h) => h.c.name,
      children: (h) => {
        const c = untrack(() => h().c), at6 = createMemo2(() => held2(look4(), c.name));
        var _el$60 = _tmpl$144();
        var _el$61 = _el$60.firstChild;
        var _el$62 = _el$61.nextSibling;
        var _el$63 = _el$62.nextSibling;
        var _el$64 = _el$63.firstChild;
        var _el$65 = _el$64.nextSibling;
        _el$60.addEventListener("click", (e) => {
          const q = e.target instanceof Element ? e.target.closest("kbd")?.dataset.place : void 0, to = q === "filter" ? q : PLACES.find((x) => x === q);
          if (to && to !== "filter" && at6() === to) takeOff(to);
          else place2(c, to);
        });
        _el$60.addEventListener("keydown", (e) => rowKey(e, c));
        _el$60.addEventListener("focus", () => {
          setRow(c.name);
          flush();
        });
        insert(_el$60, createComponent(FileIcon, { get name() {
          return c.kind;
        } }), _el$61);
        insert(_el$61, createComponent(For, {
          get each() {
            return [...c.name];
          },
          children: (letter, i) => memo(() => {
            return memo(() => {
              return !!h().on.has(i());
            })() ? (() => {
              var _el$66 = _tmpl$315();
              insert(_el$66, letter);
              return _el$66;
            })() : letter;
          })
        }));
        insert(_el$62, (() => {
          var _c$10 = memo(() => {
            return !!at6();
          });
          return () => {
            return _c$10() ? memo(() => {
              return !!(at6() === "group" || at6() === "split");
            })() ? at6() : memo(() => {
              return !!(turnedOver() && at6() === "y");
            })() ? "color" : `${at6()} axis` : inside2(c);
          };
        })());
        insert(_el$63, createComponent(For, {
          get each() {
            return PLACES.filter((q) => !c.no[q]);
          },
          children: (q) => (() => {
            var _el$67 = _tmpl$153();
            setAttribute(_el$67, "data-place", q);
            insert(_el$67, q);
            effect2(() => !!(at6() === q), (_v$, _$p) => {
              _v$ !== _$p && _el$67.classList.toggle("at", _v$);
            });
            return _el$67;
          })()
        }), _el$64);
        insert(_el$63, (() => {
          var _c$11 = memo(() => {
            return !!(c.different && !c.of);
          });
          return () => {
            return _c$11() ? (() => {
              var _el$68 = _tmpl$163();
              insert(_el$68, createComponent(FileIcon, { name: "funnel" }));
              return _el$68;
            })() : void 0;
          };
        })(), _el$65);
        effect2(() => {
          return {
            e: !!Boolean(at6()),
            t: !!(carried()?.name === c.name),
            a: !!sift.on(c.name),
            o: !!cant(c),
            i: c.name,
            n: tab3() === c.name ? 0 : -1,
            s: `${c.name}, ${at6() ? `on ${at6()}` : inside2(c)}`
          };
        }, ({ e, t, a, o, i, n: n3, s: s2 }, _p$) => {
          e !== _p$?.e && _el$60.classList.toggle("used", e);
          t !== _p$?.t && _el$60.classList.toggle("on", t);
          a !== _p$?.a && _el$60.classList.toggle("kept", a);
          o !== _p$?.o && _el$60.classList.toggle("cant", o);
          i !== _p$?.i && setAttribute(_el$60, "data-col", i);
          n3 !== _p$?.n && setAttribute(_el$60, "tabindex", n3);
          s2 !== _p$?.s && setAttribute(_el$60, "aria-label", s2);
        });
        return _el$60;
      }
    }), _el$33);
    insert(_el$32, (() => {
      var _c$6 = memo(() => {
        return !!(file() && hits().length === 0);
      });
      return () => {
        return _c$6() ? (() => {
          var _el$69 = _tmpl$173();
          insert(_el$69, (() => {
            var _c$12 = memo(() => {
              return (file()?.long ?? 0) > all3().filter((c) => c.of === "one").length;
            });
            return () => {
              return _c$12() ? `Not in the list, which has the ${all3().filter((c) => c.of === "one").length.toLocaleString("en")} with the most readings` : "No column has that in its name";
            };
          })());
          return _el$69;
        })() : void 0;
      };
    })(), _el$34);
    insert(_el$32, (() => {
      var _c$7 = memo(() => {
        return hits().length > ROWS;
      });
      return () => {
        return _c$7() ? (() => {
          var _el$70 = _tmpl$183();
          var _el$71 = _el$70.firstChild;
          insert(_el$70, () => {
            return (hits().length - ROWS).toLocaleString("en");
          }, _el$71);
          return _el$70;
        })() : void 0;
      };
    })(), _el$35);
    insert(_el$27, createComponent(sift.Side, {}), null);
    insert(_el$39, createComponent(Say, { get text() {
      return title2();
    } }));
    insert(_el$40, createComponent(Say, { get text() {
      return about2();
    } }));
    _el$42.addEventListener("click", undo);
    insert(_el$42, createComponent(FileIcon, { name: "undo" }));
    insert(_el$37, createComponent(FitSwitch, {
      always: true,
      get its() {
        return answer();
      },
      set: (fit3) => commit({
        ...s(),
        fit: fit3
      })
    }), _el$43);
    _el$43.addEventListener("click", () => {
      if (dots()) commit({
        ...s(),
        dots: !s().dots
      });
    });
    insert(_el$43, createComponent(FileIcon, { name: "dots" }));
    _el$44.addEventListener("click", back3);
    insert(_el$44, createComponent(FileIcon, { name: "pen" }));
    insert(_el$46, createComponent(For, {
      get each() {
        return key4().names;
      },
      children: ([n3, tone]) => (() => {
        var _el$72 = _tmpl$193();
        var _el$73 = _el$72.firstChild;
        insert(_el$72, n3, null);
        effect2(() => readShallow(tone), (_v$, _$p) => {
          className(_el$73, _v$, _$p);
        });
        return _el$72;
      })()
    }), _el$47);
    insert(_el$46, (() => {
      var _c$8 = memo(() => {
        return !!turnedOver();
      });
      return () => {
        return _c$8() ? [createComponent(Slot, { of: "y" }), createComponent(Ramp, { get of() {
          return key4().key;
        } })] : createComponent(Slot, { of: "group" });
      };
    })(), _el$48);
    insert(_el$45, createComponent(Slot, { of: "split" }), _el$49);
    insert(_el$49, () => {
      return key4().more.join(", ");
    });
    insert(_el$45, createComponent(sift.Chips, {}), _el$50);
    ref(() => {
      return (el) => {
        stage = el;
      };
    }, _el$51);
    insert(_el$51, createComponent(Plot, {
      get its() {
        return side2.its();
      },
      get label() {
        return chart2.head;
      },
      get pick() {
        return side2.pick;
      },
      drawn: (q) => {
        side2.drawn(q);
        const mid = q.mid ?? q.rects.plot.x + q.rects.plot.w / 2, y = q.rects.plot.y + q.rects.plot.h / 2, old2 = untrack(spot);
        if (mid !== old2.x || y !== old2.y) {
          setSpot({
            x: mid,
            y
          });
          flush();
        }
        slide(true);
      }
    }), _el$52);
    insert(_el$52, createComponent(For, {
      each: [
        "group",
        "split",
        "y",
        "x"
      ],
      children: (q) => (() => {
        var _el$74 = _tmpl$203();
        _el$74.addEventListener("click", () => aim(q));
        setAttribute(_el$74, "aria-label", `Choose a column for ${q}`);
        insert(_el$74, (() => {
          var _c$13 = memo(() => {
            return q === wideOne();
          });
          return () => {
            return _c$13() ? (() => {
              var _el$75 = _tmpl$2110();
              var _el$76 = _el$75.firstChild;
              effect2(() => areas().d, (_v$, _$p) => {
                _v$ !== _$p && setAttribute(_el$76, "d", _v$);
              });
              return _el$75;
            })() : (() => {
              var _el$77 = _tmpl$223();
              insert(_el$77, createComponent(Words2, { of: q }));
              return _el$77;
            })();
          };
        })());
        effect2(() => {
          return {
            e: readShallow([
              "cb-zone",
              q,
              {
                wide: q === wideOne(),
                aim: aimed() === q,
                hot: onto2() === q,
                no: words3(q).no
              }
            ]),
            t: readShallow(box6(q))
          };
        }, ({ e, t }, _p$) => {
          className(_el$74, e, _p$?.e);
          style(_el$74, t, _p$?.t);
        });
        return _el$74;
      })()
    }), _el$53);
    insert(_el$55, createComponent(For, {
      get each() {
        return ideas(all3());
      },
      children: (one3) => (() => {
        var _el$78 = _tmpl$232();
        var _el$79 = _el$78.firstChild;
        _el$78.addEventListener("click", () => {
          commit({
            ...s(),
            at: one3.at,
            kind: one3.kind,
            per: "",
            course: false
          });
          root5?.focus();
        });
        insert(_el$78, createComponent(FileIcon, { get name() {
          return one3.kind;
        } }), _el$79);
        insert(_el$79, () => {
          return one3.says;
        });
        return _el$78;
      })()
    }));
    insert(_el$51, (() => {
      var _c$9 = memo(() => {
        return !!turnedOver();
      });
      return () => {
        return _c$9() ? createComponent(Slot, {
          of: "group",
          left: true
        }) : createComponent(Slot, {
          of: "y",
          left: true
        });
      };
    })(), _el$56);
    insert(_el$51, createComponent(Slot, { of: "x" }), _el$57);
    insert(_el$58, line);
    effect2(() => {
      return {
        e: !!(bare() && !carried()),
        t: !!turnedOver(),
        a: !!Boolean(carried()),
        o: !!(Boolean(carried()) && !trial()),
        i: !!(over6() !== null && over6() !== kind()),
        n: file() ? `Find in ${all3().filter((c) => c.of !== "all").length.toLocaleString("en")} columns` : "",
        s: sought2(),
        h: String(all3().length || 6),
        r: !!slow(),
        d: slow() ? "Counting" : "",
        l: past2().length ? "false" : "true",
        u: dots() ? "Single readings" : "Single readings: needs a trend",
        c: dots() ? "false" : "true",
        w: dots() && s().dots ? "true" : "false",
        m: areas().yw + areas().gap - EDGE + "px",
        f: areas().sw + areas().gap - EDGE + "px",
        y: areas().high - areas().up + "px",
        g: heldRead2()
      };
    }, ({ e, t, a, o, i, n: n3, s: s2, h, r, d, l, u, c, w, m, f, y, g }, _p$) => {
      e !== _p$?.e && _el$26.classList.toggle("empty", e);
      t !== _p$?.t && _el$26.classList.toggle("over", t);
      a !== _p$?.a && _el$26.classList.toggle("dragging", a);
      o !== _p$?.o && _el$26.classList.toggle("back", o);
      i !== _p$?.i && _el$28.classList.toggle("other", i);
      n3 !== _p$?.n && setAttribute(_el$31, "placeholder", n3);
      (s2 !== _p$?.s || !g) && (_el$31.value = s2 ?? "");
      h !== _p$?.h && setStyleProperty(_el$32, "--cols", h);
      r !== _p$?.r && _el$41.classList.toggle("on", r);
      d !== _p$?.d && setAttribute(_el$41, "aria-label", d);
      l !== _p$?.l && setAttribute(_el$42, "aria-disabled", l);
      u !== _p$?.u && setAttribute(_el$43, "data-tip", u);
      c !== _p$?.c && setAttribute(_el$43, "aria-disabled", c);
      w !== _p$?.w && setAttribute(_el$43, "aria-pressed", w);
      m !== _p$?.m && setStyleProperty(_el$53, "left", m);
      f !== _p$?.f && setStyleProperty(_el$53, "right", f);
      y !== _p$?.y && setStyleProperty(_el$53, "height", y);
    });
    return _el$26;
  }

  // src/app/Tabs.tsx
  var Tabs_exports = {};
  __export(Tabs_exports, {
    Tabs: () => Tabs,
    beside: () => beside2,
    chartKey: () => chartKey,
    discard: () => discard,
    keep: () => keep,
    lastUsed: () => lastUsed,
    openTabs: () => openTabs,
    setAll: () => setAll,
    show: () => show3,
    tabOf: () => tabOf,
    take: () => take,
    takeBack: () => takeBack,
    usedBefore: () => usedBefore
  });

  // src/app/Editor.tsx
  var Editor_exports = {};
  __export(Editor_exports, {
    Text: () => Text,
    asked: () => asked3,
    calm: () => calm3,
    drop: () => drop2,
    editing: () => editing,
    give: () => give,
    gone: () => gone,
    left: () => left3,
    mark: () => mark2,
    mayLeave: () => mayLeave,
    mountEditor: () => mountEditor,
    saveAll: () => saveAll,
    savesOf: () => savesOf,
    typedIn: () => typedIn
  });
  var _tmpl$61 = /* @__PURE__ */ template(`<div class=ed>`);
  var _tmpl$221 = /* @__PURE__ */ template(`<div class="fv-foot fv-clash"role=alert><span></span><button type=button></button><button type=button>Take theirs`);
  var _tmpl$316 = /* @__PURE__ */ template(`<div class="fv-foot fv-clash"><span></span><button type=button>Open in my editor`);
  var _tmpl$414 = /* @__PURE__ */ template(`<p class=fv-foot>`);
  var PAUSE = 1e3;
  var PATIENCE = 2e3;
  var SILENCE = 5e3;
  var docs = /* @__PURE__ */ new Map();
  var [seen2, setSeen] = createSignal2({
    path: "",
    typed: "",
    clash: "",
    foot: "",
    bad: false,
    away: false
  });
  var now2 = null;
  function show2() {
    const d = now2;
    setSeen({
      path: d?.path ?? "",
      typed: unsaved().map((x) => x.path).join("\n"),
      clash: d?.clash ? other(d, d.clash) ? "copy" : "changed" : "",
      foot: d ? d.clash ? "" : wrong(d) || d.locked || (d.asks ? "mentat asks to change this file, so it waits for your answer." : "") : "",
      bad: Boolean(d && !d.clash && wrong(d) && (waits2(d) || !d.ed)),
      away: Boolean(d?.locked && !d.clash && !wrong(d))
    });
    flush();
  }
  var locks = (d) => d.ed?.lock(Boolean(d.locked) || d.asks);
  var waits2 = (d) => Boolean(d.ed?.unsaved());
  var wrong = (d) => d.slow && waits2(d) ? "mentat hasn't answered, so this waits to be saved." : d.why;
  var other = (d, got2) => Boolean(d.rev && got2.rev) && d.rev.split("-")[0] !== got2.rev?.split("-")[0];
  var unsaved = () => [...docs.values()].filter(waits2);
  async function save(d) {
    clearTimeout(d.timer);
    while (d.busy) await d.busy;
    const ed = d.ed;
    if (!ed || !waits2(d) || d.clash || d.locked) return;
    const text3 = ed.text(), silent = window.setTimeout(() => {
      d.slow = true;
      closed(d);
      show2();
    }, SILENCE);
    d.sent = text3;
    d.busy = ask({
      type: "file_save",
      path: d.path,
      text: text3,
      rev: d.rev
    }).then(async (got2) => {
      clearTimeout(silent);
      d.slow = false;
      d.saves++;
      d.why = got2.rev ? "" : got2.why ?? "";
      if (got2.rev) {
        d.rev = got2.rev;
        d.ed?.saved(text3);
        tell({
          type: "file_saved",
          path: d.path
        });
      } else if (got2.changed) {
        const is = await ask({
          type: "file",
          path: d.path
        });
        if (is.text !== void 0) give(d.path, {
          ...is,
          text: is.text
        });
        else d.why = is.why ?? d.why;
      }
      d.busy = null;
      closed(d);
      show2();
    });
    await d.busy;
  }
  var hush = (d) => notice({
    notice: "unsaved " + d.path,
    text: "",
    gone: true
  });
  function closed(d) {
    if (docs.get(d.path) !== d) return;
    if (!waits2(d)) {
      hush(d);
      if (!d.open) docs.delete(d.path);
      return;
    }
    if (d.open) return;
    const name = d.path.split(/[\\/]/).pop() ?? d.path;
    notice({
      notice: "unsaved " + d.path,
      level: "warn",
      text: `${name} isn't saved. ${d.clash ? "It changed while you typed." : wrong(d) || d.locked}`,
      act: {
        label: "Open it",
        press: () => tell({
          type: "open_path",
          path: d.path
        })
      }
    });
  }
  async function mayLeave(asks = () => {
  }) {
    await Promise.race([saveAll(), late()]);
    const left4 = names3();
    if (!left4) return true;
    asks();
    return confirm(`${left4} can't be saved. Open the other project and lose what you typed there?`, "Lose it and open", "trash");
  }
  function names3() {
    const left4 = unsaved().map((d) => d.path.split(/[\\/]/).pop());
    return left4.slice(0, 3).join(", ") + (left4.length > 3 ? " and more" : "");
  }
  var late = () => new Promise((done) => {
    window.setTimeout(done, PATIENCE);
  });
  async function saveAll() {
    await Promise.all(unsaved().map(save));
  }
  async function calm3(path) {
    const d = docs.get(path), rest = async () => {
      while (d?.busy) await d.busy;
    };
    if (d?.busy && !d.slow) await Promise.race([rest(), late()]);
  }
  var savesOf = (path) => docs.get(path)?.saves ?? 0;
  function give(path, got2) {
    const d = docs.get(path);
    if (!d) return;
    clearTimeout(d.later);
    if (d.ed?.composing()) {
      const { rev: rev2 } = d;
      d.later = window.setTimeout(() => {
        if (docs.get(path) === d && d.rev === rev2) give(path, got2);
      }, 100);
      return;
    }
    d.locked = got2.locked ?? "";
    const { ed } = d, rev = got2.rev ?? "";
    if (d.locked && waits2(d)) {
    } else if (ed && waits2(d) && d.busy && got2.text === d.sent && !other(d, got2)) {
      ed.saved(got2.text);
      d.rev = rev;
    } else if (ed && waits2(d) && (ed.text() !== got2.text || other(d, got2))) {
      if (rev !== d.rev) d.clash = got2;
      else if (d.clash) {
        d.clash = null;
        d.timer = window.setTimeout(() => void save(d), PAUSE);
      }
    } else {
      if (ed && ed.text() === got2.text) ed.saved(got2.text);
      else ed?.setText(got2.text);
      d.rev = rev;
      d.clash = null;
      d.why = "";
    }
    locks(d);
    show2();
  }
  function gone(path, why3) {
    const d = docs.get(path);
    if (!d?.ed) return null;
    clearTimeout(d.later);
    if (!d.open) return {
      text: d.ed.text(),
      rev: d.rev,
      locked: why3
    };
    d.why = why3;
    if (!waits2(d)) {
      d.locked = why3;
      locks(d);
    }
    show2();
    return "open";
  }
  function left3(path) {
    const d = docs.get(path);
    if (!d) return;
    if (d.open) d.left = true;
    else if (waits2(d) && (d.clash || d.locked || d.slow)) closed(d);
  }
  async function pick(mine2) {
    const d = now2;
    if (!d?.clash) return;
    const is = await ask({
      type: "file",
      path: d.path
    }), theirs = d.clash && is.text !== void 0 ? {
      ...is,
      text: is.text
    } : d.clash;
    if (!d.ed || !theirs || docs.get(d.path) !== d) return;
    if (mine2 && other(d, theirs) && seen2().clash !== "copy") {
      give(d.path, theirs);
      return;
    }
    clearTimeout(d.later);
    d.locked = theirs.locked ?? "";
    locks(d);
    d.clash = null;
    d.rev = theirs.rev ?? d.rev;
    if (mine2) {
      d.ed.saved(theirs.text);
      void save(d);
    } else {
      d.ed.setText(theirs.text, true);
      hush(d);
      tell({
        type: "file_saved",
        path: d.path
      });
    }
    if (!d.open && !mine2) closed(d);
    show2();
    if (now2 === d) d.ed.focus();
  }
  var editing = () => now2?.ed ?? null;
  var typedIn = (path) => seen2().typed.split("\n").includes(path);
  var Text = (p) => {
    let box6;
    const { path } = p;
    const d = docs.get(path) ?? {
      path,
      rev: "",
      locked: "",
      asks: false,
      ed: null,
      open: true,
      left: false,
      busy: null,
      sent: "",
      slow: false,
      timer: 0,
      saves: 0,
      later: 0,
      clash: null,
      why: ""
    };
    docs.set(path, d);
    d.open = true;
    d.left = false;
    now2 = d;
    let off3 = false;
    onSettled(() => {
      const { saves } = d;
      void Promise.all([packed("editor"), calm3(path)]).then(async () => {
        let { got: got2 } = p;
        if (saves !== d.saves) {
          const is = await ask({
            type: "file",
            path
          });
          if (is.text !== void 0) got2 = {
            ...is,
            text: is.text
          };
        }
        if (off3 || !box6) return;
        if (!window.mentatEditor) {
          d.why = "The editor didn't load. Open the file again.";
          show2();
          return;
        }
        if (!waits2(d)) d.rev = got2.rev ?? "";
        d.ed = new window.mentatEditor.Editor(box6, {
          text: got2.text,
          name: path,
          onSave: () => void save(d),
          onMark: (line) => p.onMark(line),
          onType: () => {
            clearTimeout(d.timer);
            d.timer = window.setTimeout(() => void save(d), PAUSE);
            d.why = "";
            show2();
            p.onType();
          }
        });
        give(path, got2);
        if (p.line || p.near) d.ed.show(p.line || p.near, Boolean(p.line));
        p.ready();
        void save(d);
      });
    });
    onCleanup(() => {
      off3 = true;
      d.open = false;
      if (now2 === d) now2 = null;
      d.ed?.close();
      if (docs.get(path) !== d) return;
      if (waits2(d)) void save(d);
      else docs.delete(path);
      queueMicrotask(() => {
        if (d.left) left3(path);
        show2();
      });
    });
    return [(() => {
      var _el$ = _tmpl$61();
      ref(() => {
        return (el) => {
          box6 = el;
        };
      }, _el$);
      return _el$;
    })(), memo(() => {
      return memo(() => {
        return !!seen2().clash;
      })() ? (() => {
        var _el$2 = _tmpl$221();
        var _el$3 = _el$2.firstChild;
        var _el$4 = _el$3.nextSibling;
        var _el$5 = _el$4.nextSibling;
        insert(_el$3, () => {
          return seen2().clash === "copy" ? "You typed this in another copy of this file." : "This file changed while you typed.";
        });
        _el$4.addEventListener("click", () => void pick(true));
        insert(_el$4, () => {
          return seen2().clash === "copy" ? "Save mine here" : "Keep mine";
        });
        _el$5.addEventListener("click", () => void pick(false));
        return _el$2;
      })() : createComponent(Show, {
        get when() {
          return seen2().foot || (p.more ? "Only the first part is shown: this file is too big." : "");
        },
        children: (foot) => memo(() => {
          return memo(() => {
            return !!seen2().away;
          })() ? (() => {
            var _el$6 = _tmpl$316();
            var _el$7 = _el$6.firstChild;
            var _el$8 = _el$7.nextSibling;
            insert(_el$7, foot);
            _el$8.addEventListener("click", () => post({
              type: "editor_open",
              path: seen2().path
            }));
            return _el$6;
          })() : (() => {
            var _el$9 = _tmpl$414();
            insert(_el$9, foot);
            effect2(() => seen2().bad ? "alert" : void 0, (_v$, _$p) => {
              _v$ !== _$p && setAttribute(_el$9, "role", _v$);
            });
            return _el$9;
          })();
        })
      });
    })];
  };
  function mark2(path, lines3) {
    docs.get(path)?.ed?.mark(lines3);
  }
  function asked3(about2) {
    for (const d of docs.values()) if (d.asks !== about2(d.path)) {
      d.asks = !d.asks;
      locks(d);
    }
    show2();
  }
  function drop2() {
    for (const d of docs.values()) {
      clearTimeout(d.timer);
      hush(d);
    }
    docs.clear();
    now2 = null;
    window.mentatEditor?.forget();
  }
  function mountEditor() {
    const held4 = /* @__PURE__ */ new WeakSet();
    if (window.mentatPage) window.mentatPage.unsaved = () => unsaved().map((d) => ({
      path: d.path,
      text: d.ed?.text() ?? ""
    }));
    let before4 = null;
    for (const type3 of [
      "task",
      "steer",
      "answer",
      "approval",
      "retry",
      "edit_message",
      "project_open",
      "project_trust",
      "load_session",
      "clear",
      "set_incognito",
      "delete_sessions",
      "clear_history"
    ]) local(type3, (m) => {
      if (held4.has(m) || !before4 && !unsaved().some((d) => !d.clash && !d.locked && !wrong(d))) return false;
      held4.add(m);
      const mine2 = Promise.race([Promise.all([before4, saveAll()]), late()]).then(() => {
        if (before4 === mine2) before4 = null;
        post(m);
      });
      before4 = mine2;
      return true;
    });
    for (const type3 of ["update", "update_back"]) local(type3, (m) => {
      if (held4.has(m) || !unsaved().length) return false;
      held4.add(m);
      void Promise.race([saveAll(), late()]).then(() => {
        const left4 = names3();
        if (left4) notice({
          notice: "update",
          level: "warn",
          text: `${left4} can't be saved, so mentat stays as it is.`
        });
        else post(m);
      });
      return true;
    });
    local("settings", ({ msg }) => {
      const action2 = typeof msg === "object" && msg !== null && "action" in msg ? msg.action : "";
      if (action2 !== "update" && action2 !== "update_back") return false;
      post(action2 === "update" ? { type: "update" } : { type: "update_back" });
      return true;
    });
    let asking2 = false;
    const says4 = (say3) => post({
      type: "project_leave",
      say: say3
    });
    hear("project_leave", (m) => {
      if (m.again) return;
      if (asking2) {
        says4("asks");
        return;
      }
      void mayLeave(() => {
        asking2 = true;
        says4("asks");
      }).then((yes) => {
        asking2 = false;
        says4(yes ? "yes" : "no");
      });
    });
    for (const type3 of ["blur", "pagehide"]) window.addEventListener(type3, () => void saveAll());
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) void saveAll();
    });
    window.addEventListener("beforeunload", (e) => {
      if (unsaved().length) {
        void saveAll();
        e.preventDefault();
      }
    });
  }

  // src/app/Tabs.tsx
  var _tmpl$70 = /* @__PURE__ */ template(`<div class=fv-head><div class=fv-tabs role=tablist aria-label="Open files"></div><button type=button class="fv-btn fv-more"data-tip="All open files">`);
  var _tmpl$224 = /* @__PURE__ */ template(`<div class=fv-tab role=tab><span><bdi></bdi></span><button type=button tabindex=-1><i class=ed-dot>`);
  var _tmpl$317 = /* @__PURE__ */ template(`<span class=fv-ic>`);
  var chartKey = (c) => "\0" + JSON.stringify([
    c.path,
    c.what,
    c.step,
    c.made
  ]);
  var MOST5 = 10;
  var [tabs, setTabs] = createSignal2([]);
  var openTabs = tabs;
  var used2 = [];
  var shut = [];
  var tabOf = (path) => tabs().find((t) => t.path === path);
  function show3(path, view2, card2, stays2 = false, chart2) {
    const was = tabOf(path);
    if (was) {
      if (was.view !== view2 || was.card !== card2 || was.chart !== chart2) setTabs((all3) => all3.map((t) => t === was ? {
        ...t,
        view: view2,
        card: card2,
        chart: chart2
      } : t));
    } else {
      const next2 = {
        path,
        view: view2,
        card: card2,
        keep: stays2,
        chart: chart2
      }, looked = stays2 ? void 0 : tabs().find((t) => !t.keep);
      if (looked) {
        used2 = used2.filter((p) => p !== looked.path);
        setTabs((all3) => all3.map((t) => t === looked ? next2 : t));
      } else {
        const old2 = tabs().length < MOST5 ? void 0 : used2.find((p) => !typedIn(p));
        if (old2) take(old2);
        setTabs((all3) => [...all3, next2]);
      }
    }
    used2 = [...used2.filter((p) => p !== path), path];
    flush();
  }
  function keep(path) {
    if (tabOf(path)?.keep !== false) return;
    setTabs((all3) => all3.map((t) => t.path === path ? {
      ...t,
      keep: true
    } : t));
    flush();
  }
  function take(path) {
    const t = tabOf(path);
    if (t) shut = [...shut.filter((s) => s.path !== path), t].slice(-MOST5);
    used2 = used2.filter((p) => p !== path);
    setTabs((all3) => all3.filter((x) => x !== t));
    flush();
    return tabOf(used2.at(-1) ?? "");
  }
  function discard(path) {
    const next2 = take(path);
    shut = shut.filter((s) => s.path !== path);
    return next2;
  }
  var lastUsed = () => tabOf(used2.at(-1) ?? "");
  var usedBefore = () => tabOf(used2.at(-2) ?? "");
  function takeBack() {
    const t = shut.at(-1);
    shut = shut.slice(0, -1);
    if (t) show3(t.path, t.view, "", true, t.chart);
    return t && tabOf(t.path);
  }
  function beside2(path, step2) {
    const all3 = tabs(), i = all3.findIndex((t) => t.path === path);
    return all3[(i + step2 + all3.length) % all3.length];
  }
  function setAll(all3) {
    used2 = all3.map((t) => t.path);
    shut = [];
    setTabs(all3);
    flush();
  }
  var nameOf3 = (path) => {
    const c = tabOf(path)?.chart;
    return c ? nameOf(c) : analysisName(path) || path.split(/[\\/]/).pop() || path;
  };
  function label(path) {
    const name = nameOf3(path);
    return !tabOf(path)?.chart && tabs().some((t) => t.path !== path && nameOf3(t.path) === name) ? path.split(/[\\/]/).slice(-2).join("/") : name;
  }
  var Tabs = (p) => {
    let row;
    const [more2, setMore] = createSignal2(0);
    const fit3 = () => {
      const shown6 = row?.querySelector("[aria-selected=true]");
      if (!row || !shown6) return;
      const from4 = shown6.offsetLeft, to = from4 + shown6.offsetWidth;
      if (from4 < row.scrollLeft) row.scrollLeft = from4;
      else if (to > row.scrollLeft + row.clientWidth) row.scrollLeft = to - row.clientWidth;
      const { left: left4, right } = row.getBoundingClientRect();
      setMore([...row.children].filter((el) => {
        const r = el.getBoundingClientRect();
        return r.left < left4 - 1 || r.right > right + 1;
      }).length);
    };
    onSettled(() => {
      if (!row) return void 0;
      const size3 = new ResizeObserver(fit3), change2 = new MutationObserver(fit3);
      size3.observe(row);
      change2.observe(row, {
        childList: true,
        subtree: true,
        characterData: true,
        attributeFilter: ["aria-selected"]
      });
      return () => {
        size3.disconnect();
        change2.disconnect();
      };
    });
    const list5 = async () => {
      const [path] = await pick2({
        title: "Open files",
        items: tabs().map((t2) => ({
          value: t2.path,
          icon: "file",
          label: nameOf3(t2.path),
          about: t2.chart ? t2.chart.path : t2.path.split(/[\\/]/).slice(0, -1).join("/"),
          on: t2.path === p.on
        }))
      }) ?? [];
      const t = tabOf(path ?? "");
      if (t) p.go(t);
    };
    const key4 = (e, t) => {
      const step2 = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0, to = step2 ? beside2(t.path, step2) : t;
      if (e.ctrlKey || e.altKey || e.metaKey || !to || !(step2 || e.key === "Enter" || e.key === "Delete")) return;
      e.preventDefault();
      e.stopPropagation();
      if (e.key === "Delete") {
        p.close(t.path);
        return;
      }
      p.go(to);
      if (step2) row?.querySelector("[aria-selected=true]")?.focus();
    };
    var _el$ = _tmpl$70();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.nextSibling;
    ref(() => {
      return (el) => {
        row = el;
      };
    }, _el$2);
    insert(_el$2, createComponent(For, {
      get each() {
        return tabs();
      },
      children: (t) => {
        const on2 = () => t.path === p.on;
        var _el$4 = _tmpl$224();
        var _el$5 = _el$4.firstChild;
        var _el$6 = _el$5.firstChild;
        var _el$7 = _el$5.nextSibling;
        var _el$8 = _el$7.firstChild;
        _el$4.addEventListener("keydown", (e) => key4(e, t));
        _el$4.addEventListener("auxclick", (e) => {
          if (e.button === 1) {
            e.preventDefault();
            p.close(t.path);
          }
        });
        _el$4.addEventListener("dblclick", () => keep(t.path));
        _el$4.addEventListener("click", () => {
          if (!on2()) p.go(t);
        });
        insert(_el$4, (() => {
          var _c$2 = memo(() => {
            return !!t.chart;
          });
          return () => {
            return _c$2() ? (() => {
              var _el$9 = _tmpl$317();
              insert(_el$9, createComponent(FileIcon, { name: "chart" }));
              return _el$9;
            })() : createComponent(Show, {
              get when() {
                return analysisName(t.path);
              },
              get fallback() {
                return createComponent(TypeIcon, { get path() {
                  return t.path;
                } });
              },
              get children() {
                var _el$10 = _tmpl$317();
                insert(_el$10, createComponent(FileIcon, { name: "histogram" }));
                return _el$10;
              }
            });
          };
        })(), _el$5);
        insert(_el$6, () => {
          return label(t.path);
        });
        _el$7.addEventListener("click", (e) => {
          e.stopPropagation();
          p.close(t.path);
        });
        insert(_el$7, createComponent(FileIcon, { name: "close" }), null);
        effect2(() => {
          return {
            e: !t.keep,
            t: !!p.gone(t.path),
            a: !!typedIn(t.path),
            o: on2() ? "0" : "-1",
            i: on2() ? "true" : "false",
            n: nameOf3(t.path) + (typedIn(t.path) ? ", not saved yet" : ""),
            s: t.chart ? t.chart.path : p.tip(t.path),
            h: label(t.path),
            r: "Close " + nameOf3(t.path),
            d: !!typedIn(t.path)
          };
        }, ({ e, t: t2, a, o, i, n: n3, s, h, r, d }, _p$) => {
          e !== _p$?.e && _el$4.classList.toggle("look", e);
          t2 !== _p$?.t && _el$4.classList.toggle("gone", t2);
          a !== _p$?.a && _el$4.classList.toggle("typed", a);
          o !== _p$?.o && setAttribute(_el$4, "tabindex", o);
          i !== _p$?.i && setAttribute(_el$4, "aria-selected", i);
          n3 !== _p$?.n && setAttribute(_el$4, "aria-label", n3);
          s !== _p$?.s && setAttribute(_el$4, "data-tip", s);
          h !== _p$?.h && setAttribute(_el$5, "data-name", h);
          r !== _p$?.r && setAttribute(_el$7, "aria-label", r);
          d !== _p$?.d && _el$8.classList.toggle("on", d);
        });
        return _el$4;
      }
    }));
    _el$3.addEventListener("click", () => void list5());
    insert(_el$3, (() => {
      var _c$ = memo(() => {
        return !!more2();
      });
      return () => {
        return _c$() ? ["+", memo(more2)] : void 0;
      };
    })());
    insert(_el$, () => {
      return p.children;
    }, null);
    effect2(() => {
      return {
        e: !more2(),
        t: !more2(),
        a: `${more2()} more open files`
      };
    }, ({ e, t, a }, _p$) => {
      e !== _p$?.e && _el$3.classList.toggle("none", e);
      t !== _p$?.t && setAttribute(_el$3, "disabled", t);
      a !== _p$?.a && setAttribute(_el$3, "aria-label", a);
    });
    return _el$;
  };

  // src/app/ChartTab.tsx
  var _tmpl$71 = /* @__PURE__ */ template(`<section class=ch><div class=ch-top><div><h2></h2><p><!><!></p></div><!><!><!></div><div class=ch-legend><!><!><!><!><!>`);
  var _tmpl$225 = /* @__PURE__ */ template(`<button type=button class="fv-btn ch-dots"data-tip="Single readings"aria-label="Single readings">`);
  var _tmpl$318 = /* @__PURE__ */ template(`<span class=ch-many role=group>`);
  var _tmpl$415 = /* @__PURE__ */ template(`<span class=fv-turn role=group>`);
  var _tmpl$511 = /* @__PURE__ */ template(`<button type=button class=fv-btn><small>`);
  var _tmpl$611 = /* @__PURE__ */ template(`<em role=img tabindex=0>+`);
  var _tmpl$710 = /* @__PURE__ */ template(`<span><i>`);
  var _tmpl$89 = /* @__PURE__ */ template(`<em>`);
  var _tmpl$99 = /* @__PURE__ */ template(`<div class=fv-why><p>`);
  var _tmpl$108 = /* @__PURE__ */ template(`<span class=ch-new role=img tabindex=0>`);
  var _tmpl$118 = /* @__PURE__ */ template(`<button type=button class="fv-btn ch-pen"data-tip="Change this chart"aria-label="Change this chart">`);
  var kept2 = /* @__PURE__ */ new Map();
  var forget = (key4, good = false) => {
    kept2.delete(key4);
    forgetDraft(key4, good);
  };
  var forgetAll = () => {
    kept2 = /* @__PURE__ */ new Map();
    forgetDrafts();
  };
  function Face(p) {
    const its3 = () => p.its, key4 = createMemo2(() => legend(its3())), side2 = untrack(() => p.side), face = createMemo2(() => large(side2.its()) ?? its3());
    var _el$ = _tmpl$71();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.firstChild;
    var _el$4 = _el$3.firstChild;
    var _el$5 = _el$4.nextSibling;
    var _el$6 = _el$5.firstChild;
    var _el$7 = _el$6.nextSibling;
    var _el$8 = _el$3.nextSibling;
    var _el$9 = _el$8.nextSibling;
    var _el$10 = _el$9.nextSibling;
    var _el$11 = _el$2.nextSibling;
    var _el$12 = _el$11.firstChild;
    var _el$13 = _el$12.nextSibling;
    var _el$14 = _el$13.nextSibling;
    var _el$15 = _el$14.nextSibling;
    var _el$16 = _el$15.nextSibling;
    insert(_el$4, () => {
      return face().title ?? p.head;
    });
    insert(_el$5, () => {
      return p.children;
    }, _el$6);
    insert(_el$5, (() => {
      var _c$ = memo(() => {
        return its3().title === void 0;
      });
      return () => {
        return _c$() ? p.waits : first(face()) + (face().about ?? "");
      };
    })(), _el$7);
    insert(_el$2, () => {
      return p.marks;
    }, _el$8);
    insert(_el$2, (() => {
      var _c$2 = memo(() => {
        return !!p.dots;
      });
      return () => {
        return _c$2() ? (() => {
          var _el$17 = _tmpl$225();
          _el$17.addEventListener("click", () => p.show({
            ...its3(),
            dots: !its3().dots
          }));
          insert(_el$17, createComponent(FileIcon, { name: "dots" }));
          effect2(() => {
            return {
              e: its3().dots ? "true" : "false",
              t: !(its3().split?.tiles[0] ?? its3()).line?.dots
            };
          }, ({ e, t }, _p$) => {
            e !== _p$?.e && setAttribute(_el$17, "aria-pressed", e);
            t !== _p$?.t && setAttribute(_el$17, "disabled", t);
          });
          return _el$17;
        })() : void 0;
      };
    })(), _el$9);
    insert(_el$2, () => {
      return p.acts;
    }, _el$10);
    insert(_el$11, createComponent(Show, {
      get when() {
        return its3().split;
      },
      children: (s) => (() => {
        var _el$18 = _tmpl$318();
        insert(_el$18, createComponent(side2.Bar, {}));
        effect2(() => `One chart per ${s().of}`, (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$18, "aria-label", _v$);
        });
        return _el$18;
      })()
    }), _el$12);
    insert(_el$11, createComponent(Show, {
      get when() {
        return turned(its3());
      },
      children: (c) => [(() => {
        var _el$19 = _tmpl$415();
        insert(_el$19, createComponent(For, {
          get each() {
            return c().panels;
          },
          children: (q, i) => (() => {
            var _el$20 = _tmpl$511();
            var _el$21 = _el$20.firstChild;
            _el$20.addEventListener("click", () => p.show({
              ...its3(),
              pick: q.name
            }));
            insert(_el$20, () => {
              return cut(q.name, 64);
            }, _el$21);
            insert(_el$21, (() => {
              var _c$3 = memo(() => {
                return !!q.planes.some((l) => l.judged);
              });
              return () => {
                return _c$3() ? outside(q) : "";
              };
            })());
            effect2(() => {
              return {
                e: picked(its3()) === i() ? "true" : "false",
                t: cut(q.name, 64) === q.name ? void 0 : q.name,
                a: `${q.name}, ${q.planes.some((l) => l.judged) ? `${outside(q)} outside` : "too few to judge"}`
              };
            }, ({ e, t, a }, _p$) => {
              e !== _p$?.e && setAttribute(_el$20, "aria-pressed", e);
              t !== _p$?.t && setAttribute(_el$20, "data-tip", t);
              a !== _p$?.a && setAttribute(_el$20, "aria-label", a);
            });
            return _el$20;
          })()
        }));
        effect2(() => c().group ?? "", (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$19, "aria-label", _v$);
        });
        return _el$19;
      })(), memo(() => {
        return memo(() => {
          return !!c().left_out;
        })() ? (() => {
          var _el$22 = _tmpl$611();
          insert(_el$22, () => {
            return c().left_out.toLocaleString("en");
          }, null);
          effect2(() => {
            return {
              e: left(c()),
              t: left(c())
            };
          }, ({ e, t }, _p$) => {
            e !== _p$?.e && setAttribute(_el$22, "aria-label", e);
            t !== _p$?.t && setAttribute(_el$22, "data-tip", t);
          });
          return _el$22;
        })() : void 0;
      })]
    }), _el$13);
    insert(_el$11, createComponent(Ramp, { get of() {
      return key4().key;
    } }), _el$14);
    insert(_el$11, createComponent(For, {
      get each() {
        return key4().names;
      },
      children: ([name, tone]) => (() => {
        var _el$24 = _tmpl$710();
        var _el$25 = _el$24.firstChild;
        insert(_el$24, name, null);
        effect2(() => readShallow(tone), (_v$, _$p) => {
          className(_el$25, _v$, _$p);
        });
        return _el$24;
      })()
    }), _el$15);
    insert(_el$11, createComponent(For, {
      get each() {
        return key4().more;
      },
      children: (text3) => (() => {
        var _el$26 = _tmpl$89();
        insert(_el$26, text3);
        return _el$26;
      })()
    }), _el$16);
    insert(_el$, createComponent(Plot, {
      get its() {
        return side2.its();
      },
      get label() {
        return p.head;
      },
      get drawn() {
        return side2.drawn;
      },
      get pick() {
        return side2.pick;
      }
    }), null);
    effect2(() => p.name, (_v$, _$p) => {
      _v$ !== _$p && setAttribute(_el$, "aria-label", _v$);
    });
    return _el$;
  }
  var refitted = (its3) => fitOf(its3)?.kind;
  function ChartTab(p) {
    const id = untrack(() => p.id), chart2 = untrack(() => p.chart), end2 = untrack(() => p.end), fresh3 = !chart2.what.chart, file = chart2.path.split("/").pop() ?? chart2.path;
    const [its3, setIts] = createSignal2(kept2.get(id) ?? {}), [building, setBuilding] = createSignal2(fresh3 || hasDraft(id)), side2 = many2(its3);
    const what = createMemo2(() => ({
      ...chart2.what,
      ...refitted(its3()) !== void 0 && { fit: refitted(its3()) }
    }));
    let open3 = true, asking2 = 0;
    const show5 = (now6) => {
      if (now6.why) kept2.delete(id);
      else kept2.set(id, now6);
      setIts(now6);
      flush();
    };
    const load5 = (now6) => {
      const mine2 = ++asking2;
      void ask({
        type: "chart_open",
        path: chart2.path,
        what: now6,
        was: chart2.was,
        step: chart2.step,
        made: chart2.made
      }).then((got2) => {
        if (!open3 || mine2 !== asking2) return;
        show5(got2.why ? got2 : {
          ...got2,
          pick: untrack(its3).pick,
          dots: untrack(its3).dots
        });
      });
    };
    onSettled(() => {
      if (fresh3) return void 0;
      load5(untrack(what));
      return () => {
        open3 = false;
      };
    });
    return memo(() => {
      return memo(() => {
        return !building();
      })() ? memo(() => {
        return memo(() => {
          return !its3().why;
        })() ? createComponent(Face, {
          get its() {
            return its3();
          },
          side: side2,
          show: show5,
          get name() {
            return nameOf(chart2);
          },
          get head() {
            return chart2.head;
          },
          waits: `Reading ${file}`,
          get dots() {
            return chart2.what.chart === "compare";
          },
          get marks() {
            return createComponent(Show, {
              get when() {
                return its3().changed;
              },
              get children() {
                var _el$29 = _tmpl$108();
                setAttribute(_el$29, "aria-label", `${file} changed since the answer`);
                setAttribute(_el$29, "data-tip", `${file} changed since the answer`);
                insert(_el$29, createComponent(FileIcon, { name: "warn" }));
                return _el$29;
              }
            });
          },
          get acts() {
            return [createComponent(FitSwitch, {
              get its() {
                return its3();
              },
              set: (fit3) => load5({
                ...chart2.what,
                fit: fit3 || "least squares"
              })
            }), memo(() => {
              return memo(() => {
                return !!its3().builder;
              })() ? (() => {
                var _el$30 = _tmpl$118();
                _el$30.addEventListener("click", () => {
                  setBuilding(true);
                  flush();
                });
                insert(_el$30, createComponent(FileIcon, { name: "pen" }));
                return _el$30;
              })() : void 0;
            })];
          }
        }) : (() => {
          var _el$27 = _tmpl$99();
          var _el$28 = _el$27.firstChild;
          insert(_el$28, () => {
            return its3().why;
          });
          return _el$27;
        })();
      }) : createComponent(Builder, {
        id,
        get chart() {
          return {
            ...chart2,
            what: untrack(what)
          };
        },
        get its() {
          return untrack(its3);
        },
        leave: (made) => {
          if (!fresh3) {
            setBuilding(false);
            flush();
          }
          if (made) {
            kept2.set(chartKey(made.chart), {
              ...made.its,
              builder: true
            });
            post({
              type: "chart_show",
              chart: made.chart
            });
            post({
              type: "chart_made",
              chart: made.chart
            });
          }
          if (fresh3) end2();
          else if (!made) document.querySelector(".ch-pen")?.focus();
        }
      });
    });
  }

  // src/app/DataTable.tsx
  var DataTable_exports = {};
  __export(DataTable_exports, {
    DataTable: () => DataTable,
    focusTable: () => focusTable,
    forgetTable: () => forgetTable,
    forgetTables: () => forgetTables,
    readAgain: () => readAgain,
    sizeOf: () => sizeOf
  });

  // src/app/tabling.ts
  var ROW3 = 25;
  var HEAD4 = 70;
  var EDGE2 = 12;
  var ROWS2 = 500;
  var COLS = 24;
  var MOST6 = 8e6;
  var LETTER3 = 7.2;
  var SMALL = 6.3;
  var PAD = 20;
  var SIGN2 = 18;
  var LEAST3 = 64;
  var WIDEST = 260;
  var NARROW = 12;
  var gaps = (c, rows2) => {
    const p = rows2 ? 100 * c.empty / rows2 : 0;
    return !p || c.empty === rows2 ? "" : `${p < 1 ? "<1" : p > 99 ? ">99" : Math.round(p)}% empty`;
  };
  function lay(heads, rows2, across2) {
    const wides = heads.map((c, i) => {
      const cell = Math.max(c.low.length, c.high.length, c.kind === "time" ? 10 : NARROW * Number(c.kind === "words" && !c.listed)), under2 = inside2(c).length + (gaps(c, rows2) ? gaps(c, rows2).length + 2 : 0);
      return Math.round(Math.min(i || !across2 ? WIDEST : Math.min(WIDEST, Math.max(LEAST3, across2 / 3)), Math.max(LEAST3, PAD + SIGN2 + c.name.length * LETTER3, PAD + cell * LETTER3, PAD + under2 * SMALL)));
    });
    const number = Math.max(52, 20 + rows2.toLocaleString("en").length * LETTER3), at6 = [0, 0];
    wides.slice(1).forEach((w, i) => at6.push((at6[i + 1] ?? 0) + w));
    const stay = Math.round(number) + (wides[0] ?? 0);
    return { wides, at: at6, wide: stay + (at6.at(-1) ?? 0) + EDGE2, stay, head: HEAD4 };
  }
  function edges(s, x, wide4) {
    const n3 = s.wides.length, first5 = s.at.findIndex((a, i) => i > 0 && i < n3 && a + (s.wides[i] ?? 0) > x), after = s.at.findIndex((a, i) => i > 0 && i < n3 && a > x + wide4 - s.stay);
    return first5 < 0 ? [Math.max(1, n3), n3] : [Math.max(1, first5 - 1), Math.min(n3, (after < 0 ? n3 : after) + 1)];
  }
  var heightOf = (rows2) => Math.min(MOST6, rows2 * ROW3);
  var scrolled = (y, by, end2, box6) => Math.min(end2, Math.max(0, box6 ?? y + by));
  function drawnTop(y, end2, box6) {
    if (end2 <= box6) return y;
    const room3 = box6 / 4;
    return y <= room3 ? y : end2 - y <= room3 ? box6 - (end2 - y) : room3 + (y - room3) / (end2 - 2 * room3) * (box6 - 2 * room3);
  }
  function thumb(at6, all3, view2) {
    if (view2 <= 0 || all3 <= view2 + 1) return null;
    const long = Math.max(40, view2 * view2 / all3), way = view2 - long;
    return { at: way * Math.min(at6, all3 - view2) / (all3 - view2), long, way };
  }
  var blockOf = (row, col) => `${Math.floor(row / ROWS2)},${Math.floor(col / COLS)}`;
  function wanted(have, first5, last3, from4, to, of) {
    const cols = [0];
    for (let c = Math.floor(from4 / COLS); c * COLS < to; c++) if (!cols.includes(c)) cols.push(c);
    for (let r = Math.floor(first5 / ROWS2); r * ROWS2 < last3; r++) for (const c of cols) {
      const key4 = `${r},${c}`;
      if (!have.has(key4)) return { key: key4, from: r * ROWS2, to: Math.min(of.rows, (r + 1) * ROWS2), columns: of.columns.flatMap((_, i) => Math.floor(i / COLS) === c ? [i] : []) };
    }
    return null;
  }
  var fetched = (want2, rows2, lost2) => ({ from: want2.from, col: want2.columns[0] ?? 0, rows: rows2, void: new Map(lost2.map(([i, k, text3]) => [`${i},${k}`, text3])) });
  var places3 = (v) => {
    const t = plain2(v);
    return /e/i.test(t) ? 0 : t.split(".")[1]?.length ?? 0;
  };
  var plain2 = (v) => {
    if (/^-?\d+$/.test(v) || v.replace(/e.*|^[-0.]+|\D/gi, "").length > 17) return v;
    const all3 = String(Number(v)), short4 = String(Number(Number(v).toPrecision(15)));
    return short4.length < all3.length - 3 ? short4 : all3;
  };
  function looks(b, heads) {
    return (b.rows[0] ?? []).flatMap((_, k) => {
      const col = b.col + k, kind = heads[col]?.kind, some3 = b.rows.flatMap((r) => r[k] ?? []);
      if (!some3.length || kind === "words") return [];
      return [[col, kind === "number" ? Math.min(6, Math.max(...some3.map(places3))) : some3.every((v) => v.length <= 10 || v.endsWith(" 00:00:00")) ? 10 : some3.every((v) => v.length <= 16 || v.slice(16) === ":00") ? 16 : 19]];
    });
  }
  function shownAs(v, c, look4) {
    if (v === null) return "";
    if (c.kind === "number") {
      const t = plain2(v), has = places3(v);
      return (t === "NaN" ? v : look4 !== void 0 && look4 > has && !/e/i.test(t) ? t + (has ? "" : ".") + "0".repeat(look4 - has) : t).replace("-", "−");
    }
    return c.kind === "time" && look4 !== void 0 && v.slice(look4).replace(/[ :0]/g, "") === "" ? v.slice(0, look4) : v;
  }
  var TALL = 20;
  var BEYOND = 3;
  function barred(b, room3) {
    const { below = 0, above: above3 = 0 } = b, gap2 = b.values && b.counts.length <= 12 ? 2 : 0, ends2 = Number(below > 0) + Number(above3 > 0), most2 = Math.max(1, ...b.counts, below, above3);
    const wide4 = Math.max(1, Math.min(14, Math.floor((room3 - ends2 * BEYOND) / (b.counts.length + ends2)) - gap2)), out = [];
    let left4 = 0;
    const add3 = (n3, name) => {
      out.push({ left: left4, wide: wide4, high: n3 ? Math.max(2, Math.round(TALL * n3 / most2)) : 0, says: `${name}: ${n3.toLocaleString("en")} ${n3 === 1 ? "row" : "rows"}` });
      left4 += wide4 + gap2;
    };
    if (below > 0) {
      add3(below, `${b.unit ? "before" : "below"} ${edge(b, 0)}`);
      left4 += BEYOND;
    }
    b.counts.forEach((n3, i) => add3(n3, b.values ? short2(b.values[i] ?? "") : stretch(b, i)));
    if (above3 > 0) {
      left4 += BEYOND;
      add3(above3, `${b.unit ? "after" : "above"} ${last(b, b.counts.length - 1)}`);
    }
    return out;
  }
  var short2 = (v) => v.length > 32 ? v.slice(0, 31) + "…" : v || "no letters";
  function edge(b, i, last3 = false, before4) {
    const { from: from4 = 0, step: step2 = 0 } = b, v = from4 + i * step2;
    if (b.unit) return when((last3 ? v + step2 - (b.unit === 86400 ? b.unit : 0) : v) * 1e3, b.unit * 1e3, before4);
    if (b.whole) return sign(v.toLocaleString("en"));
    const size3 = Math.max(Math.abs(v), step2), digits = step2 >= 100 ? 0 : Math.max(1, 1 - Math.floor(Math.log10(step2 || 1)));
    if (!step2) return sign(String(v));
    return sign(size3 >= 1e15 || digits > 8 ? String(Number(v.toPrecision(5))) : v.toLocaleString("en", { minimumFractionDigits: digits, maximumFractionDigits: digits }));
  }
  function stretch(b, i) {
    const { from: from4 = 0, step: step2 = 0 } = b, low = edge(b, i);
    if (!step2 || b.whole && step2 === 1 || b.unit === 86400 && step2 === b.unit) return low;
    return `${low} to ${last(b, i, (from4 + i * step2) * 1e3)}`;
  }
  var last = (b, i, before4) => b.unit ? edge(b, i, true, before4) : b.whole ? sign(((b.from ?? 0) + (i + 1) * (b.step ?? 0) - 1).toLocaleString("en")) : edge(b, i + 1);
  var sign = (v) => v.replace("-", "−");

  // src/app/DataTable.tsx
  var _tmpl$80 = /* @__PURE__ */ template(`<div><i>`);
  var _tmpl$226 = /* @__PURE__ */ template(`<span class=dt-no role=rowheader>`);
  var _tmpl$319 = /* @__PURE__ */ template(`<span class=dt-c role=cell>`);
  var _tmpl$416 = /* @__PURE__ */ template(`<span class=dt-bars aria-hidden=true>`);
  var _tmpl$512 = /* @__PURE__ */ template(`<i class=wait>`);
  var _tmpl$612 = /* @__PURE__ */ template(`<i><s>`);
  var _tmpl$711 = /* @__PURE__ */ template(`<div class=dt-h role=columnheader><div><b></b></div><small><span>`);
  var _tmpl$810 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$910 = /* @__PURE__ */ template(`<div class=dt><div class=dt-box><div class=dt-in tabindex=0 role=table></div><!><!><!></div><!>`);
  var _tmpl$109 = /* @__PURE__ */ template(`<div class=fv-why><p>Reading `);
  var _tmpl$119 = /* @__PURE__ */ template(`<div class=dt-all><div class=dt-head role=row aria-rowindex=1><div class=dt-stay><span class=dt-no></span></div><span></span></div><div class=dt-rows>`);
  var _tmpl$126 = /* @__PURE__ */ template(`<div class=dt-l role=row><div class=dt-stay><!><!></div><span>`);
  var _tmpl$136 = /* @__PURE__ */ template(`<div class=dt-tip role=tooltip>`);
  var _tmpl$145 = /* @__PURE__ */ template(`<button type=button class=dt-foot aria-label="How this file was read"><span></span><!>`);
  var _tmpl$154 = /* @__PURE__ */ template(`<em>+`);
  var kept3 = /* @__PURE__ */ new Map();
  var forgetTable = (path) => {
    kept3.delete(path);
  };
  var forgetTables = () => {
    kept3 = /* @__PURE__ */ new Map();
  };
  var [size2, setSize] = createSignal2(null);
  var sizeOf = (path) => {
    const s = size2();
    return s?.path === path ? s.text : "";
  };
  var now3;
  var readAgain = () => now3?.again();
  var focusTable = () => now3?.focus();
  var KEPT = 40;
  var NEAR2 = 8;
  var REST3 = 150;
  var ONCE = 12;
  function DataTable(p) {
    const { path, fails } = untrack(() => ({
      path: p.path,
      fails: p.fails
    }));
    const mine2 = kept3.get(path) ?? {
      file: null,
      blocks: /* @__PURE__ */ new Map(),
      looks: /* @__PURE__ */ new Map(),
      bars: /* @__PURE__ */ new Map(),
      y: 0,
      x: 0
    };
    kept3.set(path, mine2);
    const [file, setFile] = createSignal2(mine2.file), [y, setY] = createSignal2(mine2.y), [x, setX] = createSignal2(mine2.x), [box6, setBox2] = createSignal2({
      w: 0,
      h: 0
    });
    const [seat, setSeat] = createSignal2(0), [news3, setNews] = createSignal2(0), [open3, setOpen] = createSignal2(false), [counted, setCounted] = createSignal2(0), [tip, setTip] = createSignal2(null);
    const rows2 = () => file()?.rows ?? 0, heads = () => file()?.columns ?? [];
    const spots2 = createMemo2(() => lay(heads(), rows2(), box6().w)), high5 = createMemo2(() => heightOf(rows2())), room3 = () => Math.max(0, box6().h - spots2().head - EDGE2);
    const first5 = createMemo2(() => Math.max(0, Math.floor(y() / ROW3) - NEAR2)), last3 = createMemo2(() => Math.min(rows2(), Math.ceil((y() + room3()) / ROW3) + NEAR2));
    const seen4 = createMemo2(() => edges(spots2(), x(), box6().w)), from4 = () => seen4()[0], to = () => seen4()[1];
    const lines3 = createMemo2(() => Array.from({ length: Math.max(0, last3() - first5()) }, (_, i) => first5() + i)), across2 = createMemo2(() => Array.from({ length: Math.max(0, to() - from4()) }, (_, i) => from4() + i));
    let area2, hint, gone2 = false, busy2 = false, counting = false, top3 = 0, still2 = 0, rest = 0, drag = null;
    const end2 = () => Math.max(0, untrack(rows2) * ROW3 - untrack(room3));
    function go2(to2, left4 = untrack(x)) {
      if (!area2) return;
      const at6 = Math.min(Math.max(0, to2), end2());
      area2.scrollTop = top3 = drawnTop(at6, end2(), untrack(high5) - untrack(room3));
      area2.scrollLeft = left4;
      setSeat(top3 = area2.scrollTop);
      setY(at6);
      setX(area2.scrollLeft);
      flush();
      after();
    }
    function moved6() {
      if (gone2 || !area2?.isConnected) return;
      const next2 = scrolled(untrack(y), area2.scrollTop - top3, end2(), untrack(rows2) * ROW3 === untrack(high5) ? area2.scrollTop : void 0);
      setSeat(top3 = area2.scrollTop);
      setY(next2);
      setX(area2.scrollLeft);
      flush();
      after();
      clearTimeout(still2);
      if (untrack(rows2) * ROW3 > MOST6) still2 = window.setTimeout(() => {
        if (!drag) go2(untrack(y));
      }, 150);
    }
    function after() {
      mine2.y = untrack(y);
      mine2.x = untrack(x);
      void read2();
      clearTimeout(rest);
      rest = window.setTimeout(() => void count3(), REST3);
    }
    async function begin() {
      const had = untrack(file), got2 = await ask({
        type: "table_open",
        path,
        was: had?.stamp
      });
      if (gone2 || got2.same) return;
      if (got2.why || !got2.columns) {
        mine2.file = null;
        fails(got2.why ?? "This table couldn't be read.");
        return;
      }
      const now6 = {
        stamp: got2.stamp,
        rows: got2.rows ?? 0,
        notes: got2.notes ?? [],
        columns: got2.columns
      };
      mine2.blocks.clear();
      mine2.looks.clear();
      mine2.bars.clear();
      setCounted((n3) => n3 + 1);
      setTip(null);
      mine2.file = now6;
      setFile(now6);
      says4(now6);
      flush();
      go2(mine2.y, mine2.x);
    }
    const says4 = (f) => {
      setSize({
        path,
        text: `${f.rows.toLocaleString("en")} ${f.rows === 1 ? "row" : "rows"}, ${f.columns.length.toLocaleString("en")} ${f.columns.length === 1 ? "column" : "columns"}`
      });
    };
    async function read2() {
      if (busy2 || gone2) return;
      busy2 = true;
      for (let tries = 0; tries < 50 && !gone2; tries++) {
        const now6 = untrack(file), want2 = now6 && wanted(mine2.blocks, untrack(first5), untrack(last3), untrack(from4), untrack(to), now6);
        if (!now6 || !want2) break;
        const got2 = await ask({
          type: "table_rows",
          path,
          was: now6.stamp,
          from: want2.from,
          to: want2.to,
          columns: want2.columns
        });
        if (gone2 || now6 !== untrack(file)) continue;
        if (got2.changed) {
          void begin();
          break;
        }
        if (!got2.rows) {
          fails(got2.why ?? "These rows couldn't be read.");
          break;
        }
        const block = fetched(want2, got2.rows, got2.void ?? []);
        for (const [i, look4] of looks(block, now6.columns)) if (!mine2.looks.has(i)) mine2.looks.set(i, look4);
        mine2.blocks.delete(want2.key);
        mine2.blocks.set(want2.key, block);
        for (const old2 of [...mine2.blocks.keys()].slice(0, -KEPT)) mine2.blocks.delete(old2);
        setNews((n3) => n3 + 1);
        flush();
        tries = 0;
      }
      busy2 = false;
    }
    async function count3() {
      const now6 = untrack(file);
      if (counting || gone2 || !now6) return;
      if (busy2) {
        rest = window.setTimeout(() => void count3(), REST3);
        return;
      }
      const columns2 = untrack(() => [0, ...across2()]).filter((i) => i < now6.columns.length && !mine2.bars.has(i)).slice(0, ONCE);
      if (!columns2.length) return;
      counting = true;
      const got2 = await ask({
        type: "table_bars",
        path,
        was: now6.stamp,
        columns: columns2
      });
      counting = false;
      if (gone2) return;
      if (now6 === untrack(file)) {
        if (got2.changed) {
          void begin();
          return;
        }
        if (!got2.bars) return;
        for (const [i, b] of got2.bars) mine2.bars.set(i, b);
        setCounted((n3) => n3 + 1);
        flush();
      }
      void count3();
    }
    const cell = (row, col) => {
      news3();
      const block = mine2.blocks.get(blockOf(row, col)), head = heads()[col], i = row % ROWS2, k = col % COLS, lost2 = block?.void.get(`${i},${k}`);
      return !block || !head ? {
        text: "",
        void: false
      } : lost2 !== void 0 ? {
        text: shownAs(lost2, head, void 0),
        void: true
      } : {
        text: shownAs(block.rows[i]?.[k] ?? null, head, mine2.looks.get(col)),
        void: false
      };
    };
    function key4(e) {
      if (e.altKey || e.target !== area2) return;
      const page5 = Math.max(ROW3, Math.floor(untrack(room3) / ROW3 - 1) * ROW3), far = e.ctrlKey || e.metaKey, at6 = untrack(y), left4 = untrack(x), side2 = untrack(spots2);
      const next2 = {
        ArrowDown: () => go2(at6 + ROW3),
        ArrowUp: () => go2(at6 - ROW3),
        PageDown: () => go2(at6 + page5),
        PageUp: () => go2(at6 - page5),
        ArrowRight: () => go2(at6, left4 + 80),
        ArrowLeft: () => go2(at6, left4 - 80),
        Home: () => far ? go2(0, 0) : go2(at6, 0),
        End: () => far ? go2(end2(), left4) : go2(at6, side2.wide)
      }[e.key];
      if (!next2 || far && e.key !== "Home" && e.key !== "End") return;
      e.preventDefault();
      next2();
    }
    const bars2 = createMemo2(() => ({
      down: thumb(y(), rows2() * ROW3, room3()),
      side: thumb(x(), spots2().wide, box6().w)
    }));
    const Bar_ = (q) => createComponent(Show, {
      get when() {
        return memo(() => {
          return !!q.down;
        })() ? bars2().down : bars2().side;
      },
      children: (b) => (() => {
        var _el$ = _tmpl$80();
        var _el$2 = _el$.firstChild;
        _el$.addEventListener("pointercancel", () => {
          drag = null;
        });
        _el$.addEventListener("pointerup", () => {
          drag = null;
          after();
        });
        _el$.addEventListener("pointermove", (e) => {
          if (drag) slide(drag.down, drag.was + (drag.down ? e.clientY : e.clientX) - drag.at);
        });
        _el$.addEventListener("pointerdown", (e) => {
          if (e.button) return;
          e.preventDefault();
          e.currentTarget.setPointerCapture(e.pointerId);
          const r = e.currentTarget.getBoundingClientRect(), at6 = q.down ? e.clientY - r.top : e.clientX - r.left, t = untrack(b);
          if (at6 < t.at || at6 > t.at + t.long) slide(q.down, at6 - t.long / 2);
          drag = {
            down: q.down,
            at: q.down ? e.clientY : e.clientX,
            was: untrack(b).at
          };
          area2?.focus({ preventScroll: true });
        });
        effect2(() => {
          return {
            e: readShallow(["dt-bar", q.down ? "down" : "side"]),
            t: readShallow(q.down ? { top: spots2().head + "px" } : {}),
            a: readShallow(q.down ? {
              top: b().at + "px",
              height: b().long + "px"
            } : {
              left: b().at + "px",
              width: b().long + "px"
            })
          };
        }, ({ e, t, a }, _p$) => {
          className(_el$, e, _p$?.e);
          style(_el$, t, _p$?.t);
          style(_el$2, a, _p$?.a);
        });
        return _el$;
      })()
    });
    function slide(down, at6) {
      const t = untrack(() => down ? bars2().down : bars2().side);
      if (!t) return;
      const part5 = Math.min(1, Math.max(0, at6 / t.way));
      if (down) go2(part5 * end2());
      else go2(untrack(y), part5 * (untrack(spots2).wide - untrack(box6).w));
    }
    const its3 = {
      focus: () => area2?.focus({ preventScroll: true }),
      again: () => void begin()
    };
    onSettled(() => {
      const el = area2;
      if (!el) return void 0;
      const sizes = new ResizeObserver(() => {
        setBox2({
          w: el.clientWidth,
          h: el.clientHeight
        });
        flush();
        go2(untrack(y));
      });
      sizes.observe(el);
      now3 = its3;
      const had = untrack(file);
      if (had) says4(had);
      void begin();
      return () => {
        sizes.disconnect();
      };
    });
    onCleanup(() => {
      gone2 = true;
      clearTimeout(still2);
      clearTimeout(rest);
      if (now3 === its3) now3 = void 0;
    });
    const Number_ = (q) => (() => {
      var _el$3 = _tmpl$226();
      insert(_el$3, () => {
        return (q.row + 1).toLocaleString("en");
      });
      return _el$3;
    })();
    const Cell = (q) => {
      const c = createMemo2(() => cell(q.row, q.col));
      var _el$4 = _tmpl$319();
      insert(_el$4, () => {
        return c().text;
      });
      effect2(() => {
        return {
          e: !!(heads()[q.col]?.kind === "number"),
          t: !!q.key,
          a: !!c().void,
          o: q.col + 2,
          i: spots2().wides[q.col] + "px"
        };
      }, ({ e, t, a, o, i }, _p$) => {
        e !== _p$?.e && _el$4.classList.toggle("r", e);
        t !== _p$?.t && _el$4.classList.toggle("key", t);
        a !== _p$?.a && _el$4.classList.toggle("void", a);
        o !== _p$?.o && setAttribute(_el$4, "aria-colindex", o);
        i !== _p$?.i && setStyleProperty(_el$4, "width", i);
      });
      return _el$4;
    };
    function show5(x2, text3) {
      setTip({
        x: x2,
        text: text3
      });
      flush();
      const half = (hint?.offsetWidth ?? 0) / 2 + 4, wide4 = untrack(box6).w;
      setTip({
        x: Math.max(half, Math.min(wide4 - half, x2)),
        text: text3
      });
      flush();
    }
    const BarsOf = (q) => {
      const all3 = createMemo2(() => {
        counted();
        const b = mine2.bars.get(q.col);
        return b ? barred(b, (spots2().wides[q.col] ?? 0) - 20) : b;
      });
      var _el$5 = _tmpl$416();
      _el$5.addEventListener("pointerleave", () => setTip(null));
      insert(_el$5, (() => {
        var _c$ = memo(() => {
          return all3() !== void 0;
        });
        return () => {
          return _c$() ? createComponent(For, {
            get each() {
              return all3() ?? [];
            },
            children: (b) => (() => {
              var _el$7 = _tmpl$612();
              var _el$8 = _el$7.firstChild;
              _el$7.addEventListener("pointerenter", (e) => {
                const r = e.currentTarget.getBoundingClientRect(), o = e.currentTarget.closest(".dt-box")?.getBoundingClientRect();
                show5(r.left + r.width / 2 - (o?.left ?? 0), b.says);
              });
              effect2(() => {
                return {
                  e: b.left + "px",
                  t: b.wide + "px",
                  a: b.high + "px"
                };
              }, ({ e, t, a }, _p$) => {
                e !== _p$?.e && setStyleProperty(_el$7, "left", e);
                t !== _p$?.t && setStyleProperty(_el$7, "width", t);
                a !== _p$?.a && setStyleProperty(_el$8, "height", a);
              });
              return _el$7;
            })()
          }) : _tmpl$512();
        };
      })());
      return _el$5;
    };
    const Top = (q) => createComponent(Show, {
      get when() {
        return heads()[q.col];
      },
      children: (c) => (() => {
        var _el$9 = _tmpl$711();
        var _el$10 = _el$9.firstChild;
        var _el$11 = _el$10.firstChild;
        var _el$12 = _el$10.nextSibling;
        var _el$13 = _el$12.firstChild;
        insert(_el$10, createComponent(FileIcon, { get name() {
          return c().kind;
        } }), _el$11);
        insert(_el$11, () => {
          return c().name;
        });
        insert(_el$9, createComponent(BarsOf, { get col() {
          return q.col;
        } }), _el$12);
        insert(_el$13, () => {
          return inside2(c());
        });
        insert(_el$12, createComponent(Show, {
          get when() {
            return gaps(c(), rows2());
          },
          children: (text3) => (() => {
            var _el$14 = _tmpl$810();
            insert(_el$14, text3);
            return _el$14;
          })()
        }), null);
        effect2(() => {
          return {
            e: !!q.key,
            t: q.col + 2,
            a: spots2().wides[q.col] + "px"
          };
        }, ({ e, t, a }, _p$) => {
          e !== _p$?.e && _el$9.classList.toggle("key", e);
          t !== _p$?.t && setAttribute(_el$9, "aria-colindex", t);
          a !== _p$?.a && setStyleProperty(_el$9, "width", a);
        });
        return _el$9;
      })()
    });
    var _el$15 = _tmpl$910();
    var _el$16 = _el$15.firstChild;
    var _el$17 = _el$16.firstChild;
    var _el$18 = _el$17.nextSibling;
    var _el$19 = _el$18.nextSibling;
    var _el$20 = _el$19.nextSibling;
    var _el$21 = _el$16.nextSibling;
    insert(_el$15, (() => {
      var _c$2 = memo(() => {
        return !file();
      });
      return () => {
        return _c$2() ? (() => {
          var _el$22 = _tmpl$109();
          var _el$23 = _el$22.firstChild;
          insert(_el$23, () => {
            return p.name;
          }, null);
          return _el$22;
        })() : void 0;
      };
    })(), _el$16);
    _el$17.addEventListener("keydown", key4);
    _el$17.addEventListener("scroll", moved6);
    ref(() => {
      return (el) => {
        area2 = el;
      };
    }, _el$17);
    insert(_el$17, (() => {
      var _c$3 = memo(() => {
        return !!file();
      });
      return () => {
        return _c$3() ? (() => {
          var _el$25 = _tmpl$119();
          var _el$26 = _el$25.firstChild;
          var _el$27 = _el$26.firstChild;
          var _el$29 = _el$27.nextSibling;
          var _el$30 = _el$26.nextSibling;
          insert(_el$27, createComponent(Top, {
            col: 0,
            key: true
          }), null);
          insert(_el$26, createComponent(For, {
            get each() {
              return across2();
            },
            children: (c) => createComponent(Top, { col: c })
          }), null);
          insert(_el$30, createComponent(For, {
            get each() {
              return lines3();
            },
            children: (row) => (() => {
              var _el$31 = _tmpl$126();
              var _el$32 = _el$31.firstChild;
              var _el$33 = _el$32.firstChild;
              var _el$34 = _el$33.nextSibling;
              var _el$35 = _el$32.nextSibling;
              setAttribute(_el$31, "aria-rowindex", row + 2);
              insert(_el$32, createComponent(Number_, { row }), _el$33);
              insert(_el$32, createComponent(Cell, {
                row,
                col: 0,
                key: true
              }), _el$34);
              insert(_el$31, createComponent(For, {
                get each() {
                  return across2();
                },
                children: (c) => createComponent(Cell, {
                  row,
                  col: c
                })
              }), null);
              effect2(() => {
                return {
                  e: spots2().stay + "px",
                  t: (spots2().at[from4()] ?? 0) + "px"
                };
              }, ({ e, t }, _p$) => {
                e !== _p$?.e && setStyleProperty(_el$32, "width", e);
                t !== _p$?.t && setStyleProperty(_el$35, "width", t);
              });
              return _el$31;
            })()
          }));
          effect2(() => {
            return {
              e: spots2().wide + "px",
              t: high5() + spots2().head + EDGE2 + "px",
              a: spots2().head + "px",
              o: spots2().stay + "px",
              i: (spots2().at[from4()] ?? 0) + "px",
              n: spots2().head + seat() - y() + first5() * ROW3 + "px"
            };
          }, ({ e, t, a, o, i, n: n3 }, _p$) => {
            e !== _p$?.e && setStyleProperty(_el$25, "width", e);
            t !== _p$?.t && setStyleProperty(_el$25, "height", t);
            a !== _p$?.a && setStyleProperty(_el$26, "height", a);
            o !== _p$?.o && setStyleProperty(_el$27, "width", o);
            i !== _p$?.i && setStyleProperty(_el$29, "width", i);
            n3 !== _p$?.n && setStyleProperty(_el$30, "top", n3);
          });
          return _el$25;
        })() : void 0;
      };
    })());
    insert(_el$16, (() => {
      var _c$4 = memo(() => {
        return !!tip();
      });
      return () => {
        return _c$4() ? (() => {
          var _el$36 = _tmpl$136();
          ref(() => {
            return (el) => {
              hint = el;
            };
          }, _el$36);
          insert(_el$36, () => {
            return tip().text;
          });
          effect2(() => {
            return {
              e: tip().x + "px",
              t: spots2().head + 4 + "px"
            };
          }, ({ e, t }, _p$) => {
            e !== _p$?.e && setStyleProperty(_el$36, "--x", e);
            t !== _p$?.t && setStyleProperty(_el$36, "top", t);
          });
          return _el$36;
        })() : void 0;
      };
    })(), _el$18);
    insert(_el$16, createComponent(Bar_, { down: true }), _el$19);
    insert(_el$16, createComponent(Bar_, { down: false }), _el$20);
    insert(_el$15, (() => {
      var _c$5 = memo(() => {
        return !!file()?.notes.length;
      });
      return () => {
        return _c$5() ? (() => {
          var _el$37 = _tmpl$145();
          var _el$38 = _el$37.firstChild;
          var _el$39 = _el$38.nextSibling;
          _el$37.addEventListener("click", () => {
            setOpen((v) => !v);
            flush();
          });
          insert(_el$37, createComponent(FileIcon, { name: "warn" }), _el$38);
          insert(_el$38, createComponent(For, {
            get each() {
              return memo(() => {
                return !!open3();
              })() ? file()?.notes ?? [] : file()?.notes.slice(0, 1) ?? [];
            },
            children: (n3) => (() => {
              var _el$40 = _tmpl$810();
              insert(_el$40, n3);
              return _el$40;
            })()
          }));
          insert(_el$37, (() => {
            var _c$6 = memo(() => {
              return !!(!open3() && (file()?.notes.length ?? 0) > 1);
            });
            return () => {
              return _c$6() ? (() => {
                var _el$41 = _tmpl$154();
                insert(_el$41, () => {
                  return (file()?.notes.length ?? 1) - 1;
                }, null);
                return _el$41;
              })() : void 0;
            };
          })(), _el$39);
          effect2(() => {
            return {
              e: !!open3(),
              t: open3() ? "true" : "false"
            };
          }, ({ e, t }, _p$) => {
            e !== _p$?.e && _el$37.classList.toggle("open", e);
            t !== _p$?.t && setAttribute(_el$37, "aria-expanded", t);
          });
          return _el$37;
        })() : void 0;
      };
    })(), _el$21);
    effect2(() => {
      return {
        e: p.name,
        t: rows2() + 1,
        a: heads().length + 1
      };
    }, ({ e, t, a }, _p$) => {
      e !== _p$?.e && setAttribute(_el$17, "aria-label", e);
      t !== _p$?.t && setAttribute(_el$17, "aria-rowcount", t);
      a !== _p$?.a && setAttribute(_el$17, "aria-colcount", a);
    });
    return _el$15;
  }
  hear("project", forgetTables);

  // src/app/Files.tsx
  var _tmpl$81 = /* @__PURE__ */ template(`<span class=fv-stats><span class=stat-add></span><span class=stat-del>`);
  var _tmpl$227 = /* @__PURE__ */ template(`<button type=button><!><!>`);
  var _tmpl$320 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$417 = /* @__PURE__ */ template(`<span class=fv-turn role=group aria-label="What to show"><!><!>`);
  var _tmpl$513 = /* @__PURE__ */ template(`<div class=fv-path><span class=fv-title><b></b></span><!><!><!><!><!>`);
  var _tmpl$613 = /* @__PURE__ */ template(`<span><bdi> /`);
  var _tmpl$712 = /* @__PURE__ */ template(`<span class=fv-many>`);
  var _tmpl$811 = /* @__PURE__ */ template(`<span class=fv-turn role=group aria-label="How to show it"><!><!>`);
  var _tmpl$911 = /* @__PURE__ */ template(`<div class=fv-body tabindex=-1><!><!><!><!><!><!><!>`);
  var _tmpl$1010 = /* @__PURE__ */ template(`<div class=fv-picture><img>`);
  var _tmpl$1110 = /* @__PURE__ */ template(`<div class=fv-why><p>`);
  var [at2, setAt] = createSignal2(null);
  var [body, setBody] = createSignal2(null);
  var [texts, setTexts] = createSignal2(/* @__PURE__ */ new Set());
  var asText = (path, on2) => {
    setTexts((was) => {
      const all3 = new Set(was);
      if (on2) all3.add(path);
      else all3.delete(path);
      return all3;
    });
    flush();
  };
  var tabled = () => {
    const b = body(), path = b?.chart && b.key.startsWith("file ") ? b.key.slice(5) : "";
    return texts().has(path) ? "" : path;
  };
  var analysed = () => {
    const b = body(), path = b?.analysis && b.key.startsWith("file ") ? b.key.slice(5) : "";
    return texts().has(path) ? "" : path;
  };
  var openAgain = () => {
  };
  var [changes, setChanges] = createSignal2([]);
  var waiting3 = /* @__PURE__ */ new Set();
  var cards = /* @__PURE__ */ new Map();
  var root2 = document.createElement("div");
  var page3 = document.body.classList;
  var folder = "";
  var worktree = "";
  var turn3 = 0;
  var before2 = null;
  var str2 = (x) => typeof x === "string" ? x : "";
  var card = (m) => m.id === void 0 ? "" : String(m.id);
  var num3 = (x) => typeof x === "number" && x > 0 ? Math.floor(x) : 0;
  var obj2 = (x) => typeof x === "object" && x ? Object.fromEntries(Object.entries(x)) : {};
  function short3(path) {
    const home2 = [worktree, folder].find((f) => f && path.startsWith(f + "/"));
    return home2 ? path.slice(home2.length + 1) : path;
  }
  var changeOf = (path) => changes().find((c) => c.path === short3(path));
  function go(next2, still2 = false) {
    const same3 = openTabs().find((t) => short3(t.path) === short3(next2.path ?? ""));
    if (same3) next2 = {
      ...next2,
      path: same3.path
    };
    if (coversFile()) hideTerminal();
    closeRun(false);
    if (!at2()) {
      before2 = document.activeElement;
      page3.add("fv-open");
      window.dispatchEvent(new Event("mentat-side"));
    }
    if (page3.contains("set-open")) tell({
      type: "chats_act",
      act: "open",
      id: ""
    });
    if ((at2()?.card ?? "") !== (next2.card ?? "")) tell({
      type: "diff_shown",
      id: cards.get(next2.card ?? "")?.id ?? ""
    });
    setAt({
      path: "",
      line: 0,
      near: 0,
      card: "",
      ...next2
    });
    if (next2.path) show3(next2.path, next2.view, next2.card ?? "", Boolean(next2.chart) || next2.view === "copy" || typedIn(next2.path), next2.chart);
    onlyOpen(openTabs().map((t) => t.path));
    if (next2.view === "file" && (next2.line || typedIn(next2.path ?? ""))) asText(next2.path ?? "", true);
    flush();
    remember();
    if (body()?.file && body()?.key === "file " + next2.path && (next2.line || next2.near)) editing()?.show(next2.line || next2.near || 0, Boolean(next2.line));
    if (!still2) focusView();
    if (next2.chart) {
      turn3++;
      setBody(null);
      flush();
      return;
    }
    if (next2.view === "copy") {
      turn3++;
      setBody(null);
      flush();
      return;
    }
    void load2();
    if (next2.path) tell({
      type: "file_shown",
      path: short3(next2.path)
    });
  }
  var focusView = () => {
    const now6 = at2();
    if (!now6 || body()?.key !== now6.view + " " + now6.path) root2.querySelector(".fv-body")?.focus();
    else focusBody();
  };
  var focusBody = () => {
    if (tabled()) focusTable();
    else if (!analysed() && body()?.file) editing()?.focus();
    else if (body()?.sheet) focusText();
    else root2.querySelector(".fv-body")?.focus();
  };
  var holds = () => {
    const el = document.activeElement;
    return el === document.body || root2.contains(el) && !el?.closest(".fv-tabs");
  };
  function column2() {
    page3.toggle("fv-open", Boolean(at2()) || terminalOn() || runOpen());
    window.dispatchEvent(new Event("mentat-side"));
  }
  var focusFile = () => focusView();
  function close2(back3 = true) {
    const path = at2()?.path;
    if (path === void 0) return;
    if (at2()?.card) tell({
      type: "diff_shown",
      id: ""
    });
    turn3++;
    setAt(null);
    setBody(null);
    flush();
    column2();
    remember();
    left3(path);
    if (back3) (before2 instanceof HTMLElement && before2 !== document.body && before2.isConnected && before2.offsetParent ? before2 : document.getElementById("input"))?.focus({ preventScroll: true });
  }
  var toTab = (t, still2 = false) => {
    if (t && t.path !== at2()?.path) go({
      view: t.view,
      path: t.path,
      card: its2(t),
      ...t.chart ? { chart: t.chart } : {}
    }, still2);
  };
  var its2 = (t) => waiting3.has(t.card) && short3(cards.get(t.card)?.path ?? "") === short3(t.path) ? t.card : "";
  function closeTab(path = at2()?.path ?? "") {
    if (!tabOf(path)) return;
    if (path.startsWith(COPY)) {
      copying()?.stop();
      return;
    }
    const shown6 = at2()?.path === path, next2 = take(path);
    forget(path);
    forgetTable(short3(path));
    asText(path, false);
    onlyOpen(openTabs().map((t) => t.path));
    if (shown6) {
      if (next2) toTab(next2);
      else close2();
    } else focusView();
    left3(path);
    remember();
  }
  function showCopy(name) {
    go({
      view: "copy",
      path: COPY + name
    }, true);
  }
  function endCopy(name, stays2 = false) {
    const path = COPY + name, shown6 = at2()?.path === path, next2 = discard(path);
    if (shown6 && !stays2) {
      if (next2) toTab(next2);
      else close2();
    }
    return shown6;
  }
  function endTab(path) {
    const shown6 = at2()?.path === path, next2 = discard(path);
    forget(path, true);
    unsaved2.delete(path);
    if (shown6) {
      if (next2) toTab(next2);
      else close2();
    }
    remember();
  }
  var nextTab = (step2) => {
    const now6 = at2();
    if (now6) toTab(beside2(now6.path, step2));
  };
  var tabAt = (n3) => {
    if (at2()) toTab(openTabs()[n3]);
  };
  var tabBefore = () => {
    if (at2()) toTab(usedBefore());
  };
  var tabBack = () => toTab(takeBack());
  var keepTab = () => {
    keep(at2()?.path ?? "");
    remember();
  };
  function turnColumn() {
    if (at2() || terminalOn() || runOpen()) {
      closeRun();
      hideTerminal();
      close2();
    } else if (lastUsed()) toTab(lastUsed());
    else if (terminalRuns()) turnTerminal();
  }
  var TABS = "mentat-tabs";
  var ghost = false;
  var unsaved2 = /* @__PURE__ */ new Set();
  function setGhost(on2) {
    ghost = on2;
    if (!on2) for (const path of unsaved2) {
      const shown6 = at2()?.path === path, next2 = discard(path);
      forget(path, true);
      if (shown6) {
        if (next2) toTab(next2);
        else close2();
      }
    }
    if (!on2) {
      unsaved2.clear();
      remember();
    }
  }
  var owed = null;
  function remember() {
    if (folder) sessionStorage.setItem(TABS, JSON.stringify({
      folder,
      on: unsaved2.has(at2()?.path ?? "") ? "" : at2()?.path ?? "",
      tabs: openTabs().filter((t) => !unsaved2.has(t.path) && t.view !== "copy")
    }));
  }
  function backAgain() {
    let was;
    try {
      was = obj2(JSON.parse(sessionStorage.getItem(TABS) ?? ""));
    } catch {
      return;
    }
    if (was.folder !== folder || !Array.isArray(was.tabs) || openTabs().length) return;
    setAll(was.tabs.map(obj2).flatMap((t) => {
      const chart2 = chartOf(t.chart);
      if (t.view === "chart") return chart2 ? [{
        path: chartKey(chart2),
        view: "chart",
        card: "",
        keep: true,
        chart: chart2
      }] : [];
      return [{
        path: str2(t.path),
        view: t.view === "change" ? "change" : "file",
        card: str2(t.card),
        keep: t.keep === true
      }];
    }));
    const shown6 = tabOf(str2(was.on));
    if (!shown6 || page3.contains("side-open") && !terminalOn()) return;
    if (shown6.card && !its2(shown6)) owed = shown6;
    else toTab(shown6, true);
  }
  function openFile(path, line = 0) {
    if (path) go({
      view: "file",
      path,
      line,
      near: line
    });
  }
  function openChange(path) {
    go({
      view: "change",
      path
    });
  }
  var openPath = () => {
    const now6 = at2();
    return now6 && !now6.chart ? short3(now6.path) : "";
  };
  var columnUsed = () => Boolean(at2());
  function turnTo(view2, line = 0) {
    const now6 = at2(), sheet = body()?.sheet;
    if (now6 && now6.view !== view2) go({
      ...now6,
      view: view2,
      line: 0,
      near: line || (sheet ? topLine(sheet) : editing()?.top() ?? 0)
    });
  }
  function toEditor() {
    const now6 = at2();
    if (now6) post({
      type: "editor_open",
      path: now6.path
    });
  }
  async function load2() {
    const now6 = at2(), mine2 = ++turn3;
    if (!now6 || now6.chart || now6.view === "copy") return;
    const key4 = now6.view + " " + now6.path;
    const show5 = (b) => {
      if (mine2 !== turn3) return;
      const was = body(), same3 = was?.key === key4 ? was : void 0, held4 = holds();
      if (same3 && tabled()) {
        setBody({
          ...b,
          key: key4
        });
        flush();
        readAgain();
        return;
      }
      if (same3 && analysed()) {
        setBody({
          ...b,
          key: key4
        });
        flush();
        openAgain();
        return;
      }
      if (same3?.file && b.file) {
        give(now6.path, b.file.got);
        return;
      }
      if (same3?.sheet && b.sheet && same3.sheet.texts.join("\n") === b.sheet.texts.join("\n")) return;
      if (!same3) lines2 = /* @__PURE__ */ new Map();
      setBody({
        ...b,
        key: key4
      });
      flush();
      if (b.sheet && same3?.sheet) stayAt(same3.sheet, b.sheet);
      else if (b.sheet) startAt(b.sheet, now6.near ? b.sheet.row(now6.near) : 0);
      if (held4 && !same3) focusView();
    };
    if (now6.view === "file") {
      await calm3(now6.path);
      const saves = savesOf(now6.path), wait2 = ask({
        type: "file",
        path: now6.path
      }), list5 = loadChanges(), got2 = await wait2;
      await calm3(now6.path);
      if (mine2 !== turn3) return;
      if (saves !== savesOf(now6.path)) {
        void load2();
        return;
      }
      if (got2.text !== void 0) show5({
        file: {
          path: now6.path,
          got: {
            ...got2,
            text: got2.text
          }
        },
        more: got2.more ?? false,
        chart: got2.chart,
        analysis: got2.analysis
      });
      else if (got2.picture?.startsWith("data:image/")) show5({ picture: got2.picture });
      else {
        const kept5 = gone(now6.path, got2.why ?? "");
        await list5;
        if (mine2 !== turn3) return;
        if (kept5 && kept5 !== "open") show5({ file: {
          path: now6.path,
          got: kept5
        } });
        else if (!kept5 && changeOf(now6.path)?.state === "deleted") {
          turnTo("change");
          return;
        } else if (!kept5) show5({
          why: got2.why || "That file can't be shown here.",
          chart: got2.chart
        });
      }
      await list5;
      await loadMarks();
    } else {
      const wait2 = now6.card ? {
        diff: cards.get(now6.card)?.diff,
        why: ""
      } : ask({
        type: "change",
        path: now6.path
      });
      void loadChanges();
      const got2 = await wait2;
      const rows2 = parseDiff(got2.diff ?? "");
      show5(rows2.length ? { sheet: diffSheet(rows2, now6.path) } : { why: got2.why || (/^(Binary files|GIT binary)/m.test(got2.diff ?? "") ? "This change isn't text." : /^((new|deleted) file mode |@@ -0,0 \+1,0 @@)/m.test(got2.diff ?? "") ? "An empty file." : got2.diff ? "No line changed, only the file's name or rights." : "Nothing changed in this file.") });
    }
  }
  async function loadMarks() {
    const now6 = at2(), mine2 = turn3;
    if (now6?.view !== "file") return;
    const diff = changeOf(now6.path) ? (await ask({
      type: "change",
      path: now6.path
    })).diff : "";
    if (mine2 === turn3) {
      lines2 = marksOf(parseDiff(diff ?? ""));
      mark2(now6.path, lines2);
    }
  }
  var lines2 = /* @__PURE__ */ new Map();
  var listed = 0;
  async function loadChanges() {
    const mine2 = ++listed, got2 = await ask({ type: "changes" });
    if (mine2 !== listed) return;
    setChanges(got2.files ?? []);
    flush();
  }
  function marksOf(rows2) {
    const out = /* @__PURE__ */ new Map();
    rows2.forEach((r, i) => {
      if (r.kind === "add") out.set(r.now, "new");
      else if (r.kind === "del" && rows2[i + 1]?.kind !== "del" && !out.has(r.now)) out.set(i + 1 < rows2.length ? r.now : Math.max(1, r.now - 1), "gone");
    });
    return out;
  }
  var LARGE = "mentat-large";
  var [large2, setLarge] = createSignal2(false);
  function setSize2(on2) {
    setLarge(on2);
    flush();
    page3.toggle("fv-large", on2);
    sessionStorage.setItem(LARGE, on2 ? "1" : "0");
    window.dispatchEvent(new Event("resize"));
  }
  function turnText(path, on2) {
    asText(path, on2);
    pressed = on2 ? "" : path;
    if (on2) void load2();
    focusView();
  }
  var pressed = "";
  function noTable(path, why3) {
    if (body()?.key !== "file " + path) return;
    if (!body()?.file) setBody((b) => b && {
      ...b,
      why: why3
    });
    else if (pressed === path) notice({
      text: why3,
      level: "warn"
    });
    pressed = "";
    asText(path, true);
    if (holds()) focusView();
  }
  var nameOf4 = (path) => path.split(/[\\/]/).pop() || path;
  var folderOf2 = (path) => path.split(/[\\/]/).slice(0, -1).join("/") || (path.startsWith("/") ? "/" : "");
  var Stats2 = (p) => (() => {
    var _el$ = _tmpl$81();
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
  var Button2 = (p) => (() => {
    var _el$4 = _tmpl$227();
    var _el$5 = _el$4.firstChild;
    var _el$6 = _el$5.nextSibling;
    _el$4.addEventListener("click", () => p.press());
    insert(_el$4, createComponent(FileIcon, { get name() {
      return p.icon;
    } }), _el$5);
    insert(_el$4, (() => {
      var _c$3 = memo(() => {
        return !!p.word;
      });
      return () => {
        return _c$3() ? (() => {
          var _el$7 = _tmpl$320();
          insert(_el$7, () => {
            return p.word;
          });
          return _el$7;
        })() : void 0;
      };
    })(), _el$6);
    effect2(() => {
      return {
        e: readShallow(["fv-btn", p.cls]),
        t: p.word ?? p.tip.split(/\n| \(/)[0],
        a: p.on === void 0 ? void 0 : p.on ? "true" : "false",
        o: p.tip
      };
    }, ({ e, t, a, o }, _p$) => {
      className(_el$4, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$4, "aria-label", t);
      a !== _p$?.a && setAttribute(_el$4, "aria-pressed", a);
      o !== _p$?.o && setAttribute(_el$4, "data-tip", o);
    });
    return _el$4;
  })();
  function change(at6) {
    const asks = cards.get(at6.card);
    if (!asks) return changeOf(at6.path);
    const rows2 = parseDiff(asks.diff), n3 = (kind) => rows2.filter((r) => r.kind === kind).length;
    return {
      state: /^@@ -0,0 /m.test(asks.diff) ? "new" : "edited",
      added: n3("add"),
      removed: n3("del")
    };
  }
  var Turn = (p) => {
    const choice = createMemo2(() => {
      const c = change(p.at);
      return Boolean(c && c.state !== "deleted" && !(p.at.card && c.state === "new"));
    });
    var _el$8 = _tmpl$417();
    var _el$9 = _el$8.firstChild;
    var _el$10 = _el$9.nextSibling;
    insert(_el$8, createComponent(Button2, {
      icon: "change",
      tip: "Change",
      get on() {
        return p.at.view === "change";
      },
      press: () => turnTo("change")
    }), _el$9);
    insert(_el$8, createComponent(Button2, {
      icon: "whole",
      tip: "Whole file",
      get on() {
        return p.at.view === "file";
      },
      press: () => turnTo("file")
    }), _el$10);
    effect2(() => {
      return {
        e: !choice(),
        t: !choice()
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && _el$8.classList.toggle("none", e);
      t !== _p$?.t && setAttribute(_el$8, "inert", t);
    });
    return _el$8;
  };
  function PathRow(p) {
    const folders2 = () => folderOf2(short3(p.at.path)).split("/").filter(Boolean).join(" / ");
    var _el$11 = _tmpl$513();
    var _el$12 = _el$11.firstChild;
    var _el$13 = _el$12.firstChild;
    var _el$14 = _el$12.nextSibling;
    var _el$15 = _el$14.nextSibling;
    var _el$16 = _el$15.nextSibling;
    var _el$17 = _el$16.nextSibling;
    var _el$18 = _el$17.nextSibling;
    insert(_el$12, (() => {
      var _c$4 = memo(() => {
        return !!(analysed() !== p.at.path && folders2());
      });
      return () => {
        return _c$4() ? (() => {
          var _el$19 = _tmpl$613();
          var _el$20 = _el$19.firstChild;
          var _el$21 = _el$20.firstChild;
          insert(_el$20, folders2, _el$21);
          return _el$19;
        })() : void 0;
      };
    })(), _el$13);
    insert(_el$13, (() => {
      var _c$5 = memo(() => {
        return analysed() === p.at.path;
      });
      return () => {
        return _c$5() && analysisName(p.at.path) || nameOf4(p.at.path);
      };
    })());
    insert(_el$11, createComponent(Show, {
      get when() {
        return change(p.at);
      },
      children: (c) => createComponent(Stats2, {
        get added() {
          return c().added;
        },
        get removed() {
          return c().removed;
        }
      })
    }), _el$14);
    insert(_el$11, createComponent(Show, {
      get when() {
        return memo(() => {
          return tabled() === p.at.path;
        })() && sizeOf(short3(p.at.path));
      },
      children: (size3) => (() => {
        var _el$22 = _tmpl$712();
        insert(_el$22, size3);
        return _el$22;
      })()
    }), _el$15);
    insert(_el$11, createComponent(Show, {
      get when() {
        return memo(() => {
          return analysed() === p.at.path;
        })() && p.at.path;
      },
      keyed: true,
      children: (tab3) => createComponent(RunIt, {
        tab: tab3,
        get path() {
          return short3(tab3);
        },
        keep: keepTab
      })
    }), _el$16);
    insert(_el$11, (() => {
      var _c$6 = memo(() => {
        return !!((body()?.chart || body()?.analysis) && (body()?.file || texts().has(p.at.path)) && body()?.key === "file " + p.at.path);
      });
      return () => {
        return _c$6() ? (() => {
          var _el$23 = _tmpl$811();
          var _el$24 = _el$23.firstChild;
          var _el$25 = _el$24.nextSibling;
          insert(_el$23, createComponent(Button2, {
            get icon() {
              return body()?.analysis ? "histogram" : "table";
            },
            get tip() {
              return body()?.analysis ? "Charts" : "Table";
            },
            get on() {
              return !texts().has(p.at.path);
            },
            press: () => turnText(p.at.path, false)
          }), _el$24);
          insert(_el$23, createComponent(Button2, {
            icon: "text",
            tip: "Text",
            get on() {
              return texts().has(p.at.path);
            },
            press: () => turnText(p.at.path, true)
          }), _el$25);
          return _el$23;
        })() : void 0;
      };
    })(), _el$17);
    insert(_el$11, (() => {
      var _c$7 = memo(() => {
        return !!(body()?.chart && body()?.key === "file " + p.at.path);
      });
      return () => {
        return _c$7() ? createComponent(Button2, {
          icon: "chart",
          tip: "Chart this file",
          press: () => post({
            type: "chart_show",
            chart: {
              path: short3(p.at.path),
              what: {},
              head: "New chart"
            }
          })
        }) : void 0;
      };
    })(), _el$18);
    return _el$11;
  }
  var Large = (p) => createComponent(Button2, {
    icon: "large",
    get tip() {
      return p.tip;
    },
    get on() {
      return large2();
    },
    cls: "fv-big",
    press: () => setSize2(!large2())
  });
  var Page = () => [
    memo(() => {
      return memo(() => {
        return !!at2();
      })() ? [createComponent(Tabs, {
        get on() {
          return at2().path;
        },
        gone: (path) => changeOf(path)?.state === "deleted",
        tip: (path) => path.startsWith(COPY) ? nameOf4(path) : short3(path),
        go: toTab,
        close: closeTab,
        get children() {
          return [
            createComponent(NewsSign, {
              cls: "fv-btn tm-sign",
              lit: true
            }),
            createComponent(Turn, { get at() {
              return at2();
            } }),
            createComponent(Large, { tip: "More room for the file" }),
            createComponent(Button2, {
              icon: "close",
              get tip() {
                return at2().view === "file" ? "Close" : "Close (Esc)";
              },
              press: close2
            })
          ];
        }
      }), memo(() => {
        return memo(() => {
          return at2().view !== "copy";
        })() ? [createComponent(Show, {
          get when() {
            return !at2().chart;
          },
          get children() {
            return createComponent(PathRow, { get at() {
              return at2();
            } });
          }
        }), (() => {
          var _el$26 = _tmpl$911();
          var _el$27 = _el$26.firstChild;
          var _el$28 = _el$27.nextSibling;
          var _el$29 = _el$28.nextSibling;
          var _el$30 = _el$29.nextSibling;
          var _el$31 = _el$30.nextSibling;
          var _el$32 = _el$31.nextSibling;
          var _el$33 = _el$32.nextSibling;
          insert(_el$26, createComponent(Show, {
            get when() {
              return at2().chart;
            },
            keyed: true,
            children: (c) => createComponent(ChartTab, {
              get id() {
                return chartKey(c);
              },
              chart: c,
              end: () => endTab(chartKey(c))
            })
          }), _el$27);
          insert(_el$26, createComponent(Show, {
            get when() {
              return tabled();
            },
            keyed: true,
            children: (path) => createComponent(DataTable, {
              get path() {
                return short3(path);
              },
              get name() {
                return nameOf4(path);
              },
              fails: (why3) => noTable(path, why3)
            })
          }), _el$28);
          insert(_el$26, createComponent(Show, {
            get when() {
              return analysed();
            },
            keyed: true,
            children: (tab3) => createComponent(AnalysisView, {
              tab: tab3,
              get path() {
                return short3(tab3);
              },
              fails: (why3) => noTable(tab3, why3),
              keep: keepTab,
              at: (again5) => {
                openAgain = again5;
              }
            })
          }), _el$29);
          insert(_el$26, createComponent(Show, {
            get when() {
              return memo(() => {
                return !!(!tabled() && !analysed());
              })() ? body()?.file : !tabled() && !analysed();
            },
            keyed: true,
            children: (file) => createComponent(Text, {
              get path() {
                return file.path;
              },
              get got() {
                return file.got;
              },
              get line() {
                return at2().line;
              },
              get near() {
                return at2().near;
              },
              get more() {
                return body()?.more ?? false;
              },
              onType: keepTab,
              ready: () => {
                mark2(file.path, lines2);
                hold();
                if (holds()) focusView();
              },
              onMark: (line) => turnTo("change", line)
            })
          }), _el$30);
          insert(_el$26, createComponent(Show, {
            get when() {
              return body()?.sheet;
            },
            children: (sheet) => createComponent(FileText, {
              get sheet() {
                return sheet();
              },
              get name() {
                return nameOf4(at2().path);
              }
            })
          }), _el$31);
          insert(_el$26, createComponent(Show, {
            get when() {
              return body()?.picture;
            },
            children: (src) => (() => {
              var _el$34 = _tmpl$1010();
              var _el$35 = _el$34.firstChild;
              effect2(() => {
                return {
                  e: src(),
                  t: nameOf4(at2().path)
                };
              }, ({ e, t }, _p$) => {
                e !== _p$?.e && setAttribute(_el$35, "src", e);
                t !== _p$?.t && setAttribute(_el$35, "alt", t);
              });
              return _el$34;
            })()
          }), _el$32);
          insert(_el$26, createComponent(Show, {
            get when() {
              return memo(() => {
                return !tabled();
              })() && body()?.why;
            },
            children: (why3) => (() => {
              var _el$36 = _tmpl$1110();
              var _el$37 = _el$36.firstChild;
              insert(_el$37, why3);
              insert(_el$36, (() => {
                var _c$8 = memo(() => {
                  return !body()?.sheet;
                });
                return () => {
                  return _c$8() ? createComponent(Button2, {
                    icon: "editor",
                    tip: "Opens this file there",
                    word: "Open in my editor",
                    cls: "fv-edit",
                    press: toEditor
                  }) : void 0;
                };
              })(), null);
              return _el$36;
            })()
          }), _el$33);
          return _el$26;
        })()] : createComponent(CopyPage, {});
      })] : void 0;
    }),
    createComponent(TerminalPane, { get children() {
      return [createComponent(Show, {
        get when() {
          return !at2();
        },
        get children() {
          return createComponent(Large, { tip: "More room" });
        }
      }), createComponent(NewsSign, {
        cls: "fv-btn tm-sign",
        lit: true
      })];
    } }),
    createComponent(RunPage, { get children() {
      return [createComponent(Large, { tip: "More room for the files" }), createComponent(NewsSign, {
        cls: "fv-btn tm-sign",
        lit: true
      })];
    } })
  ];
  function key2(e) {
    const now6 = at2(), mine2 = e.target instanceof Node && root2.contains(e.target);
    if (!now6 || e.defaultPrevented || inTerminal() || runOpen() || page3.contains("set-open") || !(mine2 || e.target === document.body)) return;
    let used3 = true;
    if (e.key === "Escape") {
      if (now6.view === "file") used3 = editing()?.escape() || mine2;
      else if (closeFind()) {
      } else close2();
    } else if (!mine2) used3 = false;
    else if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && isKey(e, "f")) {
      if (body()?.sheet) openFind();
      else if (editing()) editing()?.find();
      else used3 = false;
    } else used3 = false;
    if (used3) {
      e.preventDefault();
      e.stopImmediatePropagation();
    }
  }
  function overCard() {
    const path = at2()?.path ?? "";
    if (tabOf(path)?.keep) {
      go({
        view: "file",
        path
      }, true);
      return;
    }
    const next2 = take(path);
    if (next2) toTab(next2, true);
    else close2(false);
  }
  var hold = () => {
    const its3 = new Set([...waiting3].map((id) => short3(cards.get(id)?.path ?? "")));
    asked3((path) => its3.has(short3(path)));
  };
  var soon = 0;
  var again3 = () => {
    clearTimeout(soon);
    if (at2()) soon = window.setTimeout(() => void load2(), 120);
  };
  function leave() {
    forgetAll();
    onlyOpen([]);
    cards.clear();
    worktree = "";
    folder = "";
    drop2();
    close2();
    drop2();
    setAll([]);
    setTexts(/* @__PURE__ */ new Set());
    flush();
  }
  async function askFolder() {
    const now6 = str2((await ask({ type: "projects" })).now);
    if (folder && now6 !== folder) leave();
    const first5 = !folder;
    folder = now6;
    if (first5) backAgain();
  }
  function mountFiles() {
    root2.id = "fileView";
    root2.className = "ov";
    root2.role = "region";
    root2.ariaLabel = "File";
    document.body.append(root2);
    render(Page, root2);
    document.addEventListener("keydown", key2, true);
    mountRun({
      moved: () => {
        again3();
        void loadChanges();
      },
      column: column2
    });
    if (sessionStorage.getItem(LARGE) === "1") setSize2(true);
    new MutationObserver(() => {
      if (!page3.contains("fv-open") && (at2() || terminalOn() || runOpen())) {
        closeRun(false);
        hideTerminal();
        close2(false);
      }
    }).observe(document.body, { attributeFilter: ["class"] });
    window.addEventListener("focus", again3);
    local("open_file", (m) => openFile(str2(m.path), num3(m.line) > 1 ? num3(m.line) : 0));
    local("chart_show", (m) => {
      const chart2 = chartOf(m.chart);
      if (!chart2) return;
      const path = chartKey(chart2);
      if (ghost) unsaved2.add(path);
      go({
        view: "chart",
        path,
        chart: chart2
      });
    });
    local("show_diff", (m) => {
      const c = cards.get(card(m));
      if (c) go({
        view: "change",
        path: c.path,
        card: card(m)
      });
    });
    local("approval", (m) => {
      waiting3.delete(card(m));
      hold();
      if (at2()?.card && at2()?.card === card(m)) {
        if (m.approved) setAt((x) => x && {
          ...x,
          card: ""
        });
        else overCard();
        flush();
      }
      return false;
    });
    const answered2 = (m) => {
      if (m.id === void 0) waiting3.clear();
      else waiting3.delete(card(m));
      hold();
    };
    const keep3 = {
      approve_edit: (m) => {
        cards.set(card(m), {
          id: m.id,
          path: str2(m.path),
          diff: str2(m.diff)
        });
        waiting3.add(card(m));
        hold();
        for (const id of [...cards.keys()].slice(0, -20)) cards.delete(id);
      },
      worktree: (m) => {
        worktree = str2(m.path);
        again3();
      }
    };
    for (const [type3, on2] of Object.entries(keep3)) hear(type3, on2);
    hear("restored", (m) => {
      waiting3.clear();
      hold();
      for (const e of Array.isArray(m.run) ? m.run.map(obj2) : []) keep3[str2(e.type)]?.({
        ...e,
        type: str2(e.type)
      });
      again3();
      if (owed && !at2()) toTab(owed, true);
      owed = null;
    });
    for (const type3 of [
      "done",
      "error",
      "cancelled",
      "skipped",
      "card_answered"
    ]) hear(type3, answered2);
    for (const type3 of [
      "cancelled",
      "skipped",
      "card_answered"
    ]) hear(type3, (m) => {
      if (at2()?.card && (m.id === void 0 || card(m) === at2()?.card)) overCard();
    });
    for (const type3 of [
      "open_path",
      "rules_file",
      "presets_file"
    ]) hear(type3, (m) => {
      openFile(str2(m.path), num3(m.line));
      if (m.reset) notice({ text: "mentat's rules are the built-in ones again." });
    });
    hear("file_saved", () => void loadChanges().then(loadMarks));
    hear("edit", again3);
    hear("done", again3);
    hear("cancelled", again3);
    hear("ready", (m) => {
      setGhost(m.incognito === true);
      void askFolder();
    });
    hear("incognito", (m) => setGhost(m.on === true));
    hear("project", (m) => {
      listed++;
      waiting3.clear();
      leave();
      folder = str2(m.path);
    });
  }

  // src/app/Left.tsx
  var Left_exports = {};
  __export(Left_exports, {
    act: () => act,
    focusLeft: () => focusLeft,
    leftBusy: () => leftBusy,
    mountLeft: () => mountLeft
  });

  // src/app/look.ts
  var LONG3 = 3e4;
  var looking = true;
  var running = false;
  var began = 0;
  var title = document.title;
  var fresh2 = false;
  var away = () => document.hidden || !document.hasFocus();
  var draw2 = () => {
    document.title = (fresh2 ? "(1) " : "") + title;
  };
  function setTitle(t) {
    title = t;
    draw2();
  }
  function news() {
    if (away()) {
      fresh2 = true;
      draw2();
    }
  }
  function look() {
    if (looking === !away()) return;
    looking = !looking;
    tell({ type: "looking", on: looking });
    if (looking) {
      fresh2 = false;
      draw2();
    }
  }
  function runs2() {
    if (!running) began = Date.now();
    running = true;
  }
  function mountLook() {
    for (const type3 of ["steered", "run_start"]) hear(type3, runs2);
    for (const type3 of ["approve_edit", "approve_command", "approve_access", "ask", "ssh_prompt", "ssh_job_end"]) hear(type3, news);
    for (const type3 of ["done", "error", "cancelled"]) hear(type3, () => {
      if (running && Date.now() - began >= LONG3) news();
      running = false;
    });
    for (const type3 of ["focus", "blur", "load"]) window.addEventListener(type3, look);
  }

  // src/app/leftProjects.tsx
  var leftProjects_exports = {};
  __export(leftProjects_exports, {
    BUSY: () => BUSY,
    ProjectRow: () => ProjectRow,
    TrustBox: () => TrustBox,
    closePopup: () => closePopup,
    mountProjects: () => mountProjects,
    openProject: () => openProject,
    openProjects: () => openProjects,
    popupOpen: () => popupOpen,
    projectKey: () => projectKey,
    projectName: () => projectName,
    step: () => step
  });
  var _tmpl$90 = /* @__PURE__ */ template(`<div class=l-pop role=menu aria-label=Projects><!><button class="row last"role=menuitem tabindex=-1><span>Open a folder`);
  var _tmpl$228 = /* @__PURE__ */ template(`<div class=row role=menuitem tabindex=-1><span></span><small></small><!>`);
  var _tmpl$321 = /* @__PURE__ */ template(`<i class=l-none>`);
  var _tmpl$418 = /* @__PURE__ */ template(`<button class=l-x tabindex=-1 data-tip="Forget this project">`);
  var _tmpl$514 = /* @__PURE__ */ template(`<button class=row role=menuitem tabindex=-1><span>`);
  var _tmpl$614 = /* @__PURE__ */ template(`<button aria-haspopup=menu><span>`);
  var _tmpl$713 = /* @__PURE__ */ template(`<div class=l-project>`);
  var _tmpl$812 = /* @__PURE__ */ template(`<div class=l-trust><div class=l-box role=alertdialog aria-modal=true aria-labelledby=lTrustT aria-describedby="lTrustP lTrustA"tabindex=-1><h2 id=lTrustT>Do you trust this folder?</h2><p id=lTrustP class=l-path></p><p id=lTrustA>mentat reads this project's rules and runs commands here only after your yes. Say no if you don't know who wrote it.</p><div class=l-btns>`);
  var BUSY = "Stop the run first";
  var TICK = "M3.5 8.6 6.6 11.5 12.6 5";
  var CROSS2 = "M4 4l8 8M12 4l-8 8";
  var ROW4 = 30;
  var PAD2 = 13;
  var MOST7 = 8;
  var LEAST4 = 4 * ROW4 + 2 * PAD2;
  var last2 = (path) => path.split("/").filter(Boolean).at(-1) ?? path;
  var [now4, setNow2] = createSignal2({
    path: "",
    name: ""
  });
  var [items, setItems] = createSignal2([]);
  var [known2, setKnown] = createSignal2(false);
  var [at3, setAt2] = createSignal2("");
  var [room2, setRoom] = createSignal2(0);
  var [up, setUp] = createSignal2(false);
  var [trust, setTrust] = createSignal2(null);
  var openers = {};
  var popup;
  var box4;
  var opening = false;
  var asked4 = 0;
  var projectName = () => now4().name;
  function take2(got2) {
    if (got2.items) {
      setItems(got2.items);
      setKnown(true);
    }
    if (got2.now) setNow2({
      path: got2.now,
      name: got2.items?.find((p) => p.path === got2.now)?.name || last2(got2.now)
    });
  }
  var load3 = () => {
    void ask({ type: "projects" }).then(take2);
  };
  async function openProject(path) {
    if (path === now4().path) return "same";
    if (opening) return "";
    opening = true;
    try {
      if (!await mayLeave()) return "";
      let got2 = await ask({
        type: "project_open",
        path
      });
      if (got2.type === "project_ask") {
        const at6 = got2.path ?? path, yes = await question2(at6, got2.name || last2(at6));
        if (!yes) {
          post({
            type: "project_trust",
            path: at6,
            yes
          });
          return "";
        }
        got2 = await ask({
          type: "project_trust",
          path: at6,
          yes
        });
      }
      if (got2.why) {
        notice({
          text: got2.why,
          level: "warn"
        });
        return "";
      }
      if (got2.path === now4().path) return "same";
      tell({
        type: "project",
        path: got2.path ?? path,
        name: got2.name || last2(got2.path ?? path)
      });
      return "opened";
    } finally {
      opening = false;
    }
  }
  async function openFolder() {
    const path = await pickFolder({
      title: "Open a folder",
      yes: "Open"
    });
    if (path) await openProject(path);
  }
  async function openOther() {
    const got2 = await pick2({
      title: "Open a project",
      items: [...items().map((p) => ({
        value: p.path,
        icon: "project",
        label: p.name,
        about: p.at,
        on: p.path === now4().path
      })), {
        value: "",
        icon: "folder",
        label: "Open a folder"
      }]
    });
    if (got2?.[0]) await openProject(got2[0]);
    else if (got2) await openFolder();
  }
  function question2(path, name) {
    return new Promise((done) => {
      asked4 = performance.now();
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
      box4?.focus();
    });
  }
  var popupOpen = () => at3() !== "";
  function closePopup(back3 = false) {
    const was = at3();
    if (!was) return;
    setAt2("");
    flush();
    if (back3) openers[was]?.focus();
  }
  function openPopup(where2) {
    const from4 = openers[where2]?.getBoundingClientRect(), under2 = innerHeight - (from4?.bottom ?? 0), over6 = from4?.top ?? 0;
    const rises = where2 === "line" && under2 < LEAST4 && over6 > under2;
    setUp(rises);
    setRoom(Math.max(2, Math.min(MOST7, Math.floor(((rises ? over6 : under2) - 2 * PAD2) / ROW4) - 2)));
    setAt2(where2);
    flush();
    (popup?.querySelector("[aria-current]") ?? popup?.querySelector("[role=menuitem]"))?.focus();
  }
  var openProjects = () => {
    closePopup();
    openPopup("line");
  };
  var shown4 = () => {
    const all3 = items(), some3 = all3.slice(0, room2()), on2 = all3.find((p) => p.path === now4().path);
    return !on2 || some3.includes(on2) ? some3 : [...some3.slice(0, -1), on2];
  };
  var more = () => items().length - shown4().length;
  async function forget2(path) {
    take2(await ask({
      type: "project_forget",
      path
    }));
    flush();
    if (popupOpen() && !popup?.contains(document.activeElement)) popup?.querySelector("[role=menuitem]")?.focus();
  }
  function press(e, p, busy2, go2) {
    if (closest(e, ".l-x")) {
      void forget2(p.path);
      return;
    }
    if (busy2 && p.path !== now4().path) return;
    go2();
    void openProject(p.path);
  }
  var Popup = (p) => {
    const off3 = () => p.busy ? "true" : void 0, why3 = () => p.busy ? BUSY : void 0;
    var _el$ = _tmpl$90();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.nextSibling;
    var _el$4 = _el$3.firstChild;
    ref(() => {
      return (e) => {
        popup = e;
      };
    }, _el$);
    insert(_el$, createComponent(For, {
      get each() {
        return shown4();
      },
      keyed: (x) => x.path,
      children: (x) => {
        const on2 = () => x().path === now4().path;
        var _el$5 = _tmpl$228();
        var _el$6 = _el$5.firstChild;
        var _el$7 = _el$6.nextSibling;
        var _el$8 = _el$7.nextSibling;
        _el$5.addEventListener("keydown", (e) => {
          if (e.target !== e.currentTarget) return;
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            if (!e.repeat) press(e, x(), p.busy, p.go);
          } else if (e.key === "Delete" && !on2()) {
            e.preventDefault();
            void forget2(x().path);
          }
        });
        _el$5.addEventListener("click", (e) => press(e, x(), p.busy, p.go));
        insert(_el$5, (() => {
          var _c$2 = memo(() => {
            return !!on2();
          });
          return () => {
            return _c$2() ? createComponent(LineIcon, {
              d: TICK,
              w: 1.4
            }) : _tmpl$321();
          };
        })(), _el$6);
        insert(_el$6, () => {
          return x().name;
        });
        insert(_el$7, () => {
          return x().at;
        });
        insert(_el$5, (() => {
          var _c$3 = memo(() => {
            return !on2();
          });
          return () => {
            return _c$3() ? (() => {
              var _el$10 = _tmpl$418();
              insert(_el$10, createComponent(LineIcon, {
                d: CROSS2,
                w: 1.8
              }));
              effect2(() => "Forget " + x().name, (_v$, _$p) => {
                _v$ !== _$p && setAttribute(_el$10, "aria-label", _v$);
              });
              return _el$10;
            })() : void 0;
          };
        })(), _el$8);
        effect2(() => {
          return {
            e: on2() ? "true" : void 0,
            t: on2() ? void 0 : off3(),
            a: on2() ? x().path : why3() ?? x().path
          };
        }, ({ e, t, a }, _p$) => {
          e !== _p$?.e && setAttribute(_el$5, "aria-current", e);
          t !== _p$?.t && setAttribute(_el$5, "aria-disabled", t);
          a !== _p$?.a && setAttribute(_el$5, "data-tip", a);
        });
        return _el$5;
      }
    }), _el$2);
    insert(_el$, (() => {
      var _c$ = memo(() => {
        return !!more();
      });
      return () => {
        return _c$() ? (() => {
          var _el$11 = _tmpl$514();
          var _el$12 = _el$11.firstChild;
          _el$11.addEventListener("click", () => {
            if (!p.busy) {
              p.go();
              void openOther();
            }
          });
          insert(_el$11, createComponent(LineIcon, {
            d: "M4 8h.01M8 8h.01M12 8h.01",
            w: 1.8
          }), _el$12);
          insert(_el$12, () => {
            return more() + " more";
          });
          effect2(() => {
            return {
              e: off3(),
              t: why3()
            };
          }, ({ e, t }, _p$) => {
            e !== _p$?.e && setAttribute(_el$11, "aria-disabled", e);
            t !== _p$?.t && setAttribute(_el$11, "data-tip", t);
          });
          return _el$11;
        })() : void 0;
      };
    })(), _el$3);
    _el$3.addEventListener("click", () => {
      if (!p.busy) {
        p.go();
        void openFolder();
      }
    });
    insert(_el$3, createComponent(FolderIcon, { add: true }), _el$4);
    effect2(() => {
      return {
        e: !!up(),
        t: off3(),
        a: why3()
      };
    }, ({ e, t, a }, _p$) => {
      e !== _p$?.e && _el$.classList.toggle("up", e);
      t !== _p$?.t && setAttribute(_el$3, "aria-disabled", t);
      a !== _p$?.a && setAttribute(_el$3, "data-tip", a);
    });
    return _el$;
  };
  var Named = (p) => [(() => {
    var _el$13 = _tmpl$614();
    var _el$14 = _el$13.firstChild;
    _el$13.addEventListener("click", () => {
      const was = at3();
      closePopup();
      if (was !== p.where) openPopup(p.where);
    });
    ref(() => {
      return (e) => {
        openers[p.where] = e;
      };
    }, _el$13);
    insert(_el$13, () => {
      return p.children;
    }, _el$14);
    insert(_el$14, () => {
      return now4().name || (known2() ? "Open a project" : "");
    });
    effect2(() => {
      return {
        e: readShallow([p.cls, { open: at3() === p.where }]),
        t: at3() === p.where ? "true" : "false",
        a: "Project: " + now4().name,
        o: popupOpen() ? void 0 : now4().path || void 0
      };
    }, ({ e, t, a, o }, _p$) => {
      className(_el$13, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$13, "aria-expanded", t);
      a !== _p$?.a && setAttribute(_el$13, "aria-label", a);
      o !== _p$?.o && setAttribute(_el$13, "data-tip", o);
    });
    return _el$13;
  })(), memo(() => {
    return memo(() => {
      return at3() === p.where;
    })() ? createComponent(Popup, {
      get busy() {
        return p.busy;
      },
      get go() {
        return p.go;
      }
    }) : void 0;
  })];
  var ProjectRow = (p) => (() => {
    var _el$15 = _tmpl$713();
    insert(_el$15, createComponent(Named, {
      where: "left",
      cls: "row",
      get busy() {
        return p.busy;
      },
      get go() {
        return p.go;
      },
      get children() {
        return createComponent(FolderIcon, { get open() {
          return p.open;
        } });
      }
    }));
    return _el$15;
  })();
  var TrustBox = () => memo(() => {
    return memo(() => {
      return !!trust();
    })() ? (() => {
      var _el$16 = _tmpl$812();
      var _el$17 = _el$16.firstChild;
      var _el$18 = _el$17.firstChild;
      var _el$19 = _el$18.nextSibling;
      var _el$20 = _el$19.nextSibling;
      var _el$21 = _el$20.nextSibling;
      _el$16.addEventListener("click", (e) => {
        if (e.target === e.currentTarget) trust().answer(false);
      });
      ref(() => {
        return (e) => {
          box4 = e;
        };
      }, _el$17);
      insert(_el$19, () => {
        return trust().path;
      });
      insert(_el$21, createComponent(YesNo, {
        yes: "Yes, open it",
        no: "No",
        answer: (yes) => trust().answer(yes)
      }));
      return _el$16;
    })() : void 0;
  });
  function projectKey(e) {
    const open3 = trust();
    if (open3) {
      const buttons = [...box4?.querySelectorAll("button") ?? []], at6 = buttons.findIndex((b) => b === document.activeElement);
      if (e.key === "Escape") open3.answer(false);
      else if (e.key === "Enter" || e.key === " " && at6 === 1) {
        if (at6 === 0 && !e.repeat) open3.answer(false);
        else if (keySays(e, box4, asked4)) open3.answer(true);
      } else if (e.key === "Tab" || e.key === "ArrowLeft" || e.key === "ArrowRight") buttons[at6 < 0 ? 1 : 1 - at6]?.focus();
      else return false;
      return true;
    }
    if (!popupOpen()) return false;
    if (e.key === "Escape" || e.key === "Tab") closePopup(true);
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") step(popup, e.key === "ArrowDown" ? 1 : -1);
    else return false;
    return true;
  }
  function step(where2, by) {
    const rows2 = [...where2?.querySelectorAll(".row:not(.roof)") ?? []].filter((r) => r.checkVisibility());
    const at6 = rows2.findIndex((r) => r === document.activeElement);
    rows2[(at6 < 0 ? by > 0 ? 0 : -1 : at6 + by + rows2.length) % rows2.length]?.focus();
  }
  function mountProjects(onNew, busy2) {
    const toBox2 = () => {
      closePopup();
      tell({ type: "keyboard" });
    };
    window.addEventListener("DOMContentLoaded", () => {
      render(() => createComponent(Named, {
        where: "line",
        cls: "p-name",
        get busy() {
          return busy2();
        },
        go: toBox2,
        get children() {
          return createComponent(FolderIcon, {});
        }
      }), byId("projectLine"));
    });
    load3();
    hear("project_needed", () => {
      void (items().length ? openOther() : openFolder());
    });
    hear("project", (m) => {
      if (typeof m.path === "string") setNow2({
        path: m.path,
        name: typeof m.name === "string" ? m.name : last2(m.path)
      });
      onNew();
      load3();
    });
    window.addEventListener("pointerdown", (e) => {
      if (popupOpen() && !closest(e, ".l-project, #projectLine")) closePopup();
    }, true);
    window.addEventListener("resize", () => closePopup());
  }

  // src/app/Tree.tsx
  var Tree_exports = {};
  __export(Tree_exports, {
    Tree: () => Tree,
    changedCount: () => changedCount,
    focusTree: () => focusTree,
    mountTree: () => mountTree,
    showTree: () => showTree,
    treeKey: () => treeKey,
    treeMode: () => treeMode
  });

  // src/app/treeRows.ts
  var order = new Intl.Collator(void 0, { numeric: true, sensitivity: "base" });
  var byName = (a, b) => Number(a.startsWith(".")) - Number(b.startsWith(".")) || order.compare(a, b) || (a < b ? -1 : 1);
  var nameOf5 = (path) => path.slice(path.lastIndexOf("/") + 1);
  function folders(paths2) {
    const top3 = { path: "", folders: /* @__PURE__ */ new Map(), files: [] }, known3 = /* @__PURE__ */ new Map([["", top3]]);
    const at6 = (path) => {
      const have = known3.get(path);
      if (have) return have;
      const cut3 = path.lastIndexOf("/"), it = { path, folders: /* @__PURE__ */ new Map(), files: [] };
      at6(path.slice(0, Math.max(0, cut3))).folders.set(path.slice(cut3 + 1), it);
      known3.set(path, it);
      return it;
    };
    for (const p of paths2) at6(p.slice(0, Math.max(0, p.lastIndexOf("/")))).files.push(p);
    return top3;
  }
  function treeRows(paths2, open3) {
    const rows2 = [];
    const add3 = (f, depth, parent) => {
      for (const [first5, its3] of [...f.folders].sort(([a], [b]) => byName(a, b))) {
        let at6 = its3, name = first5, one3 = [...at6.folders];
        while (!at6.files.length && one3.length === 1 && one3[0]) {
          name += "/" + one3[0][0];
          at6 = one3[0][1];
          one3 = [...at6.folders];
        }
        const me = rows2.push({ path: at6.path, name, depth, parent, folder: true, open: open3(at6.path) }) - 1;
        if (rows2[me]?.open) add3(at6, depth + 1, me);
      }
      for (const p of f.files.sort((a, b) => byName(nameOf5(a), nameOf5(b)))) rows2.push({ path: p, name: nameOf5(p), depth, parent, folder: false, open: false });
    };
    add3(folders(paths2), 0, -1);
    return rows2;
  }
  function matching(paths2, typed5) {
    const words3 = typed5.toLowerCase().split(/\s+/).filter(Boolean);
    return words3.length ? paths2.filter((p) => {
      const low = p.toLowerCase();
      return words3.every((w) => low.includes(w));
    }) : paths2;
  }
  function above2(paths2) {
    const out = /* @__PURE__ */ new Set();
    for (const p of paths2) for (let i = p.lastIndexOf("/"); i > 0 && !out.has(p.slice(0, i)); i = p.lastIndexOf("/", i - 1)) out.add(p.slice(0, i));
    return out;
  }
  function hold2(rows2, path, slot, fits2, was) {
    const i = rows2.findIndex((r) => r.path === path);
    return Math.max(0, Math.min(i < 0 ? was : i - slot, rows2.length - fits2));
  }

  // src/app/Tree.tsx
  var _tmpl$91 = /* @__PURE__ */ template(`<div role=treeitem><span><bdi></bdi></span><i class=t-dot>`);
  var _tmpl$229 = /* @__PURE__ */ template(`<div class=tree><label class=t-find><input type=text spellcheck=false autocomplete=off><!></label><div class=t-rows tabindex=-1><div role=tree><!><!></div><!><!>`);
  var _tmpl$322 = /* @__PURE__ */ template(`<small data-tip="mentat's own copy">`);
  var _tmpl$419 = /* @__PURE__ */ template(`<p>`);
  var _tmpl$515 = /* @__PURE__ */ template(`<p>First 5,000 files only`);
  var ROW5 = matchMedia("(pointer: coarse)").matches ? 30 : 24;
  var DEEP = 5;
  var STEP2 = 12;
  var KEEP2 = "mentat-tree";
  var TIP = {
    new: "New",
    edited: "Edited",
    deleted: "Deleted",
    renamed: "Renamed"
  };
  var [mode, setMode] = createSignal2("");
  var [listing, setListing] = createSignal2(null);
  var [states, setStates] = createSignal2(/* @__PURE__ */ new Map());
  var [cut2, setCut] = createSignal2(false);
  var [where, setWhere] = createSignal2("");
  var [why2, setWhy2] = createSignal2("");
  var [turned3, setTurned2] = createSignal2(/* @__PURE__ */ new Map());
  var [typed4, setTyped] = createSignal2("");
  var [from2, setFrom] = createSignal2(0);
  var [high3, setHigh3] = createSignal2(0);
  var [at4, setAt3] = createSignal2("");
  var box5;
  var find;
  var leave2 = () => {
  };
  var start = 0;
  var over3 = "";
  var before3 = 0;
  var late2 = null;
  var want = "";
  var treeMode = mode;
  var changedCount = () => states().size;
  var pathsOf = (l) => (mode() === "changes" ? l?.changed : l?.files) ?? [];
  var rowsOf = (l) => {
    if (!mode()) return [];
    const hand = turned3(), usual = mode() === "changes";
    return typed4().trim() ? treeRows(matching(pathsOf(l), typed4()), () => true) : treeRows(pathsOf(l), (p) => hand.get(p) ?? usual);
  };
  var rows = createMemo2(() => rowsOf(listing()));
  var marked = createMemo2(() => mode() === "files" ? above2(states().keys()) : /* @__PURE__ */ new Set());
  var fits = createMemo2(() => Math.max(1, Math.floor(high3() / ROW5) - (cut2() && mode() === "files" ? 1 : 0)));
  var most = () => Math.max(0, rows().length - fits());
  var shown5 = createMemo2(() => {
    const a = Math.min(from2(), most());
    return rows().slice(a, a + fits()).map((r, i) => ({
      r,
      i: a + i
    }));
  });
  var roof = createMemo2(() => {
    const first5 = shown5()[1];
    if (!first5 || !shown5()[0]?.i || first5.r.parent < 0 || first5.r.parent >= first5.i - 1) return void 0;
    return rows()[first5.r.parent];
  });
  var tab = createMemo2(() => {
    const its3 = shown5();
    return (its3.find(({ r }) => r.path === at4()) ?? its3[roof() ? 1 : 0])?.r.path;
  });
  var near = createMemo2(() => {
    const p = openPath(), f = rows().find((r) => r.path === p && !r.folder);
    return f && f.parent >= 0 ? rows()[f.parent] : void 0;
  });
  var first3 = () => rows().find((r) => !r.folder)?.path ?? "";
  var keep2 = () => {
    sessionStorage.setItem(KEEP2, JSON.stringify({
      mode: mode(),
      folders: [...turned3()],
      from: typed4() ? before3 : from2()
    }));
  };
  function scroll(to) {
    still(() => setFrom(Math.max(0, Math.min(to, most()))));
    keep2();
  }
  function still(change2) {
    const had = box5?.contains(document.activeElement);
    change2();
    flush();
    if (!had || document.activeElement !== box5 && box5?.contains(document.activeElement)) return;
    (box5?.querySelector(`[data-path="${CSS.escape(at4())}"]`) ?? box5)?.focus({ preventScroll: true });
  }
  function see(path, middle2 = false) {
    const i = rows().findIndex((r) => r.path === path), a = Math.min(from2(), most()), top3 = a + (roof() ? 1 : 0);
    if (i < 0 || i >= top3 && i < a + fits()) return;
    scroll(middle2 ? i - Math.floor(fits() / 2) : i < top3 ? i - (i && (rows()[i]?.parent ?? -1) >= 0 ? 1 : 0) : i - fits() + 1);
  }
  function focus(path) {
    setAt3(path);
    flush();
    see(path);
    box5?.querySelector(`[data-path="${CSS.escape(path)}"]`)?.focus({ preventScroll: true });
  }
  var under = () => box5?.matches(":hover") ? over3 : "";
  function calmly(next2) {
    const held4 = under() || (box5?.contains(document.activeElement) ? at4() : "") || shown5()[0]?.r.path || "";
    const slot = shown5().findIndex(({ r }) => r.path === held4), was = Math.min(from2(), most()), its3 = untrack(() => rowsOf(next2));
    const to = slot < 0 ? was : hold2(its3, held4, slot, fits(), was);
    if (under() && slot >= 0 && its3[to + slot]?.path !== held4) {
      late2 = next2;
      return;
    }
    late2 = null;
    still(() => {
      setListing(next2);
      setFrom(to);
    });
  }
  function turn4(r) {
    const its3 = r.path.split("/"), n3 = r.name.split("/").length;
    setTurned2((was) => {
      const now6 = new Map(was);
      for (let i = 0; i < n3; i++) now6.set(its3.slice(0, its3.length - i).join("/"), !r.open);
      return now6;
    });
    setAt3(r.path);
    flush();
    scroll(from2());
  }
  function type2(text3) {
    if (text3 && !typed4()) before3 = from2();
    setTyped(text3);
    flush();
    setFrom(text3 ? 0 : Math.min(before3, most()));
    flush();
  }
  var focusTree = () => find?.focus();
  function showTree(to) {
    setMode(to);
    setTyped("");
    if (late2) setListing(late2);
    late2 = null;
    over3 = want = "";
    flush();
    setFrom(0);
    flush();
    keep2();
    if (!to) return;
    busy = load4();
    reveal(openPath());
  }
  function press2(r) {
    if (r.folder) {
      if (!typed4()) turn4(r);
      return;
    }
    setAt3(r.path);
    flush();
    leave2();
    if (mode() === "changes" || states().get(r.path) === "deleted") openChange(r.path);
    else openFile(r.path);
  }
  function reveal(path) {
    want = "";
    if (!mode() || typed4() || !path || !pathsOf(listing()).includes(path)) return;
    if (under()) {
      if (path !== at4()) want = path;
      return;
    }
    const its3 = above2([path]), hand = new Map(turned3());
    for (const f of its3) if (!(hand.get(f) ?? mode() === "changes")) hand.set(f, true);
    setTurned2(hand);
    setAt3(path);
    flush();
    see(path, true);
  }
  function treeKey(e) {
    if (!mode() || e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return false;
    const its3 = e.target instanceof HTMLElement && box5?.contains(e.target) ? e.target.closest("[data-path]")?.dataset.path ?? at4() : at4();
    const list5 = rows(), i = list5.findIndex((r) => r.path === its3), now6 = list5[i], page5 = Math.max(1, fits() - 1);
    const top3 = () => Math.min(from2(), most()) + (roof() ? 1 : 0);
    const go2 = (to) => {
      const r = list5[Math.max(0, Math.min(to, list5.length - 1))];
      if (r) focus(r.path);
      return true;
    };
    if (e.key === "ArrowDown" && e.target instanceof HTMLElement && e.target.matches("#left .l-project > .row") && !popupOpen()) {
      find?.focus();
      return true;
    }
    if (e.target === find) {
      if (e.key === "Escape" && typed4()) {
        type2("");
        if (find) find.value = "";
        return true;
      }
      if (e.key === "ArrowUp") {
        document.querySelector("#left .l-project > .row")?.focus();
        return true;
      }
      if (e.key === "ArrowDown") return go2(typed4() ? list5.findIndex((r) => !r.folder) : top3());
      if (e.key === "Enter") {
        const r = list5.find((x) => !x.folder);
        if (typed4() && r) press2(r);
        return true;
      }
      return false;
    }
    if (!(e.target instanceof Node) || !box5?.contains(e.target)) return false;
    if (!now6) return e.key.startsWith("Arrow") && go2(top3());
    switch (e.key) {
      case "ArrowDown":
        return go2(i + 1);
      case "ArrowUp":
        if (i) return go2(i - 1);
        find?.focus();
        return true;
      case "PageDown":
        return go2(i + page5);
      case "PageUp":
        return go2(i - page5);
      case "Home":
        return go2(0);
      case "End":
        return go2(list5.length - 1);
      case "ArrowRight":
        if (now6.folder && !now6.open) {
          press2(now6);
          return go2(i);
        }
        return now6.folder ? go2(i + 1) : true;
      case "ArrowLeft":
        if (now6.folder && now6.open && !typed4()) {
          press2(now6);
          return go2(i);
        }
        return now6.parent < 0 || go2(now6.parent);
      case "Enter":
      case " ":
        if (!e.repeat) {
          press2(now6);
          if (now6.folder) go2(i);
        }
        return true;
    }
    if (e.key.length !== 1 || !find) return false;
    find.focus();
    find.value = typed4() + e.key;
    type2(find.value);
    return true;
  }
  var turnNo = 0;
  var soon2 = 0;
  var busy = Promise.resolve();
  async function load4() {
    const mine2 = ++turnNo;
    const [f, c] = await Promise.all([mode() ? ask({ type: "files" }) : null, ask({ type: "changes" })]);
    if (mine2 !== turnNo) return;
    const its3 = c.files ?? [], gone2 = its3.filter((x) => x.state === "deleted").map((x) => x.path);
    setStates(new Map(its3.map((x) => [x.path, x.state])));
    setWhere(c.where ?? "");
    flush();
    if (!f) return;
    setCut(f.more ?? false);
    setWhy2(f.why ?? c.why ?? "");
    flush();
    const had = listing() !== null;
    calmly({
      files: [.../* @__PURE__ */ new Set([...f.paths ?? [], ...gone2])],
      changed: its3.map((x) => x.path)
    });
    if (!had) {
      scroll(start);
      start = 0;
      reveal(openPath());
    }
  }
  function again4() {
    if (soon2) return;
    const given2 = new Promise((done) => {
      window.setTimeout(done, 5e3);
    });
    soon2 = window.setTimeout(() => void Promise.race([busy.catch(() => {
    }), given2]).then(() => {
      soon2 = 0;
      busy = load4();
    }), 120);
  }
  function kept4() {
    try {
      const k = JSON.parse(sessionStorage.getItem(KEEP2) ?? "null");
      return k;
    } catch {
      return null;
    }
  }
  var MARK = {
    new: "M8 4v8M4 8h8",
    edited: "",
    deleted: "M4 8h8",
    renamed: "M8 4v8M4 8h8"
  };
  var Row2 = (p) => {
    const state = () => p.r.folder ? void 0 : states().get(p.r.path);
    const long = () => p.r.name.includes("/") || Boolean(p.roof);
    const label2 = () => p.roof ? p.r.path : p.r.name;
    const dot = () => p.r.folder && marked().has(p.r.path);
    const on2 = () => !p.r.folder && p.r.path === openPath();
    const deep2 = () => 1 + (p.roof ? 0 : Math.min(p.r.depth, DEEP));
    const lit2 = () => {
      const f = near();
      return f && !p.roof && f.depth < DEEP && p.r.path.startsWith(f.path + "/") ? 15 + (f.depth + 1) * STEP2 : -9;
    };
    var _el$ = _tmpl$91();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.firstChild;
    var _el$4 = _el$2.nextSibling;
    _el$.addEventListener("dblclick", () => {
      if (!p.r.folder) keepTab();
    });
    _el$.addEventListener("click", () => {
      if (p.roof) {
        scroll(p.i);
        focus(p.r.path);
      } else press2(p.r);
    });
    _el$.addEventListener("focus", () => {
      if (!p.roof) setAt3(p.r.path);
    });
    _el$.addEventListener("pointerenter", () => {
      over3 = p.roof ? "" : p.r.path;
    });
    insert(_el$, (() => {
      var _c$ = memo(() => {
        return !p.r.folder;
      });
      return () => {
        return _c$() ? createComponent(TypeIcon, { get path() {
          return p.r.path;
        } }) : createComponent(FolderIcon, { get open() {
          return p.r.open;
        } });
      };
    })(), _el$2);
    insert(_el$3, label2);
    insert(_el$4, createComponent(Show, {
      get when() {
        return MARK[state() ?? "edited"];
      },
      children: (d) => createComponent(LineIcon, {
        get d() {
          return d();
        },
        w: 1.8
      })
    }));
    effect2(() => {
      return {
        e: readShallow([
          "row",
          state(),
          {
            roof: p.roof,
            pick: Boolean(typed4()) && p.r.path === first3()
          }
        ]),
        t: p.roof ? "true" : void 0,
        a: p.roof ? void 0 : p.r.path,
        o: p.roof ? void 0 : p.r.path === tab() ? "0" : "-1",
        i: p.r.depth + 1,
        n: p.r.folder ? p.r.open ? "true" : "false" : void 0,
        s: on2() ? "true" : void 0,
        h: [
          p.r.name,
          state() && TIP[state() ?? "new"],
          dot() && "has changes"
        ].filter(Boolean).join(", "),
        r: 8 + deep2() * STEP2 + "px",
        d: deep2() * STEP2 + "px",
        l: lit2() + "px",
        u: readShallow(long() ? "t-long" : void 0),
        c: !!(dot() || state() === "edited")
      };
    }, ({ e, t, a, o, i, n: n3, s, h, r, d, l, u, c }, _p$) => {
      className(_el$, e, _p$?.e);
      t !== _p$?.t && setAttribute(_el$, "aria-hidden", t);
      a !== _p$?.a && setAttribute(_el$, "data-path", a);
      o !== _p$?.o && setAttribute(_el$, "tabindex", o);
      i !== _p$?.i && setAttribute(_el$, "aria-level", i);
      n3 !== _p$?.n && setAttribute(_el$, "aria-expanded", n3);
      s !== _p$?.s && setAttribute(_el$, "aria-current", s);
      h !== _p$?.h && setAttribute(_el$, "aria-label", h);
      r !== _p$?.r && setStyleProperty(_el$, "padding-left", r);
      d !== _p$?.d && setStyleProperty(_el$, "--deep", d);
      l !== _p$?.l && setStyleProperty(_el$, "--lit", l);
      className(_el$2, u, _p$?.u);
      c !== _p$?.c && _el$4.classList.toggle("on", c);
    });
    return _el$;
  };
  var Tree = (p) => {
    leave2 = () => p.go();
    let rest = 0, finger = 0;
    const by = (px) => {
      rest += px;
      const n3 = Math.trunc(rest / ROW5);
      rest -= n3 * ROW5;
      if (n3) {
        over3 = want = "";
        scroll(Math.min(from2(), most()) + n3);
      }
    };
    const count3 = () => mode() === "changes" ? changedCount() : pathsOf(listing()).length;
    const hint = () => listing() === null ? "Reading files" : mode() === "changes" ? `${count3()} changed ${count3() === 1 ? "file" : "files"}` : `Filter ${count3().toLocaleString("en")} ${count3() === 1 ? "file" : "files"}`;
    const empty2 = () => listing() === null || rows().length ? "" : why2() || (typed4() ? "No file has that name." : mode() === "changes" ? "No changes." : "No files in this project yet.");
    onSettled(() => {
      if (!box5) return;
      const el = box5, size3 = new ResizeObserver(() => {
        setHigh3(el.clientHeight);
        flush();
      });
      size3.observe(el);
      return () => size3.disconnect();
    });
    var _el$5 = _tmpl$229();
    var _el$6 = _el$5.firstChild;
    var _el$7 = _el$6.firstChild;
    var _el$8 = _el$7.nextSibling;
    var _el$9 = _el$6.nextSibling;
    var _el$10 = _el$9.firstChild;
    var _el$11 = _el$10.firstChild;
    var _el$12 = _el$11.nextSibling;
    var _el$13 = _el$10.nextSibling;
    var _el$14 = _el$13.nextSibling;
    insert(_el$6, createComponent(LineIcon, {
      d: "M11.4 7A4.4 4.4 0 1 1 2.6 7a4.4 4.4 0 0 1 8.8 0zM10.3 10.3l3.2 3.2",
      w: 1.4
    }), _el$7);
    _el$7.addEventListener("input", (e) => type2(e.currentTarget.value));
    ref(() => {
      return (e) => {
        find = e;
      };
    }, _el$7);
    insert(_el$6, (() => {
      var _c$2 = memo(() => {
        return !!where();
      });
      return () => {
        return _c$2() ? (() => {
          var _el$15 = _tmpl$322();
          insert(_el$15, where);
          return _el$15;
        })() : void 0;
      };
    })(), _el$8);
    _el$9.addEventListener("touchmove", (e) => {
      const y = e.touches[0]?.clientY ?? finger;
      by(finger - y);
      finger = y;
    });
    _el$9.addEventListener("touchstart", (e) => {
      finger = e.touches[0]?.clientY ?? 0;
      rest = 0;
    });
    _el$9.addEventListener("wheel", (e) => by(e.deltaMode ? e.deltaY * ROW5 : e.deltaY));
    _el$9.addEventListener("pointerleave", () => {
      over3 = "";
      if (late2) calmly(late2);
      if (want) reveal(want);
    });
    ref(() => {
      return (e) => {
        box5 = e;
      };
    }, _el$9);
    insert(_el$10, (() => {
      var _c$3 = memo(() => {
        return !!roof();
      });
      return () => {
        return _c$3() ? createComponent(Row2, {
          get r() {
            return roof();
          },
          get i() {
            return rows().indexOf(roof());
          },
          roof: true
        }) : void 0;
      };
    })(), _el$11);
    insert(_el$10, createComponent(For, {
      get each() {
        return shown5();
      },
      keyed: (x) => x.r.path,
      children: (x, n3) => memo(() => {
        return memo(() => {
          return !!(n3() || !roof());
        })() ? createComponent(Row2, {
          get r() {
            return x().r;
          },
          get i() {
            return x().i;
          }
        }) : void 0;
      })
    }), _el$12);
    insert(_el$9, (() => {
      var _c$4 = memo(() => {
        return !!empty2();
      });
      return () => {
        return _c$4() ? (() => {
          var _el$16 = _tmpl$419();
          insert(_el$16, empty2);
          return _el$16;
        })() : void 0;
      };
    })(), _el$13);
    insert(_el$9, (() => {
      var _c$5 = memo(() => {
        return !!(cut2() && mode() === "files" && from2() >= most());
      });
      return () => {
        return _c$5() ? _tmpl$515() : void 0;
      };
    })(), _el$14);
    effect2(() => {
      return {
        e: !!Boolean(mode()),
        t: hint(),
        a: mode() === "changes" ? "Find a changed file" : "Find a file",
        o: typed4(),
        i: !!(from2() < most()),
        n: fits() * ROW5 + "px",
        s: mode() === "changes" ? "Changed files" : "Files",
        h: heldRead2()
      };
    }, ({ e, t, a, o, i, n: n3, s, h }, _p$) => {
      e !== _p$?.e && _el$5.classList.toggle("on", e);
      t !== _p$?.t && setAttribute(_el$7, "placeholder", t);
      a !== _p$?.a && setAttribute(_el$7, "aria-label", a);
      (o !== _p$?.o || !h) && (_el$7.value = o ?? "");
      i !== _p$?.i && _el$9.classList.toggle("more", i);
      n3 !== _p$?.n && setStyleProperty(_el$9, "--end", n3);
      s !== _p$?.s && setAttribute(_el$10, "aria-label", s);
    });
    return _el$5;
  };
  function mountTree() {
    const k = kept4();
    if (k?.mode) {
      setTurned2(new Map(k.folders));
      start = k.from;
      showTree(k.mode);
    } else busy = load4();
    for (const type3 of [
      "done",
      "cancelled",
      "error",
      "restored",
      "cleared",
      "worktree"
    ]) hear(type3, again4);
    hear("run_changes", (m) => {
      if (m.done) again4();
    });
    for (const type3 of [
      "edit",
      "file_saved",
      "files_added"
    ]) hear(type3, () => {
      if (mode()) again4();
    });
    window.addEventListener("focus", again4);
    hear("project", () => {
      ++turnNo;
      clearTimeout(soon2);
      soon2 = 0;
      busy = Promise.resolve();
      late2 = null;
      over3 = want = "";
      start = 0;
      setListing(null);
      setStates(/* @__PURE__ */ new Map());
      setTurned2(/* @__PURE__ */ new Map());
      setTyped("");
      setAt3("");
      setFrom(0);
      flush();
      keep2();
      again4();
    });
    hear("file_shown", (m) => {
      if (typeof m.path === "string") reveal(m.path);
    });
  }

  // src/app/Left.tsx
  var _tmpl$100 = /* @__PURE__ */ template(`<button class=row><span></span><!>`);
  var _tmpl$230 = /* @__PURE__ */ template(`<div class="row chat"role=button tabindex=0><span></span><!><!>`);
  var _tmpl$323 = /* @__PURE__ */ template(`<b class=state><!><!>`);
  var _tmpl$420 = /* @__PURE__ */ template(`<i role=img aria-label="Waiting for you">`);
  var _tmpl$516 = /* @__PURE__ */ template(`<svg class=work role=img aria-label=Working viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.6 stroke-linecap=round><path d="M8 2.4a5.6 5.6 0 1 1-5.6 5.6">`);
  var _tmpl$615 = /* @__PURE__ */ template(`<button class=l-x data-tip="Delete chat">`);
  var _tmpl$714 = /* @__PURE__ */ template(`<div class=l-back>`);
  var _tmpl$813 = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linejoin=round><path d="M3 13.5V7.8a5 5 0 0 1 10 0v5.7c-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0z"></path><g fill=currentColor stroke=none><circle cx=6.2 cy=7.8 r=.9></circle><circle cx=9.8 cy=7.8 r=.9>`);
  var _tmpl$912 = /* @__PURE__ */ template(`<nav id=left aria-label=mentat><div class=l-acts><!><!><!><!><!><!><!></div><div class=l-list role=group aria-label=Chats></div><div class=l-foot><!><!>`);
  var _tmpl$1011 = /* @__PURE__ */ template(`<small class=l-n>`);
  var _tmpl$1111 = /* @__PURE__ */ template(`<b class=state>`);
  var _tmpl$127 = /* @__PURE__ */ template(`<i class=calm role=img aria-label=Running>`);
  var _tmpl$137 = /* @__PURE__ */ template(`<div class=day>`);
  var ROW6 = 30;
  var SWAP = "mentat-swapped";
  var MAC3 = navigator.platform.startsWith("Mac");
  var wide3 = matchMedia("(min-width: 900px)");
  var body2 = document.body.classList;
  var [got, setGot] = createSignal2(asRows({ type: "chats" }));
  var [high4, setHigh4] = createSignal2(0);
  var leftBusy = () => got().busy;
  var old = false;
  var list4;
  var side;
  var dropped = -1;
  function fit() {
    let left4 = high4();
    const rows2 = got().rows, end2 = rows2.findIndex((r) => (left4 -= r.head ? 2 * ROW6 : ROW6) < 0);
    if (end2 < 0) return rows2;
    const at6 = rows2.findIndex((r) => r.on), open3 = rows2[at6];
    return open3 && at6 >= end2 && end2 > 0 ? [...rows2.slice(0, end2 - 1), {
      ...open3,
      head: ""
    }] : rows2.slice(0, end2);
  }
  var over4 = () => body2.contains("left-open");
  function show4() {
    body2.add("left-open");
    side?.querySelector(".row")?.focus();
  }
  function hide() {
    closePopup();
    if (!over4()) return;
    body2.remove("left-open");
    toChat();
  }
  function toChat() {
    if (document.activeElement instanceof HTMLElement && side?.contains(document.activeElement)) document.activeElement.blur();
    tell({ type: "keyboard" });
  }
  function act(what, id = "") {
    const busy2 = got().busy;
    if (busy2 && (id || what === "new" || what === "ghost")) return;
    if (what === "files" || what === "changes") {
      showTree(treeMode() === what ? "" : what);
      return;
    }
    if (what === "terminal") {
      hide();
      turnTerminal(true);
      return;
    }
    if (what === "delete") {
      post({
        type: "delete_sessions",
        ids: [id]
      });
      return;
    }
    hide();
    if (what === "settings") tell({ type: "open_settings" });
    else tell({
      type: "chats_act",
      act: what,
      id
    });
  }
  var focusLeft = () => (side?.querySelector(".chat.on") ?? side?.querySelector(".row"))?.focus();
  function remove(id) {
    dropped = [...list4?.querySelectorAll(".row") ?? []].findIndex((r) => r.contains(document.activeElement));
    act("delete", id);
  }
  function key3(e, id) {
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
    const off3 = () => Boolean(p.leaves && got().busy);
    var _el$ = _tmpl$100();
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
        t: p.act,
        a: p.on === void 0 ? void 0 : p.on ? "true" : "false",
        o: off3() ? "true" : void 0,
        i: off3() ? BUSY : p.tip
      };
    }, ({ e, t, a, o, i }, _p$) => {
      e !== _p$?.e && _el$.classList.toggle("on", e);
      t !== _p$?.t && setAttribute(_el$, "data-act", t);
      a !== _p$?.a && setAttribute(_el$, "aria-pressed", a);
      o !== _p$?.o && setAttribute(_el$, "aria-disabled", o);
      i !== _p$?.i && setAttribute(_el$, "data-tip", i);
    });
    return _el$;
  };
  var Chat = (p) => {
    const off3 = () => got().busy && !p.c.on;
    var _el$4 = _tmpl$230();
    var _el$5 = _el$4.firstChild;
    var _el$6 = _el$5.nextSibling;
    var _el$7 = _el$6.nextSibling;
    _el$4.addEventListener("keydown", (e) => key3(e, p.c.id));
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
          var _el$8 = _tmpl$323();
          var _el$9 = _el$8.firstChild;
          var _el$10 = _el$9.nextSibling;
          insert(_el$8, (() => {
            var _c$3 = memo(() => {
              return !!got().waiting;
            });
            return () => {
              return _c$3() ? _tmpl$420() : void 0;
            };
          })(), _el$9);
          insert(_el$8, (() => {
            var _c$4 = memo(() => {
              return !!(got().busy && !got().waiting);
            });
            return () => {
              return _c$4() ? _tmpl$516() : void 0;
            };
          })(), _el$10);
          return _el$8;
        })() : void 0;
      };
    })(), _el$6);
    insert(_el$4, (() => {
      var _c$2 = memo(() => {
        return !!(!p.c.on && p.c.id);
      });
      return () => {
        return _c$2() ? (() => {
          var _el$13 = _tmpl$615();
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
        a: off3() ? "true" : void 0,
        o: off3() ? BUSY : void 0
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
    const rows2 = createMemo2(fit);
    return [
      (() => {
        var _el$14 = _tmpl$714();
        _el$14.addEventListener("click", hide);
        return _el$14;
      })(),
      (() => {
        var _el$15 = _tmpl$912();
        var _el$16 = _el$15.firstChild;
        var _el$17 = _el$16.firstChild;
        var _el$18 = _el$17.nextSibling;
        var _el$20 = _el$18.nextSibling;
        var _el$21 = _el$20.nextSibling;
        var _el$22 = _el$21.nextSibling;
        var _el$23 = _el$22.nextSibling;
        var _el$24 = _el$23.nextSibling;
        var _el$25 = _el$16.nextSibling;
        var _el$26 = _el$25.nextSibling;
        var _el$27 = _el$26.firstChild;
        var _el$28 = _el$27.nextSibling;
        ref(() => {
          return (e) => {
            side = e;
          };
        }, _el$15);
        insert(_el$16, createComponent(Act, {
          act: "new",
          name: "New chat",
          leaves: true,
          get children() {
            return createComponent(LineIcon, {
              d: "M8 3v10M3 8h10",
              w: 1.4
            });
          }
        }), _el$17);
        insert(_el$16, createComponent(Act, {
          act: "find",
          name: "Search",
          tip: "Search chats",
          get children() {
            return createComponent(LineIcon, {
              d: "M11.4 7A4.4 4.4 0 1 1 2.6 7a4.4 4.4 0 0 1 8.8 0zM10.3 10.3l3.2 3.2",
              w: 1.4
            });
          }
        }), _el$18);
        insert(_el$16, createComponent(Act, {
          act: "ghost",
          name: "Ghost chat",
          tip: "Ghost chat: saves nothing",
          leaves: true,
          get on() {
            return got().ghost;
          },
          get children() {
            return _tmpl$813();
          }
        }), _el$20);
        insert(_el$16, createComponent(Act, {
          act: "overview",
          name: "Overview",
          get children() {
            return createComponent(LineIcon, {
              d: "M2.5 9.5 4.2 3.5h7.6l1.7 6M2.5 9.5h3.2l.9 1.6h2.8l.9-1.6h3.2v3.5h-11z",
              w: 1.4
            });
          }
        }), _el$21);
        insert(_el$16, createComponent(Act, {
          act: "files",
          name: "Files",
          get tip() {
            return withKey("All files", "files", MAC3);
          },
          get on() {
            return treeMode() === "files";
          },
          get children() {
            return createComponent(LineIcon, {
              d: "M9 2H4.2v12h7.6V4.8zM9 2v2.8h2.8",
              w: 1.4
            });
          }
        }), _el$22);
        insert(_el$16, createComponent(Act, {
          act: "changes",
          name: "Changes",
          get tip() {
            return withKey("Changed files", "changes", MAC3);
          },
          get on() {
            return treeMode() === "changes";
          },
          get end() {
            var _el$29 = _tmpl$1011();
            insert(_el$29, (() => {
              var _c$5 = memo(() => {
                return changedCount() > 999;
              });
              return () => {
                return _c$5() ? "999+" : changedCount() || "";
              };
            })());
            return _el$29;
          },
          get children() {
            return createComponent(LineIcon, {
              d: "M8 2.6v6.8M4.6 6h6.8M4.6 13h6.8",
              w: 1.4
            });
          }
        }), _el$23);
        insert(_el$16, createComponent(Act, {
          act: "terminal",
          name: "Terminal",
          get tip() {
            return withKey("Terminal", "terminal", MAC3);
          },
          get on() {
            return terminalOn();
          },
          get end() {
            var _el$30 = _tmpl$1111();
            insert(_el$30, (() => {
              var _c$6 = memo(() => {
                return !!terminalRuns();
              });
              return () => {
                return _c$6() ? _tmpl$127() : void 0;
              };
            })());
            return _el$30;
          },
          get children() {
            return createComponent(LineIcon, {
              d: PROMPT,
              w: 1.4
            });
          }
        }), _el$24);
        insert(_el$15, createComponent(ProjectRow, {
          get busy() {
            return got().busy;
          },
          go: hide,
          get open() {
            return Boolean(treeMode());
          }
        }), _el$25);
        ref(() => {
          return (e) => {
            list4 = e;
          };
        }, _el$25);
        insert(_el$25, createComponent(For, {
          get each() {
            return rows2();
          },
          keyed: (c) => c.id,
          children: (c) => [memo(() => {
            return memo(() => {
              return !!c().head;
            })() ? (() => {
              var _el$32 = _tmpl$137();
              insert(_el$32, () => {
                return c().head;
              });
              return _el$32;
            })() : void 0;
          }), createComponent(Chat, { get c() {
            return c();
          } })]
        }));
        insert(_el$15, createComponent(Tree, { go: hide }), _el$26);
        insert(_el$26, createComponent(Act, {
          act: "settings",
          name: "Settings",
          get tip() {
            return withKey("Settings", "settings", MAC3);
          },
          get children() {
            return createComponent(LineIcon, {
              d: COG,
              w: 1.3
            });
          }
        }), _el$27);
        insert(_el$26, createComponent(NewsSign, {
          cls: "l-news",
          go: hide
        }), _el$28);
        return _el$15;
      })(),
      createComponent(NewsSign, {
        cls: "l-sign",
        lit: true
      }),
      createComponent(TrustBox, {})
    ];
  };
  function onProject() {
    old = true;
    setGot(asRows({ type: "chats" }));
    tell({
      type: "cleared",
      fresh: true,
      first: ""
    });
    tell({ type: "context_changed" });
  }
  function mountLeft() {
    const root5 = document.createElement("div");
    root5.id = "leftRoot";
    document.body.prepend(root5);
    render(() => createComponent(Left, {}), root5);
    flush();
    if (list4) new ResizeObserver(() => setHigh4(list4?.clientHeight ?? 0)).observe(list4);
    mountProjects(onProject, () => got().busy);
    mountTree();
    hear("left_open", () => {
      if (!wide3.matches && !over4()) show4();
    });
    hear("sessions", () => {
      old = false;
    });
    local("chats", (m) => {
      if (old) return;
      const all3 = asRows(m);
      setGot(all3);
      setWaiting(all3.waiting);
      if (dropped < 0) return;
      flush();
      const rows2 = list4?.querySelectorAll(".row");
      rows2?.[Math.min(dropped, rows2.length - 1)]?.focus();
      dropped = -1;
    });
    watch(() => [
      projectName(),
      "mentat",
      got().waiting ? "needs you" : ""
    ].filter(Boolean).join(" · "), setTitle);
    const sides = (on2) => body2.toggle("swapped", on2);
    sides(sessionStorage.getItem(SWAP) === "1");
    local("swap_sides", () => {
      sessionStorage.setItem(SWAP, sides(!body2.contains("swapped")) ? "1" : "0");
      window.dispatchEvent(new Event("resize"));
    });
    local("show_chats", () => {
      if (over4()) hide();
      else show4();
    });
    wide3.addEventListener("change", hide);
    window.addEventListener("keydown", (e) => {
      const inside4 = e.target instanceof Node && side?.contains(e.target);
      if (projectKey(e) || inside4 && treeKey(e)) {
      } else if (e.key === "Escape" && over4()) hide();
      else if (e.key === "Escape" && inside4) toChat();
      else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && inside4 && !popupOpen()) step(side, e.key === "ArrowDown" ? 1 : -1);
      else return;
      e.preventDefault();
      e.stopImmediatePropagation();
    }, true);
    window.addEventListener("load", () => {
      const show5 = document.getElementById("showChats");
      if (!show5) return;
      show5.dataset.tip = "Show chats";
      tell({ type: "keyboard" });
    }, { once: true });
  }

  // src/app/Drop.tsx
  var _tmpl$101 = /* @__PURE__ */ template(`<div><p><b></b><span>`);
  var _tmpl$231 = /* @__PURE__ */ template(`<div>`);
  var PIECE4 = 4 * 1024 * 1024;
  var SOON = 400;
  var GONE2 = 700;
  var FADE = 150;
  var [hangs, setHangs] = createSignal2(false);
  var [over5, setOver] = createSignal2("");
  var [look2, setLook] = createSignal2("");
  var away2 = 0;
  var own2 = false;
  var hide2 = () => {
    clearTimeout(away2);
    setHangs(false);
    setOver("");
    setLook("");
    flush();
  };
  function showPlaces(on2) {
    if (!on2 && look2() !== "look") return;
    clearTimeout(away2);
    if (on2) setHangs(true);
    else away2 = window.setTimeout(hide2, FADE);
    setOver("");
    setLook(on2 ? "look" : "leave");
    flush();
  }
  var placeAt = (e) => {
    if (!projectName()) return "new";
    const at6 = e.target instanceof Element ? e.target.closest("[data-place]")?.dataset.place : void 0;
    return at6 === "new" ? leftBusy() ? "" : "new" : at6 === "here" ? "here" : "";
  };
  var mine = (e) => !own2 && Boolean(e.dataTransfer?.types.includes("Files")) && !document.querySelector("#dialogs:not(.aside) .dl-over, .l-trust") && !document.body.inert;
  function dragover(e) {
    if (!mine(e) || !e.dataTransfer) return;
    clearTimeout(away2);
    away2 = window.setTimeout(hide2, GONE2);
    setHangs(true);
    setLook("");
    setOver(placeAt(e));
    flush();
    e.dataTransfer.dropEffect = over5() ? "copy" : "none";
  }
  function drop3(e) {
    const place2 = mine(e) && hangs() ? placeAt(e) : "", items2 = [...e.dataTransfer?.items ?? []].filter((i) => i.kind === "file");
    const folder2 = items2.some((i) => i.webkitGetAsEntry()?.isDirectory), files3 = items2.flatMap((i) => i.getAsFile() ?? []);
    hide2();
    if (!place2) return;
    if (folder2) notice({
      text: "Drop files, not folders. A folder opens as a project on the left.",
      level: "warn"
    });
    else if (files3.length) void add2(files3, place2 === "new");
  }
  var isData = (name) => /\.(csv|tsv|parquet|jmp)$/i.test(name);
  var cleared = () => {
  };
  async function add2(files3, fresh3) {
    const warn = (text3) => notice({
      text: text3,
      level: "warn"
    });
    if (copying()) {
      warn("Wait until the files before are added.");
      return;
    }
    const first5 = Math.max(0, files3.findIndex((f) => isData(f.name))), name = files3[first5]?.name ?? "", size3 = files3.reduce((n3, f) => n3 + f.size, 0);
    let stopped = false, drop4 = "", shown6 = false, late3 = false;
    const show5 = () => {
      if (late3 && drop4) {
        shown6 = true;
        showCopy(name);
      }
    };
    const stop4 = () => {
      stopped = true;
      post({
        type: "drop_stop",
        drop: drop4
      });
      end2();
    };
    const end2 = () => {
      clearTimeout(soon3);
      setCopying(null);
      if (shown6) shown6 = endCopy(name);
    };
    setCopying({
      name,
      files: files3.length,
      size: size3,
      done: 0,
      stop: stop4
    });
    const soon3 = window.setTimeout(() => {
      late3 = true;
      show5();
    }, SOON);
    const began2 = await ask({
      type: "drop_begin",
      new: fresh3,
      files: files3.map((f) => ({
        name: f.name,
        size: f.size
      }))
    });
    if (!began2.drop) {
      end2();
      warn(began2.why ?? "The files couldn't be added.");
      return;
    }
    drop4 = began2.drop;
    show5();
    let done = 0;
    for (const [n3, f] of files3.entries()) for (let at6 = 0; at6 < f.size && !stopped; at6 += PIECE4) {
      let data;
      try {
        data = await f.slice(at6, at6 + PIECE4).arrayBuffer();
      } catch {
        stop4();
        warn(`${f.name} can't be read, or it changed meanwhile. Nothing was added.`);
        return;
      }
      if (stopped) return;
      if (!await piece(`${drop4} ${n3} ${at6}`, data)) break;
      done += data.byteLength;
      const now6 = copying();
      if (now6 && !stopped) setCopying({
        ...now6,
        done
      });
    }
    if (stopped) return;
    const got2 = await ask({
      type: "drop_end",
      drop: drop4
    });
    if (stopped) return;
    const path = got2.paths?.[first5];
    if (got2.why || !path || !got2.folder) {
      end2();
      warn(got2.why ?? "The files couldn't be added.");
      return;
    }
    const looked = !shown6 || endCopy(name, true);
    shown6 = false;
    end2();
    if (got2.cleaned?.length) warn(`Password removed from ${got2.cleaned.join(", ")}. Have it changed.`);
    if (fresh3 || !projectName()) {
      const ready = new Promise((ok) => {
        cleared = ok;
      }), how = await openProject(got2.folder);
      if (!how) {
        warn(`${name} is in ${got2.folder}.`);
        return;
      }
      if (how === "opened") await ready;
    } else {
      tell({ type: "files_added" });
      if (got2.apart) warn("This chat works in its own copy, without the new files.");
    }
    if (files3.length > 1 && treeMode() !== "files") showTree("files");
    if (looked) openFile(path);
    else notice({ text: `${name} is added.` });
  }
  var Spot = (p) => (() => {
    var _el$ = _tmpl$101();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.firstChild;
    var _el$4 = _el$3.nextSibling;
    insert(_el$2, createComponent(FileIcon, { get name() {
      return p.icon;
    } }), _el$3);
    insert(_el$3, () => {
      return p.head;
    });
    insert(_el$4, () => {
      return p.say;
    });
    effect2(() => {
      return {
        e: !!(over5() === p.place),
        t: p.place
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && _el$.classList.toggle("on", e);
      t !== _p$?.t && setAttribute(_el$, "data-place", t);
    });
    return _el$;
  })();
  var Places = () => memo(() => {
    return memo(() => {
      return !!hangs();
    })() ? (() => {
      var _el$5 = _tmpl$231();
      insert(_el$5, (() => {
        var _c$ = memo(() => {
          return !!projectName();
        });
        return () => {
          return _c$() ? [createComponent(Spot, {
            place: "here",
            icon: "into",
            get head() {
              return "Add to " + projectName();
            }
          }), createComponent(Spot, {
            place: "new",
            icon: "fresh",
            head: "New project",
            get say() {
              return leftBusy() ? BUSY : "";
            }
          })] : createComponent(Spot, {
            place: "new",
            icon: "fresh",
            head: "Drop data files or scripts",
            say: "They become a new project"
          });
        };
      })());
      effect2(() => readShallow([
        "drop-all",
        look2(),
        { two: Boolean(projectName()) }
      ]), (_v$, _$p) => {
        className(_el$5, _v$, _$p);
      });
      return _el$5;
    })() : void 0;
  });
  function mountDrop() {
    const root5 = document.createElement("div");
    root5.id = "drop";
    document.body.append(root5);
    render(Places, root5);
    window.addEventListener("dragstart", () => {
      own2 = true;
    }, true);
    for (const type3 of ["dragend", "pointerdown"]) window.addEventListener(type3, () => {
      own2 = false;
    }, true);
    window.addEventListener("dragover", dragover, true);
    window.addEventListener("drop", drop3, true);
    hear("cleared", (m) => {
      if (!m.fresh) {
        cleared();
        cleared = () => {
        };
      }
    });
  }

  // src/app/places.ts
  var inSettings = () => document.body.classList.contains("set-open");
  var leaveSettings = () => tell({ type: "close_settings" });
  var nod = 0;
  function gilb(up2) {
    const at6 = document.getElementById("gilb"), strip = at6?.querySelector(".gilb-done");
    at6?.querySelector("i")?.dispatchEvent(new PointerEvent(up2 ? "pointerenter" : "pointerleave"));
    clearTimeout(nod);
    if (!at6 || !strip) return;
    if (!up2) {
      if (at6.dataset.look) {
        at6.dataset.mood = at6.dataset.mood === "done" ? at6.dataset.look : at6.dataset.mood;
        strip.getAnimations()[0]?.finish();
        delete at6.dataset.look;
      }
      return;
    }
    if (at6.dataset.mood !== "rest" && at6.dataset.mood !== "done") return;
    at6.dataset.look = at6.dataset.mood;
    at6.dataset.mood = "done";
    const [move2] = strip.getAnimations();
    if (!move2) return;
    move2.currentTime = 0;
    move2.play();
    nod = window.setTimeout(() => {
      move2.pause();
      move2.currentTime = 700;
    }, 1250);
  }
  var setting = (key4) => ({ name: "Settings", icon: "settings", open: () => tell({ type: "open_settings", key: key4 }), spot: `[id="set-${key4}"]`, area: "#settingsPage .wrap", rest: `[id="set-${key4}"]`, on: inSettings, shut: leaveSettings });
  var inTerminal2 = (button) => ({ name: "Terminal", icon: "prompt", open: () => openTerminal(false), spot: `#term .tm-head [aria-label^="${button}"]`, area: "#term", on: terminalOn, shut: hideTerminal, hidden: () => runOpen() && !terminalOn(), act: "terminal" });
  var onLeft = (sel, name, icon) => ({ name, icon, verb: "Show", open: () => {
  }, spot: "#left " + sel, hidden: () => !seen3("#left " + sel) });
  var PLACES3 = {
    "projects": { name: "Projects", icon: "project", open: openProjects, spot: "#projectLine", on: popupOpen, shut: () => closePopup() },
    "approved-from-cards": setting("action:rules"),
    "other-agents": { ...setting("otherAgents"), spot: '[id^="set-otherAgents."]', rest: '[id^="set-otherAgents."]' },
    // the first one that is on this computer
    "sietch": setting("info:sandbox"),
    "terminal-suggestions": setting("suggest"),
    "try-pr": setting("action:try_pr"),
    "update-back": setting("info:version"),
    "update-check": setting("updateCheck")
  };
  var SPOTS = {
    "drop-area": { name: "drop area", icon: "file", verb: "Show", open: () => showPlaces(true), calm: () => showPlaces(false), spot: ".drop-all", whole: true },
    "files": onLeft('[data-act="files"]', "Files button", "file"),
    "folder": onLeft(".l-project", "folder", "project"),
    "gilb": { name: "message box", icon: "gilb", verb: "Show", open: () => gilb(true), calm: () => gilb(false), spot: "#gilb > i", area: ".composer-card, #gilb", rest: "#gilb" },
    "terminal": onLeft('[data-act="terminal"]', "Terminal button", "prompt"),
    "terminal-find": inTerminal2("Find"),
    "terminal-push": inTerminal2("Push commits")
  };
  var NOWHERE = { "approvals": "tick", "chart": "chart", "chat": "gilb", "hands-off-mode": "rocket", "project-files": "file", "run-file": "file", "terminal": "prompt", "undo-run": "undo" };
  var WAIT2 = 2e3;
  var STAY2 = 2500;
  var FADE2 = 400;
  var AGAIN = 800;
  var TWICE = 400;
  var MOST8 = 320 * 120;
  var stop2 = () => {
  };
  var held3 = false;
  var looks2 = null;
  var dead = false;
  window.addEventListener("click", (e) => {
    if (dead && e.detail) {
      e.preventDefault();
      e.stopImmediatePropagation();
    }
    dead = false;
  }, true);
  window.addEventListener("pointerdown", (e) => {
    dead = false;
    if (looks2) looks2(e);
    else stop2();
  }, true);
  window.addEventListener("keyup", () => {
    held3 = false;
  }, true);
  window.addEventListener("keydown", (e) => {
    dead = false;
    if (e.repeat && held3) {
      e.preventDefault();
      e.stopImmediatePropagation();
      return;
    }
    held3 = false;
    if (looks2) looks2(e);
    else stop2();
  }, true);
  var seen3 = (sel) => {
    const el = document.querySelector(sel);
    if (!el?.checkVisibility({ visibilityProperty: true })) return null;
    const box6 = el.getBoundingClientRect();
    return box6.width && box6.bottom > 0 && box6.right > 0 && box6.top < innerHeight && box6.left < innerWidth ? box6 : null;
  };
  function glow(sel, hold3, done, whole = false) {
    const ring = document.createElement("div"), began2 = performance.now();
    ring.className = "nw-glow";
    let left4 = STAY2 + FADE2, last3 = 0, frame2 = 0;
    const end2 = () => {
      cancelAnimationFrame(frame2);
      ring.remove();
    };
    const draw3 = () => {
      const now6 = performance.now(), box6 = seen3(sel), el = document.querySelector(sel);
      if (box6 && el && (whole || box6.width * box6.height <= MOST8)) {
        if (!last3) {
          last3 = now6;
          ring.style.borderRadius = Math.max(4, parseFloat(getComputedStyle(el).borderRadius) || 0) + 2 + "px";
          if (!whole) document.body.append(ring);
        } else ring.classList.toggle("on", left4 > FADE2);
        document.querySelector("#settingsPage .flash")?.classList.remove("flash");
        const x = Math.max(box6.left - 2, 1), y = Math.max(box6.top - 2, 1);
        Object.assign(ring.style, { left: x + "px", top: y + "px", width: Math.min(box6.right + 2, innerWidth - 1) - x + "px", height: Math.min(box6.bottom + 2, innerHeight - 1) - y + "px" });
        left4 = hold3() ? Math.max(left4, AGAIN + FADE2) : left4 - (now6 - last3);
        last3 = now6;
      } else if (last3 || now6 - began2 > WAIT2) left4 = 0;
      if (left4 > 0) frame2 = requestAnimationFrame(draw3);
      else {
        end2();
        done(last3 > 0);
      }
    };
    frame2 = requestAnimationFrame(draw3);
    return end2;
  }
  function mark3(sel) {
    stop2();
    stop2 = glow(sel, () => false, () => {
    });
  }
  var SIGNS = ["#left .l-news", ".l-sign", "#term.on .tm-sign", ".pc .tm-sign", ".fv-head .tm-sign"];
  var home = () => SIGNS.find((sel) => seen3(sel)) ?? "#showChats";
  function goHome() {
    for (const sel of [home(), "#term.on .tm-head button", ".pc .fv-head button", ".fv-head button"]) {
      if (seen3(sel)) {
        document.querySelector(sel)?.focus();
        return;
      }
    }
  }
  function look3(place2, back3) {
    const sel = place2.spot, area2 = place2.area ?? sel, rest = place2.rest ?? area2, began2 = performance.now(), was = place2.on?.() === true;
    const within = (at6, of = area2) => !place2.whole && at6 instanceof Element && at6.closest(of) !== null;
    let inside4 = false, tabbed = false;
    const typing = () => tabbed && within(document.activeElement);
    const over6 = (e) => {
      inside4 = within(e.target, rest);
    }, out = (e) => {
      if (!e.relatedTarget) inside4 = false;
    };
    const drag = (e) => {
      if (e.dataTransfer?.types.includes("Files")) end2("stays");
    };
    const quit = () => {
      looks2 = null;
      unglow();
      place2.calm?.();
      window.removeEventListener("pointermove", over6, true);
      window.removeEventListener("pointerout", out, true);
      window.removeEventListener("dragover", drag, true);
    };
    const end2 = (how) => {
      quit();
      try {
        if (how !== "stays" && !was) place2.shut?.();
      } finally {
        back3(how);
      }
    };
    stop2();
    held3 = true;
    if (place2.name !== "Settings" && inSettings()) leaveSettings();
    place2.open();
    const unglow = glow(sel, () => inside4 || typing(), (shown6) => end2(shown6 ? "back" : "lost"), place2.whole);
    window.addEventListener("pointermove", over6, true);
    window.addEventListener("pointerout", out, true);
    window.addEventListener("dragover", drag, true);
    looks2 = (e) => {
      const key4 = e instanceof KeyboardEvent ? e.key : "";
      if (/^(Shift|Control|Alt|Meta|AltGraph)$/.test(key4)) return;
      if (key4 === "Tab" && typing()) return;
      const early2 = !key4 && performance.now() - began2 < TWICE;
      if (!early2 && (key4 ? typing() && key4 !== "Escape" : within(e.target))) {
        end2("stays");
        return;
      }
      e.preventDefault();
      e.stopImmediatePropagation();
      dead = !key4;
      if (early2) return;
      if (key4 !== "Tab" || place2.whole) {
        end2("back");
        return;
      }
      tabbed = true;
      const el = document.querySelector(sel);
      (el?.matches("button, a, input") ? el : el?.querySelector("button, a, input"))?.focus();
    };
    return quit;
  }

  // src/app/Versions.tsx
  var Versions_exports = {};
  __export(Versions_exports, {
    Versions: () => Versions,
    day: () => day2,
    plain: () => plain3,
    split: () => split2,
    useVersions: () => useVersions
  });
  var _tmpl$110 = /* @__PURE__ */ template(`<mark>`);
  var _tmpl$233 = /* @__PURE__ */ template(`<div class=nw-vers id=dlRows role=listbox aria-label="All versions">`);
  var _tmpl$324 = /* @__PURE__ */ template(`<div class=dl-none>Nothing found`);
  var _tmpl$421 = /* @__PURE__ */ template(`<div class=nw-ver role=option><em></em><em></em><span>`);
  var CODE = /(?<![^\s(])`([^`]+)`/;
  var split2 = (text3) => text3.split(CODE);
  var plain3 = (text3) => split2(text3).join("");
  var day2 = (date, month) => {
    const at6 = /* @__PURE__ */ new Date(date + "T12:00");
    return at6.toLocaleDateString("en-US", {
      month,
      day: "numeric",
      ...Date.now() - at6.getTime() > 300 * 864e5 ? { year: "numeric" } : {}
    });
  };
  var ROW7 = 30;
  var wordsOf = (find2) => find2.toLowerCase().split(/\s+/).filter(Boolean);
  var told2 = (r) => r.notes.length > 0 || r.security;
  function useVersions(all3) {
    const said3 = new Map(all3.map((r) => [r.version, [...r.notes.map((n3) => n3.title), ...r.notes.flatMap((n3) => [n3.text, ...n3.points]).filter(Boolean)].map(plain3)]));
    const [high5, setHigh5] = createSignal2(ROW7);
    let own3;
    const slots = () => Math.max(1, Math.floor(high5() / ROW7) - ((own3?.found().length ?? 0) * ROW7 > high5() ? 1 : 0));
    const rows2 = own3 = useRows(() => all3.map((r) => ({
      value: r.version,
      label: [
        day2(r.date, "long"),
        day2(r.date, "short"),
        ...said3.get(r.version) ?? []
      ].join("\n")
    })), slots);
    const of = (version) => all3.find((r) => r.version === version);
    const line = (r, exact2 = false) => {
      const words3 = wordsOf(rows2.find()), lines3 = [exact2 && words3.length ? "" : r.about ?? "", ...said3.get(r.version) ?? []].map((text3) => ({
        text: text3,
        has: words3.filter((w) => text3.toLowerCase().includes(w)).length
      }));
      return lines3.reduce((best, l) => l.has > best.has ? l : best).text;
    };
    return {
      rows: rows2,
      of,
      line,
      /** The list gets the height that `main` has below the search. */
      fit: (main) => {
        const list5 = main.querySelector(".nw-vers");
        if (!list5) return;
        setHigh5(main.getBoundingClientRect().bottom - parseFloat(getComputedStyle(main).paddingBottom) - list5.getBoundingClientRect().top);
        flush();
        rows2.go(rows2.at());
      },
      take: (open3) => {
        const r = of(rows2.now()?.value ?? "");
        if (r && told2(r)) open3(r, line(r, true));
      }
    };
  }
  var Marked = (p) => {
    const parts2 = () => {
      const words3 = wordsOf(p.find).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
      if (!words3.length) return [p.text];
      const any = new RegExp(`(${words3.join("|")})`, "i"), at6 = p.text.search(any);
      const start2 = at6 > (innerWidth > 700 ? 60 : 16) ? p.text.lastIndexOf(" ", at6 - 12) + 1 : 0;
      return ((start2 ? "… " : "") + p.text.slice(start2)).split(any);
    };
    return createComponent(For, {
      get each() {
        return parts2();
      },
      keyed: false,
      children: (part5, i) => memo(() => {
        return i % 2 ? (() => {
          var _el$ = _tmpl$110();
          insert(_el$, part5);
          return _el$;
        })() : part5();
      })
    });
  };
  var Versions = (p) => {
    const rows2 = p.its.rows, to = () => rows2.first() + rows2.shown().length;
    return [
      createComponent(Filter, {
        rows: rows2,
        hint: "Search",
        name: "Search all versions"
      }),
      (() => {
        var _el$2 = _tmpl$233();
        insert(_el$2, createComponent(For, {
          get each() {
            return rows2.shown();
          },
          keyed: (i) => i.value,
          get fallback() {
            return _tmpl$324();
          },
          children: (i, n3) => {
            const at6 = () => rows2.first() + n3(), on2 = () => at6() === rows2.at(), r = () => p.its.of(i().value);
            var _el$4 = _tmpl$421();
            var _el$5 = _el$4.firstChild;
            var _el$6 = _el$5.nextSibling;
            var _el$7 = _el$6.nextSibling;
            _el$4.addEventListener("click", () => {
              rows2.go(at6());
              p.its.take(p.take);
            });
            _el$4.addEventListener("pointermove", () => {
              if (!on2()) rows2.go(at6());
            });
            insert(_el$5, () => {
              return day2(r().date, "short");
            });
            insert(_el$6, () => {
              return r().version;
            });
            insert(_el$7, createComponent(Marked, {
              get text() {
                return p.its.line(r());
              },
              get find() {
                return rows2.find();
              }
            }));
            effect2(() => {
              return {
                e: !!on2(),
                t: "dl" + at6(),
                a: on2() ? "true" : "false",
                o: told2(r()) ? void 0 : "true"
              };
            }, ({ e, t, a, o }, _p$) => {
              e !== _p$?.e && _el$4.classList.toggle("on", e);
              t !== _p$?.t && setAttribute(_el$4, "id", t);
              a !== _p$?.a && setAttribute(_el$4, "aria-selected", a);
              o !== _p$?.o && setAttribute(_el$4, "aria-disabled", o);
            });
            return _el$4;
          }
        }));
        return _el$2;
      })(),
      memo(() => {
        return memo(() => {
          return !!rows2.more();
        })() ? createComponent(p.more, {
          get from() {
            return rows2.first();
          },
          get to() {
            return to();
          },
          get of() {
            return rows2.found().length;
          },
          go: (next2) => rows2.go(next2 ? Math.min(next2 + rows2.shown().length, rows2.found().length) - 1 : 0)
        }) : void 0;
      })
    ];
  };

  // src/app/News.tsx
  var _tmpl$111 = /* @__PURE__ */ template(`<code>`);
  var _tmpl$234 = /* @__PURE__ */ template(`<div class=nw-head><b></b><span class=nw-soft></span><button class="dl-ib nw-ib"data-tip=Close aria-label=Close>`);
  var _tmpl$325 = /* @__PURE__ */ template(`<button class="dl-ib nw-ib"data-tip="Web page, for sharing"aria-label="Web page, for sharing">`);
  var _tmpl$422 = /* @__PURE__ */ template(`<button class="nw-go wide">Update`);
  var _tmpl$517 = /* @__PURE__ */ template(`<span class=nw-day> yet`);
  var _tmpl$616 = /* @__PURE__ */ template(`<button class=nw-row><span></span><!>`);
  var _tmpl$715 = /* @__PURE__ */ template(`<button class=nw-more>–<!> of <!><!>`);
  var _tmpl$814 = /* @__PURE__ */ template(`<div class=nw-box role=dialog aria-modal=true aria-label="What's new"tabindex=-1><div class=nw-list><!><!><!><!><!></div><div class=nw-main><!><!><!><span class=nw-said role=status>`);
  var _tmpl$913 = /* @__PURE__ */ template(`<i class=nw-was>`);
  var _tmpl$1012 = /* @__PURE__ */ template(`<span role=img aria-label=Opened>`);
  var _tmpl$1112 = /* @__PURE__ */ template(`<div class=nw-sep>`);
  var _tmpl$128 = /* @__PURE__ */ template(`<em>`);
  var _tmpl$138 = /* @__PURE__ */ template(`<div class=nw-all>`);
  var _tmpl$146 = /* @__PURE__ */ template(`<button class="dl-ib nw-ib nw-ph"data-tip="All of it"aria-label="All of it">`);
  var _tmpl$155 = /* @__PURE__ */ template(`<span>since <!><!>`);
  var _tmpl$164 = /* @__PURE__ */ template(`<span> · `);
  var _tmpl$174 = /* @__PURE__ */ template(`<div class=nw-text><h3>`);
  var _tmpl$184 = /* @__PURE__ */ template(`<div class=nw-line><span>`);
  var _tmpl$194 = /* @__PURE__ */ template(`<button class="dl-ib nw-ib">`);
  var _tmpl$204 = /* @__PURE__ */ template(`<div class=nw-text><h3></h3><!><!><div id=nwWords>`);
  var _tmpl$2111 = /* @__PURE__ */ template(`<button class=nw-go aria-describedby=nwWords><!> <!><!>`);
  var _tmpl$2210 = /* @__PURE__ */ template(`<button class="nw-go plain"aria-describedby=nwWords><code>`);
  var _tmpl$235 = /* @__PURE__ */ template(`<p>`);
  var _tmpl$242 = /* @__PURE__ */ template(`<div class=nw-box role=dialog aria-modal=true aria-label="What's new"tabindex=-1 autofocus><div class=nw-list></div><div class=nw-main><div class=nw-text><h3>mentat </h3><div id=nwWords role=status>`);
  var _tmpl$252 = /* @__PURE__ */ template(`<i class="nw-ib nw-ph">`);
  var _tmpl$262 = /* @__PURE__ */ template(`<span class=nw-wait>Getting its notes`);
  var FIXES = "/fixes";
  var KNOW = "/know";
  var ALL2 = "/all";
  var GROUPS = {
    [FIXES]: {
      name: "Better and fixed",
      icon: "tick",
      kinds: ["better", "fixed"]
    },
    [KNOW]: {
      name: "Good to know",
      icon: "info",
      kinds: ["know"]
    }
  };
  var [chosen2, choose] = createSignal2("");
  var [viewed, view] = createSignal2("");
  var [opened, setOpened] = createSignal2([]);
  var [lost, setLost] = createSignal2([]);
  var said2 = Object.assign(document.createElement("div"), {
    id: "nwSaid",
    role: "status"
  });
  var byKey = null;
  var newsKey = (what) => {
    const press3 = byKey;
    press3?.(what);
    return press3 !== null;
  };
  var placeOf = (n3) => {
    const from4 = n3?.spot ? SPOTS : PLACES3, id = n3?.spot || n3?.where || "";
    const at6 = n3 && !lost().includes(n3.topic) && Object.hasOwn(from4, id) ? from4[id] : void 0;
    return at6?.hidden?.() ? void 0 : at6;
  };
  var commandOf = (n3) => placeOf(n3) ? "" : /(?<![^\s(])`(mentat [^`]+)`/.exec([n3.text, ...n3.points].join(" "))?.[1] ?? "";
  var Words = (p) => createComponent(For, {
    get each() {
      return split2(p.of);
    },
    keyed: false,
    children: (part5, i) => memo(() => {
      return i % 2 ? (() => {
        var _el$ = _tmpl$111();
        insert(_el$, part5);
        return _el$;
      })() : part5();
    })
  });
  var freshOf = (news3) => news3.notes.filter((n3) => n3.kind === "new").sort((a, b) => Number(b.top) - Number(a.top));
  var groupOf = (news3, id) => news3.notes.filter((n3) => GROUPS[id]?.kinds.includes(n3.kind));
  var nowOf = (its3) => its3.versions?.find((v) => v.version === viewed()) ?? its3;
  var rowsOf2 = (its3, news3 = nowOf(its3)) => [
    ...freshOf(news3).map((n3) => n3.topic),
    ...Object.keys(GROUPS).filter((id) => groupOf(news3, id).length || id === FIXES && news3.security),
    ...(its3.versions?.length ?? 0) > 1 ? [ALL2] : []
  ];
  var Head = (p) => (() => {
    var _el$2 = _tmpl$234();
    var _el$3 = _el$2.firstChild;
    var _el$4 = _el$3.nextSibling;
    var _el$5 = _el$4.nextSibling;
    insert(_el$2, () => {
      return p.lead;
    }, _el$3);
    insert(_el$3, () => {
      return p.name;
    });
    insert(_el$4, () => {
      return p.small;
    });
    insert(_el$2, (() => {
      var _c$ = memo(() => {
        return !!p.page;
      });
      return () => {
        return _c$() ? (() => {
          var _el$6 = _tmpl$325();
          _el$6.addEventListener("click", () => window.mentatLink?.(p.page));
          insert(_el$6, createComponent(Icon2, { name: "out" }));
          return _el$6;
        })() : void 0;
      };
    })(), _el$5);
    _el$5.addEventListener("click", () => p.done(null));
    insert(_el$5, createComponent(Icon2, { name: "close" }));
    return _el$2;
  })();
  var Update = (p) => (() => {
    var _el$7 = _tmpl$422();
    var _el$8 = _el$7.firstChild;
    _el$7.addEventListener("click", () => p.done(() => post({ type: "update" })));
    insert(_el$7, createComponent(Icon2, { name: "download" }), _el$8);
    return _el$7;
  })();
  var Later = () => ["not installed", _tmpl$517()];
  var Box = (p) => {
    let box6, list5, main;
    const its3 = untrack(() => p.its), past2 = useVersions(its3.versions ?? []), all3 = () => chosen2() === ALL2;
    const news3 = createMemo2(() => nowOf(its3)), fresh3 = createMemo2(() => freshOf(news3())), rows2 = createMemo2(() => rowsOf2(its3)), group = (id) => groupOf(news3(), id);
    const later = () => news3().later === true;
    const note2 = () => fresh3().find((n3) => n3.topic === chosen2());
    const heading = () => later() && !all3() ? GROUPS[chosen2()]?.name ?? `mentat ${news3().version}` : "";
    const page5 = () => all3() || viewed() ? its3.page.replace(/[^/]+\/$/, all3() ? "" : viewed() + "/") : its3.page;
    const [listed2, setListed] = createSignal2(false), [copied2, setCopied2] = createSignal2("");
    const [room3, setRoom2] = createSignal2(untrack(fresh3).length), [first5, setFirst] = createSignal2(0), [fits2, setFits] = createSignal2(1);
    const from4 = () => Math.floor(Math.max(0, fresh3().findIndex((n3) => n3.topic === chosen2())) / room3()) * room3();
    const lines3 = createMemo2(() => {
      const n3 = note2();
      if (n3) return [...n3.text ? [{
        words: n3.text,
        lead: true
      }] : [], ...n3.points.map((words3) => ({ words: words3 }))];
      return [...group(chosen2()).map((of) => ({
        words: of.title,
        of
      })), ...chosen2() === FIXES && news3().security ? [{ words: "Includes security fixes" }] : []];
    });
    const shown6 = () => lines3().slice(first5(), first5() + fits2());
    const over6 = (el) => el.scrollHeight > el.clientHeight;
    function fit3() {
      if (!list5 || !main) return;
      const had = document.activeElement?.matches(".nw-more") ? document.activeElement.parentElement : null, film = main.querySelector(".nw-film:focus");
      fitFilm(main, false);
      setRoom2(Math.max(1, fresh3().length));
      setFits(Math.max(1, lines3().length));
      flush();
      while (over6(list5) && room3() > 1) {
        setRoom2(room3() - 1);
        flush();
      }
      if (all3()) past2.fit(main);
      else while (over6(main) && fits2() > 1) {
        setFits(fits2() - 1);
        flush();
      }
      fitFilm(main, true);
      if (film) (film.hidden ? box6 : film)?.focus();
      if (had && document.activeElement === document.body) (had.querySelector(".nw-more") ?? box6)?.focus();
    }
    const find2 = () => {
      box6?.querySelector("input")?.focus();
    };
    const land3 = () => {
      const row = box6?.querySelector('.nw-row[aria-current="true"]'), go2 = box6?.querySelector(".nw-go");
      if (all3() && !row?.checkVisibility()) find2();
      else (row?.checkVisibility() ? row : later() ? box6 : go2 ?? box6)?.focus();
    };
    const to = (id) => {
      choose(id);
      setFirst(0);
      setCopied2("");
      flush();
      fit3();
      land3();
    };
    function openAt(r, line) {
      const n3 = r.notes.find((x) => [
        x.title,
        x.text,
        ...x.points
      ].some((t) => t && plain3(t) === line));
      view(r.version);
      flush();
      to((n3?.kind === "new" ? n3.topic : Object.keys(GROUPS).find((id) => n3 && GROUPS[id]?.kinds.includes(n3.kind))) ?? rows2()[0] ?? ALL2);
      const at6 = n3 ? lines3().findIndex((l) => l.of === n3) : 0;
      if (at6 >= fits2()) {
        setFirst(Math.floor(at6 / fits2()) * fits2());
        flush();
        fit3();
      }
    }
    let away4 = null;
    const open3 = (n3, place2) => {
      const had = document.activeElement;
      if (!opened().includes(n3.topic)) {
        setOpened((all4) => [...all4, n3.topic]);
        post({
          type: "news",
          used: n3.topic
        });
      }
      aside2(true);
      said2.textContent = `Showing ${place2.name}. What's new comes back.`;
      away4 = look3(place2, (how) => {
        away4 = null;
        said2.textContent = "";
        if (how === "stays") {
          const at6 = document.activeElement;
          p.done(() => {
            post({
              type: "news",
              used: n3.topic,
              stays: true
            });
            newsUsed();
            if (at6 instanceof HTMLElement && at6 !== document.body) at6.focus();
            mark3(home());
          });
          return;
        }
        aside2(false);
        if (how === "lost") {
          setLost((all4) => [...all4, n3.topic]);
          flush();
          fit3();
          land3();
        } else if (had instanceof HTMLElement) had.focus({ preventScroll: true });
      });
    };
    const copy2 = (text3) => {
      void navigator.clipboard?.writeText(text3).then(() => {
        setCopied2(text3);
        flush();
      }, () => {
      });
    };
    function press3() {
      const n3 = note2(), place2 = placeOf(n3);
      if (all3()) find2();
      else if (later()) box6?.querySelector(".nw-go")?.focus();
      else if (n3 && place2) open3(n3, place2);
      else if (n3 && commandOf(n3)) copy2(commandOf(n3));
    }
    function key4(e) {
      const by = e.key === "ArrowDown" ? 1 : e.key === "ArrowUp" ? -1 : 0;
      if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
      if (e.target instanceof HTMLInputElement) {
        if (!past2.rows.key(e) && e.key !== "Enter") return;
        if (e.key === "Enter" && !e.repeat) past2.take(openAt);
        e.preventDefault();
        e.stopPropagation();
        return;
      }
      if (e.repeat && !by) {
        if (e.key !== "Tab") e.preventDefault();
        return;
      }
      const film = main?.querySelector(".nw-film");
      if (e.key === " ") {
        if (!(e.target instanceof Element && e.target.matches('.nw-row[aria-current="true"], .nw-box')) || !film?.checkVisibility()) return;
        film.click();
      } else if (by) {
        const next2 = rows2()[rows2().indexOf(chosen2()) + by];
        if (next2 !== void 0) to(next2);
      } else if (e.key === "Enter" && e.target instanceof Element && e.target.matches('.nw-row[aria-current="true"], .nw-box')) {
        if (listed2()) {
          setListed(false);
          flush();
          fit3();
          land3();
        } else press3();
      } else return;
      e.preventDefault();
      e.stopPropagation();
    }
    byKey = (what) => {
      if (!later() && placeOf(note2())?.act === what) press3();
    };
    onSettled(() => {
      queueMicrotask(() => {
        fit3();
        land3();
      });
      const size3 = new ResizeObserver(() => fit3());
      if (box6) size3.observe(box6);
      return () => {
        size3.disconnect();
        byKey = null;
        away4?.();
        said2.textContent = "";
      };
    });
    const Row3 = (r) => (() => {
      var _el$10 = _tmpl$616();
      var _el$11 = _el$10.firstChild;
      var _el$12 = _el$11.nextSibling;
      _el$10.addEventListener("click", () => {
        setListed(false);
        to(r.id);
        if (r.id === ALL2) find2();
      });
      insert(_el$10, createComponent(Icon2, { get name() {
        return r.icon;
      } }), _el$11);
      insert(_el$11, () => {
        return r.name;
      });
      insert(_el$10, () => {
        return r.end;
      }, _el$12);
      effect2(() => {
        return {
          e: !!(chosen2() === r.id),
          t: r.id.startsWith("/") ? void 0 : r.id,
          a: chosen2() === r.id ? "true" : void 0,
          o: chosen2() === r.id ? "0" : "-1"
        };
      }, ({ e, t, a, o }, _p$) => {
        e !== _p$?.e && _el$10.classList.toggle("on", e);
        t !== _p$?.t && setAttribute(_el$10, "data-topic", t);
        a !== _p$?.a && setAttribute(_el$10, "aria-current", a);
        o !== _p$?.o && setAttribute(_el$10, "tabindex", o);
      });
      return _el$10;
    })();
    const More2 = (m) => (() => {
      var _el$13 = _tmpl$715();
      var _el$14 = _el$13.firstChild;
      var _el$15 = _el$14.nextSibling;
      var _el$16 = _el$15.nextSibling;
      var _el$17 = _el$16.nextSibling;
      var _el$18 = _el$17.nextSibling;
      _el$13.addEventListener("click", () => m.go(m.to < m.of ? m.to : 0));
      insert(_el$13, () => {
        return m.from + 1;
      }, _el$14);
      insert(_el$13, () => {
        return m.to;
      }, _el$15);
      insert(_el$13, () => {
        return m.of;
      }, _el$17);
      insert(_el$13, createComponent(Icon2, { name: "back" }), _el$18);
      effect2(() => `${m.from + 1} to ${m.to} of ${m.of}: show the next ones`, (_v$, _$p) => {
        _v$ !== _$p && setAttribute(_el$13, "aria-label", _v$);
      });
      return _el$13;
    })();
    var _el$19 = _tmpl$814();
    var _el$20 = _el$19.firstChild;
    var _el$21 = _el$20.firstChild;
    var _el$22 = _el$21.nextSibling;
    var _el$23 = _el$22.nextSibling;
    var _el$24 = _el$23.nextSibling;
    var _el$25 = _el$24.nextSibling;
    var _el$26 = _el$20.nextSibling;
    var _el$27 = _el$26.firstChild;
    var _el$28 = _el$27.nextSibling;
    var _el$29 = _el$28.nextSibling;
    var _el$30 = _el$29.nextSibling;
    _el$19.addEventListener("keydown", key4);
    ref(() => {
      return (el) => {
        box6 = el;
      };
    }, _el$19);
    ref(() => {
      return (el) => {
        list5 = el;
      };
    }, _el$20);
    insert(_el$20, createComponent(For, {
      get each() {
        return fresh3().slice(from4(), from4() + room3());
      },
      children: (n3) => createComponent(Row3, {
        get id() {
          return n3.topic;
        },
        get icon() {
          return PLACES3[n3.where]?.icon ?? NOWHERE[n3.where] ?? "tag";
        },
        get name() {
          return plain3(n3.title);
        },
        get end() {
          var _el$31 = _tmpl$913();
          insert(_el$31, (() => {
            var _c$7 = memo(() => {
              return !!(!later() && opened().includes(n3.topic));
            });
            return () => {
              return _c$7() ? (() => {
                var _el$32 = _tmpl$1012();
                insert(_el$32, createComponent(Icon2, { name: "tick" }));
                return _el$32;
              })() : void 0;
            };
          })());
          return _el$31;
        }
      })
    }), _el$21);
    insert(_el$20, (() => {
      var _c$2 = memo(() => {
        return room3() < fresh3().length;
      });
      return () => {
        return _c$2() ? createComponent(More2, {
          get from() {
            return from4();
          },
          get to() {
            return Math.min(from4() + room3(), fresh3().length);
          },
          get of() {
            return fresh3().length;
          },
          go: (next2) => {
            const n3 = fresh3()[next2];
            if (n3) to(n3.topic);
          }
        }) : void 0;
      };
    })(), _el$22);
    insert(_el$20, (() => {
      var _c$3 = memo(() => {
        return !!(fresh3().length && rows2().some((id) => GROUPS[id]));
      });
      return () => {
        return _c$3() ? _tmpl$1112() : void 0;
      };
    })(), _el$23);
    insert(_el$20, createComponent(For, {
      get each() {
        return rows2().filter((id) => GROUPS[id]);
      },
      children: (id) => createComponent(Row3, {
        id,
        get icon() {
          return GROUPS[id].icon;
        },
        get name() {
          return GROUPS[id].name;
        },
        get end() {
          var _el$34 = _tmpl$128();
          insert(_el$34, () => {
            return group(id).length || "";
          });
          return _el$34;
        }
      })
    }), _el$24);
    insert(_el$20, (() => {
      var _c$4 = memo(() => {
        return !!rows2().includes(ALL2);
      });
      return () => {
        return _c$4() ? (() => {
          var _el$35 = _tmpl$138();
          insert(_el$35, createComponent(Row3, {
            id: ALL2,
            icon: "list",
            name: "All versions"
          }));
          return _el$35;
        })() : void 0;
      };
    })(), _el$25);
    insert(_el$19, createComponent(Head, {
      get name() {
        return all3() ? "All versions" : "What's new";
      },
      get page() {
        return memo(() => {
          return !!its3.page;
        })() ? page5() : its3.page;
      },
      get done() {
        return p.done;
      },
      get lead() {
        var _el$36 = _tmpl$146();
        _el$36.addEventListener("click", () => {
          setListed(!listed2());
          flush();
          fit3();
          land3();
        });
        insert(_el$36, createComponent(Icon2, { name: "list" }));
        effect2(() => listed2() ? "true" : "false", (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$36, "aria-expanded", _v$);
        });
        return _el$36;
      },
      get small() {
        return createComponent(Show, {
          get when() {
            return !all3();
          },
          get children() {
            return [memo(() => {
              return memo(() => {
                return !!(!viewed() && its3.since);
              })() ? (() => {
                var _el$37 = _tmpl$155();
                var _el$38 = _el$37.firstChild;
                var _el$39 = _el$38.nextSibling;
                var _el$40 = _el$39.nextSibling;
                insert(_el$37, () => {
                  return its3.since;
                }, _el$39);
                insert(_el$37, () => {
                  return later() ? " · " : "";
                }, _el$40);
                effect2(() => !!later(), (_v$, _$p) => {
                  _v$ !== _$p && _el$37.classList.toggle("nw-day", _v$);
                });
                return _el$37;
              })() : [
                memo(() => {
                  return news3().version;
                }),
                (() => {
                  var _el$41 = _tmpl$164();
                  insert(_el$41, () => {
                    return day2(news3().date, "long");
                  }, null);
                  effect2(() => !!later(), (_v$, _$p) => {
                    _v$ !== _$p && _el$41.classList.toggle("nw-day", _v$);
                  });
                  return _el$41;
                })(),
                memo(() => {
                  return later() ? " · " : "";
                })
              ];
            }), createComponent(Show, {
              get when() {
                return later();
              },
              get children() {
                return createComponent(Later, {});
              }
            })];
          }
        });
      }
    }), _el$26);
    ref(() => {
      return (el) => {
        main = el;
      };
    }, _el$26);
    insert(_el$26, (() => {
      var _c$5 = memo(() => {
        return !!all3();
      });
      return () => {
        return _c$5() ? createComponent(Versions, {
          its: past2,
          take: openAt,
          more: More2
        }) : void 0;
      };
    })(), _el$27);
    insert(_el$26, createComponent(Show, {
      get when() {
        return note2();
      },
      get fallback() {
        return [createComponent(Show, {
          get when() {
            return heading();
          },
          children: (h) => (() => {
            var _el$43 = _tmpl$174();
            var _el$44 = _el$43.firstChild;
            insert(_el$44, h);
            insert(_el$43, createComponent(Update, { get done() {
              return p.done;
            } }), null);
            return _el$43;
          })()
        }), createComponent(For, {
          get each() {
            return shown6();
          },
          children: (line) => (() => {
            var _el$45 = _tmpl$184();
            var _el$46 = _el$45.firstChild;
            insert(_el$46, createComponent(Words, { get of() {
              return line.words;
            } }));
            insert(_el$45, createComponent(Show, {
              get when() {
                return memo(() => {
                  return !!later();
                })() ? void 0 : placeOf(line.of);
              },
              children: (at6) => (() => {
                var _el$47 = _tmpl$194();
                _el$47.addEventListener("click", () => {
                  if (line.of) open3(line.of, at6());
                });
                insert(_el$47, createComponent(Icon2, { get name() {
                  return at6().icon;
                } }));
                effect2(() => {
                  return {
                    e: (at6().verb ?? "Open") + " " + at6().name,
                    t: (at6().verb ?? "Open") + " " + at6().name
                  };
                }, ({ e, t }, _p$) => {
                  e !== _p$?.e && setAttribute(_el$47, "data-tip", e);
                  t !== _p$?.t && setAttribute(_el$47, "aria-label", t);
                });
                return _el$47;
              })()
            }), null);
            return _el$45;
          })()
        })];
      },
      children: (n3) => (() => {
        var _el$48 = _tmpl$204();
        var _el$49 = _el$48.firstChild;
        var _el$50 = _el$49.nextSibling;
        var _el$51 = _el$50.nextSibling;
        var _el$52 = _el$51.nextSibling;
        insert(_el$49, createComponent(Words, { get of() {
          return n3().title;
        } }));
        insert(_el$48, (() => {
          var _c$8 = memo(() => {
            return !!later();
          });
          return () => {
            return _c$8() ? createComponent(Update, { get done() {
              return p.done;
            } }) : void 0;
          };
        })(), _el$50);
        insert(_el$48, createComponent(Show, {
          get when() {
            return memo(() => {
              return !!later();
            })() ? void 0 : placeOf(n3());
          },
          children: (at6) => (() => {
            var _el$53 = _tmpl$2111();
            var _el$54 = _el$53.firstChild;
            var _el$55 = _el$54.nextSibling;
            var _el$56 = _el$55.nextSibling;
            var _el$57 = _el$56.nextSibling;
            _el$53.addEventListener("click", press3);
            insert(_el$53, createComponent(Icon2, { get name() {
              return at6().icon;
            } }), _el$54);
            insert(_el$53, () => {
              return at6().verb ?? "Open";
            }, _el$55);
            insert(_el$53, () => {
              return at6().name;
            }, _el$56);
            insert(_el$53, createComponent(Show, {
              get when() {
                return at6().act;
              },
              children: (act2) => createComponent(Keycap, { get keys() {
                return capOf(act2(), MAC);
              } })
            }), _el$57);
            effect2(() => at6().act ? capOf(at6().act ?? "", MAC).replaceAll(" ", "+") : void 0, (_v$, _$p) => {
              _v$ !== _$p && setAttribute(_el$53, "aria-keyshortcuts", _v$);
            });
            return _el$53;
          })()
        }), _el$51);
        insert(_el$48, createComponent(Show, {
          get when() {
            return memo(() => {
              return !!later();
            })() ? "" : commandOf(n3());
          },
          children: (line) => (() => {
            var _el$58 = _tmpl$2210();
            var _el$59 = _el$58.firstChild;
            _el$58.addEventListener("click", press3);
            insert(_el$59, line);
            insert(_el$58, createComponent(Icon2, { get name() {
              return copied2() ? "tick" : "copy";
            } }), null);
            effect2(() => {
              return {
                e: copied2() ? "Copied" : "Copy",
                t: "Copy " + line()
              };
            }, ({ e, t }, _p$) => {
              e !== _p$?.e && setAttribute(_el$58, "data-tip", e);
              t !== _p$?.t && setAttribute(_el$58, "aria-label", t);
            });
            return _el$58;
          })()
        }), _el$52);
        insert(_el$52, createComponent(For, {
          get each() {
            return shown6();
          },
          children: (line) => (() => {
            var _el$60 = _tmpl$235();
            insert(_el$60, createComponent(Words, { get of() {
              return line.words;
            } }));
            effect2(() => !line.lead, (_v$, _$p) => {
              _v$ !== _$p && _el$60.classList.toggle("point", _v$);
            });
            return _el$60;
          })()
        }));
        return _el$48;
      })()
    }), _el$28);
    insert(_el$26, (() => {
      var _c$6 = memo(() => {
        return shown6().length < lines3().length;
      });
      return () => {
        return _c$6() ? createComponent(More2, {
          get from() {
            return first5();
          },
          get to() {
            return first5() + shown6().length;
          },
          get of() {
            return lines3().length;
          },
          go: (next2) => {
            setFirst(next2);
            flush();
            fit3();
          }
        }) : void 0;
      };
    })(), _el$29);
    insert(_el$26, createComponent(Show, {
      get when() {
        return memo(() => {
          return !!note2()?.film;
        })() ? note2()?.topic : void 0;
      },
      keyed: true,
      children: (topic) => createComponent(Film, {
        topic,
        get seconds() {
          return note2()?.film ?? 0;
        },
        ready: fit3
      })
    }), _el$30);
    insert(_el$30, () => {
      return copied2() ? "Copied" : "";
    });
    effect2(() => {
      return {
        e: !!listed2(),
        t: !!(room3() < fresh3().length)
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && _el$19.classList.toggle("listed", e);
      t !== _p$?.t && _el$20.classList.toggle("tight", t);
    });
    return _el$19;
  };
  var Ahead = (p) => {
    const [got2, setGot2] = createSignal2(null);
    onSettled(() => {
      let here2 = true;
      void ask({
        type: "news",
        out: p.version
      }).then((its3) => {
        if (!here2) return;
        if (!its3.why) {
          setOpened(its3.opened);
          choose(rowsOf2(its3).find((id) => id !== ALL2) ?? "");
        }
        setGot2(its3);
        flush();
      });
      return () => {
        here2 = false;
      };
    });
    return createComponent(Show, {
      get when() {
        return memo(() => {
          return !!got2()?.why;
        })() ? null : got2();
      },
      get fallback() {
        var _el$61 = _tmpl$242();
        var _el$62 = _el$61.firstChild;
        var _el$63 = _el$62.nextSibling;
        var _el$64 = _el$63.firstChild;
        var _el$65 = _el$64.firstChild;
        var _el$67 = _el$65.nextSibling;
        insert(_el$61, createComponent(Head, {
          name: "What's new",
          get small() {
            return [
              memo(() => {
                return p.version;
              }),
              " · ",
              createComponent(Later, {})
            ];
          },
          get page() {
            return got2()?.page ?? "";
          },
          get done() {
            return p.done;
          },
          get lead() {
            return _tmpl$252();
          }
        }), _el$63);
        insert(_el$65, () => {
          return p.version;
        }, null);
        insert(_el$64, createComponent(Update, { get done() {
          return p.done;
        } }), _el$67);
        insert(_el$67, () => {
          return got2()?.why ?? _tmpl$262();
        });
        return _el$61;
      },
      children: (its3) => createComponent(Box, {
        get its() {
          return its3();
        },
        get done() {
          return p.done;
        }
      })
    });
  };
  var boxes = 0;
  async function openNews(out = "") {
    if (out) {
      const own3 = [chosen2(), viewed()], mine2 = ++boxes;
      view("");
      choose("");
      flush();
      const go3 = await show((done) => createComponent(Ahead, {
        version: out,
        done
      }));
      if (mine2 === boxes) {
        choose(own3[0]);
        view(own3[1]);
        flush();
      }
      go3?.();
      return;
    }
    const got2 = await ask({ type: "news" });
    newsRead();
    boxes++;
    if (!got2.notes?.length && !got2.versions?.length) {
      notice({
        notice: "news",
        level: "warn",
        text: "Only a released mentat says what's new in it."
      });
      return;
    }
    setOpened(got2.opened);
    setLost([]);
    if (!rowsOf2(got2).includes(chosen2())) choose(rowsOf2(got2)[0] ?? "");
    flush();
    const go2 = await show((done) => createComponent(Box, {
      its: got2,
      done
    }));
    if (!go2 && document.activeElement === document.body) goHome();
    if (go2) go2();
    else if (viewed() || chosen2() === ALL2) {
      view("");
      choose("");
    }
  }
  function mountNews() {
    document.getElementById("notices")?.append(said2);
    local("open_news", () => void openNews());
  }

  // src/app/Dialogs.tsx
  var _tmpl$120 = /* @__PURE__ */ template(`<div class=dl-over>`);
  var root3 = document.createElement("div");
  var news2 = document.createElement("div");
  var [now5, setNow3] = createSignal2(null);
  var from3 = null;
  var away3 = false;
  function aside2(on2) {
    away3 = on2;
    root3.classList.toggle("aside", on2);
    behind();
  }
  function behind() {
    const settings = document.body.classList.contains("set-open");
    for (const el of document.body.children) if (el instanceof HTMLElement && el !== root3 && el.id !== "mTip") el.inert = now5() !== null && !away3 || settings && el.id !== "settingsPage" && el !== news2;
    root3.inert = away3;
  }
  function back2() {
    if (from3 instanceof HTMLElement && from3.isConnected && from3.checkVisibility()) from3.focus();
    if (document.activeElement === document.body || !document.activeElement) document.querySelector(document.body.classList.contains("set-open") ? '#settingsPage .tab[aria-selected="true"]' : "#input")?.focus();
    from3 = null;
  }
  var land2 = () => {
    (root3.querySelector("[autofocus]") ?? root3.querySelector("input") ?? root3.querySelector("button"))?.focus();
  };
  function show(box6) {
    now5()?.end();
    return new Promise((ok) => {
      const done = (v) => {
        if (now5() !== me) return;
        setNow3(null);
        flush();
        aside2(false);
        back2();
        ok(v);
      };
      const me = {
        draw: () => box6(done),
        end: () => done(null)
      };
      from3 = document.activeElement;
      setNow3(me);
      flush();
      behind();
      land2();
    });
  }
  var pick2 = (o) => show((done) => createComponent(PickBox, {
    o,
    done
  }));
  var confirm = async (text3, yes, icon, calm4 = false) => await show((done) => createComponent(ConfirmBox, {
    o: {
      text: text3,
      yes,
      icon,
      calm: calm4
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
  function tab2(e) {
    const all3 = [...root3.querySelectorAll("input, button")].filter((b) => b.tabIndex >= 0 && b.checkVisibility({ visibilityProperty: true }) && !b.matches(":disabled"));
    const at6 = all3.findIndex((b) => b === document.activeElement), to = all3[(at6 + (e.shiftKey ? -1 : 1) + all3.length) % all3.length];
    e.preventDefault();
    to?.focus();
  }
  var level = (v) => v === "warn" || v === "error" ? v : "info";
  function mountDialogs() {
    root3.id = "dialogs";
    news2.id = "notices";
    document.body.append(news2, root3);
    render(() => createComponent(Show, {
      get when() {
        return now5();
      },
      keyed: true,
      children: (d) => (() => {
        var _el$ = _tmpl$120();
        insert(_el$, () => {
          return d.draw();
        });
        return _el$;
      })()
    }), root3);
    render(() => createComponent(Notices, {}), news2);
    watchChat();
    window.addEventListener("keydown", (e) => {
      const open3 = now5();
      if (!open3 || away3) return;
      if (e.key === "Escape" && !e.isComposing) {
        e.preventDefault();
        e.stopImmediatePropagation();
        open3.end();
      } else if (e.key === "Tab") {
        e.stopImmediatePropagation();
        tab2(e);
      } else if (!(e.target instanceof Node && root3.contains(e.target))) {
        e.stopImmediatePropagation();
        land2();
      }
    }, true);
    let down = null;
    root3.addEventListener("pointerdown", (e) => {
      down = e.target;
    });
    root3.addEventListener("mousedown", (e) => {
      if (!(e.target instanceof Element && e.target.closest("input, button, p"))) e.preventDefault();
    });
    root3.addEventListener("click", (e) => {
      if (e.target === down && e.target instanceof Element && e.target.matches(".dl-over")) now5()?.end();
    });
    for (const type3 of ["click", "keydown"]) for (const el of [root3, news2]) el.addEventListener(type3, (e) => e.stopPropagation());
    new MutationObserver(() => {
      if (news2.inert && (away3 || !now5())) news2.inert = false;
    }).observe(news2, {
      attributes: true,
      attributeFilter: ["inert"]
    });
    hear("notice", (m) => {
      if (typeof m.notice !== "string") return;
      const out = typeof m.out === "string" ? m.out : "";
      notice({
        notice: m.notice,
        text: typeof m.text === "string" ? m.text : "",
        level: level(m.level),
        stop: m.stop === true,
        gone: m.gone === true,
        ...typeof m.get === "string" ? { act: {
          label: "Download",
          press: () => post({
            type: "engine",
            act: "get",
            name: m.get
          })
        } } : {},
        ...out ? {
          act: {
            label: "Update",
            icon: "download",
            press: () => post({ type: "update" }),
            stays: true
          },
          link: {
            tip: "What's new",
            press: () => void openNews(out)
          },
          closed: () => post({ type: "update_later" })
        } : {},
        ...m.news === true ? {
          news: {
            tried: m.tried === true,
            press: () => void openNews()
          },
          closed: () => {
            post({ type: "update_seen" });
            mark3(home());
          }
        } : {},
        ...m.percent === null || typeof m.percent === "number" ? { percent: m.percent } : {}
      });
    });
    flush();
  }

  // src/app/analyses.ts
  var all2 = /* @__PURE__ */ new Map();
  var [names4, setNames] = createSignal2(/* @__PURE__ */ new Map());
  var analysisName = (tab3) => names4().get(tab3) ?? "";
  function analysisOf(tab3, path) {
    const old2 = all2.get(tab3);
    if (old2) return old2;
    const [now6, put3] = createSignal2({ typed: {}, filters: [], asks: false, at: "", busy: false, asked: false, late: false, since: 0, far: { big: "", line: "" }, waits: false, why: "", first: "" });
    const a = { path, now: now6, turn: 0, seen: 0, looked: false, set: (part5) => {
      put3((was) => ({ ...was, ...part5 }));
      flush();
    } };
    all2.set(tab3, a);
    return a;
  }
  function onlyOpen(tabs2) {
    for (const [tab3, a] of all2) if (!tabs2.includes(tab3)) {
      stop3(a);
      a.turn++;
      say2("");
      all2.delete(tab3);
    }
    if ([...untrack(names4).keys()].some((t) => !all2.has(t))) {
      setNames((was) => new Map([...was].filter(([t]) => all2.has(t))));
      flush();
    }
  }
  var fit2 = (all3, forms, old2 = forms) => {
    const of = (some3, table) => some3.flatMap((d) => d.sql).find((q) => q.table === table);
    return all3.filter((f) => {
      const q = of(forms, f.table);
      return q && q.lines.join("\n") === of(old2, f.table)?.lines.join("\n") && (!q.columns.length || q.columns.some((c) => c.as === f.as && c.name === f.name && c.kind === f.kind));
    });
  };
  async function openIt(tab3, a, fails) {
    if (untrack(a.now).busy) return;
    const mine2 = ++a.turn, got2 = await ask({ type: "analysis_open", path: a.path });
    if (mine2 !== a.turn) return;
    if (got2.why || !got2.pages) {
      a.set({ holds: void 0, ran: void 0 });
      fails(got2.why ?? "This analysis couldn't be read.");
      return;
    }
    const was = untrack(a.now), name = got2.name ?? "", inputs = got2.inputs ?? [], forms = got2.forms ?? [];
    if (was.holds?.stamp === got2.stamp) {
      if (was.holds && JSON.stringify(was.holds.forms) !== JSON.stringify(forms)) a.set({ holds: { ...was.holds, forms } });
      return;
    }
    const typed5 = Object.fromEntries(inputs.map((i) => {
      const old2 = was.holds?.inputs.find((x) => x.name === i.name), had = was.typed[i.name];
      return [i.name, old2 && old2.type === i.type && had !== void 0 && had !== old2.value ? had : i.value];
    }));
    setNames((m) => new Map([...m, [tab3, name]]));
    a.set({ holds: { name, pages: got2.pages, charts: got2.charts ?? {}, left_out: got2.left_out ?? [], open: got2.open ?? [], missing: got2.missing ?? "", inputs, stamp: got2.stamp ?? "", forms }, filters: fit2(was.filters, forms, was.holds?.forms), typed: typed5, ran: void 0, waits: Boolean(was.sign || was.script), why: "" });
  }
  var say2 = (text3) => notice({ notice: "analysis", text: text3, level: "warn", gone: !text3 });
  var given = (s) => Object.fromEntries((s.holds?.inputs ?? []).filter((i) => s.typed[i.name] !== i.value).map((i) => [i.name, s.typed[i.name] ?? ""]));
  var LIST = "list";
  var isList = (i) => i.type === LIST;
  var MOST9 = 1e5;
  var brief2 = (list5) => {
    const [first5 = "", ...more2] = valuesOf(list5);
    return first5 + (more2.length ? ` and ${more2.length.toLocaleString("en")} more` : "");
  };
  var tooLong = (s) => (s.holds?.inputs ?? []).some((i) => isList(i) && valuesOf(s.typed[i.name] ?? "").length > MOST9) || s.filters.some((f) => f.values.length > MOST9);
  var parts = (all3) => all3.flatMap((f) => {
    const own3 = JSON.stringify(picksOf([f]));
    return own3 === "{}" ? [] : [own3];
  }).sort().join();
  var same2 = (x, y) => parts(x) === parts(y);
  var others = (s) => s.ran ? [...same2(s.ran.filters, s.filters) ? [] : s.ran.filters.length ? s.ran.filters.map((f) => `${f.name} ${words(f)}`) : ["No filters"], ...(s.holds?.inputs ?? []).filter((i) => s.ran?.values[i.name] !== s.typed[i.name]).map((i) => `${i.ask} ${isList(i) ? brief2(s.ran?.values[i.name] ?? "") : s.ran?.values[i.name] ?? ""}`)] : [];
  var lacking = (s, charts) => charts.filter((n3) => !s.ran || !(n3 in s.ran.charts || n3 in s.ran.wrong));
  var formsOf = (s) => {
    const all3 = s.holds?.forms ?? [], { sign: sign2 } = s;
    return !sign2 ? all3 : all3.some((f) => f.database === sign2.database) ? all3.map((f) => f.database === sign2.database ? sign2 : f) : [...all3, sign2];
  };
  var queryShown = (s) => formsOf(s).length > 0 && !s.late && !s.script && !s.holds?.missing && !s.holds?.open.length && (s.asks || Boolean(s.sign) || !s.ran && (s.waits || Boolean(s.why)));
  var formAt = (s) => {
    const all3 = formsOf(s);
    return s.sign ?? all3.find((f) => f.sql.some((q) => s.at.startsWith(`${q.table}/`))) ?? all3.find((f) => f.signs) ?? all3[0];
  };
  async function run2(a, charts, asked5, yes, look4 = false) {
    const from4 = untrack(a.now), holds2 = from4.holds;
    if (!holds2 || holds2.missing || holds2.open.length || tooLong(from4) || !asked5 && from4.busy && from4.asked) return;
    const mine2 = ++a.turn, { typed: typed5, filters: filters3 } = from4;
    const given_ = yes ? [...(from4.yes ?? []).filter((y) => y.database !== yes.database), yes] : [];
    say2("");
    a.set({ busy: true, sign: asked5 ? void 0 : from4.sign, script: asked5 ? void 0 : from4.script, asked: asked5, late: false, since: Date.now(), far: { big: "", line: "" }, why: "" });
    setTimeout(() => {
      if (mine2 === a.turn && untrack(a.now).busy) a.set({ late: true });
    }, 300);
    const got2 = await ask({ type: "analysis_run", path: a.path, given: given(from4), picks: picksOf(filters3), charts: asked5 ? Object.keys(holds2.charts) : charts, asked: asked5, ...look4 ? { look: look4 } : {}, ...yes ? { sign: given_ } : {} });
    if (mine2 !== a.turn) return;
    const over6 = { busy: false, late: false }, now6 = untrack(a.now);
    if (got2.stopped || got2.waits) {
      a.set({ ...over6, waits: true });
      return;
    }
    if (got2.looked) {
      a.looked = true;
      a.set({ ...over6, waits: true, yes: [], filters: fit2(now6.filters, got2.looked), ...now6.holds ? { holds: { ...now6.holds, forms: got2.looked } } : {} });
      return;
    }
    if (got2.sign || got2.script) {
      a.set({ ...over6, waits: true, sign: got2.sign, script: got2.script, yes: given_ });
      return;
    }
    if (got2.why || !got2.charts) {
      const why3 = got2.why ?? "This analysis couldn't run.";
      if (now6.ran) say2(why3);
      a.set({ ...over6, why: now6.ran ? "" : why3, waits: true });
      return;
    }
    const drawn3 = got2.charts, wrong2 = { ...Object.fromEntries((asked5 ? [] : charts).filter((n3) => !(n3 in drawn3)).map((n3) => [n3, "This chart wasn't drawn."])), ...got2.wrong };
    const values = got2.values ?? {}, kept5 = !asked5 && now6.ran && same2(now6.ran.filters, filters3) && Object.entries(values).every(([k, v]) => now6.ran?.values[k] === v) ? now6.ran : void 0;
    a.set({
      ...over6,
      waits: false,
      asks: asked5 ? false : now6.asks,
      ran: { filters: filters3, charts: { ...kept5?.charts, ...drawn3 }, wrong: { ...kept5?.wrong, ...wrong2 }, titles: { ...kept5?.titles, ...got2.titles }, values, empty: { ...kept5?.empty, ...got2.empty }, said: got2.said ?? [], from: got2.from ?? "", rows: kept5 && kept5.rows !== got2.rows ? null : got2.rows ?? null, read: got2.read ?? 0 },
      typed: Object.fromEntries(Object.entries(now6.typed).map(([k, v]) => [k, v === typed5[k] ? values[k] ?? v : v]))
    });
  }
  function stop3(a) {
    if (!untrack(a.now).busy) return;
    a.turn++;
    post({ type: "analysis_stop", path: a.path });
    a.set({ busy: false, late: false, waits: true });
  }
  hear("analysis_far", (m) => {
    if (typeof m.signed === "string") notice({ notice: "analysis-in", text: m.signed, level: "info" });
    for (const a of all2.values()) if (a.path === m.path && untrack(a.now).busy) a.set({ far: { big: typeof m.big === "string" ? m.big : "", line: typeof m.line === "string" ? m.line : "" } });
  });
  function footOf(s) {
    if (!s.ran) return s.waits && !s.busy && !s.why ? "Not run yet" : "";
    if (!s.ran.from) return "";
    const at6 = new Date(s.ran.read * 1e3), today = at6.toDateString() === (/* @__PURE__ */ new Date()).toDateString(), rows2 = s.ran.rows;
    const read2 = today ? `read at ${clock2(+at6)}` : `read ${at6.toLocaleDateString("en-US", { month: "short", day: "numeric", ...at6.getFullYear() === (/* @__PURE__ */ new Date()).getFullYear() ? {} : { year: "numeric" } })}, ${clock2(+at6)}`, old2 = others(s);
    return [...old2.length ? old2 : [`From ${s.ran.from}`, ...rows2 === null ? [] : [`${rows2.toLocaleString("en")} ${rows2 === 1 ? "row" : "rows"}`]], read2].join(", ");
  }
  var WIDE = 360;
  var HIGH = 250;
  function screens(pages, w, h) {
    return pages.flatMap((p) => {
      const most2 = Math.max(1, ...p.rows.map((r) => r.length));
      if (p.rows.length <= 1 && most2 <= 1 || w / most2 >= WIDE && h / p.rows.length >= HIGH) return [p];
      const names5 = p.rows.flat(), across2 = Math.min(most2, Math.max(1, Math.floor(w / WIDE))), room3 = across2 * Math.max(1, Math.floor(h / HIGH));
      const some3 = (of, n3) => Array.from({ length: Math.ceil(of.length / n3) }, (_, i) => of.slice(i * n3, (i + 1) * n3));
      return some3(names5, room3).map((part5) => ({ title: p.title, rows: some3(part5, across2) }));
    });
  }

  // src/app/ListBox.tsx
  var ListBox_exports = {};
  __export(ListBox_exports, {
    ListBox: () => ListBox
  });
  var _tmpl$121 = /* @__PURE__ */ template(`<span class="an-ask an-list-ask"><span></span><span class=lb><input type=text spellcheck=false autocomplete=off role=combobox aria-haspopup=dialog><!><!><!>`);
  var _tmpl$236 = /* @__PURE__ */ template(`<i class=lb-warn>`);
  var _tmpl$326 = /* @__PURE__ */ template(`<div class=lb-pop role=group><!><!><!><!>`);
  var _tmpl$423 = /* @__PURE__ */ template(`<header><span role=status></span><button type=button aria-label="Remove all"data-tip="Remove all">`);
  var _tmpl$518 = /* @__PURE__ */ template(`<div class=lb-row><span></span><button type=button>`);
  var _tmpl$617 = /* @__PURE__ */ template(`<em>no rows`);
  var _tmpl$716 = /* @__PURE__ */ template(`<p>and <!> more`);
  var _tmpl$815 = /* @__PURE__ */ template(`<button type=button class=lb-add><span>Add `);
  var ROW8 = 26;
  var AROUND = 72;
  function ListBox(p) {
    const { input: input2, of } = untrack(() => ({
      input: p.input,
      of: p.of
    })), { name } = input2;
    const text3 = () => (p.filter ? p.filter.its()?.values.join(", ") : of.now().typed[name]) ?? "", all3 = createMemo2(() => valuesOf(text3()));
    const [open3, setOpen] = createSignal2(false), [find2, setFind] = createSignal2(""), [room3, setRoom2] = createSignal2(8);
    let root5, field, back3 = null, was = "";
    const none = createMemo2(() => {
      const no = new Set(of.now().ran?.empty?.[name]);
      return all3().filter((v) => no.has(v));
    }), ran = () => Boolean(of.now().ran?.empty?.[name]) && of.now().ran?.values[name] === text3();
    const found3 = createMemo2(() => {
      const q = find2().trim().toLowerCase(), no = new Set(none()), some3 = q ? all3().filter((v) => v.toLowerCase().includes(q)) : all3();
      return [...some3.filter((v) => no.has(v)), ...some3.filter((v) => !no.has(v))];
    });
    const fresh3 = createMemo2(() => {
      const had = new Set(all3());
      return valuesOf(find2()).filter((v) => !had.has(v));
    });
    const over6 = () => all3().length > MOST9, n3 = (x) => x.toLocaleString("en"), values = (x) => `${n3(x)} ${x === 1 ? "value" : "values"}`;
    const tooMany = () => `${n3(all3().length)} given, ${n3(MOST9)} fit`;
    const head = () => over6() ? tooMany() : find2().trim() ? `${n3(found3().length)} of ${values(all3().length)}` : ran() && none().length ? `${n3(all3().length - none().length)} of ${n3(all3().length)} found` : values(all3().length);
    const shown6 = createMemo2(() => {
      const most2 = Math.max(1, room3() - (fresh3().length ? 1 : 0));
      return found3().slice(0, most2);
    });
    const put3 = (next2) => {
      back3 = untrack(text3);
      if (p.filter) p.filter.put(next2);
      else of.set({ typed: {
        ...untrack(of.now).typed,
        [name]: next2.join(", ")
      } });
    };
    const add3 = (more2) => {
      setFind("");
      put3([.../* @__PURE__ */ new Set([...untrack(all3), ...more2])]);
      flush();
    };
    const fit3 = () => {
      const end2 = root5?.closest(".an")?.getBoundingClientRect().bottom, from4 = field?.getBoundingClientRect().bottom;
      if (end2 && from4) setRoom2(Math.max(1, Math.floor((end2 - from4 - AROUND) / ROW8)));
      flush();
    };
    const show5 = () => {
      if (untrack(open3)) return;
      was = untrack(text3);
      setOpen(true);
      fit3();
      window.addEventListener("resize", fit3);
      window.addEventListener("keydown", leave3, true);
    };
    const off3 = () => {
      window.removeEventListener("resize", fit3);
      window.removeEventListener("keydown", leave3, true);
    };
    const shut2 = (left4) => {
      if (!untrack(open3)) return;
      off3();
      if (left4 && !untrack(all3).length && untrack(fresh3).length) add3(untrack(fresh3));
      setOpen(false);
      if (!left4) setFind("");
      flush();
      if (untrack(text3) !== was) p.look();
    };
    const leave3 = (e) => {
      if (e.key !== "Escape" || e.isComposing || !(e.target instanceof Node && root5?.contains(e.target))) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      field?.focus({ preventScroll: true });
      shut2(false);
    };
    const key4 = (e) => {
      if (e.isComposing) return;
      const inField = e.target === field;
      if (e.key === "Enter" && inField) {
        const more2 = untrack(fresh3);
        if (more2.length) {
          show5();
          add3(more2);
        } else if (untrack(find2).trim()) {
          setFind("");
          flush();
        } else {
          was = untrack(text3);
          shut2(false);
          p.run();
        }
      } else if (inField && !untrack(open3) && !e.ctrlKey && !e.metaKey && !e.altKey && (e.key.length === 1 || [
        "Backspace",
        "Delete",
        "Process",
        "Unidentified"
      ].includes(e.key))) {
        show5();
        return;
      } else if (e.key === "ArrowDown" && inField && !untrack(open3)) show5();
      else if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === "z" && !untrack(find2) && back3 !== null) {
        const old2 = back3;
        put3(valuesOf(old2));
        back3 = null;
        flush();
      } else return;
      e.preventDefault();
      e.stopPropagation();
    };
    const keep3 = (next2) => {
      field?.focus({ preventScroll: true });
      put3(next2);
      flush();
    };
    onSettled(() => off3);
    var _el$ = _tmpl$121();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.nextSibling;
    var _el$4 = _el$3.firstChild;
    var _el$5 = _el$4.nextSibling;
    var _el$6 = _el$5.nextSibling;
    var _el$7 = _el$6.nextSibling;
    insert(_el$2, () => {
      return input2.ask;
    });
    _el$3.addEventListener("focusout", (e) => {
      if (document.hasFocus() && !(e.relatedTarget instanceof Node && root5?.contains(e.relatedTarget))) shut2(true);
    });
    _el$3.addEventListener("pointerdown", (e) => {
      if (!untrack(open3) && e.target !== field) {
        e.preventDefault();
        field?.focus({ preventScroll: true });
        show5();
      }
    });
    _el$3.addEventListener("keydown", key4);
    ref(() => {
      return (el) => {
        root5 = el;
      };
    }, _el$3);
    insert(_el$3, (() => {
      var _c$ = memo(() => {
        return !!(open3() || find2());
      });
      return () => {
        return _c$() ? createComponent(FileIcon, { name: "find" }) : void 0;
      };
    })(), _el$4);
    _el$4.addEventListener("paste", (e) => {
      show5();
      const list5 = pasted(e);
      if (list5.length) add3(list5);
    });
    _el$4.addEventListener("input", (e) => {
      const typed5 = e.currentTarget.value;
      show5();
      setFind(typed5);
      flush();
    });
    _el$4.addEventListener("pointerdown", show5);
    _el$4.addEventListener("focus", show5);
    ref(() => {
      return (el) => {
        field = el;
      };
    }, _el$4);
    insert(_el$3, (() => {
      var _c$2 = memo(() => {
        return !!(!open3() && (over6() || none().length));
      });
      return () => {
        return _c$2() ? (() => {
          var _el$8 = _tmpl$236();
          insert(_el$8, createComponent(FileIcon, { name: "warn" }));
          effect2(() => over6() ? tooMany() : `${n3(none().length)} gave no rows`, (_v$, _$p) => {
            _v$ !== _$p && setAttribute(_el$8, "data-tip", _v$);
          });
          return _el$8;
        })() : void 0;
      };
    })(), _el$5);
    insert(_el$3, (() => {
      var _c$3 = memo(() => {
        return !!(!open3() && all3().length);
      });
      return () => {
        return _c$3() ? createComponent(FileIcon, { name: "fold" }) : void 0;
      };
    })(), _el$6);
    insert(_el$3, (() => {
      var _c$4 = memo(() => {
        return !!(open3() && (all3().length || fresh3().length));
      });
      return () => {
        return _c$4() ? (() => {
          var _el$9 = _tmpl$326();
          var _el$10 = _el$9.firstChild;
          var _el$11 = _el$10.nextSibling;
          var _el$12 = _el$11.nextSibling;
          var _el$13 = _el$12.nextSibling;
          _el$9.addEventListener("mousedown", (e) => e.preventDefault());
          insert(_el$9, (() => {
            var _c$5 = memo(() => {
              return !!all3().length;
            });
            return () => {
              return _c$5() ? (() => {
                var _el$14 = _tmpl$423();
                var _el$15 = _el$14.firstChild;
                var _el$16 = _el$15.nextSibling;
                insert(_el$14, (() => {
                  var _c$8 = memo(() => {
                    return !!over6();
                  });
                  return () => {
                    return _c$8() ? createComponent(FileIcon, { name: "warn" }) : void 0;
                  };
                })(), _el$15);
                insert(_el$15, head);
                _el$16.addEventListener("click", () => keep3([]));
                insert(_el$16, createComponent(FileIcon, { name: "trash" }));
                return _el$14;
              })() : void 0;
            };
          })(), _el$10);
          insert(_el$9, createComponent(For, {
            get each() {
              return shown6();
            },
            keyed: true,
            children: (v) => (() => {
              var _el$17 = _tmpl$518();
              var _el$18 = _el$17.firstChild;
              var _el$19 = _el$18.nextSibling;
              insert(_el$17, (() => {
                var _c$9 = memo(() => {
                  return !!none().includes(v);
                });
                return () => {
                  return _c$9() ? createComponent(FileIcon, { name: "warn" }) : void 0;
                };
              })(), _el$18);
              insert(_el$18, v);
              insert(_el$17, (() => {
                var _c$10 = memo(() => {
                  return !!none().includes(v);
                });
                return () => {
                  return _c$10() ? _tmpl$617() : void 0;
                };
              })(), _el$19);
              _el$19.addEventListener("click", () => keep3(untrack(all3).filter((x) => x !== v)));
              setAttribute(_el$19, "aria-label", `Remove ${v}`);
              insert(_el$19, createComponent(FileIcon, { name: "close" }));
              return _el$17;
            })()
          }), _el$11);
          insert(_el$9, (() => {
            var _c$6 = memo(() => {
              return found3().length > shown6().length;
            });
            return () => {
              return _c$6() ? (() => {
                var _el$21 = _tmpl$716();
                var _el$22 = _el$21.firstChild;
                var _el$23 = _el$22.nextSibling;
                insert(_el$21, () => {
                  return n3(found3().length - shown6().length);
                }, _el$23);
                return _el$21;
              })() : void 0;
            };
          })(), _el$12);
          insert(_el$9, (() => {
            var _c$7 = memo(() => {
              return !!fresh3().length;
            });
            return () => {
              return _c$7() ? (() => {
                var _el$25 = _tmpl$815();
                var _el$26 = _el$25.firstChild;
                _el$25.addEventListener("click", () => add3(untrack(fresh3)));
                insert(_el$26, (() => {
                  var _c$11 = memo(() => {
                    return fresh3().length > 1;
                  });
                  return () => {
                    return _c$11() ? values(fresh3().length) : fresh3()[0];
                  };
                })(), null);
                insert(_el$25, createComponent(FileIcon, { name: "typed" }), null);
                return _el$25;
              })() : void 0;
            };
          })(), _el$13);
          effect2(() => `${input2.ask}: ${head()}`, (_v$, _$p) => {
            _v$ !== _$p && setAttribute(_el$9, "aria-label", _v$);
          });
          return _el$9;
        })() : void 0;
      };
    })(), _el$7);
    effect2(() => {
      return {
        e: !!open3(),
        t: open3() ? "true" : "false",
        a: input2.ask,
        o: open3() && all3().length ? "Find, or paste a list" : "Type or paste a list",
        i: open3() || find2() ? find2() : brief2(text3()),
        n: heldRead2()
      };
    }, ({ e, t, a, o, i, n: n4 }, _p$) => {
      e !== _p$?.e && _el$3.classList.toggle("open", e);
      t !== _p$?.t && setAttribute(_el$4, "aria-expanded", t);
      a !== _p$?.a && setAttribute(_el$4, "aria-label", a);
      o !== _p$?.o && setAttribute(_el$4, "placeholder", o);
      (i !== _p$?.i || !n4) && (_el$4.value = i ?? "");
    });
    return _el$;
  }

  // src/app/QueryPage.tsx
  var QueryPage_exports = {};
  __export(QueryPage_exports, {
    QueryPage: () => QueryPage
  });

  // src/app/RunScript.tsx
  var RunScript_exports = {};
  __export(RunScript_exports, {
    Fact: () => Fact,
    RunScript: () => RunScript,
    meant: () => meant
  });
  var _tmpl$129 = /* @__PURE__ */ template(`<span><bdi>`);
  var _tmpl$237 = /* @__PURE__ */ template(`<div class=an-query tabindex=0 role=group><!><!>`);
  var _tmpl$327 = /* @__PURE__ */ template(`<b>`);
  var _tmpl$424 = /* @__PURE__ */ template(`<pre>`);
  var _tmpl$519 = /* @__PURE__ */ template(`<button type=button class=an-more><!> more <!>`);
  var _tmpl$618 = /* @__PURE__ */ template(`<section class="an-sign an-script"><div class=an-to><h2><bdi></bdi></h2><button type=button class=fv-btn aria-label="The script"data-tip="The script"></button></div><p class=an-facts><!><!></p><div class=an-way><button type=button class=yn aria-label="Don't run it"data-tip="Don't run it"></button><button type=button class="yn yes"><span class=yn-word>Run script`);
  var LINE3 = 19;
  var SLIP2 = 300;
  var Fact = (p) => (() => {
    var _el$ = _tmpl$129();
    var _el$2 = _el$.firstChild;
    insert(_el$, createComponent(FileIcon, { get name() {
      return p.icon;
    } }), _el$2);
    insert(_el$2, () => {
      return p.says;
    });
    return _el$;
  })();
  var meant = (e, since2) => e.isTrusted && e.detail <= 1 && performance.now() - since2 >= SLIP2;
  function Lines2(p) {
    const [more2, setMore] = createSignal2(0);
    let box6;
    const below = () => {
      setMore(box6?.clientHeight ? Math.floor((box6.scrollHeight - box6.clientHeight - box6.scrollTop) / LINE3) : 0);
      flush();
    };
    onSettled(() => {
      const size3 = new ResizeObserver(below);
      if (box6) size3.observe(box6);
      return () => size3.disconnect();
    });
    var _el$3 = _tmpl$237();
    var _el$4 = _el$3.firstChild;
    var _el$5 = _el$4.nextSibling;
    _el$3.addEventListener("scroll", below);
    ref(() => {
      return (el) => {
        box6 = el;
      };
    }, _el$3);
    insert(_el$3, createComponent(For, {
      get each() {
        return p.of;
      },
      children: (one3) => [memo(() => {
        return memo(() => {
          return !!one3.name;
        })() ? (() => {
          var _el$6 = _tmpl$327();
          insert(_el$6, () => {
            return one3.name;
          });
          return _el$6;
        })() : void 0;
      }), createComponent(For, {
        get each() {
          return one3.lines;
        },
        children: (line) => (() => {
          var _el$7 = _tmpl$424();
          insert(_el$7, line);
          return _el$7;
        })()
      })]
    }), _el$4);
    insert(_el$3, (() => {
      var _c$ = memo(() => {
        return !!more2();
      });
      return () => {
        return _c$() ? (() => {
          var _el$8 = _tmpl$519();
          var _el$9 = _el$8.firstChild;
          var _el$10 = _el$9.nextSibling;
          var _el$11 = _el$10.nextSibling;
          _el$8.addEventListener("click", () => {
            if (box6) box6.scrollTop = box6.scrollHeight;
          });
          insert(_el$8, createComponent(FileIcon, { name: "fold" }), _el$9);
          insert(_el$8, more2, _el$10);
          insert(_el$8, () => {
            return more2() === 1 ? "line" : "lines";
          }, _el$11);
          return _el$8;
        })() : void 0;
      };
    })(), _el$5);
    effect2(() => {
      return {
        e: !p.open,
        t: p.name
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && _el$3.classList.toggle("shut", e);
      t !== _p$?.t && setAttribute(_el$3, "aria-label", t);
    });
    return _el$3;
  }
  function RunScript(p) {
    const { of, its: its3 } = untrack(() => ({
      of: p.of,
      its: p.its
    })), since2 = performance.now(), [open3, setOpen] = createSignal2(false);
    var _el$12 = _tmpl$618();
    var _el$13 = _el$12.firstChild;
    var _el$14 = _el$13.firstChild;
    var _el$15 = _el$14.firstChild;
    var _el$16 = _el$14.nextSibling;
    var _el$17 = _el$13.nextSibling;
    var _el$18 = _el$17.firstChild;
    var _el$19 = _el$18.nextSibling;
    var _el$20 = _el$17.nextSibling;
    var _el$21 = _el$20.firstChild;
    var _el$22 = _el$21.nextSibling;
    var _el$23 = _el$22.firstChild;
    insert(_el$15, () => {
      return its3.name;
    });
    _el$16.addEventListener("click", () => {
      setOpen((was) => !was);
      flush();
    });
    insert(_el$16, createComponent(FileIcon, { name: "find" }));
    insert(_el$17, createComponent(Fact, {
      icon: "eye",
      get says() {
        return its3.reads.join(", ") || "no files";
      }
    }), _el$18);
    insert(_el$17, createComponent(Fact, {
      icon: "offline",
      says: "no internet"
    }), _el$19);
    _el$21.addEventListener("click", () => of.set({
      script: void 0,
      yes: []
    }));
    insert(_el$21, createComponent(FileIcon, { name: "close" }));
    _el$22.addEventListener("click", (e) => {
      if (meant(e, since2)) void run2(of, [], true, {
        database: its3.name,
        mark: its3.mark
      });
    });
    insert(_el$22, createComponent(FileIcon, { name: "run" }), _el$23);
    insert(_el$12, createComponent(Lines2, {
      name: "The script",
      get of() {
        return its3.code;
      },
      get open() {
        return open3();
      }
    }), null);
    effect2(() => {
      return {
        e: `Run ${its3.name}?`,
        t: open3() ? "true" : "false"
      };
    }, ({ e, t }, _p$) => {
      e !== _p$?.e && setAttribute(_el$12, "aria-label", e);
      t !== _p$?.t && setAttribute(_el$16, "aria-pressed", t);
    });
    return _el$12;
  }

  // src/app/QueryPage.tsx
  var _tmpl$130 = /* @__PURE__ */ template(`<label class=qp-in><input type=text spellcheck=false autocomplete=off>`);
  var _tmpl$238 = /* @__PURE__ */ template(`<div class=qp-body><div class=qp-rows role=group><!><!></div><!>`);
  var _tmpl$328 = /* @__PURE__ */ template(`<button type=button class=qp-row role=checkbox><i></i><span>`);
  var _tmpl$425 = /* @__PURE__ */ template(`<button type=button class="qp-row qp-add"><span>Add `);
  var _tmpl$520 = /* @__PURE__ */ template(`<p class=an-bad><span> given, <!> fit`);
  var _tmpl$619 = /* @__PURE__ */ template(`<p>`);
  var _tmpl$717 = /* @__PURE__ */ template(`<label class=qp-end><span></span><input type=text spellcheck=false autocomplete=off>`);
  var _tmpl$816 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$914 = /* @__PURE__ */ template(`<button type=button class=qp-chip>`);
  var _tmpl$1013 = /* @__PURE__ */ template(`<pre>`);
  var _tmpl$1113 = /* @__PURE__ */ template(`<button type=button class=fv-btn>`);
  var _tmpl$1210 = /* @__PURE__ */ template(`<input type=text spellcheck=false autocomplete=off>`);
  var _tmpl$139 = /* @__PURE__ */ template(`<section class="an-sign qp"><div class=an-to><h2><bdi></bdi></h2><span class=qp-slot><span><button type=button class="yn yes"><span class=yn-word></span></button></span><span role=status class=qp-ok>signed in, columns read</span></span></div><p class=an-facts><!><!><!><!></p><!><div class=an-query tabindex=0 role=group aria-label="The query"></div><p class=qp-more></p><div class=qp-panel><div class=qp-list><!><div class=qp-rows></div><!></div><div class=qp-side><!><!>`);
  var _tmpl$147 = /* @__PURE__ */ template(`<span class=fv-turn role=group aria-label="How to sign in"><!><!>`);
  var _tmpl$156 = /* @__PURE__ */ template(`<button type=button class=yn aria-label="Back to the charts"data-tip="Back to the charts">`);
  var _tmpl$165 = /* @__PURE__ */ template(`<div class=an-way><!><!>`);
  var _tmpl$175 = /* @__PURE__ */ template(`<p class=an-bad role=alert><span>`);
  var _tmpl$185 = /* @__PURE__ */ template(`<b>`);
  var _tmpl$195 = /* @__PURE__ */ template(`<pre class=gap>`);
  var _tmpl$205 = /* @__PURE__ */ template(`<h3>In the query`);
  var _tmpl$2112 = /* @__PURE__ */ template(`<button type=button class=qp-row><span></span><em>`);
  var _tmpl$2211 = /* @__PURE__ */ template(`<h3><!> columns`);
  var _tmpl$239 = /* @__PURE__ */ template(`<h3>`);
  var _tmpl$243 = /* @__PURE__ */ template(`<button type=button aria-label="Another query"><!><!>`);
  var _tmpl$253 = /* @__PURE__ */ template(`<p>and <!> more`);
  var _tmpl$263 = /* @__PURE__ */ template(`<header><b>`);
  var _tmpl$272 = /* @__PURE__ */ template(`<p class=qp-about>Asked for by this file`);
  var _tmpl$282 = /* @__PURE__ */ template(`<div class=qp-body><div class=qp-rows role=radiogroup>`);
  var _tmpl$292 = /* @__PURE__ */ template(`<button type=button class=qp-row role=radio><i></i><span>`);
  var _tmpl$302 = /* @__PURE__ */ template(`<p class=qp-about>`);
  var _tmpl$3110 = /* @__PURE__ */ template(`<span class=qp-not role=group>`);
  var _tmpl$329 = /* @__PURE__ */ template(`<button type=button>`);
  var ROW9 = 28;
  var LINE4 = 19;
  var EDGE3 = 10;
  var KIND = {
    category: "words",
    number: "number",
    time: "time"
  };
  var n = (x) => x.toLocaleString("en");
  var ICONS = {
    date: "time",
    number: "number"
  };
  var iconOf = (i) => ICONS[i.type] ?? "words";
  var alike = (x, y) => JSON.stringify(x) === JSON.stringify(y);
  function fitting() {
    const [rows2, setRows] = createSignal2(4);
    let box6;
    const fit3 = () => {
      const list5 = box6?.querySelector(".qp-rows");
      if (box6?.clientHeight && list5) {
        setRows(Math.max(1, Math.floor((box6.getBoundingClientRect().bottom - list5.getBoundingClientRect().top - 32) / ROW9)));
        flush();
      }
    };
    onSettled(() => {
      const size3 = new ResizeObserver(fit3);
      if (box6) {
        size3.observe(box6);
        for (const e of box6.children) size3.observe(e);
      }
      return () => size3.disconnect();
    });
    return {
      at: (el) => {
        box6 = el;
      },
      rows: rows2
    };
  }
  var Find = (p) => (() => {
    var _el$ = _tmpl$130();
    var _el$2 = _el$.firstChild;
    insert(_el$, createComponent(FileIcon, { name: "find" }), _el$2);
    _el$2.addEventListener("paste", (e) => {
      const list5 = p.paste ? pasted(e) : [];
      if (list5.length) p.paste?.(list5);
    });
    _el$2.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.isComposing) {
        e.preventDefault();
        p.enter?.();
      }
    });
    _el$2.addEventListener("input", (e) => {
      p.put(e.currentTarget.value);
      flush();
    });
    effect2(() => {
      return {
        e: p.first ? "" : void 0,
        t: p.name,
        a: p.hint,
        o: p.value,
        i: heldRead2()
      };
    }, ({ e, t, a, o, i }, _p$) => {
      e !== _p$?.e && setAttribute(_el$2, "data-first", e);
      t !== _p$?.t && setAttribute(_el$2, "aria-label", t);
      a !== _p$?.a && setAttribute(_el$2, "placeholder", a);
      (o !== _p$?.o || !i) && (_el$2.value = o ?? "");
    });
    return _el$;
  })();
  function Values(p) {
    const [find2, setFind] = createSignal2(""), { at: at6, rows: rows2 } = fitting();
    const all3 = createMemo2(() => [...p.values.filter((v) => !p.known?.includes(v)), ...p.known ?? []]), found3 = createMemo2(() => {
      const q = find2().trim().toLowerCase();
      return q ? all3().filter((v) => v.toLowerCase().includes(q)) : all3();
    });
    const fresh3 = createMemo2(() => {
      const had = new Set(p.values);
      return valuesOf(find2()).filter((v) => !had.has(v));
    });
    const add3 = (more3) => {
      p.put([.../* @__PURE__ */ new Set([...untrack(() => p.values), ...more3])]);
      setFind("");
      flush();
    };
    const shown6 = createMemo2(() => {
      const most2 = Math.max(1, rows2() - (fresh3().length ? 1 : 0));
      return found3().slice(0, most2);
    }), more2 = () => found3().length - shown6().length;
    var _el$3 = _tmpl$238();
    var _el$4 = _el$3.firstChild;
    var _el$5 = _el$4.firstChild;
    var _el$6 = _el$5.nextSibling;
    var _el$7 = _el$4.nextSibling;
    ref(() => {
      return at6;
    }, _el$3);
    insert(_el$3, createComponent(Find, {
      get name() {
        return `Values of ${p.name}`;
      },
      first: true,
      get hint() {
        return all3().length ? "Find, or paste a list" : "Type or paste a list";
      },
      get value() {
        return find2();
      },
      put: setFind,
      enter: () => {
        if (untrack(fresh3).length) add3(untrack(fresh3));
      },
      paste: add3
    }), _el$4);
    insert(_el$4, createComponent(For, {
      get each() {
        return shown6();
      },
      keyed: true,
      children: (v) => (() => {
        var _el$8 = _tmpl$328();
        var _el$9 = _el$8.firstChild;
        var _el$10 = _el$9.nextSibling;
        _el$8.addEventListener("click", () => {
          const had = untrack(() => p.values);
          p.put(had.includes(v) ? had.filter((x) => x !== v) : [...had, v]);
          flush();
        });
        insert(_el$9, createComponent(FileIcon, { name: "tick" }));
        insert(_el$10, v || "(empty)");
        effect2(() => {
          return {
            e: !!p.values.includes(v),
            t: p.values.includes(v) ? "true" : "false"
          };
        }, ({ e, t }, _p$) => {
          e !== _p$?.e && _el$8.classList.toggle("on", e);
          t !== _p$?.t && setAttribute(_el$8, "aria-checked", t);
        });
        return _el$8;
      })()
    }), _el$5);
    insert(_el$4, (() => {
      var _c$ = memo(() => {
        return !!fresh3().length;
      });
      return () => {
        return _c$() ? (() => {
          var _el$11 = _tmpl$425();
          var _el$12 = _el$11.firstChild;
          _el$11.addEventListener("click", () => add3(untrack(fresh3)));
          insert(_el$12, (() => {
            var _c$3 = memo(() => {
              return fresh3().length > 1;
            });
            return () => {
              return _c$3() ? `${n(fresh3().length)} values` : fresh3()[0];
            };
          })(), null);
          insert(_el$11, createComponent(FileIcon, { name: "typed" }), null);
          return _el$11;
        })() : void 0;
      };
    })(), _el$6);
    insert(_el$3, (() => {
      var _c$2 = memo(() => {
        return p.values.length > MOST9;
      });
      return () => {
        return _c$2() ? (() => {
          var _el$14 = _tmpl$520();
          var _el$15 = _el$14.firstChild;
          var _el$16 = _el$15.firstChild;
          var _el$17 = _el$16.nextSibling;
          insert(_el$14, createComponent(FileIcon, { name: "warn" }), _el$15);
          insert(_el$15, () => {
            return n(p.values.length);
          }, _el$16);
          insert(_el$15, () => {
            return n(MOST9);
          }, _el$17);
          return _el$14;
        })() : (() => {
          var _el$19 = _tmpl$619();
          insert(_el$19, (() => {
            var _c$4 = memo(() => {
              return !!more2();
            });
            return () => {
              return _c$4() ? `and ${n(more2())} more` : p.foot;
            };
          })());
          return _el$19;
        })();
      };
    })(), _el$7);
    effect2(() => p.name, (_v$, _$p) => {
      _v$ !== _$p && setAttribute(_el$4, "aria-label", _v$);
    });
    return _el$3;
  }
  var Field = (p) => (() => {
    var _el$20 = _tmpl$717();
    var _el$21 = _el$20.firstChild;
    var _el$22 = _el$21.nextSibling;
    insert(_el$21, () => {
      return p.word;
    });
    _el$22.addEventListener("input", (e) => {
      if (p.small) e.currentTarget.value = e.currentTarget.value.replace(/\D/g, "").replace(/^0+/, "").slice(0, 4);
      p.put(e.currentTarget.value);
      flush();
    });
    insert(_el$20, (() => {
      var _c$5 = memo(() => {
        return !!p.after;
      });
      return () => {
        return _c$5() ? (() => {
          var _el$23 = _tmpl$816();
          insert(_el$23, () => {
            return p.after;
          });
          return _el$23;
        })() : void 0;
      };
    })(), null);
    effect2(() => {
      return {
        e: !!p.small,
        t: p.first ? "" : void 0,
        a: `${p.name} ${p.word}`,
        o: p.hint ?? "",
        i: p.value,
        n: heldRead2()
      };
    }, ({ e, t, a, o, i, n: n3 }, _p$) => {
      e !== _p$?.e && _el$22.classList.toggle("small", e);
      t !== _p$?.t && setAttribute(_el$22, "data-first", t);
      a !== _p$?.a && setAttribute(_el$22, "aria-label", a);
      o !== _p$?.o && setAttribute(_el$22, "placeholder", o);
      (i !== _p$?.i || !n3) && (_el$22.value = i ?? "");
    });
    return _el$20;
  })();
  function QueryPage(p) {
    const of = untrack(() => p.of), now6 = of.now, form = createMemo2(() => formAt(now6())), inputs = () => now6().holds?.inputs ?? [];
    const tables = createMemo2(() => formsOf(now6()).flatMap((f) => f.sql)), table = createMemo2(() => form()?.sql.find((q) => now6().at.startsWith(`${q.table}/`)) ?? form()?.sql[0]);
    const columns2 = createMemo2(() => {
      const all3 = table()?.columns ?? [];
      return [...all3.filter((c) => c.needed), ...all3.filter((c) => !c.needed)];
    });
    const input2 = createMemo2(() => inputs().find((i) => i.name === now6().at), { equals: alike }), col = createMemo2(() => columns2().find((c) => keyOf(table()?.table ?? "", c.as) === now6().at), { equals: alike });
    const filterOf = (t, c) => now6().filters.find((f) => f.table === t && f.as === c.as) ?? noFilter(t, c);
    const [find2, setFind] = createSignal2(""), [key4, setKey] = createSignal2(untrack(() => Boolean(form()?.key_file))), [user, setUser] = createSignal2(untrack(() => form()?.user ?? "")), [file, setFile] = createSignal2(untrack(() => form()?.key_file ?? "")), [below, setBelow] = createSignal2(0);
    const left4 = fitting();
    let root5, sql, since2 = performance.now(), touched = false;
    const choose2 = (at6) => {
      touched = true;
      of.set({ at: at6 });
      queueMicrotask(() => root5?.querySelector(".qp-side [data-first]")?.focus({ preventScroll: true }));
    };
    const put3 = (next2) => {
      touched = true;
      of.set({ filters: changed(untrack(now6).filters, next2).filter((f) => filters(f) || f === next2) });
    };
    const type3 = (name, v) => of.set({ typed: {
      ...untrack(now6).typed,
      [name]: v
    } });
    const says4 = (i) => {
      const v = now6().typed[i.name] ?? "";
      return isList(i) ? brief2(v) : v;
    };
    const chip = (x) => (() => {
      var _el$24 = _tmpl$914();
      _el$24.addEventListener("click", () => choose2(x.key ?? ""));
      insert(_el$24, () => {
        return x.text;
      });
      effect2(() => !!(now6().at === x.key), (_v$, _$p) => {
        _v$ !== _$p && _el$24.classList.toggle("at", _v$);
      });
      return _el$24;
    })();
    const Line = (l) => (() => {
      var _el$25 = _tmpl$1013();
      insert(_el$25, createComponent(For, {
        get each() {
          return l.of;
        },
        keyed: false,
        children: (x) => createComponent(Show, {
          get when() {
            return x().key;
          },
          get fallback() {
            return x().text;
          },
          get children() {
            return chip(x());
          }
        })
      }));
      effect2(() => !!l.lit, (_v$, _$p) => {
        _v$ !== _$p && _el$25.classList.toggle("lit", _v$);
      });
      return _el$25;
    })();
    const mine2 = (q) => now6().filters.filter((f) => f.table === q.table && filters(f));
    const ask3 = (name) => {
      const i = inputs().find((x) => x.name === name);
      return i && `${i.ask}: ${says4(i) || "?"}`;
    };
    const begin = () => {
      const t = untrack(table), first5 = untrack(inputs)[0]?.name ?? untrack(() => {
        const c = columns2()[0];
        return t && c ? keyOf(t.table, c.as) : "";
      }), has = document.activeElement;
      if (!untrack(now6).at && first5) of.set({ at: first5 });
      if (of.looked && (!has || has === document.body || root5?.contains(has))) root5?.querySelector(".qp-list input")?.focus({ preventScroll: true });
      of.looked = false;
    };
    const mark4 = createMemo2(() => form()?.mark);
    createEffect2(mark4, () => {
      since2 = performance.now();
      of.seen = since2;
      queueMicrotask(begin);
    });
    const under2 = () => {
      setBelow(sql?.clientHeight ? Math.max(0, Math.ceil((sql.scrollHeight - sql.clientHeight - EDGE3) / LINE4)) : 0);
      flush();
    };
    const moved6 = createMemo2(() => JSON.stringify([
      now6().filters,
      now6().at,
      mark4()
    ]));
    createEffect2(moved6, () => queueMicrotask(() => {
      if (!touched && !untrack(now6).ran) {
        under2();
        return;
      }
      const to = sql?.querySelector(".qp-chip.at")?.closest("pre") ?? (untrack(now6).at ? sql?.querySelector("pre.lit:last-of-type") : void 0);
      to?.scrollIntoView({ block: "nearest" });
      under2();
    }));
    onSettled(() => {
      const size3 = new ResizeObserver(under2);
      if (sql) size3.observe(sql);
      return () => {
        size3.disconnect();
        of.seen = 0;
      };
    });
    const can2 = () => !key4() || Boolean(user().trim() && file().trim()), stranger = () => Boolean(form()?.signs && !form()?.database.startsWith("snowflake/"));
    const yes = (e) => {
      const f = untrack(form);
      if (!f || !meant(e, since2)) return;
      const way = !f.signs ? {} : untrack(key4) ? {
        way: "key",
        user: untrack(user).trim(),
        key_file: untrack(file).trim()
      } : { way: "person" };
      void run2(of, [], true, {
        database: f.database,
        mark: f.mark,
        ...way
      }, true);
    };
    const done = () => Boolean(form() && !form()?.signs && form()?.sql.every((q) => q.columns.length));
    const Way = (w) => (() => {
      var _el$26 = _tmpl$1113();
      _el$26.addEventListener("click", () => {
        setKey(w.on);
        flush();
      });
      insert(_el$26, createComponent(FileIcon, { get name() {
        return w.icon;
      } }));
      effect2(() => {
        return {
          e: key4() === w.on ? "true" : "false",
          t: w.name,
          a: w.name
        };
      }, ({ e, t, a }, _p$) => {
        e !== _p$?.e && setAttribute(_el$26, "aria-pressed", e);
        t !== _p$?.t && setAttribute(_el$26, "aria-label", t);
        a !== _p$?.a && setAttribute(_el$26, "data-tip", a);
      });
      return _el$26;
    })();
    const Typed = (t) => (() => {
      var _el$27 = _tmpl$1210();
      _el$27.addEventListener("input", (e) => {
        t.put(e.currentTarget.value);
        flush();
      });
      effect2(() => {
        return {
          e: t.name,
          t: t.name,
          a: t.value,
          o: heldRead2()
        };
      }, ({ e, t: t2, a, o }, _p$) => {
        e !== _p$?.e && setAttribute(_el$27, "aria-label", e);
        t2 !== _p$?.t && setAttribute(_el$27, "placeholder", t2);
        (a !== _p$?.a || !o) && (_el$27.value = a ?? "");
      });
      return _el$27;
    })();
    const found3 = createMemo2(() => {
      const q = find2().trim().toLowerCase();
      return q ? columns2().filter((c) => c.name.toLowerCase().includes(q)) : columns2();
    });
    const shown6 = createMemo2(() => {
      const some3 = found3().slice(0, left4.rows()), c = col();
      return c && found3().includes(c) && !some3.includes(c) ? [...some3.slice(0, -1), c] : some3;
    });
    const another = async () => {
      const [v] = await pick2({
        title: "Which query",
        items: untrack(tables).map((q) => ({
          value: q.table,
          label: q.table,
          on: q === untrack(table)
        }))
      }) ?? [], first5 = untrack(tables).find((q) => q.table === v)?.columns[0];
      if (v !== void 0) {
        setFind("");
        of.set({
          sign: void 0,
          at: keyOf(v, first5?.as ?? "")
        });
      }
    };
    const when2 = (c) => c.values ? `From the run of ${new Date(c.values[0] * 1e3).toLocaleDateString("en-US", {
      month: "short",
      day: "numeric"
    })}` : "";
    var _el$28 = _tmpl$139();
    var _el$29 = _el$28.firstChild;
    var _el$30 = _el$29.firstChild;
    var _el$31 = _el$30.firstChild;
    var _el$32 = _el$30.nextSibling;
    var _el$33 = _el$32.firstChild;
    var _el$34 = _el$33.firstChild;
    var _el$35 = _el$34.firstChild;
    var _el$36 = _el$33.nextSibling;
    var _el$37 = _el$36.firstChild;
    var _el$38 = _el$29.nextSibling;
    var _el$39 = _el$38.firstChild;
    var _el$40 = _el$39.nextSibling;
    var _el$41 = _el$40.nextSibling;
    var _el$42 = _el$41.nextSibling;
    var _el$43 = _el$38.nextSibling;
    var _el$44 = _el$43.nextSibling;
    var _el$45 = _el$44.nextSibling;
    var _el$46 = _el$45.nextSibling;
    var _el$47 = _el$46.firstChild;
    var _el$48 = _el$47.firstChild;
    var _el$49 = _el$48.nextSibling;
    var _el$50 = _el$49.nextSibling;
    var _el$51 = _el$47.nextSibling;
    var _el$52 = _el$51.firstChild;
    var _el$53 = _el$52.nextSibling;
    ref(() => {
      return (el) => {
        root5 = el;
      };
    }, _el$28);
    insert(_el$31, () => {
      return form()?.server;
    });
    insert(_el$33, (() => {
      var _c$6 = memo(() => {
        return !!(form()?.signs || done());
      });
      return () => {
        return _c$6() ? (() => {
          var _el$54 = _tmpl$147();
          var _el$55 = _el$54.firstChild;
          var _el$56 = _el$55.nextSibling;
          insert(_el$54, createComponent(Way, {
            on: false,
            name: "In the browser",
            icon: "person"
          }), _el$55);
          insert(_el$54, createComponent(Way, {
            on: true,
            name: "With a key file",
            icon: "key"
          }), _el$56);
          return _el$54;
        })() : void 0;
      };
    })(), _el$34);
    _el$34.addEventListener("click", yes);
    insert(_el$34, createComponent(FileIcon, { get name() {
      return form()?.signs || done() ? "enter" : "table";
    } }), _el$35);
    insert(_el$35, () => {
      return form()?.signs || done() ? "Sign in" : "Read columns";
    });
    insert(_el$36, createComponent(FileIcon, { name: "tick" }), _el$37);
    insert(_el$29, (() => {
      var _c$7 = memo(() => {
        return !!now6().ran;
      });
      return () => {
        return _c$7() ? (() => {
          var _el$57 = _tmpl$156();
          _el$57.addEventListener("click", () => of.set({
            sign: void 0,
            yes: [],
            asks: false
          }));
          insert(_el$57, createComponent(FileIcon, { name: "close" }));
          return _el$57;
        })() : void 0;
      };
    })(), null);
    insert(_el$38, createComponent(Fact, {
      icon: "table",
      get says() {
        return form()?.holds ?? "";
      }
    }), _el$39);
    insert(_el$38, createComponent(Fact, {
      icon: "whole",
      get says() {
        return form()?.file ?? "";
      }
    }), _el$40);
    insert(_el$38, createComponent(Fact, {
      icon: "eye",
      says: "read only"
    }), _el$41);
    insert(_el$38, (() => {
      var _c$8 = memo(() => {
        return !!form()?.commands;
      });
      return () => {
        return _c$8() ? createComponent(Fact, {
          icon: "terminal",
          says: "commands too"
        }) : void 0;
      };
    })(), _el$42);
    insert(_el$28, (() => {
      var _c$9 = memo(() => {
        return !!(form()?.signs && key4() && !stranger());
      });
      return () => {
        return _c$9() ? (() => {
          var _el$58 = _tmpl$165();
          var _el$59 = _el$58.firstChild;
          var _el$60 = _el$59.nextSibling;
          insert(_el$58, createComponent(Typed, {
            name: "User",
            get value() {
              return user();
            },
            put: setUser
          }), _el$59);
          insert(_el$58, createComponent(Typed, {
            name: "Key file",
            get value() {
              return file();
            },
            put: setFile
          }), _el$60);
          return _el$58;
        })() : void 0;
      };
    })(), _el$43);
    insert(_el$28, createComponent(Show, {
      get when() {
        return form()?.why || now6().why;
      },
      children: (why3) => (() => {
        var _el$61 = _tmpl$175();
        var _el$62 = _el$61.firstChild;
        insert(_el$61, createComponent(FileIcon, { name: "warn" }), _el$62);
        insert(_el$62, why3);
        return _el$61;
      })()
    }), _el$44);
    ref(() => {
      return (el) => {
        sql = el;
      };
    }, _el$44);
    insert(_el$44, createComponent(For, {
      get each() {
        return form()?.sql ?? [];
      },
      keyed: (q) => q.table,
      children: (q) => [
        memo(() => {
          return memo(() => {
            return !!q().name;
          })() ? (() => {
            var _el$63 = _tmpl$185();
            insert(_el$63, () => {
              return q().name;
            });
            return _el$63;
          })() : void 0;
        }),
        memo(() => {
          return memo(() => {
            return !q().whole;
          })() ? memo(() => {
            return memo(() => {
              return !!mine2(q()).length;
            })() ? createComponent(Line, {
              lit: true,
              of: [{ text: "SELECT * FROM (" }]
            }) : _tmpl$195();
          }) : void 0;
        }),
        createComponent(For, {
          get each() {
            return q().lines;
          },
          keyed: false,
          children: (line) => createComponent(Line, { get of() {
            return pieces(line(), ask3);
          } })
        }),
        createComponent(For, {
          get each() {
            return added(mine2(q()), q().whole);
          },
          keyed: false,
          children: (line) => createComponent(Line, {
            lit: true,
            get of() {
              return line();
            }
          })
        })
      ]
    }));
    insert(_el$45, (() => {
      var _c$10 = memo(() => {
        return !!below();
      });
      return () => {
        return _c$10() ? `${below()} more ${below() === 1 ? "line" : "lines"}` : "";
      };
    })());
    var _ref$ = left4.at;
    typeof _ref$ === "function" || Array.isArray(_ref$) ? ref(() => {
      return _ref$;
    }, _el$47) : left4.at = _el$47;
    insert(_el$47, (() => {
      var _c$11 = memo(() => {
        return !!inputs().length;
      });
      return () => {
        return _c$11() ? [_tmpl$205(), createComponent(For, {
          get each() {
            return inputs();
          },
          keyed: (i) => i.name,
          children: (i) => (() => {
            var _el$66 = _tmpl$2112();
            var _el$67 = _el$66.firstChild;
            var _el$68 = _el$67.nextSibling;
            _el$66.addEventListener("click", () => choose2(i().name));
            insert(_el$66, createComponent(FileIcon, { get name() {
              return iconOf(i());
            } }), _el$67);
            insert(_el$67, () => {
              return i().ask;
            });
            insert(_el$68, () => {
              return says4(i());
            });
            effect2(() => now6().at === i().name ? "true" : "false", (_v$, _$p) => {
              _v$ !== _$p && setAttribute(_el$66, "aria-pressed", _v$);
            });
            return _el$66;
          })()
        })] : void 0;
      };
    })(), _el$48);
    insert(_el$47, (() => {
      var _c$12 = memo(() => {
        return !!columns2().length;
      });
      return () => {
        return _c$12() ? [(() => {
          var _el$69 = _tmpl$2211();
          var _el$70 = _el$69.firstChild;
          var _el$71 = _el$70.nextSibling;
          insert(_el$69, (() => {
            var _c$14 = memo(() => {
              return tables().length > 1;
            });
            return () => {
              return _c$14() ? (() => {
                var _el$73 = _tmpl$243();
                var _el$74 = _el$73.firstChild;
                var _el$75 = _el$74.nextSibling;
                _el$73.addEventListener("click", () => void another());
                insert(_el$73, () => {
                  return table()?.table;
                }, _el$74);
                insert(_el$73, createComponent(FileIcon, { name: "fold" }), _el$75);
                return _el$73;
              })() : void 0;
            };
          })(), _el$70);
          insert(_el$69, () => {
            return n(columns2().length);
          }, _el$71);
          effect2(() => !!(inputs().length > 0), (_v$, _$p) => {
            _v$ !== _$p && _el$69.classList.toggle("line", _v$);
          });
          return _el$69;
        })(), createComponent(Find, {
          name: "Find a column",
          hint: "Find a column",
          get value() {
            return find2();
          },
          put: setFind
        })] : (() => {
          var _el$72 = _tmpl$239();
          insert(_el$72, (() => {
            var _c$15 = memo(() => {
              return !!stranger();
            });
            return () => {
              return _c$15() ? "" : form()?.signs ? "All columns show after you sign in" : "All columns show once they are read";
            };
          })());
          effect2(() => !!(inputs().length > 0), (_v$, _$p) => {
            _v$ !== _$p && _el$72.classList.toggle("line", _v$);
          });
          return _el$72;
        })();
      };
    })(), _el$49);
    insert(_el$49, createComponent(For, {
      get each() {
        return shown6();
      },
      keyed: (c) => c.name,
      children: (c) => (() => {
        var _el$76 = _tmpl$2112();
        var _el$77 = _el$76.firstChild;
        var _el$78 = _el$77.nextSibling;
        _el$76.addEventListener("click", () => choose2(keyOf(table()?.table ?? "", c().as)));
        insert(_el$76, createComponent(FileIcon, { get name() {
          return KIND[c().kind];
        } }), _el$77);
        insert(_el$77, () => {
          return c().name;
        });
        insert(_el$78, () => {
          return words(filterOf(table()?.table ?? "", c()));
        });
        effect2(() => c() === col() ? "true" : "false", (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$76, "aria-pressed", _v$);
        });
        return _el$76;
      })()
    }));
    insert(_el$47, (() => {
      var _c$13 = memo(() => {
        return found3().length > shown6().length;
      });
      return () => {
        return _c$13() ? (() => {
          var _el$79 = _tmpl$253();
          var _el$80 = _el$79.firstChild;
          var _el$81 = _el$80.nextSibling;
          insert(_el$79, () => {
            return n(found3().length - shown6().length);
          }, _el$81);
          return _el$79;
        })() : void 0;
      };
    })(), _el$50);
    insert(_el$51, createComponent(Show, {
      get when() {
        return input2();
      },
      keyed: true,
      children: (i) => [
        (() => {
          var _el$83 = _tmpl$263();
          var _el$84 = _el$83.firstChild;
          insert(_el$84, () => {
            return i.ask;
          });
          return _el$83;
        })(),
        _tmpl$272(),
        memo(() => {
          return memo(() => {
            return !!isList(i);
          })() ? createComponent(Values, {
            get name() {
              return i.ask;
            },
            get values() {
              return valuesOf(now6().typed[i.name] ?? "");
            },
            known: null,
            foot: "",
            put: (v) => type3(i.name, v.join(", "))
          }) : createComponent(Show, {
            get when() {
              return i.choices.length;
            },
            get fallback() {
              return createComponent(Field, {
                first: true,
                word: "is",
                get name() {
                  return i.ask;
                },
                get value() {
                  return now6().typed[i.name] ?? "";
                },
                put: (v) => type3(i.name, v)
              });
            },
            get children() {
              var _el$86 = _tmpl$282();
              var _el$87 = _el$86.firstChild;
              insert(_el$87, createComponent(For, {
                get each() {
                  return i.choices;
                },
                keyed: true,
                children: (v) => (() => {
                  var _el$88 = _tmpl$292();
                  var _el$89 = _el$88.firstChild;
                  var _el$90 = _el$89.nextSibling;
                  _el$88.addEventListener("click", () => type3(i.name, v));
                  insert(_el$89, createComponent(FileIcon, { name: "tick" }));
                  insert(_el$90, v);
                  effect2(() => {
                    return {
                      e: !!(v === now6().typed[i.name]),
                      t: v === now6().typed[i.name] ? "true" : "false"
                    };
                  }, ({ e, t }, _p$) => {
                    e !== _p$?.e && _el$88.classList.toggle("on", e);
                    t !== _p$?.t && setAttribute(_el$88, "aria-checked", t);
                  });
                  return _el$88;
                })()
              }));
              effect2(() => i.ask, (_v$, _$p) => {
                _v$ !== _$p && setAttribute(_el$87, "aria-label", _v$);
              });
              return _el$86;
            }
          });
        })
      ]
    }), _el$52);
    insert(_el$51, createComponent(Show, {
      get when() {
        return memo(() => {
          return !input2();
        })() && col();
      },
      keyed: true,
      children: (c) => {
        const t = untrack(() => table()?.table ?? ""), f = createMemo2(() => filterOf(t, c));
        return [
          (() => {
            var _el$91 = _tmpl$263();
            var _el$92 = _el$91.firstChild;
            insert(_el$92, () => {
              return c.name;
            });
            insert(_el$91, (() => {
              var _c$16 = memo(() => {
                return c.kind === "category";
              });
              return () => {
                return _c$16() ? (() => {
                  var _el$94 = _tmpl$3110();
                  insert(_el$94, createComponent(For, {
                    each: [false, true],
                    children: (not) => (() => {
                      var _el$95 = _tmpl$329();
                      _el$95.addEventListener("click", () => put3({
                        ...untrack(f),
                        not
                      }));
                      insert(_el$95, not ? "is not" : "is");
                      effect2(() => f().not === not ? "true" : "false", (_v$, _$p) => {
                        _v$ !== _$p && setAttribute(_el$95, "aria-pressed", _v$);
                      });
                      return _el$95;
                    })()
                  }));
                  effect2(() => `${c.name} is or is not`, (_v$, _$p) => {
                    _v$ !== _$p && setAttribute(_el$94, "aria-label", _v$);
                  });
                  return _el$94;
                })() : void 0;
              };
            })(), null);
            return _el$91;
          })(),
          (() => {
            var _el$93 = _tmpl$302();
            insert(_el$93, () => {
              return c.needed ? "The charts use it" : "";
            });
            return _el$93;
          })(),
          memo(() => {
            return memo(() => {
              return c.kind === "category";
            })() ? createComponent(Values, {
              get name() {
                return c.name;
              },
              get values() {
                return f().values;
              },
              get known() {
                return c.values?.[1] ?? null;
              },
              get foot() {
                return when2(c);
              },
              put: (values) => put3({
                ...untrack(f),
                values
              })
            }) : [
              createComponent(Field, {
                first: true,
                word: "from",
                get name() {
                  return c.name;
                },
                get hint() {
                  return c.kind === "time" ? "2026-12-31" : "";
                },
                get value() {
                  return f().from;
                },
                put: (from4) => put3({
                  ...untrack(f),
                  from: from4,
                  last: ""
                })
              }),
              createComponent(Field, {
                word: "to",
                get name() {
                  return c.name;
                },
                get value() {
                  return f().to;
                },
                put: (to) => put3({
                  ...untrack(f),
                  to,
                  last: ""
                })
              }),
              memo(() => {
                return memo(() => {
                  return c.kind === "time";
                })() ? createComponent(Field, {
                  small: true,
                  word: "or last",
                  get name() {
                    return c.name;
                  },
                  after: "days",
                  get value() {
                    return f().last;
                  },
                  put: (last3) => put3({
                    ...untrack(f),
                    last: last3,
                    from: "",
                    to: ""
                  })
                }) : void 0;
              })
            ];
          })
        ];
      }
    }), _el$53);
    effect2(() => {
      return {
        e: `The query for ${form()?.server ?? ""}`,
        t: !!(done() || stranger()),
        a: done() || Boolean(form()?.signs) && !can2(),
        o: !done(),
        i: form()?.user ? `as ${form()?.user}` : void 0
      };
    }, ({ e, t, a, o, i }, _p$) => {
      e !== _p$?.e && setAttribute(_el$28, "aria-label", e);
      t !== _p$?.t && _el$33.classList.toggle("off", t);
      a !== _p$?.a && setAttribute(_el$34, "disabled", a);
      o !== _p$?.o && _el$36.classList.toggle("off", o);
      i !== _p$?.i && setAttribute(_el$36, "data-tip", i);
    });
    return _el$28;
  }

  // src/app/Analysis.tsx
  var _tmpl$131 = /* @__PURE__ */ template(`<span role=status aria-label=Running><b></b><span>`);
  var _tmpl$240 = /* @__PURE__ */ template(`<button type=button class="fv-btn an-run">`);
  var _tmpl$330 = /* @__PURE__ */ template(`<span class=an-ask><span></span><button type=button class=an-box><span>`);
  var _tmpl$426 = /* @__PURE__ */ template(`<label><span></span><input type=text spellcheck=false autocomplete=off>`);
  var _tmpl$521 = /* @__PURE__ */ template(`<section class="ch an-text"><h2>`);
  var _tmpl$620 = /* @__PURE__ */ template(`<b>`);
  var _tmpl$718 = /* @__PURE__ */ template(`<p>`);
  var _tmpl$817 = /* @__PURE__ */ template(`<pre tabindex=0>`);
  var _tmpl$915 = /* @__PURE__ */ template(`<button type=button class=ch-nav>`);
  var _tmpl$1014 = /* @__PURE__ */ template(`<div class=an><div class=an-charts><!><!><!><!><!><!><!><!></div><div class=an-foot><span class=an-from></span><!><!>`);
  var _tmpl$1114 = /* @__PURE__ */ template(`<div class=an-in><!><!><!>`);
  var _tmpl$1211 = /* @__PURE__ */ template(`<span class=an-ask><span></span><button type=button class="an-box an-filter"><span>`);
  var _tmpl$1310 = /* @__PURE__ */ template(`<button type=button class="an-box an-query-open"data-tip="Filters and the query"><!><!>`);
  var _tmpl$148 = /* @__PURE__ */ template(`<span> more`);
  var _tmpl$157 = /* @__PURE__ */ template(`<div class=an-says><h2> is missing</h2><p>It belongs in the folder of this analysis.`);
  var _tmpl$166 = /* @__PURE__ */ template(`<div class=an-says><h2> open <!>`);
  var _tmpl$176 = /* @__PURE__ */ template(`<div class=fv-why><p>`);
  var _tmpl$186 = /* @__PURE__ */ template(`<div class=an-page>`);
  var _tmpl$196 = /* @__PURE__ */ template(`<div>`);
  var _tmpl$206 = /* @__PURE__ */ template(`<div class=an-list tabindex=0 role=group>`);
  var _tmpl$2113 = /* @__PURE__ */ template(`<span class=an-pages role=group aria-label=Pages><output><!> of <!></output><!>`);
  var _tmpl$2212 = /* @__PURE__ */ template(`<span>, `);
  var _tmpl$2310 = /* @__PURE__ */ template(`<button type=button class=fv-btn><span>`);
  var named2 = (name) => name.length * 8 + 198;
  var AROUND2 = 122;
  function Far(p) {
    const [time, setTime] = createSignal2(Date.now()), s = () => Math.floor((time() - p.of.now().since) / 1e3);
    onSettled(() => {
      const each = window.setInterval(() => {
        setTime(Date.now());
        flush();
      }, 1e3);
      return () => clearInterval(each);
    });
    const big = () => p.of.now().far.big || (s() >= 10 ? `${Math.floor(s() / 60)}:${String(s() % 60).padStart(2, "0")}` : "");
    var _el$ = _tmpl$131();
    var _el$2 = _el$.firstChild;
    var _el$3 = _el$2.nextSibling;
    insert(_el$, createComponent(Turning, {}), _el$2);
    insert(_el$2, big);
    insert(_el$3, () => {
      return p.of.now().far.line;
    });
    effect2(() => readShallow(p.large ? "cp-wait" : "an-say"), (_v$, _$p) => {
      className(_el$, _v$, _$p);
    });
    return _el$;
  }
  function RunIt(p) {
    const a = untrack(() => analysisOf(p.tab, p.path)), now6 = a.now, can2 = () => Boolean(now6().holds && !now6().holds?.missing && !now6().holds?.open.length && !tooLong(now6()));
    const press3 = (e) => {
      const s = untrack(now6), f = untrack(() => queryShown(s)) ? formAt(s) : void 0;
      p.keep();
      void run2(a, [], true, f && !f.signs && a.seen && meant(e, a.seen) ? {
        database: f.database,
        mark: f.mark
      } : void 0);
    };
    const ready = () => can2() && queryShown(now6()) && !formAt(now6())?.signs;
    return [memo(() => {
      return memo(() => {
        return !!(now6().late && now6().ran);
      })() ? createComponent(Far, { of: a }) : void 0;
    }), (() => {
      var _el$4 = _tmpl$240();
      _el$4.addEventListener("click", (e) => {
        if (now6().late) stop3(a);
        else press3(e);
      });
      insert(_el$4, createComponent(FileIcon, { get name() {
        return now6().late ? "stop" : "run";
      } }));
      effect2(() => {
        return {
          e: !!ready(),
          t: !can2() && !now6().late,
          a: now6().late ? "Stop" : "Run",
          o: now6().late ? "Stop" : "Run"
        };
      }, ({ e, t, a: a2, o }, _p$) => {
        e !== _p$?.e && _el$4.classList.toggle("ready", e);
        t !== _p$?.t && setAttribute(_el$4, "disabled", t);
        a2 !== _p$?.a && setAttribute(_el$4, "aria-label", a2);
        o !== _p$?.o && setAttribute(_el$4, "data-tip", o);
      });
      return _el$4;
    })()];
  }
  function Box2(p) {
    const { input: input2, of } = untrack(() => ({
      input: p.input,
      of: p.of
    })), value = () => of.now().typed[input2.name] ?? "";
    const put3 = (v) => of.set({ typed: {
      ...untrack(of.now).typed,
      [input2.name]: v
    } });
    const choose2 = async () => {
      const [v] = await pick2({
        title: input2.ask,
        items: input2.choices.map((c) => ({
          value: c,
          label: c,
          on: c === untrack(value)
        }))
      }) ?? [];
      if (v !== void 0) {
        put3(v);
        p.look();
      }
    };
    return memo(() => {
      return memo(() => {
        return !!input2.choices.length;
      })() ? (() => {
        var _el$5 = _tmpl$330();
        var _el$6 = _el$5.firstChild;
        var _el$7 = _el$6.nextSibling;
        var _el$8 = _el$7.firstChild;
        insert(_el$6, () => {
          return input2.ask;
        });
        _el$7.addEventListener("click", () => void choose2());
        insert(_el$8, value);
        insert(_el$7, createComponent(FileIcon, { name: "fold" }), null);
        effect2(() => {
          return {
            e: String(Math.max(0, ...input2.choices.map((c) => c.length))),
            t: `${input2.ask}: ${value()}`
          };
        }, ({ e, t }, _p$) => {
          e !== _p$?.e && setStyleProperty(_el$7, "--longest", e);
          t !== _p$?.t && setAttribute(_el$7, "aria-label", t);
        });
        return _el$5;
      })() : (() => {
        var _el$9 = _tmpl$426();
        var _el$10 = _el$9.firstChild;
        var _el$11 = _el$10.nextSibling;
        insert(_el$10, () => {
          return input2.ask;
        });
        _el$11.addEventListener("keydown", (e) => {
          if (e.key === "Enter" && !e.isComposing) {
            e.preventDefault();
            p.keep();
            void run2(of, [], true);
          }
        });
        _el$11.addEventListener("change", () => p.look());
        _el$11.addEventListener("input", (e) => put3(e.currentTarget.value));
        effect2(() => {
          return {
            e: readShallow(input2.type),
            t: value(),
            a: heldRead2()
          };
        }, ({ e, t, a }, _p$) => {
          className(_el$11, e, _p$?.e);
          (t !== _p$?.t || !a) && (_el$11.value = t ?? "");
        });
        return _el$9;
      })();
    });
  }
  function One(p) {
    const title2 = () => p.of.now().ran?.titles[p.name] ?? p.of.now().holds?.charts[p.name] ?? p.name, its3 = () => p.of.now().ran?.charts[p.name] ?? {}, wrong2 = () => p.of.now().ran?.wrong[p.name] ?? "";
    const show5 = (next2) => {
      const { ran } = untrack(p.of.now);
      if (ran) p.of.set({ ran: {
        ...ran,
        charts: {
          ...ran.charts,
          [p.name]: next2
        }
      } });
    };
    return memo(() => {
      return memo(() => {
        return !!(!wrong2() && its3().text === void 0);
      })() ? createComponent(Face, {
        get its() {
          return its3();
        },
        get side() {
          return many2(its3);
        },
        show: show5,
        get name() {
          return title2();
        },
        get head() {
          return title2();
        },
        waits: "",
        get dots() {
          return Boolean(its3().compare ?? its3().split?.tiles[0]?.compare);
        },
        get children() {
          return memo(() => {
            return memo(() => {
              return !!(p.several && its3().title !== void 0);
            })() ? (() => {
              var _el$14 = _tmpl$620();
              insert(_el$14, title2);
              return _el$14;
            })() : void 0;
          });
        }
      }) : (() => {
        var _el$12 = _tmpl$521();
        var _el$13 = _el$12.firstChild;
        insert(_el$13, () => {
          return its3().title ?? title2();
        });
        insert(_el$12, (() => {
          var _c$ = memo(() => {
            return !!wrong2();
          });
          return () => {
            return _c$() ? (() => {
              var _el$15 = _tmpl$718();
              insert(_el$15, wrong2);
              return _el$15;
            })() : (() => {
              var _el$16 = _tmpl$817();
              insert(_el$16, () => {
                return its3().text;
              });
              return _el$16;
            })();
          };
        })(), null);
        effect2(() => title2(), (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$12, "aria-label", _v$);
        });
        return _el$12;
      })();
    });
  }
  function AnalysisView(p) {
    const a = untrack(() => analysisOf(p.tab, p.path)), now6 = a.now, [box6, setBox2] = createSignal2({
      w: 0,
      h: 0
    }), [told3, setTold] = createSignal2("");
    let area2;
    const holds2 = createMemo2(() => now6().holds), pages = createMemo2(() => {
      const { w, h } = box6();
      return w ? screens(holds2()?.pages ?? [], w, h) : [];
    }, { equals: (x, y) => JSON.stringify(x) === JSON.stringify(y) });
    const at6 = createMemo2(() => Math.max(0, pages().findIndex((s) => s.rows.flat().includes(now6().first)))), page5 = createMemo2(() => pages()[at6()]), shown6 = createMemo2(() => page5()?.rows.flat() ?? []);
    const old2 = () => now6().late || others(now6()).length > 0, empty2 = () => !now6().ran;
    const asking2 = createMemo2(() => queryShown(now6())), on2 = createMemo2(() => now6().filters.filter((f) => filters(f) || now6().ran?.filters.some((r) => filters(r) && keyOf(r.table, r.as) === keyOf(f.table, f.as))));
    const shownFilters = createMemo2(() => {
      let room3 = box6().w - AROUND2 - (holds2()?.inputs ?? []).reduce((sum, i) => sum + named2(i.ask), 0);
      return on2().filter((f) => (room3 -= named2(f.name)) >= 0);
    }), hidden2 = () => on2().length - shownFilters().length;
    const look4 = () => {
      void run2(a, untrack(shown6), false);
    };
    const open3 = () => {
      void openIt(untrack(() => p.tab), a, (why3) => p.fails(why3));
    };
    createEffect2(() => {
      const s = now6();
      return Boolean(holds2() && !s.busy && !s.waits && !s.why && lacking(s, shown6()).length);
    }, (need) => {
      if (need) queueMicrotask(look4);
    });
    const busy_ = createMemo2(() => now6().busy);
    createEffect2(busy_, (busy2) => {
      if (!busy2) queueMicrotask(open3);
    });
    onSettled(() => {
      const size3 = new ResizeObserver(() => {
        if (area2?.clientWidth) {
          setBox2({
            w: area2.clientWidth,
            h: area2.clientHeight
          });
          flush();
        }
      });
      if (area2) size3.observe(area2);
      untrack(() => p.at(open3));
      return () => size3.disconnect();
    });
    const go2 = (by) => {
      const name = untrack(pages)[untrack(at6) + by]?.rows.flat()[0];
      if (name) a.set({
        first: name,
        waits: untrack(now6).waits && !untrack(now6).ran
      });
    };
    const lists = () => {
      const out = holds2()?.left_out ?? [], said3 = now6().ran?.said ?? [];
      return [{
        id: "out",
        says: `${out.length} left out`,
        lines: out
      }, {
        id: "said",
        says: `${said3.length} ${said3.length === 1 ? "note" : "notes"}`,
        lines: said3
      }].filter((l) => l.lines.length);
    };
    const Turn2 = (t) => (() => {
      var _el$17 = _tmpl$915();
      _el$17.addEventListener("click", () => go2(t.by));
      insert(_el$17, createComponent(FileIcon, { get name() {
        return t.icon;
      } }));
      effect2(() => {
        return {
          e: t.name,
          t: pages()[at6() + t.by] ? "false" : "true"
        };
      }, ({ e, t: t2 }, _p$) => {
        e !== _p$?.e && setAttribute(_el$17, "aria-label", e);
        t2 !== _p$?.t && setAttribute(_el$17, "aria-disabled", t2);
      });
      return _el$17;
    })();
    var _el$18 = _tmpl$1014();
    var _el$19 = _el$18.firstChild;
    var _el$20 = _el$19.firstChild;
    var _el$21 = _el$20.nextSibling;
    var _el$22 = _el$21.nextSibling;
    var _el$23 = _el$22.nextSibling;
    var _el$24 = _el$23.nextSibling;
    var _el$25 = _el$24.nextSibling;
    var _el$26 = _el$25.nextSibling;
    var _el$27 = _el$26.nextSibling;
    var _el$28 = _el$19.nextSibling;
    var _el$29 = _el$28.firstChild;
    var _el$30 = _el$29.nextSibling;
    var _el$31 = _el$30.nextSibling;
    insert(_el$18, (() => {
      var _c$2 = memo(() => {
        return !!(!asking2() && (holds2()?.inputs.length || holds2()?.forms.length));
      });
      return () => {
        return _c$2() ? (() => {
          var _el$32 = _tmpl$1114();
          var _el$33 = _el$32.firstChild;
          var _el$34 = _el$33.nextSibling;
          var _el$35 = _el$34.nextSibling;
          insert(_el$32, createComponent(For, {
            get each() {
              return holds2()?.inputs;
            },
            children: (i) => isList(i) ? createComponent(ListBox, {
              input: i,
              of: a,
              look: look4,
              run: () => {
                p.keep();
                void run2(a, [], true);
              }
            }) : createComponent(Box2, {
              input: i,
              of: a,
              look: look4,
              keep: () => p.keep()
            })
          }), _el$33);
          insert(_el$32, createComponent(For, {
            get each() {
              return shownFilters();
            },
            keyed: (f) => keyOf(f.table, f.as),
            children: (f) => memo(() => {
              return memo(() => {
                return !!plain(f());
              })() ? createComponent(ListBox, {
                get input() {
                  return {
                    name: "",
                    ask: f().name,
                    type: LIST,
                    value: "",
                    choices: []
                  };
                },
                of: a,
                look: look4,
                run: () => {
                  p.keep();
                  void run2(a, [], true);
                },
                filter: {
                  its: f,
                  put: (values) => a.set({ filters: changed(untrack(now6).filters, {
                    ...untrack(f),
                    values
                  }) })
                }
              }) : (() => {
                var _el$36 = _tmpl$1211();
                var _el$37 = _el$36.firstChild;
                var _el$38 = _el$37.nextSibling;
                var _el$39 = _el$38.firstChild;
                insert(_el$37, () => {
                  return f().name;
                });
                _el$38.addEventListener("click", () => a.set({
                  asks: true,
                  at: keyOf(f().table, f().as)
                }));
                insert(_el$39, () => {
                  return words(f());
                });
                insert(_el$38, createComponent(FileIcon, { name: "fold" }), null);
                effect2(() => `${f().name}: ${words(f())}`, (_v$, _$p) => {
                  _v$ !== _$p && setAttribute(_el$38, "aria-label", _v$);
                });
                return _el$36;
              })();
            })
          }), _el$34);
          insert(_el$32, (() => {
            var _c$7 = memo(() => {
              return !!holds2()?.forms.length;
            });
            return () => {
              return _c$7() ? (() => {
                var _el$40 = _tmpl$1310();
                var _el$41 = _el$40.firstChild;
                var _el$42 = _el$41.nextSibling;
                _el$40.addEventListener("click", () => a.set({ asks: true }));
                insert(_el$40, createComponent(FileIcon, { name: "funnel" }), _el$41);
                insert(_el$40, (() => {
                  var _c$8 = memo(() => {
                    return !!hidden2();
                  });
                  return () => {
                    return _c$8() ? (() => {
                      var _el$43 = _tmpl$148();
                      var _el$44 = _el$43.firstChild;
                      insert(_el$43, hidden2, _el$44);
                      return _el$43;
                    })() : void 0;
                  };
                })(), _el$42);
                effect2(() => `Filters and the query${hidden2() ? `, ${hidden2()} more` : ""}`, (_v$, _$p) => {
                  _v$ !== _$p && setAttribute(_el$40, "aria-label", _v$);
                });
                return _el$40;
              })() : void 0;
            };
          })(), _el$35);
          effect2(() => !!Boolean(holds2()?.forms.length), (_v$, _$p) => {
            _v$ !== _$p && _el$32.classList.toggle("many", _v$);
          });
          return _el$32;
        })() : void 0;
      };
    })(), _el$19);
    ref(() => {
      return (el) => {
        area2 = el;
      };
    }, _el$19);
    insert(_el$19, createComponent(Show, {
      get when() {
        return holds2()?.missing;
      },
      children: (name) => (() => {
        var _el$45 = _tmpl$157();
        var _el$46 = _el$45.firstChild;
        var _el$47 = _el$46.firstChild;
        insert(_el$46, name, _el$47);
        return _el$45;
      })()
    }), _el$20);
    insert(_el$19, createComponent(Show, {
      get when() {
        return memo(() => {
          return !holds2()?.missing;
        })() && holds2()?.open.length;
      },
      children: (n3) => (() => {
        var _el$48 = _tmpl$166();
        var _el$49 = _el$48.firstChild;
        var _el$50 = _el$49.firstChild;
        var _el$51 = _el$50.nextSibling;
        insert(_el$49, n3, _el$50);
        insert(_el$49, () => {
          return n3() === 1 ? "question" : "questions";
        }, _el$51);
        insert(_el$48, createComponent(For, {
          get each() {
            return holds2()?.open;
          },
          children: (q) => (() => {
            var _el$52 = _tmpl$718();
            insert(_el$52, q);
            return _el$52;
          })()
        }), null);
        return _el$48;
      })()
    }), _el$21);
    insert(_el$19, (() => {
      var _c$3 = memo(() => {
        return !!(empty2() && now6().late);
      });
      return () => {
        return _c$3() ? createComponent(Far, {
          of: a,
          large: true
        }) : void 0;
      };
    })(), _el$22);
    insert(_el$19, createComponent(Show, {
      get when() {
        return memo(() => {
          return !!(empty2() && !now6().busy && !asking2());
        })() ? now6().why : empty2() && !now6().busy && !asking2();
      },
      children: (why3) => (() => {
        var _el$53 = _tmpl$176();
        var _el$54 = _el$53.firstChild;
        insert(_el$54, why3);
        return _el$53;
      })()
    }), _el$23);
    insert(_el$19, (() => {
      var _c$4 = memo(() => {
        return !!asking2();
      });
      return () => {
        return _c$4() ? createComponent(QueryPage, { of: a }) : void 0;
      };
    })(), _el$24);
    insert(_el$19, createComponent(Show, {
      get when() {
        return now6().script;
      },
      keyed: true,
      children: (its3) => createComponent(RunScript, {
        of: a,
        its: its3
      })
    }), _el$25);
    insert(_el$19, (() => {
      var _c$5 = memo(() => {
        return !!(!empty2() && !asking2() && !now6().script);
      });
      return () => {
        return _c$5() ? (() => {
          var _el$55 = _tmpl$186();
          insert(_el$55, createComponent(For, {
            get each() {
              return page5()?.rows;
            },
            children: (row) => (() => {
              var _el$56 = _tmpl$196();
              insert(_el$56, createComponent(For, {
                each: row,
                children: (name) => createComponent(One, {
                  of: a,
                  name,
                  get several() {
                    return Object.keys(holds2()?.charts ?? {}).length > 1;
                  }
                })
              }));
              return _el$56;
            })()
          }));
          effect2(() => !!old2(), (_v$, _$p) => {
            _v$ !== _$p && _el$55.classList.toggle("old", _v$);
          });
          return _el$55;
        })() : void 0;
      };
    })(), _el$26);
    insert(_el$19, createComponent(Show, {
      get when() {
        return lists().find((l) => l.id === told3());
      },
      children: (l) => (() => {
        var _el$57 = _tmpl$206();
        insert(_el$57, createComponent(For, {
          get each() {
            return l().lines;
          },
          children: (line) => (() => {
            var _el$58 = _tmpl$718();
            insert(_el$58, line);
            return _el$58;
          })()
        }));
        effect2(() => l().says, (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$57, "aria-label", _v$);
        });
        return _el$57;
      })()
    }), _el$27);
    insert(_el$29, () => {
      return footOf(now6());
    });
    insert(_el$28, (() => {
      var _c$6 = memo(() => {
        return pages().length > 1;
      });
      return () => {
        return _c$6() ? (() => {
          var _el$59 = _tmpl$2113();
          var _el$60 = _el$59.firstChild;
          var _el$61 = _el$60.firstChild;
          var _el$62 = _el$61.nextSibling;
          var _el$63 = _el$62.nextSibling;
          var _el$64 = _el$60.nextSibling;
          insert(_el$59, createComponent(Turn2, {
            by: -1,
            name: "Previous page",
            icon: "prev"
          }), _el$60);
          insert(_el$60, (() => {
            var _c$9 = memo(() => {
              return holds2()?.pages.length !== 1;
            });
            return () => {
              return _c$9() ? (() => {
                var _el$65 = _tmpl$2212();
                var _el$66 = _el$65.firstChild;
                insert(_el$65, () => {
                  return page5()?.title;
                }, _el$66);
                return _el$65;
              })() : void 0;
            };
          })(), _el$61);
          insert(_el$60, () => {
            return at6() + 1;
          }, _el$62);
          insert(_el$60, () => {
            return pages().length;
          }, _el$63);
          insert(_el$59, createComponent(Turn2, {
            by: 1,
            name: "Next page",
            icon: "next"
          }), _el$64);
          return _el$59;
        })() : void 0;
      };
    })(), _el$30);
    insert(_el$28, createComponent(For, {
      get each() {
        return lists();
      },
      keyed: (l) => l.id,
      children: (l) => (() => {
        var _el$67 = _tmpl$2310();
        var _el$68 = _el$67.firstChild;
        _el$67.addEventListener("click", () => {
          setTold((was) => was === l().id ? "" : l().id);
          flush();
        });
        insert(_el$67, createComponent(FileIcon, { name: "text" }), _el$68);
        insert(_el$68, () => {
          return l().says;
        });
        effect2(() => told3() === l().id ? "true" : "false", (_v$, _$p) => {
          _v$ !== _$p && setAttribute(_el$67, "aria-pressed", _v$);
        });
        return _el$67;
      })()
    }), _el$31);
    return _el$18;
  }

  // src/app/main.tsx
  var main_exports = {};

  // src/app/keys.ts
  var MAC4 = navigator.platform.startsWith("Mac");
  var page4 = document.body.classList;
  var at5 = (sel) => document.querySelector(sel);
  var inside3 = (el) => Boolean(el?.contains(document.activeElement));
  var toBox = () => at5("#input")?.focus();
  var chat = (what) => tell({ type: "chats_act", act: what, id: "" });
  var COLUMN = "#fileView, .worker-view, .ov";
  function tree(what) {
    if (treeMode() === what && inside3(at5("#left"))) {
      act(what);
      toBox();
      return;
    }
    if (treeMode() !== what) act(what);
    tell({ type: "left_open" });
    focusTree();
  }
  function part4() {
    const column3 = page4.contains("side-open") ? [...document.querySelectorAll(COLUMN)].find((el) => el.offsetWidth && (el.id === "fileView" || !page4.contains("fv-open"))) : void 0;
    const stops = [
      [inside3(at5("#left")), focusLeft],
      [inside3(at5("#log")) || inside3(at5(".composer-wrap")), toBox],
      ...column3 && !(terminalOn() && !columnUsed()) ? [[inside3(column3) && !inTerminal(), () => {
        if (column3.id === "fileView") focusFile();
        else column3.querySelector("button, [tabindex]")?.focus();
      }]] : [],
      ...terminalOn() ? [[inTerminal(), focusTerminal]] : [],
      ...at5("#notices .dn-news") ? [[inside3(at5("#notices")), () => at5("#notices .dn-news")?.focus()]] : []
    ];
    if (!at5("#left")?.offsetWidth) stops.shift();
    stops[(stops.findIndex(([here2]) => here2) + 1) % stops.length]?.[1]();
  }
  var DOES = {
    find: () => post({ type: "open_file_pick" }),
    files: () => tree("files"),
    changes: () => tree("changes"),
    settings: () => act("settings"),
    new: () => act("new"),
    box: toBox,
    mode: () => chat("mode"),
    models: () => tell({ type: "open_settings", key: "model" }),
    stop: () => chat("stop"),
    last: () => chat("last"),
    next: () => chat("next"),
    close: () => {
      if (page4.contains("set-open")) chat("open");
      else closeTab();
    },
    part: part4,
    "tab-last": () => nextTab(-1),
    "tab-next": () => nextTab(1),
    "tab-used": tabBefore,
    "tab-back": tabBack,
    column: turnColumn,
    terminal: turnTerminal
  };
  function mountKeys() {
    window.addEventListener("keydown", (e) => {
      const what = e.isComposing ? "" : actOf(e, document.activeElement?.id === "input", MAC4);
      if (!what || inTerminal() && what !== "terminal" && what !== "part") return;
      e.preventDefault();
      e.stopImmediatePropagation();
      if (!e.repeat && newsKey(what)) return;
      if (at5("#dialogs .dl-over, .l-trust") || e.repeat && what !== "last" && what !== "next") return;
      closePopup();
      if (page4.contains("set-open") && !["settings", "find", "stop", "close"].includes(what)) {
        if (what === "part") return;
        chat("open");
      }
      if (/^tab-\d$/.test(what)) tabAt(Number(what.slice(4)) - 1);
      else DOES[what]?.();
    }, true);
  }

  // src/app/menuData.ts
  var isRec = (x) => typeof x === "object" && x !== null;
  var recs = (x) => Array.isArray(x) ? x.filter(isRec) : [];
  var str3 = (x) => typeof x === "string" ? x : "";
  var strs = (x) => Array.isArray(x) ? x.filter((v) => typeof v === "string") : [];
  var base2 = (path) => path.replace(/[\\/]+$/, "").split(/[\\/]/).pop() || path;

  // src/app/menus.ts
  var ENGINE = "llama.cpp";
  var PICTURES = "image/png,image/jpeg,image/webp,image/gif";
  var MOST10 = 24 * 1024 * 1024;
  var root4 = "";
  var [past, setPast] = createSignal2([]);
  var [rules, setRules] = createSignal2([]);
  var [pinned, setPinned] = createSignal2([]);
  var [hidden, setHidden] = createSignal2([]);
  var editing2 = false;
  var n2 = (count3, what) => `${count3} ${what}${count3 === 1 ? "" : "s"}`;
  var one2 = async (o) => (await pick2(o))?.[0] ?? "";
  var waits3 = /* @__PURE__ */ new Map();
  function next(type3) {
    const all3 = waits3.get(type3) ?? [];
    if (!waits3.has(type3)) {
      waits3.set(type3, all3);
      hear(type3, () => {
        for (const go2 of all3.splice(0)) go2();
      });
    }
    return new Promise((go2) => {
      all3.push(go2);
    });
  }
  function stays() {
    const on2 = document.body.classList.contains("busy");
    if (on2) tell({ type: "note", id: "stays" + Date.now(), text: "A worker is running: stop it first." });
    return on2;
  }
  async function mainMenu() {
    const what = await one2({ title: "mentat", hint: "Type to find", items: [
      { value: "starters", icon: "starts", label: "Starters…", about: "add, pin, hide" },
      { value: "rollback", icon: "reset", label: "Rollback", about: "last turn" },
      { value: "undo", icon: "undo", label: "Undo last edit", about: "files as before" },
      { value: "stats", icon: "stats", label: "Stats for nerds", about: "speed, VRAM" },
      { value: "log", icon: "log", label: "Worker log", about: "last run" },
      { value: "engine", icon: "engine", label: ENGINE + "…", about: "GPU, models" }
    ] });
    if (what === "starters") tell({ type: "starters_menu_request" });
    else if (what === "rollback" || what === "undo" || what === "stats") post({ type: what });
    else if (what === "log") post({ type: "open_worker_log" });
    else if (what === "engine") void engineMenu();
  }
  async function engineMenu() {
    const act2 = await one2({ title: ENGINE, items: [
      { value: "unload", icon: "eject", label: "Free the GPU", about: "until your next message" },
      { value: "remove", icon: "trash", label: "Remove model…", about: "free disk" },
      { value: "start", icon: "play", label: "Start " + ENGINE },
      { value: "stop", icon: "stop", label: "Stop " + ENGINE }
    ] });
    if (act2 === "remove") void removeModel();
    else if (act2) post({ type: "engine", act: act2 });
  }
  async function removeModel() {
    const { models, why: why3 } = await ask({ type: "engine_models" });
    if (why3) {
      notice({ level: "error", text: why3 });
      return;
    }
    const items2 = recs(models).map((m) => ({ value: str3(m.name), icon: "models", label: str3(m.name), about: str3(m.size) }));
    const name = await one2({ title: "Remove a model", hint: "The one to delete from this computer", items: items2, empty: "No local models installed." });
    if (name && await confirm(`Delete local model ${name}?`, "Delete", "trash")) post({ type: "engine", act: "remove", name });
  }
  async function history(ticking = false) {
    if (!ticking) post({ type: "list_sessions" });
    const drop4 = (ids3) => {
      post({ type: "delete_sessions", ids: ids3 });
      setPast((all3) => all3.filter((c) => !ids3.includes(str3(c.id))));
      notice({ notice: "chats", text: `Deleted ${n2(ids3.length, "chat")}` });
    };
    const items2 = () => past().map((c) => {
      const id = str3(c.id), turns = Number(c.turns) || 1, ts = Number(c.ts);
      return {
        value: id,
        whole: true,
        label: str3(c.title) || "Untitled chat",
        about: n2(turns, "turn") + (ts ? " · " + new Date(ts * 1e3).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : ""),
        ...ticking ? {} : { buttons: [{ icon: "trash", tip: "Delete chat", danger: true, press: () => drop4([id]) }] }
      };
    });
    const tools = ticking ? [{ icon: "back", tip: "Back to the list", press: () => history() }] : [{ icon: "ticks", tip: "Select chats", press: () => {
      if (past().length) void history(true);
    } }, { icon: "trash", tip: "Delete all chats", danger: true, press: clearHistory }];
    const got2 = await pick2({ title: "Search chats", hint: ticking ? "Tick the chats to delete" : "Find a chat to go on with", items: items2, tools, empty: "No past chats in this project yet.", ...ticking ? { many: "Delete", danger: true } : {} });
    if (!got2) return;
    if (ticking) drop4(got2);
    else if (!stays()) {
      tell({ type: "close_settings" });
      post({ type: "load_session", id: got2[0] });
    }
  }
  async function clearHistory() {
    if (!past().length || !await confirm(`Delete all ${n2(past().length, "past chat")}?`, "Delete", "trash")) return;
    post({ type: "clear_history" });
    notice({ notice: "chats", text: "Chat history cleared" });
  }
  async function approved() {
    const answer = next("rules");
    post({ type: "list_rules" });
    await answer;
    const where2 = { chat: "this chat", project: "this project", global: "all projects (older)" };
    const items2 = () => rules().map((r) => {
      const rule = str3(r.rule), scope = str3(r.scope), host = str3(r.host), start2 = r.kind === "prefix";
      return {
        value: `${scope} ${host} ${str3(r.kind)} ${rule}`,
        icon: start2 ? "key" : "terminal",
        label: start2 ? rule + " …" : (rule.split("\n")[0] ?? "").slice(0, 90),
        about: `${start2 ? "any command starting with this" : "this exact command"}${host && ` · on ${host}`} · ${where2[scope] ?? scope}`,
        buttons: [{ icon: "trash", tip: "Remove approval", danger: true, press: () => {
          post({ type: "revoke_rule", scope: r.scope, kind: r.kind, rule: r.rule, ...host ? { host } : {} });
          setRules((all3) => all3.filter((x) => x !== r));
        } }]
      };
    });
    await pick2({ title: "Approved commands", hint: "Find a command", items: items2, stay: true, empty: 'None yet. Press "Always" or "Session" on a command card.' });
  }
  async function agentRules() {
    const what = await one2({ title: "Rules mentat follows in every chat", items: [
      { value: "open_rules", icon: "edit", label: "Edit rules", about: "opens your rules file" },
      { value: "reset_rules", icon: "reset", label: "Reset to defaults", about: "back to the built-in list" }
    ] });
    if (what === "reset_rules" && !await confirm("Replace your rules file with the built-in list?", "Reset", "reset")) return;
    if (what) post({ type: what });
  }
  var editFile = (path) => {
    editing2 = true;
    post({ type: "editor_open", path });
  };
  async function startersMenu(all3) {
    const files3 = new Map(all3.map((c) => [str3(c.id), str3(c.file)]));
    const items2 = () => [{ value: "", icon: "add", label: "Add starter", about: "new prompt file" }, ...all3.map((c) => {
      const id = str3(c.id), file = str3(c.file), pin2 = c.pin === true || pinned().includes(id), off3 = hidden().includes(id);
      const set2 = (what, on2) => async () => {
        if (what === "pinned" && !on2 && c.pin === true) {
          notice({ text: `"${str3(c.label)}" is pinned in its file (pin: true).` });
          return;
        }
        const answer = next("starters");
        post({ type: "starter_set", starter: id, [what]: on2 });
        await answer;
      };
      return { value: id, icon: pin2 ? "pinned" : "spark", label: str3(c.label), about: `/${id} · ${str3(c.source) || "default"}${off3 ? " · hidden" : ""}${c.hint ? " · " + str3(c.hint) : ""}`, buttons: [
        { icon: pin2 ? "pinned" : "pin", tip: pin2 ? "Unpin" : "Pin", press: set2("pinned", !pin2) },
        { icon: off3 ? "hidden" : "eye", tip: off3 ? "Show" : "Hide", press: set2("hidden", !off3) },
        ...file ? [{ icon: "edit", tip: "Edit file", press: () => editFile(file) }] : []
      ] };
    })];
    const got2 = await pick2({ title: "Starters", hint: "Pin, hide or edit · 8 show, pinned first", items: items2 });
    if (got2?.[0] === "") void addStarter();
    else if (got2) {
      const file = files3.get(got2[0] ?? "");
      if (file) editFile(file);
    }
  }
  async function addStarter() {
    const where2 = await one2({ title: "Add starter", hint: "Where should it live?", items: [
      { value: "project", icon: "project", label: "This project", about: ".mentat/starters" },
      { value: "all", icon: "home", label: "All projects", about: "~/.mentat/starters" }
    ] });
    if (!where2) return;
    const name = await askText({ title: "Name the starter", hint: "e.g. Deploy check", yes: "Add", check: (v) => !v ? "Name it" : v.split(/\s+/).length > 2 ? "2 words at most" : "" });
    if (!name) return;
    editing2 = true;
    post({ type: "starter_add", where: where2, name });
  }
  async function files2() {
    const got2 = await ask({ type: "files" });
    if (got2.why) {
      notice({ level: "error", text: got2.why });
      return null;
    }
    const items2 = strs(got2.paths).map((path) => ({ value: path, icon: "file", label: base2(path), about: path.slice(0, -base2(path).length).replace(/\/$/, "") }));
    return { items: items2.sort((a, b) => a.value < b.value ? -1 : 1), more: got2.more === true };
  }
  var first4 = (more2) => more2 ? " · the first 5,000" : "";
  async function pickFile() {
    const got2 = await files2();
    if (!got2) return;
    const path = await one2({ title: "Attach a file", hint: "Find a file" + first4(got2.more), items: got2.items, empty: "No files in this project yet." });
    if (path) tell({ type: "insert_input", text: `In ${path}: ` });
  }
  async function viewFile() {
    const got2 = await files2();
    if (!got2) return;
    const changed2 = new Set(recs((await ask({ type: "changes" })).files).map((c) => str3(c.path)));
    const items2 = [...got2.items.filter((i) => changed2.has(i.value)), ...got2.items.filter((i) => !changed2.has(i.value))];
    const path = await one2({ title: "Open a file", hint: "Find a file" + first4(got2.more), items: items2, empty: "No files in this project yet." });
    if (path) post({ type: "open_file", path });
  }
  var input = Object.assign(document.createElement("input"), { type: "file", multiple: true, accept: PICTURES });
  function pickImage() {
    input.value = "";
    input.click();
  }
  input.onchange = async () => {
    for (const file of input.files ?? []) {
      if (!PICTURES.split(",").includes(file.type)) {
        notice({ level: "warn", text: `${file.name} isn't a PNG, JPG, WebP or GIF picture.` });
        continue;
      }
      if (file.size > MOST10) {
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
  async function folderFor(title2, yes, go2, from4 = "") {
    const path = await pickFolder({ title: title2, yes, ...from4 ? { from: from4 } : {} });
    if (path) go2(path);
  }
  async function pin() {
    const got2 = await files2(), send = (path2) => post({ type: "context", op: "pin", path: path2 });
    if (!got2) return;
    const path = (await pick2({ title: "Pin for mentat", hint: "Find a file" + first4(got2.more), items: [{ value: "", icon: "folder", label: "Choose a folder…", about: "one of this project" }, ...got2.items] }))?.[0];
    if (path) send(path);
    else if (path === "") void folderFor("Pin a folder of this project", "Pin", send, root4);
  }
  async function trustEnv() {
    const what = await one2({ title: ".env and direnv values in this project", items: [
      { value: "mask", icon: "hidden", label: "Mask values", about: "the model sees KEY=•••• (default)" },
      { value: "show", icon: "eye", label: "Trust this project", about: "the model sees the real values" }
    ] });
    if (what) post({ type: "trust_env", on: what === "show" });
  }
  async function profile() {
    const name = await one2({ title: "Choose mentat's specialist profile", items: [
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
    mountLook();
    local("task", (m) => {
      if (!m.queued) runs2();
      return false;
    });
    window.addEventListener("DOMContentLoaded", menuButton);
    hear("ready", (m) => {
      root4 = str3(m.root) || root4;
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
    window.addEventListener("focus", () => {
      if (editing2) post({ type: "get_starters" });
      editing2 = false;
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
    local("open_file_pick", () => {
      void viewFile();
    });
    local("pick_file", () => {
      void pickFile();
    });
    local("pick_image", pickImage);
    local("context", (m) => {
      if (m.op === "pin_pick") void pin();
      else return false;
    });
    local("settings", (m) => {
      const go2 = isRec(m.msg) && m.msg.type === "action" ? ACTIONS[str3(m.msg.action)] : void 0;
      if (!go2) return false;
      go2();
    });
    local("hide_starter", () => {
      notice({ text: "Starter hidden. It's under Starters in mentat's menu." });
      return false;
    });
    const preview = (m) => {
      const url = URL.parse(str3(m.url));
      if (url && /^https?:$/.test(url.protocol) && ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname)) notice({ notice: "preview", text: `Preview at ${url.host}`, act: { label: "Open", press: () => {
        window.mentatLink?.(url.href);
      } } });
    };
    hear("open_preview", preview);
    hear("restored", (m) => {
      const last3 = recs(m.run).findLast((e) => e.type === "open_preview");
      if (last3) preview(last3);
    });
    local("run_in_terminal", (m) => {
      void copy(str3(m.command));
    });
    local("host_terminal", (m) => {
      if (HOST.test(str3(m.alias))) void copy("ssh " + str3(m.alias));
    });
  }

  // src/app/starting.ts
  function mountStarting() {
    const line = document.createElement("span"), body3 = document.body.classList;
    line.id = "starting";
    line.role = "status";
    hear("starting", (m) => {
      if (typeof m.text !== "string") return;
      line.textContent = m.text;
      document.querySelector(".model-line")?.append(line);
      body3.add("starting");
    });
    const end2 = () => {
      line.remove();
      body3.remove("starting");
    };
    hear("ready", end2);
    hear("error", end2);
    for (const type3 of ["info", "cancelled"]) hear(type3, (m) => {
      if (m.gone) end2();
    });
  }

  // src/app/main.tsx
  for (const mount of [
    mountKeys,
    mountDialogs,
    mountFiles,
    mountEditor,
    mountTerminal,
    mountMenus,
    mountLeft,
    mountNews,
    mountDrop,
    mountStarting
  ]) mount();

  // src/app/app.js
  window.mentatApp = { Analysis: Analysis_exports, Builder: Builder_exports, ChartTab: ChartTab_exports, Copying: Copying_exports, DataTable: DataTable_exports, Dialogs: Dialogs_exports, Drop: Drop_exports, Editor: Editor_exports, FileText: FileText_exports, Files: Files_exports, Film: Film_exports, Filters: Filters_exports, FitSwitch: FitSwitch_exports, GhBox: GhBox_exports, Left: Left_exports, ListBox: ListBox_exports, Many: Many_exports, News: News_exports, Plot: Plot_exports, QueryPage: QueryPage_exports, RunPage: RunPage_exports, RunScript: RunScript_exports, Tabs: Tabs_exports, Terminal: Terminal_exports, Tree: Tree_exports, Versions: Versions_exports, YesNo: YesNo_exports, dialogBoxes: dialogBoxes_exports, dialogIcons: dialogIcons_exports, dialogList: dialogList_exports, dialogNotices: dialogNotices_exports, fileicons: fileicons_exports, filetypes: filetypes_exports, leftProjects: leftProjects_exports, main: main_exports };
})();
/*! The file icons come from Seti UI (https://github.com/jesseweed/seti-ui), the ones VS Code shows. MIT License.
Copyright (c) 2014 Jesse Weed

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the
"Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish,
distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to
the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR
ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE
SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE. */
