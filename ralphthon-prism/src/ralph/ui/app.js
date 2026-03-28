/* ───────────────────────────────────────────────────────────
   Prism Dashboard — self-explanatory cockpit v4
   ─────────────────────────────────────────────────────────── */

const REFRESH_MS = 1000;

const el = {
  projectName: document.querySelector("#project-name"),
  narrativeTag: document.querySelector("#narrative-tag"),
  narrativeHeadline: document.querySelector("#narrative-headline"),
  storiesSubtitle: document.querySelector("#stories-subtitle"),
  storiesCount: document.querySelector("#stories-count"),
  storiesList: document.querySelector("#stories-list"),
  doneGate: document.querySelector("#done-gate"),
  metricsPanel: document.querySelector("#metrics-panel"),
  graphDetail: document.querySelector("#graph-detail"),
  graphSummary: document.querySelector("#graph-summary"),
  graphMeta: document.querySelector("#graph-meta"),
  graphLegend: document.querySelector("#graph-legend"),
  graphSvg: document.querySelector("#graph-svg"),
  iterationTimeline: document.querySelector("#iteration-timeline"),
  statusLoop: document.querySelector("#status-loop"),
  statusUpdated: document.querySelector("#status-updated"),
  refreshButton: document.querySelector("#refresh-button"),
  autoRefresh: document.querySelector("#auto-refresh"),
};

let refreshTimer = null;
let expandedStory = null; // track which story is expanded
let lastData = null; // cache for re-renders
let lastDataJson = ""; // stringified last data for change detection
let viewingSnapshot = null; // iteration number if viewing historical graph, null = live

// ── Utilities ─────────────────────────────────────────────

