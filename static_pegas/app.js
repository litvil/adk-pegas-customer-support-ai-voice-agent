const INPUT_SAMPLE_RATE = 16000;
const OUTPUT_SAMPLE_RATE = 24000;
const DEFAULT_AGENT_ID = "pegas_orchestrator";

const talkBtn = document.getElementById("talk");
const statusEl = document.getElementById("status");
const captionsEl = document.getElementById("captions");
const activeAgentEl = document.getElementById("active-agent");
const agentPipelineEl = document.getElementById("agent-pipeline");
const textForm = document.getElementById("text-form");
const textInput = document.getElementById("text-input");

const DEMO_DATA = window.PEGAS_DEMO_DATA || {
  agents: [],
  scenarios: [],
  kbCategories: [],
  notInKnowledgeBase: [],
  testData: { customers: [], otp: {}, branches: [], languages: [] },
};

const KNOWN_AGENT_IDS = new Set(DEMO_DATA.agents.map((a) => a.id));

let ws = null;
let micContext = null;
let playbackContext = null;
let recorderNode = null;
let playerNode = null;
let mediaStream = null;
let active = false;
let sessionError = false;

let currentAgentId = DEFAULT_AGENT_ID;
const visitedAgents = new Set();

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

/* ---------- Live 7-Agent Pipeline ---------- */

function renderAgentPipeline() {
  if (!agentPipelineEl) return;
  agentPipelineEl.innerHTML = "";
  for (const agent of DEMO_DATA.agents) {
    const pill = el("span", "agent-pill");
    pill.dataset.agentId = agent.id;
    pill.title = agent.id;
    pill.appendChild(el("span", "pill-dot"));
    pill.appendChild(el("span", null, agent.label));
    agentPipelineEl.appendChild(pill);
  }
  syncAgentPipelineUI();
}

function syncAgentPipelineUI() {
  if (activeAgentEl) {
    activeAgentEl.textContent = `Active agent: ${currentAgentId}`;
  }
  if (!agentPipelineEl) return;
  for (const pill of agentPipelineEl.querySelectorAll(".agent-pill")) {
    const id = pill.dataset.agentId;
    const isActive = id === currentAgentId;
    const isVisited = visitedAgents.has(id) && !isActive;
    pill.classList.toggle("is-active", isActive);
    pill.classList.toggle("is-visited", isVisited);
  }
}

function resetAgentPipeline() {
  visitedAgents.clear();
  currentAgentId = DEFAULT_AGENT_ID;
  syncAgentPipelineUI();
}

function setActiveAgent(targetAgent, fromAgent) {
  if (!targetAgent) return;
  if (fromAgent && KNOWN_AGENT_IDS.has(fromAgent)) {
    visitedAgents.add(fromAgent);
  }
  if (currentAgentId && currentAgentId !== targetAgent && KNOWN_AGENT_IDS.has(currentAgentId)) {
    visitedAgents.add(currentAgentId);
  }
  currentAgentId = targetAgent;
  if (KNOWN_AGENT_IDS.has(targetAgent)) {
    visitedAgents.add(targetAgent);
  }
  syncAgentPipelineUI();
}

/* ---------- Demo Guide Tabs & Content ---------- */

function initTabs() {
  const tabs = Array.from(document.querySelectorAll('.guide-tabs [role="tab"]'));
  if (!tabs.length) return;

  function activateTab(selectedTab) {
    for (const tab of tabs) {
      const isSelected = tab === selectedTab;
      tab.setAttribute("aria-selected", String(isSelected));
      tab.tabIndex = isSelected ? 0 : -1;
      const panelId = tab.getAttribute("aria-controls");
      const panel = panelId ? document.getElementById(panelId) : null;
      if (panel) panel.hidden = !isSelected;
    }
  }

  for (const tab of tabs) {
    tab.addEventListener("click", () => activateTab(tab));
    tab.addEventListener("keydown", (e) => {
      const idx = tabs.indexOf(tab);
      if (e.key === "ArrowRight") {
        e.preventDefault();
        const next = tabs[(idx + 1) % tabs.length];
        activateTab(next);
        next.focus();
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        const prev = tabs[(idx - 1 + tabs.length) % tabs.length];
        activateTab(prev);
        prev.focus();
      }
    });
  }
}

