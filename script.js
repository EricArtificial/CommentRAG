const state = {
  messages: [],
  lastResults: [],
  status: null,
  mode: "eldercare_needs",
  modes: {},
  llmModel: "deepseek_v4_flash",
  llmModels: {},
};

const API_BASE = (() => {
  if (window.API_BASE) return window.API_BASE.replace(/\/$/, "");
  if (window.location.protocol === "file:") return "http://127.0.0.1:8000";
  return "";
})();

const els = {
  dataStatus: document.getElementById("dataStatus"),
  resetBtn: document.getElementById("resetBtn"),
  modeSwitcher: document.getElementById("modeSwitcher"),
  sampleStack: document.getElementById("sampleStack"),
  personaSelect: document.getElementById("personaSelect"),
  personaSummary: document.getElementById("personaSummary"),
  modelSelect: document.getElementById("modelSelect"),
  voiceLangSelect: document.getElementById("voiceLangSelect"),
  progressCard: document.querySelector(".progress-card"),
  progressLabel: document.getElementById("progressLabel"),
  progressDetail: document.getElementById("progressDetail"),
  topK: document.getElementById("topK"),
  topKValue: document.getElementById("topKValue"),
  exportBtn: document.getElementById("exportBtn"),
  messages: document.getElementById("messages"),
  composer: document.getElementById("composer"),
  questionInput: document.getElementById("questionInput"),
  micBtn: document.getElementById("micBtn"),
  sendBtn: document.getElementById("sendBtn"),
  hint: document.getElementById("hint"),
  evidenceGrid: document.getElementById("evidenceGrid"),
};

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function renderInlineMarkdown(text) {
  let html = escapeHtml(text);
  html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
  html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  html = html.replace(/\*([^*]+)\*/g, "<em>$1</em>");
  html = html.replace(
    /\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g,
    '<a href="$2" target="_blank" rel="noreferrer">$1</a>',
  );
  return html;
}

function renderMarkdown(value) {
  const lines = String(value ?? "").replace(/\r\n/g, "\n").split("\n");
  const blocks = [];
  let paragraph = [];
  let listItems = [];

  const parseTableRow = (line) => {
    const trimmed = line.trim().replace(/^\|/, "").replace(/\|$/, "");
    return trimmed.split("|").map((cell) => cell.trim());
  };

  const isTableSeparator = (line) => {
    const cells = parseTableRow(line);
    return cells.length > 0 && cells.every((cell) => /^:?-{3,}:?$/.test(cell));
  };

  const flushParagraph = () => {
    if (!paragraph.length) return;
    blocks.push(`<p>${renderInlineMarkdown(paragraph.join(" "))}</p>`);
    paragraph = [];
  };

  const flushList = () => {
    if (!listItems.length) return;
    blocks.push(`<ul>${listItems.map((item) => `<li>${renderInlineMarkdown(item)}</li>`).join("")}</ul>`);
    listItems = [];
  };

  for (let index = 0; index < lines.length; index += 1) {
    const rawLine = lines[index];
    const line = rawLine.trim();
    if (!line) {
      flushParagraph();
      flushList();
      continue;
    }

    const nextLine = String(lines[index + 1] ?? "").trim();
    if (line.includes("|") && nextLine.includes("|") && isTableSeparator(nextLine)) {
      flushParagraph();
      flushList();
      const headers = parseTableRow(line);
      const rows = [];
      index += 2;
      while (index < lines.length) {
        const rowLine = lines[index].trim();
        if (!rowLine || !rowLine.includes("|")) {
          index -= 1;
          break;
        }
        const cells = parseTableRow(rowLine);
        if (cells.length !== headers.length) {
          index -= 1;
          break;
        }
        rows.push(cells);
        index += 1;
      }
      const head = headers.map((cell) => `<th>${renderInlineMarkdown(cell)}</th>`).join("");
      const body = rows.map(
        (row) => `<tr>${row.map((cell) => `<td>${renderInlineMarkdown(cell)}</td>`).join("")}</tr>`,
      ).join("");
      blocks.push(`<div class="markdown-table-wrap"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`);
      continue;
    }

    const heading = line.match(/^(#{1,3})\s+(.+)$/);
    if (heading) {
      flushParagraph();
      flushList();
      const level = heading[1].length + 2;
      blocks.push(`<h${level}>${renderInlineMarkdown(heading[2])}</h${level}>`);
      continue;
    }

    const bullet = line.match(/^[-*]\s+(.+)$/);
    if (bullet) {
      flushParagraph();
      listItems.push(bullet[1]);
      continue;
    }

    const numbered = line.match(/^\d+[.)]\s+(.+)$/);
    if (numbered) {
      flushParagraph();
      listItems.push(numbered[1]);
      continue;
    }

    flushList();
    paragraph.push(line);
  }

  flushParagraph();
  flushList();
  return blocks.join("");
}

function trimText(value, limit = 260) {
  const text = String(value ?? "").replace(/\s+/g, " ").trim();
  return text.length > limit ? `${text.slice(0, limit - 1)}...` : text;
}

async function apiGet(path) {
  const response = await fetch(`${API_BASE}${path}`);
  if (!response.ok) {
    const detail = await readError(response);
    throw new Error(detail);
  }
  return response.json();
}

async function apiPost(path, body) {
  const response = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    const detail = await readError(response);
    throw new Error(detail);
  }
  return response.json();
}

