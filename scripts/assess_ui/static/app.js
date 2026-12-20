/* 摸底卷前端：一屏一题。答案只存本地 state，提交后由服务端校验并落盘 answers.json。 */
const IDK = "__idk__";
const $ = (id) => document.getElementById(id);

let pack = { meta: {}, questions: [] };
let answers = {};        // id -> { value, confidence }
let index = 0;
let token = "";                     // 页面自取，提交时带回（防 CSRF，不靠 Origin）
let storeKey = "assess_ui_draft";   // 草稿存本地，刷新/提交失败都不丢

function loadDraft() {
  try { return JSON.parse(localStorage.getItem(storeKey) || "{}"); } catch { return {}; }
}
function saveDraft() {
  try { localStorage.setItem(storeKey, JSON.stringify({ index, answers })); } catch { /* 隐私模式忽略 */ }
}
function clearDraft() {
  try { localStorage.removeItem(storeKey); } catch { /* ignore */ }
}

/* ---------------------------------------------------------------- boot */

async function boot() {
  try {
    const [q, st] = await Promise.all([
      fetch("/api/questions").then((r) => r.json()),
      fetch("/api/state").then((r) => r.json()),
    ]);
    if (q.error) throw new Error(q.error);
    pack = q;
    token = q.token || "";
    storeKey = "assess_ui_draft:" + (pack.meta.title || "pack");
    const draft = loadDraft();
    if (draft.answers && Object.keys(draft.answers).length) {
      answers = draft.answers;
      index = Math.min(draft.index || 0, Math.max(pack.questions.length - 1, 0));
    }
    (st.saved ? Object.values(st.saved) : []).forEach((a) => {
      answers[a.id] = { value: a.value, confidence: a.confidence || "sure" };
    });
    if (st.submitted) {
      showDone(`这份答卷已经在 ${st.submitted_at} 提交过了（${st.answered}/${st.total}）。重新提交会覆盖。`);
      return;
    }
    $("quiz-title").textContent = pack.meta.title || "摸底卷";
    $("quiz-sub").textContent = pack.meta.subtitle || "一屏一题 · 不会就点不会 · 25 分钟内答完";
    $("question-card").hidden = false;
    render();
  } catch (err) {
    $("quiz-sub").textContent = "题库读不到：" + err.message;
  }
}

/* ---------------------------------------------------------------- render */

function current() { return pack.questions[index]; }

function render() {
  const q = current();
  if (!q) return;
  const total = pack.questions.length;
  $("counter").textContent = `${index + 1} / ${total}`;
  $("bar").style.width = `${((index + 1) / total) * 100}%`;
  $("q-dim").textContent = q.dim || "—";
  $("q-point").textContent = q.point || "";
  $("q-prompt").textContent = q.prompt;
  $("q-hint").textContent = q.hint || "";

  const body = $("q-body");
  body.innerHTML = "";
  const saved = answers[q.id] || { value: undefined, confidence: "sure" };
  const value = saved.value;

  if (q.kind === "choice") {
    q.options.forEach((opt, i) => body.appendChild(optionRow(q, opt, value === opt, i + 1, false)));
  } else if (q.kind === "multi") {
    const picked = Array.isArray(value) ? value : [];
    q.options.forEach((opt, i) => body.appendChild(optionRow(q, opt, picked.includes(opt), i + 1, true)));
  } else if (q.kind === "scale") {
    const wrap = document.createElement("div");
    wrap.className = "scale";
    (q.options || ["不熟", "见过", "会用"]).forEach((opt, i) => {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = `${i + 1}. ${opt}`;
      if (value === opt) b.classList.add("is-on");
      b.onclick = () => setValue(q, opt);
      wrap.appendChild(b);
    });
    body.appendChild(wrap);
  } else {
    const ta = document.createElement(q.kind === "short" ? "input" : "textarea");
    if (q.kind === "short") ta.type = "text";
    ta.className = q.kind === "code" ? "code" : "restate";
    ta.placeholder = q.placeholder || "";
    ta.value = typeof value === "string" && value !== IDK ? value : "";
    ta.oninput = () => setValue(q, ta.value, true);
    body.appendChild(ta);
  }

  // 置信度 + 不会
  const conf = saved.confidence || "sure";
  document.querySelectorAll(".conf-btn").forEach((b) => {
    b.classList.toggle("is-on", b.dataset.conf === conf);
  });
  $("idk").classList.toggle("is-on", value === IDK);

  // 导航
  $("prev").disabled = index === 0;
  const last = index === pack.questions.length - 1;
  $("next").hidden = last;
  $("submit").hidden = !last;
  $("status").textContent = "";
}