function renderScenarios() {
  const container = document.getElementById("scenarios-list");
  if (!container) return;
  container.innerHTML = "";

  DEMO_DATA.scenarios.forEach((scenario, index) => {
    const details = el("details", "scenario-card");
    if (index === 0) details.open = true;

    const summary = el("summary", "scenario-summary");
    const main = el("div", "scenario-summary-main");

    const titleRow = el("div", "scenario-title-row");
    titleRow.appendChild(el("span", "scenario-num", String(index + 1)));
    titleRow.appendChild(el("span", "scenario-title", scenario.title));
    if (scenario.tag) {
      titleRow.appendChild(
        el("span", `scenario-tag ${scenario.tagClass || ""}`.trim(), scenario.tag)
      );
    }
    main.appendChild(titleRow);
    main.appendChild(el("div", "scenario-goal", scenario.goal));

    summary.appendChild(main);
    summary.appendChild(el("span", "chevron", "▾"));
    details.appendChild(summary);

    const body = el("div", "scenario-body");

    if (scenario.route && scenario.route.length) {
      const routeRow = el("div", "route-row");
      routeRow.appendChild(el("span", "route-label", "Expected route"));
      scenario.route.forEach((hop, hopIdx) => {
        if (hopIdx > 0) {
          routeRow.appendChild(el("span", "route-arrow", "→"));
        }
        routeRow.appendChild(
          el("span", `route-chip kind-${hop.kind || "gate"}`, hop.label)
        );
      });
      body.appendChild(routeRow);
    }

    const stepsList = el("ol", "spoken-steps");
    scenario.steps.forEach((step, stepIdx) => {
      const li = el("li", "spoken-step");
      li.appendChild(el("span", "step-index", String(stepIdx + 1)));
      const content = el("div", "step-content");
      content.appendChild(el("span", "step-say", `“${step.say}”`));
      if (step.note) {
        content.appendChild(el("span", "step-note", step.note));
      }
      li.appendChild(content);
      stepsList.appendChild(li);
    });
    body.appendChild(stepsList);

    if (scenario.watchFor) {
      const watch = el("div", "watch-box");
      watch.appendChild(el("strong", null, "What to watch for: "));
      watch.appendChild(document.createTextNode(scenario.watchFor));
      body.appendChild(watch);
    }

    details.appendChild(body);
    container.appendChild(details);
  });

  const toggleBtn = document.getElementById("toggle-scenarios-btn");
  if (toggleBtn) {
    const syncLabel = () => {
      const cards = Array.from(container.querySelectorAll("details.scenario-card"));
      const allOpen = cards.length > 0 && cards.every((d) => d.open);
      toggleBtn.textContent = allOpen ? "Collapse all" : "Expand all";
    };
    toggleBtn.addEventListener("click", () => {
      const cards = Array.from(container.querySelectorAll("details.scenario-card"));
      const shouldOpen = !cards.every((d) => d.open);
      cards.forEach((d) => {
        d.open = shouldOpen;
      });
      syncLabel();
    });
    container.addEventListener("toggle", syncLabel, true);
    syncLabel();
  }
}

