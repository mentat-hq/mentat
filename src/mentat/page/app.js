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
        const n2 = e.X(C2);
        const o2 = typeof n2 === "object" && n2 !== null;
        const E2 = e.T?.Ee !== t2;
        if (false) ;
        C2 = E2 || !o2 ? n2 : handleAsync(e, n2);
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
      G !== null && e._parent?.l & CONFIG_HELD || !isSame(e, E2, C2);
      if (n && r2 && // A stale lane reader that computed what it last applied owes no run.
      !(e.R & REACTIVE_SCREEN_READ && !e.Ae && Object.is(e.ge, C2)) && // A re-staging pass owes no run: the commit replays the effect (#3802).
      o2) {
        e.Ae = !e.T?.U;
        if (!t) globalQueue.enqueue(n, e, G);
      }
      if (laneOutcomeHook && !t && G === null && e.l & CONFIG_GUESS && laneOutcomeHook(e, C2, F, R)) ;
      else if (F) ;
      else if (r2) {
        if (G !== null) {
          if (n && e.ue === NOT_PENDING) e.le = C2;
          else e.ue = C2;
          if (t && !n) e.m |= STATUS_UNINITIALIZED;
        } else if (t ? !(s2 !== null && (D || creatorPass(A)?.R & REACTIVE_JOINED)) : n && e.ue === NOT_PENDING) {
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
    if (keepReadersHook && E !== NOT_PENDING && Object.is(C2, E)) keepReadersHook(e);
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
  var IS_DEV = false;
  var sharedConfig = {
    hydrating: false,
    registry: void 0,
    done: false
  };
  var _createMemo;
  var createMemo2 = (...args) => {
    return (_createMemo || createMemo)(...args);
  };
  var createSignal2 = createSignal;
  var createRoot2 = createRoot;
  var createRenderEffect2 = createRenderEffect;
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
        const child = props.children;
        const fn = typeof child === "function" && child.length > 0;
        return fn ? keyed ? untrack(() => child(c), IS_DEV) : untrack(() => child(() => {
          verdict && shown2 === run || condition() || narrowedError("Show");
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
      const key2 = prevKeys[i];
      if (!key2 || key2 === "undefined" || hasOwn.call(value, key2)) continue;
      node.classList.remove(key2);
    }
    for (i = 0, len = classKeys.length; i < len; i++) {
      const key2 = classKeys[i], classValue = !!value[key2];
      if (!key2 || key2 === "undefined" || applied[key2] === classValue || !classValue) continue;
      node.classList.add(key2);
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
        const again2 = ran;
        ran = true;
        if (typeof value !== "function") return value;
        const innerOptions = again2 && !(options && options.schedule) ? {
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
      const result = {}, keys = Object.keys(classList);
      for (let i = 0, len = keys.length; i < len; i++) {
        const key2 = keys[i];
        if (!classList[key2]) continue;
        const classNames = key2.trim().split(/\s+/);
        for (let j = 0, nameLen = classNames.length; j < nameLen; j++) classNames[j] && (result[classNames[j]] = true);
      }
      return result;
    }
    return classList;
  }
  function flattenClassList(list2, result) {
    for (let i = 0, len = list2.length; i < len; i++) {
      const item = list2[i];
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
    const items = [].concat(value ?? []);
    let kept;
    current.forEach((n, k) => {
      const at2 = items.indexOf(current[k - 1]) + 1;
      if (items.includes(n)) n._$u = 0;
      else if (n._$u && n.data != "" + items[at2]) {
        items.splice(at2, 0, n);
        kept = items;
      }
    });
    return kept || value;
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
            const last = prev._$d;
            if (last !== item && (last !== void 0 || prev.data !== "" + item)) prev.data = prev._$d = item;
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

  // src/app/fileicons.tsx
  var fileicons_exports = {};
  __export(fileicons_exports, {
    FileIcon: () => FileIcon
  });
  var _tmpl$ = /* @__PURE__ */ template(`<svg viewBox="0 0 16 16"fill=none stroke=currentColor stroke-width=1.4 stroke-linecap=round stroke-linejoin=round aria-hidden=true><path>`);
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
    var _el$ = _tmpl$();
    var _el$2 = _el$.firstChild;
    effect2(() => ICON[p.name], (_v$, _$p) => {
      _v$ !== _$p && setAttribute(_el$2, "d", _v$);
    });
    return _el$;
  })();

  // src/app/FileList.tsx
  var _tmpl$2 = /* @__PURE__ */ template(`<span class=fv-stats><span class=stat-add></span><span class=stat-del>`);
  var _tmpl$22 = /* @__PURE__ */ template(`<input class=fv-filter type=text spellcheck=false autocomplete=off role=combobox aria-expanded=true aria-controls=fvList aria-label="Find a changed file">`);
  var _tmpl$3 = /* @__PURE__ */ template(`<div class=fv-list><div id=fvList role=listbox aria-label="Changed files"></div><!><!>`);
  var _tmpl$4 = /* @__PURE__ */ template(`<div class=fv-row role=option><span role=img></span><span class=fv-name></span><span class=fv-dir>`);
  var _tmpl$5 = /* @__PURE__ */ template(`<div class=fv-more> more: type to find`);
  var _tmpl$6 = /* @__PURE__ */ template(`<p class=fv-none>`);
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
  var ROW = 30;
  var nameOf = (path) => path.split(/[\\/]/).pop() || path;
  var folderOf = (path) => path.split(/[\\/]/).slice(0, -1).join("/") || (path.startsWith("/") ? "/" : "");
  var Stats = (p) => (() => {
    var _el$ = _tmpl$2();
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
  var [high, setHigh] = createSignal2(0);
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
  var shown = (files) => {
    const words = query().toLowerCase().split(/\s+/).filter(Boolean);
    return words.length ? files.filter((f) => words.every((w) => f.path.toLowerCase().includes(w))) : files;
  };
  function keepPick(was, is) {
    const path = shown(was)[picked()]?.path, i = shown(is).findIndex((f) => f.path === path);
    if (i >= 0) setPicked(i);
  }
  var FileFind = (p) => {
    function key2(e) {
      const all2 = shown(p.files), last = all2.length - 1, page2 = Math.max(1, Math.floor(high() / ROW) - 1);
      const to = {
        ArrowDown: picked() + 1,
        ArrowUp: picked() - 1,
        PageDown: picked() + page2,
        PageUp: picked() - page2
      };
      if (e.key in to && !e.altKey) {
        e.preventDefault();
        setPicked(Math.max(0, Math.min(last, to[e.key] ?? 0)));
      } else if (e.key === "Enter" && !e.isComposing) {
        const f = all2[Math.min(picked(), last)];
        if (f) {
          e.preventDefault();
          p.onOpen(f.path);
        }
      }
    }
    var _el$4 = _tmpl$22();
    _el$4.addEventListener("keydown", key2);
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
    let box2;
    const all2 = createMemo2(() => shown(p.files)), at2 = () => Math.min(picked(), all2().length - 1);
    const fit = () => {
      const n = Math.floor(high() / ROW);
      return all2().length > n ? Math.max(1, n - 1) : n;
    };
    const from2 = createMemo2(() => Math.max(0, Math.min(at2() - Math.floor(fit() / 2), all2().length - fit())));
    const more = () => all2().length - fit();
    onSettled(() => {
      if (!box2) return;
      const el = box2, size = new ResizeObserver(() => {
        setHigh(el.clientHeight);
      });
      size.observe(el);
      return () => size.disconnect();
    });
    var _el$5 = _tmpl$3();
    var _el$6 = _el$5.firstChild;
    var _el$7 = _el$6.nextSibling;
    var _el$8 = _el$7.nextSibling;
    ref(() => {
      return (el) => {
        box2 = el;
      };
    }, _el$5);
    insert(_el$6, createComponent(For, {
      get each() {
        return all2().slice(from2(), from2() + fit());
      },
      keyed: (f) => f.path,
      children: (f, i) => (() => {
        var _el$9 = _tmpl$4();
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
            e: "fv-" + (from2() + i()),
            t: from2() + i() === at2() ? "true" : "false",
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
        return more() > 0;
      });
      return () => {
        return _c$3() ? (() => {
          var _el$13 = _tmpl$5();
          var _el$14 = _el$13.firstChild;
          insert(_el$13, more, _el$14);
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
          var _el$15 = _tmpl$6();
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
    const groups = Object.entries({ c: p.c, o: p.o, k: p.k, s: p.s, w: words && WORD }).filter(([, r]) => r).map(([n, r]) => `(?<${n}>${r})`);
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
  function colour(line, open, by) {
    const pieces = [];
    const put = (t, look) => {
      const last = pieces.at(-1);
      if (!t) return;
      if (last && last[1] === look) last[0] += t;
      else pieces.push([t, look]);
    };
    let at2 = 0;
    const through = (opener, from2) => {
      const how = ENDS[opener];
      if (!how) return true;
      how.end.lastIndex = from2;
      const hit = how.end.exec(line), to = hit ? hit.index + hit[0].length : line.length;
      put(line.slice(at2, to), how.look);
      at2 = to;
      return hit !== null;
    };
    if (open && !through(open, 0)) return { pieces, open };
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
  function colours(lines, by, fresh2 = /* @__PURE__ */ new Set()) {
    if (!by) return (i) => [[lines[i] ?? "", ""]];
    const open = [""];
    const look = (i) => {
      const line = lines[i] ?? "", before2 = fresh2.has(i) ? "" : open[i] ?? "";
      const got = line.length > LONG ? { pieces: [[line, ""]], open: before2 } : colour(line, before2, by);
      open[i + 1] = got.open;
      return got.pieces;
    };
    return (i) => {
      for (let k = open.length - 1; k < i; k++) look(k);
      return look(i);
    };
  }
  function over(pieces, spans, look) {
    if (!spans.length) return pieces;
    const out = [];
    let at2 = 0, k = 0;
    for (const [text, was] of pieces) {
      for (let from2 = 0; from2 < text.length; ) {
        while (k < spans.length && (spans[k]?.[1] ?? 0) <= at2 + from2) k++;
        const [a, b] = spans[k] ?? [Infinity, Infinity], inside = a <= at2 + from2, to = Math.min(text.length, (inside ? b : a) - at2);
        out.push([text.slice(from2, to), inside ? (was + " " + look).trim() : was]);
        from2 = to;
      }
      at2 += text.length;
    }
    return out;
  }

  // src/app/filesheet.ts
  var columns = (s) => /[\t\u1100-\uffff]/.test(s) ? [...s].reduce((n, c) => n + (c === "	" ? 4 : c >= "ᄀ" ? 2 : 1), 0) : s.length;
  var widest = (all2) => all2.reduce((n, l) => l.length * 4 <= n ? n : Math.max(n, columns(l)), 0);
  function fileSheet(text, path) {
    const texts = text.split(/\r?\n/);
    if (texts.at(-1) === "") texts.pop();
    const look = colours(texts, langOf(path));
    return {
      diff: false,
      texts,
      wide: widest(texts),
      digits: Math.max(3, String(texts.length).length),
      line: (i) => ({ kind: "", old: 0, now: i + 1, text: texts[i] ?? "", pieces: look(i), words: [] }),
      row: (line) => Math.min(Math.max(line, 1), texts.length) - 1
    };
  }
  function diffSheet(rows, path) {
    const side = (not) => {
      const its = [], at2 = /* @__PURE__ */ new Map(), fresh2 = /* @__PURE__ */ new Set();
      for (const r of rows) if (r.kind === "gap") fresh2.add(its.length);
      else if (r.kind !== not) {
        at2.set(r, its.length);
        its.push(r.text);
      }
      return { at: at2, look: colours(its, langOf(path), fresh2) };
    };
    const old = side("add"), now = side("del"), last = rows.at(-1);
    const pieces = (r) => {
      if (r.kind === "gap") return [[r.text, "c"]];
      const its = r.kind === "del" ? old : now;
      return its.look(its.at.get(r) ?? 0);
    };
    const texts = rows.map((r) => r.text);
    return {
      diff: true,
      texts,
      wide: widest(texts),
      digits: Math.max(3, String(Math.max(last?.old ?? 0, last?.now ?? 0)).length),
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
    let top2 = 0, end = 0;
    while (top2 < a.length && top2 < b.length && a[top2] === b[top2]) top2++;
    if (i < top2) return i;
    while (end < a.length - top2 && end < b.length - top2 && a[a.length - 1 - end] === b[b.length - 1 - end]) end++;
    return a.length - i <= end ? i + b.length - a.length : Math.min(i, Math.max(0, b.length - 1));
  }

  // src/app/FileText.tsx
  var _tmpl$7 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$23 = /* @__PURE__ */ template(`<div><span class=fv-g><b></b><i class=fv-s></i></span><span class=fv-t>
`);
  var _tmpl$32 = /* @__PURE__ */ template(`<b>`);
  var _tmpl$42 = /* @__PURE__ */ template(`<i class=fv-m>`);
  var _tmpl$52 = /* @__PURE__ */ template(`<button tabindex=-1 data-tip="Show this change"aria-label="Show this change">`);
  var _tmpl$62 = /* @__PURE__ */ template(`<div class=fv-text tabindex=0 role=region><span class=fv-zeros aria-hidden=true></span><div class=fv-all><div class=fv-in>`);
  var _tmpl$72 = /* @__PURE__ */ template(`<div class=fv-find><input type=text spellcheck=false autocomplete=off placeholder=Find aria-label="Find in this file"><span data-tip="Enter: next, Shift+Enter: back"aria-live=polite>`);
  var ROW2 = 19;
  var MORE = 25;
  var STEP = 500;
  var HITS = 5e3;
  var KEEP = 3e3;
  var GAP = 26;
  var [top, setTop] = createSignal2(0);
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
  var topLine = (sheet) => sheet.line(Math.ceil((area?.scrollTop ?? 0) / ROW2)).now;
  var inView = (row) => {
    const y = row * ROW2 - (area?.scrollTop ?? 0);
    return y >= 0 && y + ROW2 <= (area?.clientHeight ?? 0);
  };
  var scrollTo = (y, x) => {
    if (!area) return;
    area.scrollTop = Math.max(0, y);
    if (x !== void 0) area.scrollLeft = x;
    setTop(area.scrollTop);
    setLeft(area.scrollLeft);
  };
  function startAt(row) {
    setQuery2(null);
    flush();
    scrollTo(row ? row * ROW2 - Math.round((area?.clientHeight ?? 0) / 3) : 0, 0);
    flush();
  }
  function stayAt(was, is) {
    const y = area?.scrollTop ?? 0, i = Math.floor(y / ROW2);
    scrollTo(y + (moved(was, is, i) - i) * ROW2);
    flush();
  }
  function openFind() {
    const chosen = String(getSelection() ?? "");
    setQuery2((q) => chosen && !chosen.includes("\n") ? chosen : q ?? "");
    flush();
    const input2 = area?.parentElement?.querySelector(".fv-find input");
    input2?.focus();
    input2?.select();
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
    children: ([text, look]) => look ? (() => {
      var _el$ = _tmpl$7();
      insert(_el$, text);
      effect2(() => readShallow(look), (_v$, _$p) => {
        className(_el$, _v$, _$p);
      });
      return _el$;
    })() : text
  });
  var Row = (p) => {
    const line = createMemo2(() => p.sheet.line(p.i));
    const from2 = createMemo2(() => line().text.length > LONG ? Math.max(0, Math.floor(left() / box().ch / STEP) - 1) * STEP : 0);
    const pieces = createMemo2(() => {
      const l = line(), a = from2(), b = a + Math.ceil(box().w / box().ch / STEP + 3) * STEP;
      const cut = (s) => a ? s.map(([x, y]) => [Math.max(0, x - a), y - a]).filter(([, y]) => y > 0) : [...s];
      const base = l.text.length > LONG ? [[l.text.slice(a, b), ""]] : l.pieces;
      return over(over(over(base, cut(l.words), "w"), cut(p.hits), "f"), p.now ? cut([p.now]) : [], "f-now");
    });
    const mark = () => p.marks.get(line().now);
    var _el$2 = _tmpl$23();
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
          var _el$8 = _tmpl$32();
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
            return _tmpl$42();
          },
          children: (m) => (() => {
            var _el$10 = _tmpl$52();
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
        o: from2() + "ch"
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
    const rows = createMemo2((last) => {
      const count = p.sheet.texts.length;
      let from2 = Math.max(0, Math.floor(top() / ROW2) - MORE), to = Math.min(count, Math.ceil((top() + box().h) / ROW2) + MORE);
      const chosen = getSelection();
      const held = last?.length && chosen && !chosen.isCollapsed && area?.contains(chosen.anchorNode) ? last : null;
      if (held && Math.max(to, (held.at(-1) ?? 0) + 1) - Math.min(from2, held[0] ?? 0) < KEEP) {
        from2 = Math.min(from2, held[0] ?? 0);
        to = Math.min(count, Math.max(to, (held.at(-1) ?? 0) + 1));
      }
      return Array.from({ length: Math.max(0, to - from2) }, (_, k) => from2 + k);
    });
    const hits = createMemo2(() => {
      const q = query2(), out = [];
      if (!q) return out;
      const find = new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "giu");
      p.sheet.texts.forEach((text, row) => {
        for (const m of text.matchAll(find)) {
          if (out.length >= HITS) return;
          out.push({
            row,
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
    const now = () => hits()[picked2()];
    function go2(to) {
      const n = hits().length;
      if (!n) return;
      setPicked2((to + n) % n);
      flush();
      const h = now();
      if (!h) return;
      const x = h.span[0] * box().ch, seen = x >= left() && x < left() + box().w - 160;
      scrollTo(inView(h.row) ? area?.scrollTop ?? 0 : h.row * ROW2 - Math.round(box().h / 3), seen ? void 0 : Math.max(0, x - box().w / 3));
    }
    function typed(q) {
      setQuery2(q);
      flush();
      const from2 = Math.floor(top() / ROW2), i = hits().findIndex((h) => h.row >= from2);
      go2(Math.max(0, i));
    }
    function key2(e) {
      all = (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a" || all && (e.ctrlKey || e.metaKey);
      if (!all || e.key.toLowerCase() !== "a" || !area) return;
      e.preventDefault();
      getSelection()?.selectAllChildren(area);
    }
    function copy(e) {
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
      var _el$11 = _tmpl$62();
      var _el$12 = _el$11.firstChild;
      var _el$13 = _el$12.nextSibling;
      var _el$14 = _el$13.firstChild;
      _el$11.addEventListener("pointerdown", () => {
        all = false;
      });
      _el$11.addEventListener("copy", copy);
      _el$11.addEventListener("keydown", key2);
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
              return now()?.row === i;
            })() ? now()?.span : void 0;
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
          o: p.sheet.texts.length * ROW2 + "px",
          i: `calc(${numbers() + p.sheet.wide}ch + ${GAP * 2 + 20}px)`,
          n: (rows()[0] ?? 0) * ROW2 + "px"
        };
      }, ({ e, t, a, o, i, n }, _p$) => {
        e !== _p$?.e && _el$11.classList.toggle("diff", e);
        t !== _p$?.t && setAttribute(_el$11, "aria-label", t);
        a !== _p$?.a && setStyleProperty(_el$11, "--digits", a);
        o !== _p$?.o && setStyleProperty(_el$13, "height", o);
        i !== _p$?.i && setStyleProperty(_el$13, "width", i);
        n !== _p$?.n && setStyleProperty(_el$14, "top", n);
      });
      return _el$11;
    })(), memo(() => {
      return memo(() => {
        return query2() !== null;
      })() ? (() => {
        var _el$15 = _tmpl$72();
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
    const rows = [], lines = diff.split(/\r?\n/);
    if (lines.at(-1) === "") lines.pop();
    let old = 1, now = 1;
    const plain = !lines.some((l) => l.startsWith("@@"));
    let inside = plain;
    let gone = [], come = [];
    const pair = () => {
      if (gone.length && come.length) pairUp(gone, come);
      gone = [];
      come = [];
    };
    for (const line of lines) {
      const hunk = /^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)/.exec(line);
      if (hunk) {
        pair();
        old = Number(hunk[1]) + (hunk[2] === "0" ? 1 : 0);
        now = Number(hunk[3]) + (hunk[4] === "0" ? 1 : 0);
        if (rows.length) rows.push({ kind: "gap", old: 0, now, text: hunk[5] ?? "", words: NONE });
        inside = true;
        continue;
      }
      if (!inside || line.startsWith("\\") || plain && !rows.length && /^(--- |\+\+\+ |diff |index )/.test(line)) continue;
      const text = line.slice(1);
      if (line[0] === "-") {
        if (come.length) pair();
        const r = { kind: "del", old: old++, now, text, words: NONE };
        gone.push(r);
        rows.push(r);
      } else if (line[0] === "+") {
        const r = { kind: "add", old, now: now++, text, words: NONE };
        come.push(r);
        rows.push(r);
      } else {
        pair();
        rows.push({ kind: "same", old: old++, now: now++, text, words: NONE });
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
          const got = compare2(g.text, come[k]?.text ?? "");
          if (got && got.share > (best?.share ?? 0)) {
            best = got;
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
  function compare2(old, now) {
    const a = split(old), b = split(now);
    let top2 = 0, end = 0;
    while (top2 < a.length && top2 < b.length && a[top2] === b[top2]) top2++;
    while (end < a.length - top2 && end < b.length - top2 && a[a.length - 1 - end] === b[b.length - 1 - end]) end++;
    const x = a.slice(top2, a.length - end), y = b.slice(top2, b.length - end);
    if (x.length > WORDS || y.length > WORDS) return null;
    const sameX = x.map(() => false), sameY = y.map(() => false);
    const best = Array.from({ length: x.length + 1 }, () => new Uint16Array(y.length + 1));
    const at2 = (i, j) => best[i]?.[j] ?? 0;
    for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--) {
      const row = best[i];
      if (row) row[j] = x[i] === y[j] ? at2(i + 1, j + 1) + 1 : Math.max(at2(i + 1, j), at2(i, j + 1));
    }
    for (let i = 0, j = 0; i < x.length && j < y.length; ) {
      if (x[i] === y[j]) {
        sameX[i++] = true;
        sameY[j++] = true;
      } else if (at2(i + 1, j) >= at2(i, j + 1)) i++;
      else j++;
    }
    const kept = [...a.slice(0, top2), ...x.filter((_, i) => sameX[i]), ...a.slice(a.length - end)].reduce((n, w) => n + letters(w), 0);
    const small = Math.min(letters(old), letters(now));
    if (!small || kept * 5 < small * 2) return null;
    return { old: changed(a, top2, sameX), now: changed(b, top2, sameY), share: kept / Math.max(letters(old), letters(now)) };
  }
  function changed(all2, top2, same) {
    const isNew = (i) => i >= top2 && i < top2 + same.length && !same[i - top2];
    const out = [];
    let at2 = 0;
    all2.forEach((w, i) => {
      const on = isNew(i) || isNew(i - 1) && isNew(i + 1) && w.length < 3 && !/[\p{L}\p{N}_]/u.test(w), last = out.at(-1);
      if (on && last && last[1] === at2) last[1] = at2 + w.length;
      else if (on) out.push([at2, at2 + w.length]);
      at2 += w.length;
    });
    return out;
  }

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
    locals.set(type, [...locals.get(type) ?? [], on]);
  }
  function post(m) {
    api.postMessage(m);
  }
  function ask(m) {
    const id = "p" + ++ids;
    return new Promise((done) => {
      waiting.set(id, (got) => done(got));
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

  // src/app/Files.tsx
  var _tmpl$8 = /* @__PURE__ */ template(`<button type=button><!><!>`);
  var _tmpl$24 = /* @__PURE__ */ template(`<span>`);
  var _tmpl$33 = /* @__PURE__ */ template(`<span class=fv-title><b></b><span>`);
  var _tmpl$43 = /* @__PURE__ */ template(`<span class=fv-turn role=group aria-label="What to show"><!><!>`);
  var _tmpl$53 = /* @__PURE__ */ template(`<div class=fv-head><!><!>`);
  var _tmpl$63 = /* @__PURE__ */ template(`<div class=fv-body tabindex=-1>`);
  var _tmpl$73 = /* @__PURE__ */ template(`<span class=fv-where data-tip="mentat's own copy">`);
  var _tmpl$82 = /* @__PURE__ */ template(`<p class=fv-foot>Only the first part is shown: this file is too big.`);
  var _tmpl$9 = /* @__PURE__ */ template(`<div class=fv-picture><img>`);
  var _tmpl$10 = /* @__PURE__ */ template(`<div class=fv-why><p>`);
  var [at, setAt] = createSignal2(null);
  var [body, setBody] = createSignal2(null);
  var [changes, setChanges] = createSignal2([]);
  var [where, setWhere] = createSignal2("");
  var [marks, setMarks] = createSignal2(/* @__PURE__ */ new Map());
  var cards = /* @__PURE__ */ new Map();
  var root = document.createElement("div");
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
  function go(next) {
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
    if ((at()?.card ?? "") !== (next.card ?? "")) tell({
      type: "diff_shown",
      id: cards.get(next.card ?? "")?.id ?? ""
    });
    setAt({
      path: "",
      line: 0,
      near: 0,
      card: "",
      listed: false,
      ...next
    });
    if (next.view === "list") {
      setBody(null);
      startList(changes().findIndex((c) => c.path === short(next.path ?? "")));
    }
    flush();
    focusView();
    void load();
  }
  var focusView = () => {
    if (at()?.view === "list") focusList();
    else if (body()?.sheet) focusText();
    else root.querySelector(".fv-body")?.focus();
  };
  function close(back2 = true) {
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
    if (back2) (before instanceof HTMLElement && before !== document.body && before.isConnected && before.offsetParent ? before : document.getElementById("input"))?.focus({ preventScroll: true });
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
  function back() {
    const now = at();
    if (now?.listed && now.view !== "list") go({
      view: "list",
      path: now.path
    });
    else close();
  }
  function turnTo(view, line = 0) {
    const now = at(), sheet = body()?.sheet;
    if (now && now.view !== view) go({
      ...now,
      view,
      line: 0,
      near: line || (sheet ? topLine(sheet) : 0)
    });
  }
  function step(by) {
    const all2 = changes(), now = at();
    if (!all2.length || !now || now.view === "list") return;
    const i = all2.findIndex((c) => c.path === short(now.path)), next = all2[i < 0 ? 0 : (i + by + all2.length) % all2.length];
    if (next) go({
      view: "change",
      path: next.path,
      listed: now.listed
    });
  }
  function toEditor() {
    const now = at(), sheet = body()?.sheet;
    if (!now) return;
    const line = !sheet ? 0 : now.line && inView(sheet.row(now.line)) ? now.line : topLine(sheet);
    post({
      type: "editor_open",
      path: now.path,
      ...line > 1 ? { line } : {}
    });
  }
  async function load() {
    const now = at(), mine = ++turn;
    if (!now) return;
    if (now.view === "list") {
      await loadChanges();
      return;
    }
    const key2 = now.view + " " + now.path;
    const show = (b) => {
      if (mine !== turn) return;
      const was = body(), same = was?.key === key2 ? was.sheet : void 0, held = root.contains(document.activeElement) || document.activeElement === document.body;
      if (same && b.sheet && same.diff === b.sheet.diff && same.texts.join("\n") === b.sheet.texts.join("\n")) return;
      if (!same) setMarks(/* @__PURE__ */ new Map());
      if (same && b.sheet && now.line) {
        const line = moved(same, b.sheet, now.line - 1) + 1;
        setAt((x) => x && {
          ...x,
          line
        });
      }
      setBody({
        ...b,
        key: key2
      });
      flush();
      if (b.sheet && same) stayAt(same, b.sheet);
      else if (b.sheet) startAt(now.near ? b.sheet.row(now.near) : 0);
      if (held && !same) focusView();
    };
    if (now.view === "file") {
      const wait = ask({
        type: "file",
        path: now.path
      }), list2 = loadChanges(), got = await wait;
      if (got.text !== void 0) show({
        sheet: fileSheet(got.text, now.path),
        more: got.more ?? false,
        ...got.text ? {} : { why: "This file is empty." }
      });
      else show(got.picture?.startsWith("data:image/") ? { picture: got.picture } : { why: got.why || "That file can't be shown here." });
      await list2;
      const diff = changeOf(now.path) ? (await ask({
        type: "change",
        path: now.path
      })).diff : "";
      if (mine === turn) {
        setMarks(marksOf(parseDiff(diff ?? "")));
        flush();
      }
    } else {
      const wait = now.card ? {
        diff: cards.get(now.card)?.diff,
        why: ""
      } : ask({
        type: "change",
        path: now.path
      });
      void loadChanges();
      const got = await wait;
      const rows = parseDiff(got.diff ?? "");
      show(rows.length ? { sheet: diffSheet(rows, now.path) } : { why: got.why || (/^(Binary files|GIT binary)/m.test(got.diff ?? "") ? "This change isn't text." : got.diff ? "No line changed, only the file's name or rights." : "Nothing changed in this file.") });
    }
  }
  async function loadChanges() {
    const got = await ask({ type: "changes" });
    keepPick(changes(), got.files ?? []);
    setChanges(got.files ?? []);
    setWhere(got.where ?? "");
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
    var _el$ = _tmpl$8();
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
          var _el$4 = _tmpl$24();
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
      return changes().reduce((n, c) => n + c.added, 0);
    },
    get removed() {
      return changes().reduce((n, c) => n + c.removed, 0);
    }
  });
  function FileHead(p) {
    const change = () => {
      const asks = cards.get(p.at.card);
      if (!asks) return changeOf(p.at.path);
      const rows = parseDiff(asks.diff), n = (kind) => rows.filter((r) => r.kind === kind).length;
      return {
        state: /^@@ -0,0 /m.test(asks.diff) ? "new" : "edited",
        added: n("add"),
        removed: n("del")
      };
    };
    return [
      (() => {
        var _el$5 = _tmpl$33();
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
            var _el$8 = _tmpl$43();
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
      var _el$11 = _tmpl$53();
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
                var _el$15 = _tmpl$73();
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
      var _el$14 = _tmpl$63();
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
                var _el$17 = _tmpl$9();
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
                var _el$19 = _tmpl$10();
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
                return _tmpl$82();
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
    const list2 = (x) => Array.isArray(x) ? x.map(obj) : [];
    if (m.what === "rules") {
      const r = list2(ctx.rules)[Number(m.index)];
      if (r?.path) openFile(str(r.path));
      else if (r) post({ type: "open_rules" });
    } else if (m.what === "pin") {
      const p = list2(ctx.pins)[Number(m.index)], path = str(ctx.root) + "/" + str(p?.path);
      if (p?.kind === "folder") post({
        type: "editor_open",
        path
      });
      else if (p) openFile(path, num(p.start));
    } else if (m.what === "saved") {
      const it = list2(ctx.saved).find((x) => x.name === m.name);
      if (it) openFile(str(ctx.dir) + "/saved/" + nameOf(str(it.name)));
    }
  }
  function key(e) {
    const now = at(), mine = e.target instanceof Node && root.contains(e.target);
    if (!now || e.defaultPrevented || page.contains("set-open") || !(mine || e.target === document.body)) return;
    let used = true;
    if (e.key === "Escape") {
      if (!closeFind() && !(now.view === "list" && clearList())) back();
    } else if (!mine) used = false;
    else if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "f") {
      if (now.view === "list") focusList();
      else if (body()?.sheet) openFind();
      else used = false;
    } else if (e.altKey && (e.key === "ArrowDown" || e.key === "ArrowUp") && now.view !== "list") step(e.key === "ArrowDown" ? 1 : -1);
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
    const now = str((await ask({ type: "projects" })).now);
    if (folder && now !== folder) {
      cards.clear();
      worktree = "";
      close();
    }
    folder = now;
  }
  function mountFiles() {
    root.id = "fileView";
    root.className = "ov";
    root.role = "region";
    root.ariaLabel = "File";
    document.body.append(root);
    render(Page, root);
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
  function mountLeft() {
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
  window.mentatApp = { Dialogs: Dialogs_exports, FileList: FileList_exports, FileText: FileText_exports, Files: Files_exports, Left: Left_exports, fileicons: fileicons_exports, main: main_exports };
})();
