"use strict";

const $ = id => document.getElementById(id);
const sampleNames = [
  "01-api.pdf", "02-billing.docx", "03-ops.txt", "04-copy.pdf",
  "05-scan.pdf", "06-note.txt", "07-coordination.txt"
];
const boardUrls = new Map([
  ["Wellfound", "https://wellfound.com/recruit/overview"],
  ["We Work Remotely", "https://weworkremotely.com/post-a-remote-job"],
  ["LinkedIn", "https://business.linkedin.com/talent-solutions/post-jobs"],
  ["Indeed", "https://www.indeed.com/hire"]
]);
const manualReasons = {
  content_review: ["Content review", "The document needs an integrity check. Review the original before drawing conclusions."],
  unsupported: ["Format restriction", "Provide a synthetic plain-text version or one of the bundled sample files."],
  encrypted: ["Encrypted file", "Provide an accessible text version."],
  too_large: ["File too large", "Provide a smaller file, up to 2 MiB."],
  too_long: ["Document too long", "Review manually or provide a concise relevant text version."],
  no_text: ["No readable text", "Ask for a text version or review the original separately."],
  parse_error: ["Unreadable file", "Check the document and provide a readable copy."],
  invalid_evidence: ["Evidence check failed", "Inspect the source manually and repeat when appropriate."],
  provider_error: ["Review unavailable", "The evidence service could not complete this file. Try again later or review manually."]
};
const states = { demonstrated: "Demonstrated", mentioned: "Mentioned", unknown: "Unclear" };
const modelFields = [
  ["title", "Role title", "e.g. Backend Engineer"],
  ["company", "Company", "e.g. Orbit Works"],
  ["location", "Location", "e.g. Bengaluru, India"],
  ["work_mode", "Work arrangement", null, [["", "Unspecified"], ["remote", "Remote"], ["hybrid", "Hybrid"], ["onsite", "On-site"]]],
  ["employment_type", "Employment type", "e.g. Full-time"],
  ["apply", "Application URL or email", "https://…"],
  ["compensation", "Compensation (optional)", "Only if stated"],
  ["family", "Role category", null, [["", "Unspecified"], ["technical", "Technical"], ["general", "General"]]],
  ["startup", "Startup", null, [["", "Unspecified"], ["true", "Yes"], ["false", "No"]]]
];
let state = {
  role: null,
  approved: null,
  files: [],
  roleRevision: 0,
  batchRevision: 0,
  generation: 0,
  response: null,
  focusId: null,
  preview: false,
  expanded: new Set(),
  acknowledged: new Set(),
  selected: new Set(),
  post: null,
  postEdited: false,
  requests: new Map(),
  view: "role"
};

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function button(text, className, action) {
  const node = element("button", text, className);
  node.type = "button";
  node.addEventListener("click", action);
  return node;
}

function testId(node, value) {
  node.dataset.testid = value;
  return node;
}

function alertText(id, message) {
  $(id).hidden = !message;
  $(id).textContent = message || "";
}

let toastTimeout;
function notify(message) {
  window.clearTimeout(toastTimeout);
  $("toast").textContent = message;
  $("toast").hidden = false;
  toastTimeout = window.setTimeout(() => { $("toast").hidden = true; }, 4000);
}

function gotoView(view) {
  if (view !== "role" && !state.approved) return;
  state.view = view;
  for (const name of ["role", "review", "post"]) {
    $(name + "-view").hidden = name !== view;
    const nav = $("nav-" + name);
    nav.classList.toggle("active", name === view);
    if (name === view) nav.setAttribute("aria-current", "step");
    else nav.removeAttribute("aria-current");
  }
  window.scrollTo(0, 0);
}

function beginRequest(kind) {
  stopRequest(kind);
  const request = {
    controller: new AbortController(),
    roleRevision: state.roleRevision,
    batchRevision: state.batchRevision,
    generation: state.generation
  };
  state.requests.set(kind, request);
  updateControls();
  return request;
}

function isCurrent(kind, request) {
  return (
    state.requests.get(kind) === request &&
    request.generation === state.generation &&
    request.roleRevision === state.roleRevision &&
    (kind !== "screen" && kind !== "files" && kind !== "sample" || request.batchRevision === state.batchRevision)
  );
}

function stopRequest(kind) {
  const previous = state.requests.get(kind);
  if (previous) previous.controller.abort();
  state.requests.delete(kind);
}