function renderKnowledgeBase() {
  const container = document.getElementById("kb-categories");
  if (container) {
    container.innerHTML = "";
    for (const category of DEMO_DATA.kbCategories) {
      const section = el("div", "kb-category");
      section.appendChild(el("h3", "kb-category-title", category.name));

      const grid = el("div", "kb-grid");
      for (const topic of category.topics) {
        const card = el("article", "kb-card");

        const head = el("div", "kb-card-head");
        head.appendChild(el("h4", "kb-card-title", topic.title));
        card.appendChild(head);

        card.appendChild(el("p", "kb-card-summary", topic.summary));

        const sample = el("div", "kb-sample");
        sample.appendChild(el("span", "kb-sample-label", "Try asking"));
        sample.appendChild(document.createTextNode(`“${topic.sample}”`));
        card.appendChild(sample);

        const factsDetails = el("details", "kb-facts");
        factsDetails.appendChild(el("summary", null, "Key facts & rates"));
        const ul = el("ul");
        for (const fact of topic.facts) {
          ul.appendChild(el("li", null, fact));
        }
        factsDetails.appendChild(ul);
        card.appendChild(factsDetails);

        grid.appendChild(card);
      }

      section.appendChild(grid);
      container.appendChild(section);
    }

    const toggleBtn = document.getElementById("toggle-kb-btn");
    if (toggleBtn) {
      const syncLabel = () => {
        const panels = Array.from(container.querySelectorAll("details.kb-facts"));
        const allOpen = panels.length > 0 && panels.every((d) => d.open);
        toggleBtn.textContent = allOpen ? "Collapse facts" : "Expand facts";
      };
      toggleBtn.addEventListener("click", () => {
        const panels = Array.from(container.querySelectorAll("details.kb-facts"));
        const shouldOpen = !panels.every((d) => d.open);
        panels.forEach((d) => {
          d.open = shouldOpen;
        });
        syncLabel();
      });
      container.addEventListener("toggle", syncLabel, true);
      syncLabel();
    }
  }

  const oosBox = document.getElementById("kb-out-of-scope");
  if (oosBox && DEMO_DATA.notInKnowledgeBase.length) {
    oosBox.innerHTML = "";
    oosBox.appendChild(el("strong", null, "Not in the Knowledge Base: "));
    oosBox.appendChild(
      document.createTextNode(
        "Asking about topics below should trigger an honest “I don't have that information” response instead of guessed rates."
      )
    );
    const chips = el("div", "out-of-scope-chips");
    for (const item of DEMO_DATA.notInKnowledgeBase) {
      chips.appendChild(el("span", "oos-chip", item));
    }
    oosBox.appendChild(chips);
  }
}