function optionRow(q, opt, on, keyNum, multi) {
  const label = document.createElement("label");
  label.className = "opt" + (on ? " is-on" : "");
  const input = document.createElement("input");
  input.type = multi ? "checkbox" : "radio";
  input.name = q.id;
  input.checked = on;
  input.onchange = () => {
    if (multi) {
      const cur = Array.isArray(answers[q.id]?.value) ? [...answers[q.id].value] : [];
      const i = cur.indexOf(opt);
      if (i >= 0) cur.splice(i, 1); else cur.push(opt);
      setValue(q, cur);
    } else {
      setValue(q, opt);
      // 单选题自动进下一题（最后一题不跳）
      if (index < pack.questions.length - 1) setTimeout(next, 120);
    }
  };
  const k = document.createElement("span");
  k.className = "key";
  k.textContent = keyNum <= 9 ? String(keyNum) : "";
  const t = document.createElement("span");
  t.className = "txt";
  t.textContent = opt;
  label.append(input, k, t);
  return label;
}

/* ---------------------------------------------------------------- state */

function setValue(q, value, quiet) {
  const prev = answers[q.id] || {};
  answers[q.id] = { value, confidence: prev.confidence || "sure" };
  saveDraft();
  if (quiet) {
    $("idk").classList.toggle("is-on", value === IDK);
  } else {
    render();
  }
}

function setConfidence(conf) {
  const q = current();
  const cur = answers[q.id] || { value: undefined };
  answers[q.id] = { value: cur.value, confidence: conf };
  saveDraft();
  document.querySelectorAll(".conf-btn").forEach((b) => b.classList.toggle("is-on", b.dataset.conf === conf));
}

function markIdk() {
  const q = current();
  const cur = answers[q.id] || { confidence: "sure" };
  answers[q.id] = { value: cur.value === IDK ? undefined : IDK, confidence: "sure" };
  saveDraft();
  render();
}

/* ---------------------------------------------------------------- nav */

function next() {
  const q = current();
  const a = answers[q.id];
  if (q.required && (!a || a.value === undefined || a.value === "" || (Array.isArray(a.value) && !a.value.length))) {
    $("status").textContent = "这题还没答：不会就点「不会 / 没接触」。";
    return;
  }
  if (index < pack.questions.length - 1) {
    index += 1;
    saveDraft();
    render();
  }
}

function prev() {
  if (index > 0) {
    index -= 1;
    render();
  }
}

async function submit() {
  const pending = pack.questions.filter((q) => {
    if (!q.required) return false;
    const a = answers[q.id];
    return !a || a.value === undefined || a.value === "" || (Array.isArray(a.value) && !a.value.length);
  });
  if (pending.length) {
    $("status").textContent = `还有 ${pending.length} 题没答：${pending.map((q) => q.id).join("、")}`;
    index = pack.questions.indexOf(pending[0]);
    render();
    return;
  }
  const payload = {
    answers: Object.entries(answers)
      .filter(([, a]) => a.value !== undefined && a.value !== "")
      .map(([id, a]) => ({ id, value: a.value, confidence: a.confidence })),
  };
  const res = await fetch("/api/answers", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Assess-Token": token },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) {
    $("status").textContent = `没提交成功（${res.status}）：${data.error || "看服务器日志"} · 你的答案已存在本地，刷新也不丢`;
    return;
  }
  clearDraft();
  showDone(`已写入 ${data.path}（${data.answers} 题）。`);
}

function showDone(text) {
  $("question-card").hidden = true;
  document.querySelector(".nav").hidden = true;
  $("done").hidden = false;
  $("done-text").textContent = text;
}

/* ---------------------------------------------------------------- keys */

document.addEventListener("keydown", (e) => {
  if (e.target.matches("input[type=text], textarea")) return;
  const q = current();
  if (!q) return;
  if (/^[1-9]$/.test(e.key) && (q.kind === "choice" || q.kind === "scale" || q.kind === "multi")) {
    const i = Number(e.key) - 1;
    if (q.options && q.options[i] !== undefined) {
      if (q.kind === "multi") {
        const cur = Array.isArray(answers[q.id]?.value) ? [...answers[q.id].value] : [];
        const at = cur.indexOf(q.options[i]);
        if (at >= 0) cur.splice(at, 1); else cur.push(q.options[i]);
        setValue(q, cur);
      } else {
        setValue(q, q.options[i]);
        if (index < pack.questions.length - 1) setTimeout(next, 120);
      }
    }
  }
  if (e.key === "ArrowRight") next();
  if (e.key === "ArrowLeft") prev();
});

$("next").onclick = next;
$("prev").onclick = prev;
$("submit").onclick = submit;
$("idk").onclick = markIdk;
document.querySelectorAll(".conf-btn").forEach((b) => {
  b.onclick = () => setConfidence(b.dataset.conf);
});

boot();