function completeRequest(kind, request) {
  if (state.requests.get(kind) === request) {
    state.requests.delete(kind);
    updateControls();
  }
}

async function jsonFetch(path, options = {}) {
  const response = await fetch(path, { ...options, cache: "no-store" });
  let body;
  try { body = await response.json(); }
  catch { throw new Error("The server returned an unreadable response. Please try again."); }
  if (!response.ok) {
    const safe = body && body.error && body.error.message;
    throw new Error(typeof safe === "string" ? safe : "The request could not be completed. Try again.");
  }
  return body;
}

function jsonOptions(data, request) {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
    signal: request.controller.signal
  };
}

function reportError(id, error) {
  if (error.name !== "AbortError") alertText(id, error.message || "Unable to complete the request.");
}

function clearReview() {
  state.response = null;
  state.focusId = null;
  state.preview = false;
  state.expanded.clear();
  state.acknowledged.clear();
  state.selected.clear();
  $("results-section").hidden = true;
  $("results-list").replaceChildren();
  $("issue-list").replaceChildren();
  $("compare-criteria").replaceChildren();
  $("screen-loading").hidden = true;
  alertText("screen-error", "");
}

function clearPost() {
  state.post = null;
  state.postEdited = false;
  $("post-text").value = "";
  renderPost();
}

function roleChanged() {
  state.roleRevision++;
  state.approved = null;
  for (const kind of ["draft", "screen", "post", "sample", "files"]) stopRequest(kind);
  clearReview();
  clearPost();
  $("rail-role").hidden = true;
  $("approved-badge").hidden = true;
  alertText("role-error", "");
  if (state.view !== "role") gotoView("role");
  updateControls();
}

function filesChanged(files) {
  state.batchRevision++;
  stopRequest("screen");
  stopRequest("files");
  stopRequest("sample");
  clearReview();
  state.files = [...files];
  renderFiles();
  updateControls();
}

function updateControls() {
  const consent = $("consent").checked;
  const busyDraft = state.requests.has("draft");
  const busyScreen = state.requests.has("screen");
  const busyPost = state.requests.has("post");
  const busySample = state.requests.has("sample") || state.requests.has("files");
  const approved = Boolean(state.approved);
  $("extract").disabled = !consent || $("jd").value.trim().length < 30 || busyDraft || busySample;
  $("extract").textContent = busyDraft ? "Extracting criteria…" : "Extract hiring rubric →";
  $("manual-role").disabled = busyDraft || busySample;
  $("load-sample").disabled = busySample;
  $("load-sample").textContent = busySample ? "Loading example…" : "✦ Try example";
  $("approve").disabled = !state.role || !consent || busyDraft;
  $("nav-review").disabled = !approved;
  $("nav-post").disabled = !approved;
  $("screen").disabled = !approved || !consent || !validFiles(state.files) || busyScreen || busySample;
  $("screen").textContent = busyScreen ? "Reviewing…" : "Review resumes →";
  $("clear-files").disabled = !state.files.length;
  $("sample-files").disabled = busySample;
  $("posting").disabled = !approved || busyPost;
  $("generate-post").disabled = !approved || busyPost;
  $("generate-post").textContent = busyPost ? "Generating…" : state.post ? "Regenerate job post" : "Generate job post →";
  $("copy-post").disabled = !state.post || !state.post.ready || !$("post-text").value.trim();
}

async function loadHealth() {
  try {
    const data = await jsonFetch("/api/health");
    $("mode").className = "mode " + (data.mode === "live" ? "live" : "fixture");
    $("mode").replaceChildren(element("i"), document.createTextNode(data.mode === "live" ? "Live AI" : "Fixture mode"));
  } catch {
    $("mode").className = "mode error";
    $("mode").replaceChildren(element("i"), document.createTextNode("Server unavailable"));
  }
}

function blankRole() {
  return {
    title: null, company: null, location: null, work_mode: null, employment_type: null,
    apply: null, compensation: null, family: null, startup: null,
    responsibilities: [], criteria: [blankCriterion("c1")]
  };
}

function blankCriterion(id) {
  return { id, label: "", priority: "required", terms: [[""]] };
}