function renderTestData() {
  const container = document.getElementById("testdata-sections");
  if (!container) return;
  container.innerHTML = "";
  const td = DEMO_DATA.testData;

  // 1. Mock Customers
  const custSection = el("div");
  custSection.appendChild(el("h3", "td-section-title", "Mock Customer Profiles"));
  const profilesGrid = el("div", "profiles-grid");

  for (const cust of td.customers) {
    const card = el("article", "profile-card");
    const head = el("div", "profile-head");
    head.appendChild(el("h4", "profile-name", cust.fullName));
    head.appendChild(
      el(
        "span",
        `tier-badge ${cust.tierStyle === "silver" ? "silver" : ""}`.trim(),
        cust.tier
      )
    );
    card.appendChild(head);

    const dl = el("dl", "kv-grid");
    const rows = [
      ["DOB", `${cust.dob} (${cust.dobSpoken})`],
      ["Phone", cust.phone],
      ["Postal", cust.postal],
      ["Email", cust.email],
      ["Home Branch", cust.homeBranch],
    ];
    for (const [k, v] of rows) {
      dl.appendChild(el("dt", null, k));
      const dd = el("dd");
      if (k === "DOB" || k === "Phone" || k === "Postal") {
        const primary = k === "DOB" ? cust.dob : v;
        dd.appendChild(el("code", null, primary));
        if (k === "DOB") {
          dd.appendChild(document.createTextNode(` · ${cust.dobSpoken}`));
        }
      } else {
        dd.textContent = v;
      }
      dl.appendChild(dd);
    }
    card.appendChild(dl);

    const accBox = el("div", "accounts-box");
    accBox.appendChild(el("span", "accounts-title", "Accounts & Balances"));
    for (const acc of cust.accounts) {
      const row = el("div", "account-row");
      const left = el("span", "account-type");
      left.textContent = `${acc.type} (${acc.masked})`;
      if (acc.meta) {
        left.appendChild(el("span", "account-meta", acc.meta));
      }
      row.appendChild(left);
      row.appendChild(
        el(
          "span",
          `account-bal ${acc.negative ? "negative" : ""}`.trim(),
          acc.balance
        )
      );
      accBox.appendChild(row);
    }
    card.appendChild(accBox);
    profilesGrid.appendChild(card);
  }
  custSection.appendChild(profilesGrid);
  container.appendChild(custSection);

  // 2. OTP & Languages
  const authSection = el("div");
  authSection.appendChild(
    el("h3", "td-section-title", "2-Step MFA & Supported Languages")
  );
  const authGrid = el("div", "info-grid");

  const otpCard = el("div", "info-card");
  otpCard.appendChild(el("h4", null, "Mock OTP Verification"));
  const otpLine = el("p");
  otpLine.appendChild(document.createTextNode("Code: "));
  otpLine.appendChild(el("code", null, td.otp.code || "123456"));
  otpCard.appendChild(otpLine);
  otpCard.appendChild(el("p", null, `Channels: ${td.otp.channels}`));
  otpCard.appendChild(el("p", null, td.otp.maxAttempts));
  otpCard.appendChild(el("p", null, td.otp.note));
  authGrid.appendChild(otpCard);

  const langCard = el("div", "info-card");
  langCard.appendChild(el("h4", null, "Mandatory Language Gate"));
  for (const lang of td.languages) {
    const line = el("p");
    line.appendChild(el("code", null, lang.code));
    line.appendChild(document.createTextNode(` — ${lang.label}`));
    langCard.appendChild(line);
  }
  authGrid.appendChild(langCard);

  authSection.appendChild(authGrid);
  container.appendChild(authSection);

  // 3. Branches
  const branchSection = el("div");
  branchSection.appendChild(el("h3", "td-section-title", "Pegas Bank Branches"));
  const branchGrid = el("div", "info-grid");
  for (const b of td.branches) {
    const card = el("div", "info-card");
    const h4 = el("h4");
    h4.appendChild(el("code", null, b.code));
    h4.appendChild(document.createTextNode(` ${b.name}`));
    card.appendChild(h4);
    card.appendChild(el("p", null, b.address));
    card.appendChild(el("span", "branch-hours", b.hours));
    branchGrid.appendChild(card);
  }
  branchSection.appendChild(branchGrid);
  container.appendChild(branchSection);
}

/* ---------- Live Voice & WebSocket Console ---------- */

function setStatus(text, live) {
  statusEl.textContent = text;
  talkBtn.classList.toggle("live", !!live);
}

function appendCaption(who, text) {
  const line = document.createElement("div");
  if (who === "system") {
    line.className = "system";
    line.textContent = text;
  } else {
    line.className = who === "you" ? "you" : "agent";
    line.textContent = (who === "you" ? "You: " : "Pegas: ") + text;
  }
  captionsEl.appendChild(line);
  captionsEl.scrollTop = captionsEl.scrollHeight;
}