async function readError(response) {
  try {
    const data = await response.json();
    return data.detail || response.statusText;
  } catch {
    return response.statusText;
  }
}

function updateMetrics() {
  const status = state.status || {};
  els.dataStatus.textContent = status.comments ? `${Number(status.comments).toLocaleString()} 条数据已索引` : "Backend not ready";
}

function currentMode() {
  return state.modes[state.mode] || {};
}

function renderModeSwitcher() {
  els.modeSwitcher.innerHTML = Object.values(state.modes).map((mode) => `
    <button
      class="mode-card ${mode.key === state.mode ? "is-active" : ""}"
      type="button"
      data-mode="${escapeHtml(mode.key)}"
      aria-pressed="${mode.key === state.mode}"
    >
      <span class="mode-card-title">${escapeHtml(mode.label)}</span>
      <span class="mode-card-description">${escapeHtml(mode.description)}</span>
      <span class="mode-card-meta">
        ${Number(mode.dataset_records || 0).toLocaleString()} 条数据
        ${mode.dataset_sources ? ` · ${Number(mode.dataset_sources).toLocaleString()} 个来源` : ""}
      </span>
    </button>
  `).join("");
}

function renderSampleQuestions() {
  const mode = currentMode();
  els.sampleStack.innerHTML = (mode.sample_questions || []).map(
    (question) => `<button class="sample-question" type="button">${escapeHtml(question)}</button>`,
  ).join("");
}

function applyModeCopy() {
  const mode = currentMode();
  els.questionInput.placeholder = mode.placeholder || "请输入问题…";
  renderModeSwitcher();
  renderSampleQuestions();
}

function setProgress(label, detail, mode = "ready") {
  els.progressLabel.textContent = label;
  els.progressDetail.textContent = detail;
  els.progressCard.classList.toggle("is-working", mode === "working");
  els.progressCard.classList.toggle("is-error", mode === "error");
}

function addMessage(role, text) {
  state.messages.push({ role, text, time: new Date().toISOString() });
  renderMessages();
  return state.messages.length - 1;
}

function updateMessage(index, text) {
  if (!state.messages[index]) return;
  state.messages[index].text = text;
  renderMessages();
}

function renderMessages() {
  els.messages.innerHTML = state.messages.map((message) => {
    const content = message.role === "agent" ? renderMarkdown(message.text) : escapeHtml(message.text);
    return `<div class="message ${message.role}">${content}</div>`;
  }).join("");
  els.messages.scrollTop = els.messages.scrollHeight;
}