function createField(name, label, placeholder, options, value) {
  const wrapper = element("label", label, "field");
  let input;
  if (options) {
    input = element("select");
    for (const [optionValue, name] of options) {
      const option = element("option", name);
      option.value = optionValue;
      input.append(option);
    }
    input.value = value == null ? "" : String(value);
  } else {
    input = element("input");
    input.type = "text";
    input.maxLength = 300;
    input.placeholder = placeholder || "";
    input.value = value || "";
  }
  input.id = "role-" + name;
  input.addEventListener("input", () => {
    if (name === "startup") state.role[name] = input.value === "" ? null : input.value === "true";
    else state.role[name] = input.value.trim() || null;
    roleChanged();
  });
  wrapper.append(input);
  return wrapper;
}

function renderCriteria() {
  $("criteria").replaceChildren();
  state.role.criteria.forEach((criterion, index) => {
    criterion.id = "c" + (index + 1);
    const card = element("div", null, "criterion-edit");
    const row = element("div", null, "criterion-edit-row");
    const title = element("label", "Criterion " + (index + 1), "field");
    const name = element("input");
    name.type = "text";
    name.value = criterion.label || "";
    name.placeholder = "e.g. Docker deployments";
    name.maxLength = 100;
    name.addEventListener("input", () => {
      criterion.label = name.value;
      roleChanged();
    });
    title.append(name);
    const priority = element("label", "Priority", "field");
    const select = element("select");
    for (const [value, label] of [["required", "Required"], ["preferred", "Preferred"]]) {
      const option = element("option", label);
      option.value = value;
      select.append(option);
    }
    select.value = criterion.priority;
    select.addEventListener("change", () => {
      criterion.priority = select.value;
      roleChanged();
    });
    priority.append(select);
    const remove = button("×", "ghost remove-criterion", () => {
      state.role.criteria.splice(index, 1);
      roleChanged();
      renderCriteria();
    });
    remove.disabled = state.role.criteria.length === 1;
    remove.setAttribute("aria-label", "Remove criterion " + (index + 1));
    row.append(title, priority, remove);
    const groups = element("div", null, "term-row");
    for (let group = 0; group < 3; group++) {
      const label = element("label", "Term group " + (group + 1) + (group ? " (optional)" : ""), "field");
      const input = element("input");
      input.type = "text";
      input.maxLength = 220;
      input.value = (criterion.terms[group] || []).join(", ");
      input.placeholder = group ? "e.g. queries, query" : "e.g. Python";
      input.addEventListener("input", () => {
        criterion.terms[group] = input.value.split(",").map(term => term.trim());
        roleChanged();
      });
      label.append(input);
      groups.append(label);
    }
    card.append(row, element("p", "Separate alternatives with commas. Every filled term group must be supported by a passage.", "term-title"), groups);
    $("criteria").append(card);
  });
  $("add-criterion").disabled = state.role.criteria.length >= 6;
}

function renderRole() {
  $("role-editor").hidden = !state.role;
  if (!state.role) return;
  $("role-fields").replaceChildren(...modelFields.map(([name, label, placeholder, options]) =>
    createField(name, label, placeholder, options, state.role[name])));
  $("responsibilities").value = state.role.responsibilities.join("\n");
  renderCriteria();
  updateControls();
}

async function extractRole() {
  if ($("extract").disabled) return;
  roleChanged();
  state.role = null;
  renderRole();
  alertText("draft-error", "");
  const request = beginRequest("draft");
  try {
    const data = await jsonFetch("/api/role", jsonOptions({ jd: $("jd").value.trim() }, request));
    if (!isCurrent("draft", request)) return;
    state.role = data.role;
    if (!state.role.criteria.length) state.role.criteria = [blankCriterion("c1")];
    renderRole();
    $("role-editor").scrollIntoView({ block: "start", behavior: "smooth" });
  } catch (error) {
    if (isCurrent("draft", request)) reportError("draft-error", error);
  } finally {
    completeRequest("draft", request);
  }
}

function manualRole() {
  if ($("manual-role").disabled) return;
  roleChanged();
  state.role = state.role || blankRole();
  renderRole();
  alertText("draft-error", "");
  $("role-editor").scrollIntoView({ block: "start", behavior: "smooth" });
}