function floatToPcm16(float32) {
  const out = new Int16Array(float32.length);
  for (let i = 0; i < float32.length; i++) {
    const s = Math.max(-1, Math.min(1, float32[i]));
    out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  return out;
}

function pcm16ToFloat(int16) {
  const out = new Float32Array(int16.length);
  for (let i = 0; i < int16.length; i++) out[i] = int16[i] / 0x8000;
  return out;
}

function base64ToArrayBuffer(b64) {
  const binary = atob(b64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes.buffer;
}

function arrayBufferToBase64(buffer) {
  let binary = "";
  const bytes = new Uint8Array(buffer);
  for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
  return btoa(binary);
}

async function start(withMic = true) {
  active = true;
  sessionError = false;
  talkBtn.textContent = "End call";
  captionsEl.innerHTML = "";
  resetAgentPipeline();
  setStatus("connecting to Pegas Bank Live…", false);

  const userId = Math.random().toString(36).slice(2);
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws/${userId}`);

  ws.onopen = async () => {
    if (!withMic) {
      setStatus("connected (text mode)", true);
      return;
    }
    try {
      await setupAudio();
      setStatus("live call active — speak or type below (barge-in enabled)", true);
    } catch (err) {
      console.error("Audio setup failed:", err);
      const denied =
        err && (err.name === "NotAllowedError" || err.name === "SecurityError");
      const msg = denied
        ? "Microphone blocked — continuing in text mode (or allow mic access)."
        : "Audio setup failed — continuing in text mode.";
      setStatus(msg, true);
    }
  };

  ws.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    if (msg.type === "audio") {
      const pcm = new Int16Array(base64ToArrayBuffer(msg.data));
      playerNode?.port.postMessage(pcm16ToFloat(pcm));
    } else if (msg.type === "interrupted") {
      playerNode?.port.postMessage("clear");
    } else if (msg.type === "input_transcript" && msg.text) {
      appendCaption("you", msg.text);
    } else if (msg.type === "output_transcript" && msg.text) {
      if (msg.author && msg.author !== DEFAULT_AGENT_ID && KNOWN_AGENT_IDS.has(msg.author)) {
        setActiveAgent(msg.author);
      }
      appendCaption("agent", msg.text);
    } else if (msg.type === "agent_transfer" && (msg.to_agent || msg.agent)) {
      const target = msg.to_agent || msg.agent;
      setActiveAgent(target, msg.from_agent);
      appendCaption("system", `[Routed to ${target}]`);
    } else if (msg.type === "error") {
      sessionError = true;
      setStatus(msg.message || "Live session error", false);
    }
  };

  ws.onclose = () => {
    if (active && !sessionError) setStatus("call ended", false);
    teardown();
  };
  ws.onerror = () => setStatus("connection error", false);
}

async function setupAudio() {
  playbackContext = new AudioContext({ sampleRate: OUTPUT_SAMPLE_RATE });
  await playbackContext.audioWorklet.addModule("/pcm-player-processor.js");
  playerNode = new AudioWorkletNode(playbackContext, "pcm-player-processor");
  playerNode.connect(playbackContext.destination);

  micContext = new AudioContext({ sampleRate: INPUT_SAMPLE_RATE });
  await micContext.audioWorklet.addModule("/pcm-recorder-processor.js");
  mediaStream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
  });
  const source = micContext.createMediaStreamSource(mediaStream);
  recorderNode = new AudioWorkletNode(micContext, "pcm-recorder-processor");
  recorderNode.port.onmessage = (event) => {
    if (ws?.readyState !== WebSocket.OPEN) return;
    const pcm16 = floatToPcm16(event.data);
    ws.send(
      JSON.stringify({ type: "audio", data: arrayBufferToBase64(pcm16.buffer) })
    );
  };
  source.connect(recorderNode);
}

function teardown() {
  mediaStream?.getTracks().forEach((t) => t.stop());
  recorderNode?.disconnect();
  playerNode?.disconnect();
  micContext?.close();
  playbackContext?.close();
  recorderNode = playerNode = micContext = playbackContext = mediaStream = null;
  active = false;
  talkBtn.textContent = "Start call";
}

function stop() {
  ws?.close();
  setStatus("Click to start a live voice call or send a text message below.", false);
}

talkBtn?.addEventListener("click", () => (active ? stop() : start(true)));

textForm?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = textInput.value.trim();
  if (!text) return;
  textInput.value = "";

  if (!ws || ws.readyState !== WebSocket.OPEN) {
    await start(false);
    await new Promise((resolve) => {
      const check = setInterval(() => {
        if (ws && ws.readyState === WebSocket.OPEN) {
          clearInterval(check);
          resolve();
        }
      }, 50);
    });
  }
  appendCaption("you", text);
  ws.send(JSON.stringify({ type: "text", data: text }));
});

/* ---------- Bootstrap Static Demo Guide ---------- */

renderAgentPipeline();
initTabs();
renderScenarios();
renderKnowledgeBase();
renderTestData();