function renderEvidence(results) {
  state.lastResults = Array.isArray(results) ? results : [];
  updateMetrics();

  if (!state.lastResults.length) {
    els.evidenceGrid.innerHTML = `<div class="empty-state">Ask a question to retrieve evidence.</div>`;
    return;
  }

  els.evidenceGrid.innerHTML = state.lastResults.map((item, index) => {
    const title = trimText(item.topic || item.clean_text || item.text || "Retrieved evidence", 140);
    const text = trimText(item.clean_text || item.text, 520);
    const score = Number(item.score || 0).toFixed(3);
    return `
      <details class="evidence-item">
        <summary>
          <span class="evidence-rank">#${index + 1}</span>
          <span class="evidence-title">${escapeHtml(title)}</span>
          <span class="evidence-score">${score}</span>
        </summary>
        <div class="evidence-body">
          <p>${escapeHtml(text)}</p>
          <div class="evidence-meta">
            <span>${escapeHtml(item.source || "Unknown source")}</span>
            <span>${escapeHtml(item.source_type || "Unspecified type")}</span>
            <span>${escapeHtml(item.author_or_group || "Unknown group")}</span>
            <span>${escapeHtml(item.date || "")}</span>
          </div>
        </div>
      </details>
    `;
  }).join("");
}

function resizeInput() {
  els.questionInput.style.height = "auto";
  els.questionInput.style.height = `${Math.min(els.questionInput.scrollHeight, 150)}px`;
}

function updateSendState() {
  els.sendBtn.disabled = els.questionInput.value.trim().length === 0 || els.sendBtn.dataset.busy === "true";
}

function updateRangeAppearance() {
  const min = Number(els.topK.min || 0);
  const max = Number(els.topK.max || 100);
  const value = Number(els.topK.value || min);
  const progress = max === min ? 0 : ((value - min) / (max - min)) * 100;
  els.topK.style.setProperty("--range-progress", `${progress}%`);
}

function setBusy(isBusy) {
  els.sendBtn.dataset.busy = isBusy ? "true" : "false";
  els.questionInput.disabled = isBusy;
  els.hint.textContent = isBusy ? "Embedding query locally and retrieving evidence..." : "";
  if (isBusy) {
    setProgress("Embedding", "Preparing local retrieval", "working");
  }
  updateSendState();
}

async function retrieveEvidence(question) {
  setProgress("Retrieving", `Preparing ${els.topK.value} comments`, "working");
  const data = await apiPost("/api/ask", {
    question,
    mode: state.mode,
    llm_model: state.llmModel,
    persona: els.personaSelect.value,
    top_k: Number(els.topK.value),
    generate: false,
  });
  renderEvidence(data.results);
  setProgress("Comments ready", `${state.lastResults.length} comments packaged`, "working");
  els.hint.textContent = "Comments are ready. Generating answer...";
}