function approveRole() {
  if (!state.role || !$("consent").checked) return;
  const role = JSON.parse(JSON.stringify(state.role));
  role.responsibilities = $("responsibilities").value.split("\n").map(value => value.trim()).filter(Boolean);
  if (!role.title) return alertText("role-error", "Add a role title.");
  if (role.responsibilities.length > 6 || role.responsibilities.some(value => value.length > 300)) {
    return alertText("role-error", "Use up to six responsibilities, with a maximum of 300 characters each.");
  }
  if (!role.criteria.length || role.criteria.length > 6 || !role.criteria.some(c => c.priority === "required")) {
    return alertText("role-error", "Approve one to six criteria, including at least one required criterion.");
  }
  const labels = new Set();
  for (const [index, criterion] of role.criteria.entries()) {
    criterion.label = criterion.label.trim();
    const normalized = criterion.label.toLowerCase().replace(/\s+/g, " ");
    if (!normalized || labels.has(normalized)) return alertText("role-error", "Each criterion needs a unique label.");
    labels.add(normalized);
    criterion.id = "c" + (index + 1);
    criterion.terms = criterion.terms.filter(Boolean).map(group => [...new Set(group.map(term => term.trim()).filter(Boolean))]).filter(group => group.length > 0);
    if (!criterion.terms.length || criterion.terms.some(group => group.length > 4 || group.some(term => term.length > 50))) {
      return alertText("role-error", "Every criterion needs 1–3 term groups. Use a maximum of four terms per group, with up to 50 characters each.");
    }
  }
  if (role.apply && !/^https:\/\/[^\s]+$|^[^\s@]+@[^\s@]+\.[^\s@]+$/i.test(role.apply)) {
    return alertText("role-error", "Enter an HTTPS application link or an email address.");
  }
  roleChanged();
  state.approved = role;
  $("approved-badge").hidden = false;
  $("rail-title").textContent = role.title;
  $("rail-summary").textContent = role.criteria.length + " criteria · " + role.criteria.filter(c => c.priority === "required").length + " required";
  $("rail-role").hidden = false;
  $("review-heading").textContent = role.title;
  $("review-description").textContent = "Review evidence for " + ((role.company && role.company + " · ") || "") + role.criteria.length + " approved criteria.";
  updateControls();
  gotoView("review");
}

function validFiles(files) {
  return files.length >= 1 && files.length <= 10 &&
    files.every(file => file.size <= 2 * 1024 * 1024) &&
    files.reduce((sum, file) => sum + file.size, 0) <= 10 * 1024 * 1024;
}

function renderFiles() {
  $("file-list").replaceChildren();
  state.files.forEach((file, index) => {
    const card = element("div", null, "file-item");
    const name = element("span", file.name, "file-name");
    const remove = button("×", "remove-file", () => {
      $("files").value = "";
      filesChanged(state.files.filter((_, i) => i !== index));
    });
    remove.setAttribute("aria-label", "Remove " + file.name);
    card.append(name, remove);
    $("file-list").append(card);
  });
  if (state.files.length && !validFiles(state.files)) {
    alertText("screen-error", "Choose up to 10 files, 2 MiB each and 10 MiB total.");
  }
}

async function fetchSamples(signal) {
  return Promise.all(sampleNames.map(async name => {
    const response = await fetch("/sample/resumes/" + encodeURIComponent(name), { signal, cache: "no-store" });
    if (!response.ok) throw new Error("Could not load the bundled sample resumes.");
    return new File([await response.blob()], name);
  }));
}

async function useSample(includeJD) {
  const kind = includeJD ? "sample" : "files";
  if (state.requests.has(kind)) return;
  const request = beginRequest(kind);
  try {
    const signal = request.controller.signal;
    const [files, jd] = await Promise.all([
      fetchSamples(signal),
      includeJD ? fetch("/sample/jd.txt", { signal, cache: "no-store" }).then(response => {
        if (!response.ok) throw new Error("Could not load the example role.");
        return response.text();
      }) : Promise.resolve(null)
    ]);
    if (!isCurrent(kind, request)) return;
    if (includeJD) {
      $("jd").value = jd;
      $("jd-count").textContent = jd.length;
      roleChanged();
      state.role = null;
      renderRole();
    }
    $("files").value = "";
    filesChanged(files);
    notify("Example loaded. " + (includeJD ? "Review the job description and extract your rubric." : "Seven synthetic resume files are ready."));
  } catch (error) {
    if (isCurrent(kind, request)) reportError(includeJD ? "draft-error" : "screen-error", error);
  } finally {
    completeRequest(kind, request);
  }
}