function esc(v) {
  return String(v ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}

function num(v, d = 2) {
  if (v == null || Number.isNaN(Number(v))) return "-";
  return Number(v).toFixed(d);
}

function pct(v) {
  if (v == null || Number.isNaN(Number(v))) return "-";
  return `${Math.round(Number(v) * 100)}%`;
}

function hashCode(s) {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = ((h << 5) - h + s.charCodeAt(i)) | 0;
  return h;
}

function seededRandom(seed) {
  let x = Math.abs(seed) || 1;
  return () => { x = (x * 16807) % 2147483647; return (x - 1) / 2147483646; };
}

function formatDuration(seconds) {
  if (!seconds || Number.isNaN(Number(seconds))) return "";
  const s = Math.round(Number(seconds));
  const m = Math.floor(s / 60);
  return m === 0 ? `${s}s` : `${m}m ${s % 60}s`;
}

// Branch icon SVG for diverged stories
const BRANCH_ICON = `<svg width="8" height="8" viewBox="0 0 12 12" fill="none"><path d="M6 1v4M6 5L3 9M6 5l3 4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>`;

// ── Narrative ─────────────────────────────────────────────

function computeNarrative(data) {
  const live = data.live_status;
  const tasks = data.plan.tasks;
  const commitment = tasks.filter(t => t.track === "commitment");
  const exploration = tasks.filter(t => t.track === "exploration");
  const doneC = commitment.filter(t => t.status === "done").length;
  const doneE = exploration.filter(t => t.status === "done").length;
  const track = data.run_state?.current?.track || live.next_task_track || "commitment";

  if (live.done) {
    const total = doneC + doneE;
    return { state: "complete", tag: "Complete", head: `Done. ${total} stories delivered${doneE > 0 ? ` (${doneE} discovered beyond your plan)` : ""}. Every discovery addressed.` };
  }
  if (live.stable_loops > 0 && doneC === commitment.length && commitment.length > 0) {
    const r = live.stable_loops_required - live.stable_loops;
    return { state: "converging", tag: "Converging", head: `Everything is built. Confirming nothing was missed. ${r} loop${r !== 1 ? "s" : ""} to go.` };
  }
  if (track === "exploration") {
    return {
      state: "diverging", tag: "Discovered",
      head: live.top_opportunity
        ? `Found something worth building beyond your plan: ${live.top_opportunity}`
        : "Found something worth building beyond your plan.",
    };
  }
  return {
    state: "building", tag: "Building",
    head: `Building what you asked for. ${doneC} of ${commitment.length} stories complete.`,
  };
}

// ── Building Toward strip ─────────────────────────────────


// ── Topbar ────────────────────────────────────────────────

function shortNarrative(n) {
  if (n.state === "complete") return "Done";
  if (n.state === "converging") return "Wrapping up";
  if (n.state === "diverging") return "Exploring a discovery";
  return "";
}

function renderTopbar(data) {
  const n = computeNarrative(data);
  const fullName = data.project.name || "";
  const dirName = (data.project.path || "").split("/").filter(Boolean).pop() || "Project";
  const shortName = fullName.split(/\s*[—–\-,.]/).map(s => s.trim()).find(s => s.length > 0 && s.length <= 30) || dirName;
  el.projectName.textContent = "";
  el.narrativeTag.style.display = "none";
  // Headline = current narrative + building toward
  const bt = data.building_toward || data.intent?.building_toward || "";
  el.narrativeHeadline.innerHTML = bt
    ? `<span class="nhead-narrative">${esc(n.head)}</span><span class="nhead-sep">\u00b7</span><span class="nhead-goal">${esc(shortName)}: ${esc(bt)}</span>`
    : esc(n.head);
  el.narrativeHeadline.title = "";
}

// ── Done gates ────────────────────────────────────────────

function renderGates(data) {
  const live = data.live_status;
  const checks = live.done_checks || [];
  const tasks = data.plan.tasks;
  const commitment = tasks.filter(t => t.track === "commitment");
  const doneC = commitment.filter(t => t.status === "done").length;
  const stableReq = live.stable_loops_required || 3;
  const stableCur = live.stable_loops || 0;
  const utilPct = Math.round((live.contract_utility || 0) * 100);
  const threshPct = Math.round((live.contract_threshold || 0.8) * 100);

  // Use backend-computed pass/fail from done_checks, but with plain-English labels and custom progress
  const labels = [
    "Your requirements are met",
    "Every planned story is complete",
    "No discovery worth exploring remains",
    "Nothing left in the graph worth building",
    "Confirmed stable",
  ];

  // At iteration 0, discovery-related gates should show clean state
  // since init-seeded opportunities are internal, not real discoveries.
  const iteration = live.iteration || 0;
  const hasBuilt = iteration > 0;

  const progressWidgets = [
    `<div class="gate-bar-track"><div class="gate-bar-fill" style="width:${Math.min(100, threshPct > 0 ? Math.round((utilPct / threshPct) * 100) : 0)}%"></div></div>
     <div class="gate-bar-label"><span>${utilPct}%</span><span>need ${threshPct}%</span></div>`,
    `<span class="gate-fraction">${doneC} of ${commitment.length} done</span>`,
    hasBuilt
      ? (live.top_opportunity
        ? (checks[2]?.passed
          ? `<span class="gate-fraction">${esc(live.top_opportunity)} active but below gate</span>`
          : `<span class="gate-fraction">${esc(live.top_opportunity)} exceeds gate</span>`)
        : `<span class="gate-fraction">graph is quiet</span>`)
      : `<span class="gate-fraction">not started</span>`,
    hasBuilt
      ? ((live.remaining_graph_value || 0) > 0
        ? `<span class="gate-fraction">${num(live.remaining_graph_value)} remaining</span>`
        : `<span class="gate-fraction">exhausted</span>`)
      : `<span class="gate-fraction">not started</span>`,
    `<div class="gate-dots">${Array.from({ length: stableReq }, (_, i) =>
      `<span class="gate-dot ${i < stableCur ? "gate-dot-on" : "gate-dot-off"}"></span>`
    ).join("")}</div>`,
  ];

  const gates = checks.map((check, i) => ({
    label: labels[i] || check.label,
    passed: check.passed,
    progress: progressWidgets[i] || `<span class="gate-fraction">${esc(check.detail || "")}</span>`,
  }));

  el.doneGate.innerHTML = `<div class="stagger">${gates.map(g => `
    <div class="gate ${g.passed ? "gate-pass" : "gate-blocking"}">
      <div class="gate-indicator"></div>
      <div class="gate-body">
        <p class="gate-label">${esc(g.label)}</p>
        <div class="gate-progress">${g.progress}</div>
      </div>
    </div>`).join("")}</div>`;
}

// ── Unified story list ────────────────────────────────────

function renderStories(data) {
  const live = data.live_status;
  const tasks = data.plan.tasks;
  // Determine active story: use selected_story if it's still pending/active,
  // otherwise fall back to next_task (selected_story may be stale from a prior loop)
  const selectedStory = data.run_state?.current?.selected_story;
  const selectedTask = selectedStory ? tasks.find(t => t.task_id === selectedStory) : null;
  const selectedIsDone = selectedTask && selectedTask.status === "done";
  const currentStory = (selectedStory && !selectedIsDone) ? selectedStory : (live.next_task || selectedStory);
  const commitment = tasks.filter(t => t.track === "commitment");
  const exploration = tasks.filter(t => t.track === "exploration");
  const doneTotal = tasks.filter(t => t.status === "done").length;

  // Build promoted map: story_id -> opportunity_id
  const storyToOpp = {};
  for (const p of (data.graph.promoted || [])) storyToOpp[p.story_id] = p.id;

  // Only show exploration stories that have actually been acted on (done or active).
  // Init-seeded exploration stories that are still pending haven't been "discovered"
  // by building — they were pre-planned from the PRD and shouldn't appear yet.
  const activeExploration = exploration.filter(t => t.status === "done" || t.task_id === currentStory);
  const visibleTasks = [...commitment, ...activeExploration];
  const visibleDone = visibleTasks.filter(t => t.status === "done").length;

  const pendingCount = visibleTasks.length - visibleDone;
  el.storiesCount.textContent = `${visibleDone}/${visibleTasks.length}`;
  const activeName = currentStory ? (visibleTasks.find(t => t.task_id === currentStory)?.title || currentStory) : "";
  el.storiesSubtitle.textContent = pendingCount > 0
    ? (activeName ? `Now: ${activeName}. ${pendingCount} remaining.` : `${pendingCount} stories remaining`)
    : (activeExploration.length > 0
      ? `All done. ${activeExploration.length} discovered beyond plan.`
      : "All stories complete.");

  function storyRow(task) {
    const isDone = task.status === "done";
    const isActive = task.task_id === currentStory;
    const isPending = !isDone && !isActive;
    const isDiverged = task.track === "exploration";
    const isActedOn = isDone || isActive;
    const dotCls = isDone ? "story-dot-done" : isActive ? "story-dot-active" : "story-dot-pending";
    const statusCls = isDone ? "story-status-done" : isActive ? "story-status-active" : "story-status-pending";
    const iterNum = isDone ? iterByStory[task.task_id] : null;
    const statusText = isDone ? (iterNum ? `iter ${iterNum}` : "Done") : isActive ? "Building now" : `next #${Math.round(task.priority)}`;
    let rowCls = isDiverged ? "story-row story-row-diverged" : "story-row";
    if (isActedOn) rowCls += " story-row-clickable";
    if (isPending) rowCls += " story-row-pending";
    const opp = isDiverged ? storyToOpp[task.task_id] : null;
    const originCls = isDone ? "story-origin story-origin-done" : "story-origin";
    const oppShort = opp ? opp.replace(/^opp:/, "") : "";
    const divergeLabel = isDiverged
      ? (oppShort
        ? `<span class="${originCls}">${BRANCH_ICON} discovered: ${esc(oppShort)}</span>`
        : `<span class="${originCls}">${BRANCH_ICON} discovered while building</span>`)
      : "";
    // Show outcome inline for active/done stories, rationale for diverged
    const showDetail = isActive || isDone;
    const outcomeLine = showDetail && task.outcome
      ? `<p class="story-outcome">${esc(task.outcome)}</p>` : "";
    const rationaleLine = showDetail && isDiverged && task.rationale
      ? `<p class="story-rationale">Why: ${esc(task.rationale)}</p>` : "";
    return `
      <div class="${rowCls}" ${isActedOn ? `data-story-id="${esc(task.task_id)}"` : ""}>
        <span class="story-dot ${dotCls}"></span>
        <div class="story-info">
          <p class="story-id">${esc(task.task_id)}</p>
          <p class="story-title">${esc(task.title)}</p>
          ${divergeLabel}
          ${outcomeLine}
          ${rationaleLine}
        </div>
        <span class="story-status ${statusCls}">${statusText}</span>
      </div>`;
  }

  if (!tasks.length) {
    el.storiesList.innerHTML = `<div class="empty-state">Prism is planning what to build.</div>`;
    return;
  }

  // Sort by actual execution order using snapshot index.
  // Done stories sorted by the iteration they were built in.
  // Active story next, then pending by priority.
  const snapIndex = data.snapshot_index || [];
  const iterByStory = {};
  for (const s of snapIndex) { iterByStory[s.story_id] = s.iteration; }
  const sorted = [...visibleTasks].sort((a, b) => {
    const aDone = a.status === "done" ? 0 : a.task_id === currentStory ? 1 : 2;
    const bDone = b.status === "done" ? 0 : b.task_id === currentStory ? 1 : 2;
    if (aDone !== bDone) return aDone - bDone;
    if (aDone === 0) return (iterByStory[a.task_id] ?? 999) - (iterByStory[b.task_id] ?? 999);
    return a.priority - b.priority;
  });
  el.storiesList.innerHTML = `<div class="stagger">${sorted.map(t => storyRow(t)).join("")}</div>`;

  // Click done/active stories to load graph snapshot for that iteration
  el.storiesList.querySelectorAll("[data-story-id]").forEach(row => {
    row.addEventListener("click", () => {
      const id = row.dataset.storyId;

      // Deselect previous
      el.storiesList.querySelectorAll(".story-row-selected").forEach(r => r.classList.remove("story-row-selected"));

      if (expandedStory === id) {
        // Clicking same story again — go back to live
        expandedStory = null;
        viewingSnapshot = null;
        // Restore all hidden rows
        el.storiesList.querySelectorAll(".story-row").forEach(r => r.style.display = "");
        if (lastData) renderGraph(lastData).catch(() => {});
      } else {
        expandedStory = id;
        row.classList.add("story-row-selected");
        if (lastData) loadStorySnapshot(id, lastData);
      }
    });
  });

}

function filterStoriesToSnapshot(snapshotTasks, selectedStoryId) {
  // Hide stories that didn't exist at this iteration, show the ones that did with snapshot status
  const snapTaskIds = new Set(snapshotTasks.map(t => t.task_id));
  const snapStatusMap = {};
  for (const t of snapshotTasks) snapStatusMap[t.task_id] = t.status;

  el.storiesList.querySelectorAll("[data-story-id]").forEach(row => {
    const id = row.dataset.storyId;
    if (!snapTaskIds.has(id)) {
      row.style.display = "none";
    } else {
      row.style.display = "";
    }
  });

  // Also hide stories without data-story-id that aren't in snapshot
  el.storiesList.querySelectorAll(".story-row:not([data-story-id])").forEach(row => {
    const idEl = row.querySelector(".story-id");
    if (idEl && !snapTaskIds.has(idEl.textContent)) {
      row.style.display = "none";
    }
  });
}

async function loadStorySnapshot(storyId, data) {
  const loops = data.loop_history?.recent || [];
  const snapIndex = data.snapshot_index || [];

  // Find which iteration built this story
  let iter = null;
  const match = loops.find(l => l.story === storyId);
  if (match && snapIndex.some(s => s.iteration === match.iteration)) {
    iter = match.iteration;
  }
  if (!iter) {
    const storySnap = snapIndex.find(s => s.story_id === storyId);
    if (storySnap) iter = storySnap.iteration;
  }
  if (!iter) { viewingSnapshot = null; renderGraph(data); return; }

  try {
    // Fetch this iteration's snapshot + previous iteration's snapshot for diff
    const [curRes, prevRes] = await Promise.all([
      fetch(`/api/snapshot/${iter}`, { cache: "no-store" }),
      iter > 1 ? fetch(`/api/snapshot/${iter - 1}`, { cache: "no-store" }) : Promise.resolve(null),
    ]);

    if (!curRes.ok) { viewingSnapshot = null; renderGraph(data); return; }
    const snap = await curRes.json();
    const prevSnap = prevRes?.ok ? await prevRes.json() : null;

    // Compute new node IDs (in this snapshot but not in previous)
    const initIds = await fetchInitNodeIds(data);
    const prevNodeIds = new Set((prevSnap?.nodes || []).map(n => n.id));
    // Only count nodes that are: new (not in prev), not init-seeded, and are observations/opportunities
    const newNodeIds = new Set(
      (snap.nodes || []).filter(n =>
        !prevNodeIds.has(n.id) &&
        !initIds.has(n.id) &&
        (n.kind === "observation" || n.kind === "opportunity")
      ).map(n => n.id)
    );

    viewingSnapshot = iter;
    const newCount = newNodeIds.size;
    const label = newCount > 0
      ? `Iteration ${iter} \u00b7 ${storyId} \u00b7 ${newCount} new discovery${newCount !== 1 ? "s" : ""}`
      : `Iteration ${iter} \u00b7 ${storyId}`;
    await renderGraphWithData(snap, data, label, newNodeIds);

    // Filter story list to only show tasks that existed at this iteration
    if (snap.tasks) {
      filterStoriesToSnapshot(snap.tasks, storyId);
    }
  } catch (_) {
    viewingSnapshot = null;
    renderGraph(data);
  }
}

// ── Knowledge graph ───────────────────────────────────────

async function renderGraphWithData(snapGraph, data, label, newNodeIds) {
  el.graphMeta.textContent = label || "";
  const initIds = await fetchInitNodeIds(data);
  // Show only the snapshot's nodes (minus init-seeded ones) — not the full live graph
  const snapshotOnly = {
    ...snapGraph,
    nodes: (snapGraph.nodes || []).filter(n =>
      (n.kind === "observation" || n.kind === "opportunity") && !initIds.has(n.id)
    ),
    edges: (snapGraph.edges || []).filter(e => {
      const visIds = new Set(
        (snapGraph.nodes || []).filter(n =>
          (n.kind === "observation" || n.kind === "opportunity") && !initIds.has(n.id)
        ).map(n => n.id)
      );
      return visIds.has(e.source) && visIds.has(e.target);
    }),
  };
  _renderGraphSvg(snapshotOnly, data, newNodeIds || new Set(), null);
}

// Cache init node IDs so we only fetch the first snapshot once
let _initNodeIds = null;
let _initNodesFetched = false;

async function fetchInitNodeIds(data) {
  if (_initNodesFetched) return _initNodeIds || new Set();
  const snapshots = data.snapshot_index || [];
  const iteration = data.live_status?.iteration || 0;
  if (snapshots.length === 0) {
    if (iteration === 0) {
      // No loop has completed yet — ALL current observations/opportunities
      // are init-seeded (from PRD analysis), not discovered by building.
      // Return all their IDs so they get filtered out of the discovery view.
      // Don't cache — re-check once snapshots appear after loop 1.
      return new Set((data.graph?.nodes || [])
        .filter(n => n.kind === "observation" || n.kind === "opportunity")
        .map(n => n.id));
    }
    // Snapshots missing but loops have run — show all nodes.
    // Don't cache so we re-check once snapshots appear.
    return new Set();
  }
  // Use snapshot 0 (the init baseline) to identify PRD-seeded nodes.
  // Snapshot 0 is captured during bootstrap before any loop runs.
  const initSnapshot = snapshots.find(s => s.iteration === 0);
  if (!initSnapshot) {
    // No snapshot 0 — older project. Don't filter anything rather than
    // using snapshot 1 (which would incorrectly hide iteration-1 discoveries).
    // Don't cache so we re-check if snapshot 0 appears later.
    return new Set();
  }
  _initNodesFetched = true;
  try {
    const res = await fetch(`/api/snapshot/${initSnapshot.iteration}`, { cache: "no-store" });
    if (res.ok) {
      const snap = await res.json();
      _initNodeIds = new Set((snap.nodes || []).map(n => n.id));
    } else {
      _initNodeIds = new Set();
    }
  } catch (_) {
    _initNodeIds = new Set();
  }
  return _initNodeIds;
}

async function renderGraph(data) {
  viewingSnapshot = null;
  const graph = data.graph;
  const live = data.live_status;
  const svgColors = { goal: "#4a8fe2", constraint: "#e06060", observation: "#2bb88a", opportunity: "#d9a020" };

  // "What Ralph Learned" only shows nodes discovered DURING building.
  // Goals/constraints are always internal. Init-seeded observations/opportunities
  // are filtered out — they came from reading the PRD, not from building.
  const initIds = await fetchInitNodeIds(data);

  const discoveredGraph = {
    ...graph,
    nodes: (graph.nodes || []).filter(n =>
      (n.kind === "observation" || n.kind === "opportunity") && !initIds.has(n.id)
    ),
    edges: (graph.edges || []).filter(e => {
      const visIds = new Set(
        (graph.nodes || []).filter(n =>
          (n.kind === "observation" || n.kind === "opportunity") && !initIds.has(n.id)
        ).map(n => n.id)
      );
      return visIds.has(e.source) && visIds.has(e.target);
    }),
  };

  // Summary — count only runtime-discovered nodes
  const obsCount = discoveredGraph.nodes.filter(n => n.kind === "observation").length;
  const oppCount = discoveredGraph.nodes.filter(n => n.kind === "opportunity").length;
  const discoveredCount = obsCount + oppCount;
  const promotedCount = (graph.promoted || []).length;

  // Legend — pipeline flow explainer
  if (discoveredCount === 0) {
    el.graphLegend.innerHTML = "";
    el.graphMeta.textContent = "";
  } else {
    // Pipeline: observe → opportunity → promoted to story
    const hasObs = discoveredGraph.nodes.some(n => n.kind === "observation");
    const hasOpp = discoveredGraph.nodes.some(n => n.kind === "opportunity");
    const steps = [];
    if (hasObs) steps.push(`<span class="legend-chip"><span class="legend-dot" style="background:${svgColors.observation}"></span>observe while building</span>`);
    if (hasObs && hasOpp) steps.push(`<span class="pipeline-arrow">\u2192</span>`);
    if (hasOpp) steps.push(`<span class="legend-chip"><span class="legend-dot" style="background:${svgColors.opportunity}"></span>score as opportunity</span>`);
    if (hasOpp && promotedCount > 0) {
      steps.push(`<span class="pipeline-arrow">\u2192</span>`);
      steps.push(`<span class="legend-chip"><span class="legend-dot legend-dot-promoted"></span>promote to story</span>`);
    }
    el.graphLegend.innerHTML = steps.join("");

    if (oppCount > 0) {
      const promoted = promotedCount > 0 ? ` ${promotedCount} promoted to stories.` : "";
      el.graphMeta.textContent = `${discoveredCount} discoveries. ${oppCount} active ${oppCount === 1 ? "opportunity" : "opportunities"} being evaluated.${promoted}`;
    } else {
      el.graphMeta.textContent = `${discoveredCount} observations captured. No opportunities strong enough to act on yet.`;
    }
  }

  _renderGraphSvg(discoveredGraph, data, new Set(), null);
}

function _renderGraphSvg(graph, data, newNodeIds, visibleNodeIds) {
  // visibleNodeIds: null = show all (live), Set = only these nodes visible (snapshot)
  const nodes = (graph.nodes || []).filter(n => n.id);
  const svgColors = { goal: "#4a8fe2", constraint: "#e06060", observation: "#2bb88a", opportunity: "#d9a020" };

  const box = el.graphSvg.viewBox.baseVal;
  const W = box.width, H = box.height;
  const CX = W / 2, CY = H / 2;

  if (!nodes.length) {
    el.graphSvg.innerHTML = `
      <rect width="${W}" height="${H}" fill="var(--graph-bg)"/>
      <text x="${CX}" y="${CY}" text-anchor="middle" dominant-baseline="central" fill="var(--graph-text)" font-size="20" font-family="var(--sans)" opacity="0.5">Nothing discovered yet.</text>`;
    return;
  }

  // Radial layout — only observations and opportunities
  const ringRadius = { observation: 0.4, opportunity: 0.8 };
  const maxR = Math.min(CX - 90, CY - 70);
  const positions = new Map();

  ["observation", "opportunity"].forEach(kind => {
    const kindNodes = nodes.filter(n => n.kind === kind);
    if (!kindNodes.length) return;
    const baseR = (ringRadius[kind] || 0.5) * maxR;
    const angleStep = (2 * Math.PI) / kindNodes.length;
    const angleOffset = hashCode(kind) * 0.4;

    kindNodes.forEach((node, i) => {
      const rng = seededRandom(hashCode(node.id));
      const angle = angleOffset + angleStep * i + (rng() - 0.5) * 0.5;
      const r = baseR + (rng() - 0.5) * maxR * 0.1;
      positions.set(node.id, {
        x: CX + Math.cos(angle) * r,
        y: CY + Math.sin(angle) * r,
        kind, node,
      });
    });
  });

  // Defs
  const defs = `<defs>
    <filter id="gl"><feGaussianBlur stdDeviation="4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
    <filter id="gs"><feGaussianBlur stdDeviation="10" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
    <radialGradient id="bgr" cx="50%" cy="50%" r="55%">
      <stop offset="0%" stop-color="#e2e4e8" stop-opacity="0.4"/>
      <stop offset="100%" stop-color="#f0f1f3" stop-opacity="0"/>
    </radialGradient>
  </defs>`;

  const bg = `<rect width="${W}" height="${H}" fill="var(--graph-bg)"/><rect width="${W}" height="${H}" fill="url(#bgr)"/>`;

  // Subtle ring guides with labels — only show rings that have nodes
  const ringGuides = [
    { r: ringRadius.observation, label: "observations", kind: "observation" },
    { r: ringRadius.opportunity, label: "opportunities", kind: "opportunity" },
  ].filter(({ kind }) => nodes.filter(n => n.kind === kind).length >= 3)
  .map(({ r, label }) => {
    const radius = r * maxR;
    return `
      <circle cx="${CX}" cy="${CY}" r="${radius}" fill="none" stroke="var(--graph-border)" stroke-width="0.5" opacity="0.12" stroke-dasharray="4 8"/>
      <text x="${CX + radius + 4}" y="${CY - 4}" fill="var(--graph-text)" font-size="8" font-family="var(--sans)" opacity="0.25">${label}</text>`;
  }).join("");

  // Edges — clean, tooltip on hover
  const edges = (graph.edges || []).map(e => {
    const s = positions.get(e.source), t = positions.get(e.target);
    if (!s || !t) return "";
    if (visibleNodeIds && (!visibleNodeIds.has(e.source) || !visibleNodeIds.has(e.target))) return "";
    return `<line x1="${s.x}" y1="${s.y}" x2="${t.x}" y2="${t.y}" stroke="var(--graph-border)" stroke-width="0.7" opacity="0.3"/>`;
  }).join("");

  // Promoted set
  const promotedIds = new Set((data.graph.promoted || []).map(p => p.id));
  const promotedMap = {};
  for (const p of (data.graph.promoted || [])) promotedMap[p.id] = p.story_id;

  // Nodes
  const nodeMarkup = nodes.map(n => {
    const p = positions.get(n.id);
    if (!p) return "";
    const color = svgColors[n.kind] || svgColors.goal;
    const isOpp = n.kind === "opportunity";
    const isObs = n.kind === "observation";
    const val = n.live_value || n.expected_value || 0;

    // Size: opportunities scale with value, observations medium
    let r;
    if (isOpp) r = 20 + Math.round(val * 40);  // 20px at 0, 60px at 1.0
    else if (isObs) r = 18;
    else if (n.kind === "goal") r = 14;
    else r = 12;

    const filt = isOpp && val > 0.3 ? 'filter="url(#gs)"' : (isObs ? '' : 'filter="url(#gl)"');

    // Tooltip
    let tooltip = n.id;
    if (isOpp) {
      tooltip += `\nValue: ${num(val)} | Confidence: ${pct(n.confidence)}`;
      if (promotedIds.has(n.id)) tooltip += `\nPromoted to ${promotedMap[n.id]}`;
    } else if (n.notes) {
      tooltip += `\n${n.notes}`;
    }

    // Short label — strip prefix, allow longer labels for bigger nodes
    const label = n.id.replace(/^(goal|constraint|obs|opp):/, "");
    const maxLen = isOpp ? 24 : 22;
    const displayLabel = label.length > maxLen ? label.slice(0, maxLen) + "\u2026" : label;
    // Notes snippet for observation nodes (shown inline below label)
    const notesSnippet = isObs && n.notes ? (n.notes.length > 40 ? n.notes.slice(0, 40) + "\u2026" : n.notes) : "";

    // Promoted ring
    const promoted = promotedIds.has(n.id);
    const promotedRing = promoted
      ? `<circle r="${r + 8}" fill="none" stroke="${color}" stroke-width="1.5" stroke-dasharray="4 3" opacity="0.5"/>`
      : "";

    // Promoted arrow label
    const promotedLabel = promoted
      ? `<text y="${r + 28}" text-anchor="middle" fill="${color}" font-size="7.5" font-family="var(--sans)" opacity="0.7">\u2192 ${esc(promotedMap[n.id]?.replace(/^(story|explore):/, "") || "story")}</text>`
      : "";

    // Opportunity pulse animation
    const oppPulse = isOpp && val > 0.2
      ? `<circle r="${r + 6}" fill="${color}" opacity="0.1">
          <animate attributeName="r" values="${r + 6};${r + 16};${r + 6}" dur="3.5s" repeatCount="indefinite"/>
          <animate attributeName="opacity" values="0.12;0.02;0.12" dur="3.5s" repeatCount="indefinite"/>
        </circle>`
      : "";

    // Always show labels — nodes are big enough now
    const showLabel = true;

    const fontSize = isOpp ? 13 : (isObs ? 11 : 11);
    const labelWeight = isOpp ? 700 : 500;

    // Value label shown directly on opportunity nodes
    const valueLabel = isOpp && val > 0
      ? `<text y="0" text-anchor="middle" dominant-baseline="central" fill="#fff" font-size="${Math.max(10, r * 0.65)}" font-weight="800" font-family="var(--mono)" opacity="0.95">${num(val, 2)}</text>`
      : "";

    // Confidence ring thickness: low=1, medium=2, high=3
    const confThickness = isOpp ? Math.max(1, Math.round((n.confidence || 0) * 4)) : 0;
    const confRing = isOpp && confThickness > 0
      ? `<circle r="${r + 2}" fill="none" stroke="#fff" stroke-width="${confThickness}" opacity="0.4"/>`
      : "";

    // Relevance/impact bars below opportunity labels
    const barY = r + 30;
    const barW = 50;
    const miniScores = isOpp && (n.relevance > 0 || n.impact > 0)
      ? `<g transform="translate(0,${barY})">
          <rect x="${-barW/2}" y="0" width="${barW}" height="5" rx="2.5" fill="${color}" opacity="0.12"/>
          <rect x="${-barW/2}" y="0" width="${Math.round((n.relevance || 0) * barW)}" height="5" rx="2.5" fill="#4a8fe2" opacity="0.8"/>
          <rect x="${-barW/2}" y="7" width="${barW}" height="5" rx="2.5" fill="${color}" opacity="0.12"/>
          <rect x="${-barW/2}" y="7" width="${Math.round((n.impact || 0) * barW)}" height="5" rx="2.5" fill="#2bb88a" opacity="0.8"/>
          <text x="${barW/2 + 4}" y="4" dominant-baseline="central" fill="var(--graph-text)" font-size="8" font-family="var(--sans)" opacity="0.5">rel ${pct(n.relevance)}</text>
          <text x="${barW/2 + 4}" y="11" dominant-baseline="central" fill="var(--graph-text)" font-size="8" font-family="var(--sans)" opacity="0.5">imp ${pct(n.impact)}</text>
        </g>`
      : "";

    // Notes line for observation nodes
    const notesLine = notesSnippet
      ? `<text y="${r + 30}" text-anchor="middle" fill="var(--graph-text)" font-size="9" font-family="var(--sans)" opacity="0.6" font-style="italic">${esc(notesSnippet)}</text>`
      : "";
    const isNew = newNodeIds.has(n.id);
    const isVisible = visibleNodeIds === null || visibleNodeIds.has(n.id);

    // Skip rendering nodes not in snapshot
    if (!isVisible) return "";

    // New nodes get a highlight ring
    const newRing = isNew
      ? `<circle r="${r + 10}" fill="none" stroke="${color}" stroke-width="2.5" opacity="0.7">
          <animate attributeName="opacity" values="0.7;0.3;0.7" dur="2s" repeatCount="indefinite"/>
        </circle>`
      : "";

    // Dim nodes that aren't new when viewing a snapshot with diffs
    const dimmed = newNodeIds.size > 0 && !isNew;
    const nodeOpacity = dimmed ? 0.3 : 0.9;
    const labelOpacity = dimmed ? 0.35 : 1;

    return `<g transform="translate(${p.x},${p.y})" ${filt} data-clickable data-node-id="${esc(n.id)}">
      ${newRing}
      ${oppPulse}
      ${promotedRing}
      <circle r="${r + 4}" fill="${color}" opacity="${dimmed ? 0.03 : 0.1}"/>
      <circle r="${r}" fill="${color}" opacity="${nodeOpacity}" stroke="var(--graph-bg)" stroke-width="2"/>
      ${confRing}
      ${valueLabel}
      ${showLabel ? `<text y="${r + 17}" text-anchor="middle" fill="var(--graph-text-bright)" font-size="${fontSize}" font-weight="${labelWeight}" font-family="var(--sans)" opacity="${labelOpacity}">${esc(displayLabel)}</text>` : ""}
      ${notesLine}
      ${miniScores}
      ${promotedLabel}
    </g>`;
  }).join("");

  el.graphSvg.innerHTML = `${defs}${bg}${ringGuides}${edges}${nodeMarkup}`;

  // Hover nodes to show tooltip near the node + highlight linked story
  const promotedMapForHover = {};
  for (const p of (data.graph.promoted || [])) promotedMapForHover[p.id] = p.story_id;

  el.graphSvg.querySelectorAll("[data-node-id]").forEach(g => {
    g.addEventListener("mouseenter", (e) => {
      const nodeId = g.dataset.nodeId;
      const node = nodes.find(n => n.id === nodeId);
      if (!node) return;
      const svgRect = el.graphSvg.getBoundingClientRect();
      const gRect = g.getBoundingClientRect();
      const x = gRect.left + gRect.width / 2 - svgRect.left;
      const y = gRect.top - svgRect.top;
      showNodeTooltip(node, data, x, y);
      // Reverse-link: highlight the promoted story in the left panel
      const linkedStory = promotedMapForHover[nodeId];
      if (linkedStory) {
        const storyRow = el.storiesList.querySelector(`[data-story-id="${CSS.escape(linkedStory)}"]`);
        if (storyRow) storyRow.classList.add("story-row-graph-highlight");
      }
    });
    g.addEventListener("mouseleave", () => {
      hideNodeTooltip();
      // Remove all graph highlights
      el.storiesList.querySelectorAll(".story-row-graph-highlight").forEach(r => r.classList.remove("story-row-graph-highlight"));
    });
  });
}

function showNodeTooltip(node, data, x, y) {
  const isOpp = node.kind === "opportunity";
  const promoted = (data.graph.promoted || []).find(p => p.id === node.id);

  let rows = [`<strong>${esc(node.id)}</strong>`];
  if (node.reason) rows.push(`<em>Why: ${esc(node.reason)}</em>`);
  else if (node.serves_building_toward) rows.push(`<em>Serves: ${esc(node.serves_building_toward)}</em>`);
  if (node.notes) rows.push(esc(node.notes));
  if (isOpp) {
    const val = node.live_value || node.expected_value || 0;
    rows.push(`Value: ${num(val)} \u00b7 Confidence: ${pct(node.confidence)}`);
    rows.push(`Relevance ${pct(node.relevance)} \u00b7 Impact ${pct(node.impact)}`);
  }
  if (promoted) {
    rows.push(`Promoted to ${esc(promoted.story_id)}`);
    if (promoted.reason) rows.push(esc(promoted.reason));
  }

  const tooltip = document.createElement("div");
  tooltip.className = "graph-tooltip";
  tooltip.innerHTML = rows.join("<br/>");

  // Position above the node — measure first, then show, to avoid flicker
  const container = el.graphSvg.closest(".graph-canvas");
  tooltip.style.visibility = "hidden";
  tooltip.style.transform = "none";
  container.appendChild(tooltip);
  const rect = tooltip.getBoundingClientRect();
  const containerRect = container.getBoundingClientRect();
  let left = x - rect.width / 2;
  let top = y - rect.height - 8;
  // Clamp to container bounds
  left = Math.max(0, Math.min(left, containerRect.width - rect.width));
  top = Math.max(0, top);
  tooltip.style.left = `${left}px`;
  tooltip.style.top = `${top}px`;
  tooltip.style.visibility = "visible";
}

function hideNodeTooltip() {
  const container = el.graphSvg.closest(".graph-canvas");
  container.querySelectorAll(".graph-tooltip").forEach(t => t.remove());
}

// ── Metrics panel ─────────────────────────────────────────

function renderMetrics(data) {
  const live = data.live_status;
  const utility = live.contract_utility || 0;
  const threshold = live.divergence_threshold || 0;
  const pressure = live.opportunity_pressure || 0;
  const remaining = live.remaining_graph_value || 0;
  const topOppValue = live.top_opportunity_value || 0;
  const topOpp = live.top_opportunity || "";
  const topOppShort = topOpp.replace(/^(opp:|graph:)/, "");

  // Is pressure above threshold?
  const pressureAbove = pressure > threshold;

  const rows = [];

  // 1. How much is built
  const utilPctVal = Math.round(utility * 100);
  const threshPctVal = Math.round((live.contract_threshold || 0.9) * 100);
  rows.push(`
    <div class="metric-card" title="Weighted progress across all requirements. Prism needs ${threshPctVal}% to consider the spec fulfilled.">
      <div class="metric-header">
        <span class="metric-label">How much is built</span>
        <span class="metric-value">${utilPctVal}%</span>
      </div>
      <div class="metric-bar-track">
        <div class="metric-bar-fill metric-bar-utility" style="width:${utilPctVal}%"></div>
        <div class="metric-bar-marker" style="left:${threshPctVal}%" title="Need ${threshPctVal}%"></div>
      </div>
      <div class="metric-hint">${utilPctVal >= threshPctVal ? "Spec requirements met" : `${threshPctVal - utilPctVal}% more to go`}</div>
    </div>`);

  // 2. Divergence threshold — the bar an opportunity must clear to justify exploration
  const threshPctValDiv = Math.round(threshold * 100);
  const topOppPctVal = Math.round(topOppValue * 100);
  rows.push(`
    <div class="metric-card" title="An opportunity must score above this threshold to justify pausing planned work. The threshold adapts: it's lower early (encourage exploration) and higher late (stay focused).">
      <div class="metric-header">
        <span class="metric-label">Divergence threshold</span>
        <span class="metric-value">${num(threshold, 2)}</span>
      </div>
      <div class="metric-bar-track metric-bar-threshold-track">
        <div class="metric-bar-marker" style="left:${threshPctValDiv}%" title="Threshold: ${num(threshold, 2)}"></div>
        ${topOpp ? `<div class="metric-bar-fill ${pressureAbove ? "metric-bar-hot" : "metric-bar-cool"}" style="width:${topOppPctVal}%"></div>` : ""}
      </div>
      <div class="metric-hint">${topOpp
        ? (pressureAbove
          ? `Top opportunity (${num(topOppValue, 2)}) clears the bar \u2014 exploring`
          : `Top opportunity (${num(topOppValue, 2)}) below the bar \u2014 staying on plan`)
        : "No opportunities discovered yet"}</div>
    </div>`);

  // 3. Should Prism explore? (merged explore gate + top opportunity)
  if (pressureAbove && topOpp) {
    rows.push(`
      <div class="metric-card metric-card-highlight" title="Prism found something worth a detour. The opportunity scored ${num(topOppValue, 2)}, above the ${num(threshold, 2)} minimum needed to justify pausing planned work.">
        <div class="metric-header">
          <span class="metric-label">Should Prism explore?</span>
          <span class="metric-badge metric-hot">YES</span>
        </div>
        <div class="metric-opp">
          <span class="metric-opp-name" title="${esc(topOpp)}">${esc(topOppShort)}</span>
          <div class="metric-hint" style="margin-top:4px">Scored ${num(topOppValue, 2)} \u2014 above the ${num(threshold, 2)} threshold to explore</div>
        </div>
      </div>`);
  } else if (topOpp) {
    rows.push(`
      <div class="metric-card" title="The best opportunity scored ${num(topOppValue, 2)}, but Prism needs at least ${num(threshold, 2)} to justify a detour. Staying focused on the plan.">
        <div class="metric-header">
          <span class="metric-label">Should Prism explore?</span>
          <span class="metric-badge metric-cool">NO</span>
        </div>
        <div class="metric-opp">
          <span class="metric-opp-name" title="${esc(topOpp)}">${esc(topOppShort)}</span>
          <div class="metric-hint" style="margin-top:4px">Scored ${num(topOppValue, 2)} \u2014 needs ${num(threshold, 2)} to justify a detour</div>
        </div>
      </div>`);
  } else {
    rows.push(`
      <div class="metric-card" title="No opportunities have been discovered yet. Prism is focused on building the plan.">
        <div class="metric-header">
          <span class="metric-label">Should Prism explore?</span>
          <span class="metric-badge metric-cool">NO</span>
        </div>
        <div class="metric-hint">No discoveries yet. Building the plan.</div>
      </div>`);
  }

  // 3. Unexplored value
  const remainThresh = live.remaining_graph_value_threshold || 0.15;
  const remainPct = Math.min(100, Math.round((remaining / Math.max(0.01, remainThresh)) * 100));
  rows.push(`
    <div class="metric-card" title="Total value of undiscovered opportunities. Must drop near zero for Prism to finish \u2014 meaning every worthwhile idea has been addressed.">
      <div class="metric-header">
        <span class="metric-label">Unexplored value</span>
        <span class="metric-value">${remaining > 0.005 ? num(remaining, 2) : "0"}</span>
      </div>
      <div class="metric-bar-track">
        <div class="metric-bar-fill metric-bar-graph" style="width:${remainPct}%"></div>
      </div>
      <div class="metric-hint">${remaining <= 0.005 ? "Nothing left worth exploring" : remaining <= remainThresh ? "Almost exhausted" : "Discoveries still worth pursuing"}</div>
    </div>`);

  // 4. Scoring weights — how Ralph weighs relevance vs impact
  const wRel = (0.4 + 0.2 * Math.min(1, Math.max(0, utility))) * 100;
  const wImp = 100 - wRel;
  rows.push(`
    <div class="metric-card" title="How Prism weighs relevance vs impact when scoring opportunities. Early on, impact matters more (explore broadly). As the spec gets built, relevance increases (stay focused on the goal).">
      <div class="metric-header">
        <span class="metric-label">Scoring weights</span>
        <span class="metric-value-sm">${utility < 0.3 ? "early stage" : utility < 0.7 ? "mid stage" : "late stage"}</span>
      </div>
      <div class="metric-weights">
        <div class="metric-weight-bar">
          <div class="metric-weight-rel" style="width:${wRel}%">
            <span>relevance ${Math.round(wRel)}%</span>
          </div>
          <div class="metric-weight-imp" style="width:${wImp}%">
            <span>impact ${Math.round(wImp)}%</span>
          </div>
        </div>
      </div>
      <div class="metric-hint">${utility < 0.3 ? "Favoring broad exploration" : utility < 0.7 ? "Balanced" : "Favoring goal alignment"}</div>
    </div>`);

  el.metricsPanel.innerHTML = rows.join("");
}

// ── Scoring explainer ─────────────────────────────────────

function renderScoringExplainer(data) {
  const live = data.live_status;
  const utility = live.contract_utility || 0;
  const threshold = live.divergence_threshold || 0;
  const wRel = (0.4 + 0.2 * Math.min(1, Math.max(0, utility))) * 100;
  const wImp = 100 - wRel;
  const stage = utility < 0.3 ? "early" : utility < 0.7 ? "mid" : "late";

  const el = document.querySelector("#scoring-explainer");
  if (!el) return;

  el.innerHTML = `
    <div class="scoring-section">
      <p class="scoring-title">Opportunity value</p>
      <p class="scoring-formula">value = max(agent estimate, weighted score) × confidence</p>
      <p class="scoring-detail">Weighted score = ${Math.round(wRel)}% relevance + ${Math.round(wImp)}% impact (${stage} stage)</p>
      <p class="scoring-detail">Confidence: low (0.3) · medium (0.6) · high (0.9)</p>
    </div>
    <div class="scoring-section">
      <p class="scoring-title">Divergence threshold</p>
      <p class="scoring-formula">threshold = noise floor + alignment swing × (1 − utility)</p>
      <p class="scoring-detail">Currently <strong>${num(threshold, 3)}</strong> — ${stage === "early" ? "high bar, focus on building first" : stage === "mid" ? "moderate, balanced" : "low bar, free to explore"}</p>
      <p class="scoring-detail">As more gets built, the bar drops → easier to explore</p>
    </div>
    <div class="scoring-section">
      <p class="scoring-title">Explore gate</p>
      <p class="scoring-formula">explore when: opportunity value > threshold</p>
      <p class="scoring-detail">Circle sizes in the graph scale with value. Larger = higher scoring opportunity.</p>
    </div>`;
}

// ── Iteration timeline ────────────────────────────────────

function renderTimeline(data) {
  const snapIndex = data.snapshot_index || [];
  const loopHistory = data.loop_history?.recent || [];
  const currentLoop = data.loop_history?.current;
  const live = data.live_status;
  const iteration = live.iteration || 0;

  // Nothing to show before first iteration
  if (iteration === 0 && !currentLoop) {
    el.iterationTimeline.innerHTML = "";
    return;
  }

  // Build step data from snapshots + loop history
  const steps = [];
  const loopByIter = {};
  for (const l of loopHistory) loopByIter[l.iteration] = l;

  // Show completed iterations
  for (let i = 1; i <= iteration; i++) {
    const snap = snapIndex.find(s => s.iteration === i);
    const loop = loopByIter[i];
    const storyId = snap?.story_id || loop?.story || "";
    const storyShort = storyId.replace(/^(story|explore):/, "");
    const isExplore = storyId.startsWith("explore:");
    const dur = loop?.duration_seconds ? formatDuration(loop.duration_seconds) : "";
    steps.push({
      iteration: i,
      story: storyShort,
      isExplore,
      done: true,
      active: false,
      dur,
    });
  }

  // Show active iteration if a loop is running
  if (currentLoop && currentLoop.started_at && !currentLoop.ended_at) {
    const activeStory = data.run_state?.current?.selected_story || live.next_task || "";
    const activeShort = activeStory.replace(/^(story|explore):/, "");
    const isExplore = activeStory.startsWith("explore:");
    const lastUpdate = currentLoop.updates?.length ? currentLoop.updates[currentLoop.updates.length - 1] : null;
    const phase = lastUpdate?.phase || "starting";
    steps.push({
      iteration: currentLoop.iteration || iteration + 1,
      story: activeShort,
      isExplore,
      done: false,
      active: true,
      phase,
      dur: currentLoop.duration_seconds ? formatDuration(currentLoop.duration_seconds) : "",
    });
  }

  if (!steps.length) {
    el.iterationTimeline.innerHTML = "";
    return;
  }

  const stepsHtml = steps.map(s => {
    const dotCls = s.active ? "tl-dot-active" : (s.isExplore ? "tl-dot-explore" : "tl-dot-done");
    const label = s.story || `iter ${s.iteration}`;
    const subtitle = s.active ? s.phase : (s.dur || "");
    return `
      <div class="tl-step ${s.active ? "tl-step-active" : ""}" title="Iteration ${s.iteration}: ${esc(s.story)}${s.dur ? " (" + s.dur + ")" : ""}">
        <span class="tl-dot ${dotCls}"></span>
        <span class="tl-label">${esc(label)}</span>
        ${subtitle ? `<span class="tl-sub">${esc(subtitle)}</span>` : ""}
      </div>`;
  }).join(`<span class="tl-connector"></span>`);

  el.iterationTimeline.innerHTML = stepsHtml;
}

// ── Footer ────────────────────────────────────────────────

function renderFooter(data) {
  const live = data.live_status;
  const loop = data.loop_history?.current;
  const story = data.run_state?.current?.selected_story || live.next_task || "";

  const totalIterations = live.iteration || 0;
  let loopText = "";
  if (loop) {
    const iter = loop.iteration || live.iteration;
    const total = loop.total_passes || "";
    const dur = loop.duration_seconds ? formatDuration(loop.duration_seconds) : "";
    const lastUpdate = loop.updates?.length ? loop.updates[loop.updates.length - 1] : null;
    const phase = lastUpdate?.phase || "";
    const isRunning = loop.started_at && !loop.ended_at;

    const parts = [`Loop ${iter}`];
    if (total) parts[0] += ` of ${total}`;
    if (isRunning && phase) parts.push(phase);
    else if (loop.result) parts.push(loop.result);
    if (story) parts.push(story);
    if (dur) parts.push(dur);
    loopText = parts.join(" \u00b7 ");
  } else {
    loopText = story ? `Next: ${story}` : `Iteration ${totalIterations}`;
  }
  if (totalIterations > 0 && !loop) {
    loopText += ` \u00b7 ${totalIterations} iteration${totalIterations !== 1 ? "s" : ""} completed`;
  }

  // Add live phase indicator
  const isRunning = loop && loop.started_at && !loop.ended_at;
  if (isRunning) {
    const lastUpdate = loop.updates?.length ? loop.updates[loop.updates.length - 1] : null;
    const phase = lastUpdate?.phase || "";
    el.statusLoop.innerHTML = `<span class="status-live-dot"></span>${esc(loopText)}`;
  } else {
    el.statusLoop.textContent = loopText;
  }
  el.statusUpdated.textContent = data.generated_at || "";
}

// ── Main ──────────────────────────────────────────────────

async function renderDashboard(data) {
  lastData = data;

  // Check if data actually changed — skip full re-render if identical
  const dataJson = JSON.stringify({
    iteration: data.live_status?.iteration,
    done: data.live_status?.done,
    utility: data.live_status?.contract_utility,
    stableLoops: data.live_status?.stable_loops,
    topOpp: data.live_status?.top_opportunity,
    tasksDone: data.plan?.tasks?.filter(t => t.status === "done").length,
    tasksTotal: data.plan?.tasks?.length,
    nodeCount: data.graph?.nodes?.length,
    edgeCount: data.graph?.edges?.length,
    promotedCount: data.graph?.promoted?.length,
    nextTask: data.live_status?.next_task,
    taskStatuses: data.plan?.tasks?.map(t => t.status).join(","),
  });
  const changed = dataJson !== lastDataJson;
  lastDataJson = dataJson;

  // Always update topbar, timeline, and footer (lightweight)
  renderTopbar(data);
  renderTimeline(data);
  renderFooter(data);

  // Only re-render stories, gates, and graph if:
  // 1. User isn't inspecting a snapshot
  // 2. Data actually changed since last render
  if (!viewingSnapshot && !expandedStory && changed) {
    renderMetrics(data);
    renderGates(data);
    renderScoringExplainer(data);
    renderStories(data);
    await renderGraph(data);
  }
}

let _loading = false;
async function loadState() {
  if (_loading) return;
  _loading = true;
  el.refreshButton.disabled = true;
  try {
    const res = await fetch("/api/state", { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    await renderDashboard(await res.json());
  } catch (err) {
    el.statusLoop.textContent = `Error: ${err.message}`;
  } finally {
    _loading = false;
    el.refreshButton.disabled = false;
  }
}

function resetAutoRefresh() {
  if (refreshTimer) { clearInterval(refreshTimer); refreshTimer = null; }
  if (el.autoRefresh.checked) refreshTimer = setInterval(loadState, REFRESH_MS);
}

el.refreshButton.addEventListener("click", loadState);
el.autoRefresh.addEventListener("change", resetAutoRefresh);

loadState();
resetAutoRefresh();