async function generateAnswer(question) {
  setProgress("Generating", "Streaming grounded answer", "working");
  const messageIndex = addMessage("agent", "");
  const evidence = state.lastResults.slice(0, Number(els.topK.value)).map((item, index) => ({
    rank: item.rank || index + 1,
    score: Number(item.score || 0),
    source: item.source || "",
    source_type: item.source_type || "",
    topic: item.topic || "",
    date: item.date || "",
    clean_text: item.clean_text || item.text || "",
  }));
  const response = await fetch(`${API_BASE}/api/ask/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question,
      mode: state.mode,
      llm_model: state.llmModel,
      persona: els.personaSelect.value,
      top_k: Number(els.topK.value),
      generate: true,
      evidence,
    }),
  });

  if (!response.ok) {
    const detail = await readError(response);
    throw new Error(detail);
  }

  const reader = response.body?.getReader();
  if (!reader) {
    const text = await response.text();
    updateMessage(messageIndex, text);
    setProgress("Complete", "Answer stream finished", "ready");
    els.hint.textContent = "Generated from embedded retrieval results.";
    return;
  }

  const decoder = new TextDecoder();
  let answer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    answer += decoder.decode(value, { stream: true });
    updateMessage(messageIndex, answer);
  }
  answer += decoder.decode();
  updateMessage(messageIndex, answer || "Doubao Ark returned an empty response.");
  setProgress("Complete", "Answer stream finished", "ready");
  els.hint.textContent = "Generated from embedded retrieval results.";
}

async function submitQuestion(question) {
  const cleanQuestion = question.trim();
  if (!cleanQuestion || els.sendBtn.dataset.busy === "true") return;

  addMessage("user", cleanQuestion);
  els.questionInput.value = "";
  resizeInput();
  setBusy(true);

  try {
    await retrieveEvidence(cleanQuestion);
    await generateAnswer(cleanQuestion);
  } catch (error) {
    addMessage("agent", `Request failed: ${error.message}`);
    setProgress("Request failed", error.message, "error");
    els.hint.textContent = "Backend request failed.";
  } finally {
    setBusy(false);
  }
}

function resetChat() {
  state.messages = [];
  state.lastResults = [];
  renderMessages();
  renderEvidence([]);
  setProgress("Ready", "Waiting for a question", "ready");
  addMessage("agent", currentMode().welcome || "请选择功能并输入问题。");
}

function exportNotes() {
  const lines = state.messages.map((message) => `${message.role.toUpperCase()}: ${message.text}`);
  if (state.lastResults.length) {
    lines.push("\nRETRIEVED EVIDENCE:");
    state.lastResults.forEach((item, index) => {
      lines.push(`${index + 1}. ${item.source} | ${item.topic}\n${item.clean_text || item.text}`);
    });
  }
  const blob = new Blob([lines.join("\n\n")], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${state.mode}-notes.txt`;
  link.click();
  URL.revokeObjectURL(url);
}

function getVoiceRecognitionLang() {
  const selectedLang = els.voiceLangSelect?.value || "zh-CN";
  if (selectedLang !== "auto") return selectedLang;
  return /[\u4e00-\u9fff]/.test(els.questionInput.value) ? "zh-CN" : "en-US";
}

function getVoiceLanguageLabel(lang) {
  if (lang === "zh-CN") return "中文普通话";
  if (lang === "en-US") return "English";
  return lang;
}

function setupVoiceInput() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    els.micBtn.disabled = true;
    els.hint.textContent = "Voice input is not available in this browser. You can still type.";
    return;
  }

  const recognition = new SpeechRecognition();
  let finalTranscript = "";
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.lang = getVoiceRecognitionLang();

  recognition.onstart = () => {
    els.micBtn.classList.add("listening");
    els.micBtn.setAttribute("aria-label", "Stop voice input");
    els.hint.textContent = `Listening in ${getVoiceLanguageLabel(recognition.lang)}...`;
    finalTranscript = els.questionInput.value ? `${els.questionInput.value} ` : "";
  };

  recognition.onend = () => {
    els.micBtn.classList.remove("listening");
    els.micBtn.setAttribute("aria-label", "Start voice input");
    els.hint.textContent = els.questionInput.value.trim() ? "Ready to send." : "";
    updateSendState();
  };

  recognition.onerror = (event) => {
    els.hint.textContent = event.error ? `Voice error: ${event.error}` : "Voice input stopped.";
  };

  recognition.onresult = (event) => {
    let interimTranscript = "";
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const spoken = event.results[i][0].transcript;
      if (event.results[i].isFinal) {
        finalTranscript += `${spoken} `;
      } else {
        interimTranscript += spoken;
      }
    }
    els.questionInput.value = (finalTranscript + interimTranscript).trim();
    resizeInput();
    updateSendState();
  };

  els.micBtn.addEventListener("click", () => {
    if (els.micBtn.classList.contains("listening")) {
      recognition.stop();
    } else {
      recognition.lang = getVoiceRecognitionLang();
      try {
        recognition.start();
      } catch (error) {
        els.hint.textContent = error.message ? `Voice input could not start: ${error.message}` : "Voice input could not start.";
      }
    }
  });
}