async function screenBatch() {
  if ($("screen").disabled) return;
  state.batchRevision++;
  clearReview();
  const request = beginRequest("screen");
  const form = new FormData();
  form.append("role", JSON.stringify(state.approved));
  for (const file of state.files) form.append("files", file, file.name);
  $("screen-loading").hidden = false;
  $("screen-loading-message").textContent = "Reviewing " + state.files.length + " documents. This may take a moment.";
  try {
    const data = await jsonFetch("/api/screen", { method: "POST", body: form, signal: request.controller.signal });
    if (!isCurrent("screen", request)) return;
    state.response = data;
    state.focusId = state.approved.criteria.find(c => c.priority === "required")?.id || state.approved.criteria[0].id;
    renderReview();
    $("results-section").scrollIntoView({ block: "start", behavior: "smooth" });
  } catch (error) {
    if (isCurrent("screen", request)) reportError("screen-error", error);
  } finally {
    if (isCurrent("screen", request)) $("screen-loading").hidden = true;
    completeRequest("screen", request);
  }
}

function applicant(index) {
  return "Applicant " + String(index + 1).padStart(2, "0");
}

function labelSource(source) {
  if (!source) return "";
  let parts = /^p(\d+)\.(\d+)$/.exec(source);
  if (parts) return "PDF · Page " + parts[1] + ", line " + parts[2];
  parts = /^b(\d+)$/.exec(source);
  if (parts) return "DOCX · Block " + parts[1];
  parts = /^l(\d+)$/.exec(source);
  return parts ? "TXT · Line " + parts[1] : "Source " + source;
}

function stateBadge(match) {
  const key = states[match.state] ? match.state : "unknown";
  return element("span", states[key], "state " + key);
}

function quoteCell(match, criterion) {
  const quote = element("div", null, "quote-cell");
  if (!match.quote) {
    quote.classList.add("unknown");
    quote.textContent = "No supporting passage found.";
    return quote;
  }
  const terms = criterion.terms.flat().sort((left, right) => right.length - left.length);
  const source = match.quote;
  let first = -1;
  let termLength = 0;
  for (const term of terms) {
    const start = source.toLowerCase().indexOf(term.toLowerCase());
    if (start >= 0 && (first < 0 || start < first)) {
      first = start;
      termLength = term.length;
    }
  }
  if (first >= 0) {
    quote.append(document.createTextNode(source.slice(0, first)),
      element("mark", source.slice(first, first + termLength)),
      document.createTextNode(source.slice(first + termLength)));
  } else quote.textContent = source;
  quote.append(element("small", labelSource(match.source), "source"));
  return quote;
}

function requiredSummary(row) {
  const required = state.approved.criteria.filter(c => state.preview ? c.id === state.focusId : c.priority === "required");
  const demonstrated = required.filter(c => row.matches.find(m => m.id === c.id)?.state === "demonstrated").length;
  return demonstrated + " of " + required.length + " required shown";
}

function changedValue(original, current, suffix, differentClass) {
  const wrapper = element("span");
  if (state.preview) wrapper.append(element("span", original + suffix + " →", "previous-value"));
  wrapper.append(element("span", current + suffix, state.preview ? differentClass : ""));
  return wrapper;
}

function selectionBadge() {
  $("selected-count").textContent = String(state.selected.size);
  $("copy-shortlist").disabled = !state.selected.size || state.preview;
}

function detailPanel(row) {
  const detail = testId(element("div", null, "evidence-detail"), "evidence-" + row.index);
  detail.hidden = !state.expanded.has(row.index);
  const header = element("div", null, "detail-header");
  header.append(element("h4", "Evidence & follow-up"), element("span", state.files[row.index]?.name || "", "file-source-name"));
  detail.append(header);
  for (const criterion of state.approved.criteria) {
    const match = row.matches.find(m => m.id === criterion.id);
    const item = element("div", null, "evidence-item");
    item.append(element("b", criterion.label), stateBadge(match), quoteCell(match, criterion));
    detail.append(item);
  }
  const question = element("div", null, "question");
  if (!state.preview) {
    question.append(element("strong", "Interview follow-up"), document.createTextNode(row.question));
    detail.append(question);
  }
  const acknowledgement = element("div", null, "acknowledge");
  const ack = testId(element("input"), "ack-" + row.index);
  ack.type = "checkbox";
  ack.checked = state.acknowledged.has(row.index);
  ack.disabled = state.preview;
  const ackLabel = element("label", null, "checkbox-label");
  ackLabel.append(ack, element("span", "I reviewed these self-reported claims."));
  const select = testId(element("input"), "select-" + row.index);
  select.type = "checkbox";
  select.checked = state.selected.has(row.index);
  select.disabled = state.preview || !ack.checked;
  const selectLabel = element("label", null, "checkbox-label");
  selectLabel.append(select, element("span", "Add to shortlist"));
  ack.addEventListener("change", () => {
    if (state.preview) return;
    if (ack.checked) state.acknowledged.add(row.index);
    else {
      state.acknowledged.delete(row.index);
      state.selected.delete(row.index);
      select.checked = false;
    }
    select.disabled = !ack.checked;
    selectionBadge();
  });
  select.addEventListener("change", () => {
    if (state.preview || !state.acknowledged.has(row.index)) return;
    if (select.checked) state.selected.add(row.index);
    else state.selected.delete(row.index);
    selectionBadge();
  });
  acknowledgement.append(ackLabel, selectLabel);
  detail.append(acknowledgement);
  return detail;
}

function renderReview() {
  if (!state.response || !state.approved) return;
  const reviewed = state.response.results.filter(row => row.status === "reviewed");
  const issues = state.response.results.filter(row => row.status !== "reviewed");
  const summary = $("summary-strip");
  summary.replaceChildren();
  for (const [number, label, id] of [
    [state.response.results.length, "Uploaded", null],
    [reviewed.length, "Reviewed", null],
    [issues.length, "Unscored", null],
    [state.selected.size, "Shortlisted", "selected-count"]
  ]) {
    const block = element("div");
    const digit = element("b", String(number));
    if (id) { digit.id = id; testId(digit, id); }
    block.append(digit, element("span", label));
    summary.append(block);
  }
  const criterion = state.approved.criteria.find(c => c.id === state.focusId) || state.approved.criteria[0];
  $("comparison-controls").hidden = !reviewed.length;
  $("comparison").classList.toggle("preview-active", state.preview);
  $("compare-criteria").replaceChildren();
  for (const rule of state.approved.criteria) {
    const control = button(rule.label, "criterion-button", () => {
      state.focusId = rule.id;
      state.preview = false;
      renderReview();
      const restored = $("compare-criteria").querySelector('[aria-pressed="true"]');
      if (restored) restored.focus({ preventScroll: true });
    });
    control.setAttribute("aria-pressed", String(criterion.id === rule.id));
    control.append(element("small", (state.preview ? rule.id === criterion.id : rule.priority === "required") ? "Required" : "Preferred"));
    const firstLabelWord = rule.label.toLowerCase().match(/[a-z0-9]+/)?.[0];
    const skill = (firstLabelWord || rule.terms[0][0] || rule.id).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    testId(control, "compare-" + (skill || rule.id));
    $("compare-criteria").append(control);
  }
  $("preview").textContent = state.preview ? "Return to approved order" : "Preview as sole requirement";
  $("preview").setAttribute("aria-pressed", String(state.preview));
  $("comparison-note").textContent = state.preview
    ? "Preview only. " + criterion.label + " is the sole required skill. The original evidence and shortlist stay intact."
    : "Approved order. Focus on " + criterion.label + " to see supporting passages side by side.";
  $("order-heading").textContent = state.preview ? "Order change" : "Order";
  $("coverage-heading").textContent = state.preview ? "Coverage change" : "Coverage";
  $("source-heading").textContent = criterion.label;
  const preview = state.response.previews.find(p => p.focus_id === criterion.id);
  const order = state.preview && preview ? preview.order : reviewed;
  $("results-list").replaceChildren();
  if (!reviewed.length) {
    $("results-list").append(element("p", "No reviewed documents. Use the manual-review guidance below to continue.", "comparison-footer"));
  } else if (reviewed.every(row => row.score === 0)) {
    $("results-list").append(element("p", "No supporting examples found. Review the originals.", "comparison-footer"));
  }
  order.forEach((item, rank) => {
    const originalRank = reviewed.findIndex(r => r.index === item.index);
    const row = reviewed[originalRank];
    if (!row) return;
    const match = row.matches.find(m => m.id === criterion.id);
    const wrapper = testId(element("article", null, "review-row"), "result");
    const main = element("div", null, "result-grid result-main");
    const position = element("div", null, "order");
    position.append(changedValue("#" + (originalRank + 1), "#" + (rank + 1), "", rank < originalRank ? "new-up" : rank > originalRank ? "new-down" : ""));
    const name = element("span", applicant(row.index), "applicant-name");
    name.append(element("small", requiredSummary(row)));
    const coverage = element("div", null, "coverage");
    coverage.append(element("small", "Coverage", "mobile-caption"),
      changedValue(row.score, item.score, "%", item.score > row.score ? "new-up" : item.score < row.score ? "new-down" : ""));
    const detail = detailPanel(row);
    const inspect = testId(button(state.expanded.has(row.index) ? "Close" : "Inspect", "ghost inspect-button", () => {
      if (state.expanded.has(row.index)) state.expanded.delete(row.index);
      else state.expanded.add(row.index);
      detail.hidden = !state.expanded.has(row.index);
      inspect.textContent = detail.hidden ? "Inspect" : "Close";
      inspect.setAttribute("aria-expanded", String(!detail.hidden));
    }), "inspect-" + row.index);
    inspect.setAttribute("aria-expanded", String(!detail.hidden));
    main.append(position, name, coverage, stateBadge(match), quoteCell(match, criterion), inspect);
    wrapper.append(main, detail);
    $("results-list").append(wrapper);
  });
  $("issue-list").replaceChildren();
  $("issues").hidden = !issues.length;
  $("issue-count").textContent = String(issues.length);
  for (const row of issues) {
    const [status, remedy] = row.status === "duplicate"
      ? ["Duplicate", "Matches " + applicant(row.duplicate_of) + ". Only the first copy is reviewed."]
      : manualReasons[row.reason] || ["Review required", "Inspect the original file separately."];
    const card = testId(element("article", null, "issue-row"), "result");
    card.append(element("b", applicant(row.index)), element("span", status, "issue-status"), element("p", remedy));
    $("issue-list").append(card);
  }
  $("comparison-footer").textContent = state.preview
    ? "Priority preview uses the same evidence. Only the approved order can be used for shortlisting."
    : "Required skills count twice. A mention earns half credit. Evidence is self-reported and requires human review.";
  $("results-section").hidden = false;
  selectionBadge();
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    notify("Copied to clipboard.");
  } catch {
    const dialog = element("dialog");
    const heading = element("h2", "Copy this text");
    const area = element("textarea");
    area.value = text;
    area.readOnly = true;
    area.rows = 14;
    const close = button("Done", "primary", () => dialog.close());
    dialog.append(heading, area, close);
    dialog.addEventListener("close", () => dialog.remove(), { once: true });
    document.body.append(dialog);
    dialog.showModal();
    area.select();
  }
}