function bindEvents() {
  els.modeSwitcher.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-mode]");
    if (!button || button.dataset.mode === state.mode || els.sendBtn.dataset.busy === "true") return;
    state.mode = button.dataset.mode;
    applyModeCopy();
    resetChat();
    try {
      await initStatus();
    } catch (error) {
      setProgress("知识库加载失败", error.message, "error");
    }
  });
  els.sampleStack.addEventListener("click", (event) => {
    const button = event.target.closest(".sample-question");
    if (!button) return;
    els.questionInput.value = button.textContent.trim();
    resizeInput();
    updateSendState();
    els.questionInput.focus();
  });
  els.personaSelect.addEventListener("change", () => {
    const option = els.personaSelect.selectedOptions[0];
    els.personaSummary.textContent = option?.dataset.description || "Eldercare analysis persona";
  });
  els.modelSelect.addEventListener("change", () => {
    state.llmModel = els.modelSelect.value;
  });
  els.topK.addEventListener("input", () => {
    els.topKValue.textContent = els.topK.value;
    updateRangeAppearance();
  });
  els.questionInput.addEventListener("input", () => {
    resizeInput();
    updateSendState();
  });
  els.questionInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submitQuestion(els.questionInput.value);
    }
  });
  els.composer.addEventListener("submit", (event) => {
    event.preventDefault();
    submitQuestion(els.questionInput.value);
  });
  els.resetBtn.addEventListener("click", resetChat);
  els.exportBtn.addEventListener("click", exportNotes);
}

async function initPersonas() {
  const data = await apiGet("/api/personas");
  els.personaSelect.innerHTML = "";
  data.personas.forEach((persona) => {
    const option = document.createElement("option");
    option.value = persona.value;
    option.textContent = persona.label;
    option.dataset.description = persona.description;
    els.personaSelect.appendChild(option);
  });
  els.personaSelect.value = "General eldercare needs analyst";
  els.personaSummary.textContent = els.personaSelect.selectedOptions[0]?.dataset.description || "Eldercare analysis persona";
}

async function initModels() {
  const data = await apiGet("/api/models");
  state.llmModel = data.default;
  state.llmModels = Object.fromEntries(data.models.map((model) => [model.key, model]));
  els.modelSelect.innerHTML = "";
  data.models.forEach((model) => {
    const option = document.createElement("option");
    option.value = model.key;
    option.textContent = model.label;
    option.disabled = !model.available;
    els.modelSelect.appendChild(option);
  });
  els.modelSelect.value = state.llmModel;
}

async function initStatus() {
  setProgress("Loading data", "Checking local embedding index", "working");
  state.status = await apiGet(`/api/status?mode=${encodeURIComponent(state.mode)}`);
  els.topK.min = state.status.packaged_comments_min;
  els.topK.max = state.status.packaged_comments_max;
  els.topK.value = state.status.packaged_comments_default;
  els.topKValue.textContent = els.topK.value;
  updateRangeAppearance();
  updateMetrics();
  setProgress("Ready", `${Number(state.status.comments || 0).toLocaleString()} 条数据已索引`, "ready");
}

async function initModes() {
  const data = await apiGet("/api/modes");
  state.mode = data.default;
  state.modes = Object.fromEntries(data.modes.map((mode) => [mode.key, mode]));
  applyModeCopy();
}

async function init() {
  bindEvents();
  setupVoiceInput();
  try {
    await initModes();
    resetChat();
    await initPersonas();
    await initModels();
    await initStatus();
  } catch (error) {
    els.dataStatus.textContent = "Backend unavailable";
    setProgress("Backend unavailable", error.message, "error");
    addMessage("agent", `Backend is not ready: ${error.message}`);
  }
}

init();