function copyShortlist() {
  if (!state.response || !state.approved || state.preview || !state.selected.size) return;
  const lines = ["Shortlist for " + state.approved.title, "Self-reported claims; verify during human review.", ""];
  for (const row of state.response.results) {
    if (row.status !== "reviewed" || !state.selected.has(row.index) || !state.acknowledged.has(row.index)) continue;
    lines.push(applicant(row.index) + " — " + row.score + "% evidence coverage");
    for (const criterion of state.approved.criteria) {
      const match = row.matches.find(m => m.id === criterion.id);
      lines.push("- " + criterion.label + ": " + states[match.state] +
        (match.quote ? ' — "' + match.quote + '" (' + labelSource(match.source) + ")" : " — no supporting passage"));
    }
    lines.push("Interview follow-up: " + row.question, "");
  }
  copyText(lines.join("\n"));
}

function renderPost() {
  const post = state.post;
  $("post-text").hidden = !post;
  $("post-empty").hidden = Boolean(post);
  $("post-badge").hidden = !post;
  $("post-missing").hidden = !post || post.ready;
  $("post-badge").classList.toggle("incomplete", Boolean(post && !post.ready));
  const platforms = $("platform-list");
  platforms.replaceChildren();
  if (post) {
    $("post-badge").textContent = post.ready ? "Ready to edit" : "Incomplete";
    $("post-missing").textContent = post.ready ? "" : "Complete these fields in the approved role before copying: " + post.missing.join(", ").replace(/_/g, " ") + ".";
    for (const board of post.platforms) {
      const url = boardUrls.get(board.name);
      if (!url || url !== board.url) continue;
      const card = testId(element("article", null, "platform"), "platform");
      const icon = element("span", board.name.slice(0, 1), "platform-icon");
      const description = element("div");
      const link = element("a", board.name + " ↗");
      link.href = url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      description.append(link, element("p", board.reason));
      card.append(icon, description);
      platforms.append(card);
    }
  } else {
    platforms.append(element("p", "Generate a job post to see suggested platforms.", "empty-platforms"));
  }
  updateControls();
}

async function generatePost() {
  if (!state.approved || state.requests.has("post")) return;
  if (state.postEdited && !window.confirm("Replace your edited job post with a new draft?")) return;
  gotoView("post");
  alertText("post-error", "");
  const request = beginRequest("post");
  try {
    const data = await jsonFetch("/api/posting", jsonOptions({ role: state.approved }, request));
    if (!isCurrent("post", request)) return;
    state.post = data;
    state.postEdited = false;
    $("post-text").value = data.text;
    renderPost();
  } catch (error) {
    if (isCurrent("post", request)) reportError("post-error", error);
  } finally {
    completeRequest("post", request);
  }
}

function reset() {
  state.generation++;
  for (const kind of [...state.requests.keys()]) stopRequest(kind);
  state.role = null;
  state.files = [];
  $("jd").value = "";
  $("consent").checked = false;
  $("files").value = "";
  $("jd-count").textContent = "0";
  roleChanged();
  state.batchRevision++;
  alertText("draft-error", "");
  alertText("post-error", "");
  renderRole();
  renderFiles();
  gotoView("role");
  updateControls();
  notify("Workspace reset.");
}

for (const nav of document.querySelectorAll("[data-view]")) {
  nav.addEventListener("click", () => gotoView(nav.dataset.view));
}
$("jd").addEventListener("input", () => {
  $("jd-count").textContent = $("jd").value.length;
  state.role = null;
  roleChanged();
  renderRole();
  alertText("draft-error", "");
});
$("consent").addEventListener("change", () => {
  if (!$("consent").checked) roleChanged();
  updateControls();
});
$("extract").addEventListener("click", extractRole);
$("manual-role").addEventListener("click", manualRole);
$("load-sample").addEventListener("click", () => useSample(true));
$("sample-files").addEventListener("click", () => useSample(false));
$("responsibilities").addEventListener("input", () => {
  state.role.responsibilities = $("responsibilities").value.split("\n");
  roleChanged();
});
$("add-criterion").addEventListener("click", () => {
  if (!state.role || state.role.criteria.length >= 6) return;
  state.role.criteria.push(blankCriterion("c" + (state.role.criteria.length + 1)));
  roleChanged();
  renderCriteria();
});
$("approve").addEventListener("click", approveRole);
$("edit-role").addEventListener("click", () => gotoView("role"));
$("files").addEventListener("change", () => filesChanged($("files").files));
$("clear-files").addEventListener("click", () => { $("files").value = ""; filesChanged([]); });
$("drop-zone").addEventListener("dragover", event => {
  event.preventDefault();
  $("drop-zone").classList.add("dragging");
});
$("drop-zone").addEventListener("dragleave", () => $("drop-zone").classList.remove("dragging"));
$("drop-zone").addEventListener("drop", event => {
  event.preventDefault();
  $("drop-zone").classList.remove("dragging");
  $("files").value = "";
  filesChanged(event.dataTransfer.files);
});
$("screen").addEventListener("click", screenBatch);
$("preview").addEventListener("click", () => {
  if (!state.response) return;
  state.preview = !state.preview;
  renderReview();
});
$("copy-shortlist").addEventListener("click", copyShortlist);
$("posting").addEventListener("click", generatePost);
$("generate-post").addEventListener("click", generatePost);
$("back-review").addEventListener("click", () => gotoView("review"));
$("post-text").addEventListener("input", () => { state.postEdited = true; updateControls(); });
$("copy-post").addEventListener("click", () => {
  if (state.post?.ready) copyText($("post-text").value);
});
document.querySelector('[data-testid="reset"]').addEventListener("click", reset);
updateControls();
loadHealth();
