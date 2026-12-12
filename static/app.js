(function () {
  "use strict";

  const ACTION_HEADERS = { "X-SmartAttend-Action": "1" };
  const page = document.body.dataset.page || "";

  // Mobile hamburger toggle
  const navToggle = document.getElementById("nav-toggle");
  const navMenu = document.getElementById("nav-menu");
  if (navToggle && navMenu) {
    navToggle.addEventListener("click", () => {
      const isOpen = navMenu.classList.toggle("open");
      navToggle.setAttribute("aria-expanded", String(isOpen));
    });
  }

  function updateStatusPill(cam) {
    const pill = document.getElementById("nav-status-pill");
    if (!pill || !cam) return;
    const status = cam.status || "Stopped";
    pill.className = "status-pill status-" + status.toLowerCase();
    const textEl = pill.querySelector(".status-text");
    if (!textEl) return;
    if (status === "Running" || status === "Starting") {
      const detail =
        cam.mode === "register" && cam.target
          ? "Registration (" + cam.target + ")"
          : "Face Recognition";
      textEl.textContent = status + " · " + detail;
    } else {
      textEl.textContent = status;
    }
  }

  function updateButtonsAndLogs(cam) {
    if (!cam) return;
    const running = Boolean(cam.running);

    ["hero-start-btn", "att-start-btn", "register-submit-btn"].forEach((id) => {
      const btn = document.getElementById(id);
      if (btn) btn.disabled = running;
    });

    ["att-stop-btn", "reg-stop-btn"].forEach((id) => {
      const btn = document.getElementById(id);
      if (btn) btn.disabled = !running;
    });

    const errBox = document.getElementById("camera-error-box");
    const logPre = document.getElementById("camera-log-pre");
    if (errBox && logPre) {
      if (cam.status === "Error" && cam.log_tail) {
        errBox.hidden = false;
        logPre.textContent = cam.log_tail;
      } else {
        errBox.hidden = true;
      }
    }
  }

  function showFeedback(elId, message, kind) {
    const el = document.getElementById(elId);
    if (!el) return;
    if (!message) {
      el.hidden = true;
      el.textContent = "";
      return;
    }
    el.hidden = false;
    el.className = "feedback-msg feedback-" + (kind || "info");
    el.textContent = message;
  }

  function makeBadge(status) {
    const span = document.createElement("span");
    span.className = "badge " + (status === "Late" ? "badge-late" : "badge-present");
    span.textContent = status;
    return span;
  }

  function makeCell(text, className) {
    const td = document.createElement("td");
    if (className) td.className = className;
    td.textContent = text;
    return td;
  }

  function renderOverview(data) {
    if (!data) return;
    const regEl = document.getElementById("stat-registered");
    const presEl = document.getElementById("stat-present");
    const lateEl = document.getElementById("stat-late");
    const absEl = document.getElementById("stat-absent");
    if (regEl) regEl.textContent = String(data.registered);
    if (presEl) presEl.textContent = String(data.present_today);
    if (lateEl) lateEl.textContent = String(data.late_today);
    if (absEl) absEl.textContent = String(data.absent_today);

    const tbody = document.getElementById("today-records-body");
    const wrap = document.getElementById("today-records-wrap");
    const empty = document.getElementById("today-records-empty");
    const count = document.getElementById("today-records-count");
    if (tbody && wrap && empty) {
      const rows = data.today_records || [];
      if (count) count.textContent = String(rows.length);
      tbody.replaceChildren();
      if (rows.length === 0) {
        wrap.hidden = true;
        empty.hidden = false;
        empty.textContent = data.has_data
          ? "No attendance marked today yet."
          : "No registered people yet. Register a face first, then start recognition.";
      } else {
        wrap.hidden = false;
        empty.hidden = true;
        rows.forEach((r) => {
          const tr = document.createElement("tr");
          tr.appendChild(makeCell(r.Name));
          tr.appendChild(makeCell(r.Time, "mono"));
          const statusTd = document.createElement("td");
          statusTd.appendChild(makeBadge(r.Status));
          tr.appendChild(statusTd);
          tbody.appendChild(tr);
        });
      }
    }

    const absList = document.getElementById("absent-list");
    const absEmpty = document.getElementById("absent-empty");
    const absCount = document.getElementById("absent-count");
    if (absList && absEmpty) {
      const names = data.absent_names || [];
      if (absCount) absCount.textContent = String(names.length);
      absList.replaceChildren();
      if (names.length === 0) {
        absList.hidden = true;
        absEmpty.hidden = false;
        absEmpty.textContent = data.has_data
          ? "All registered people are present today."
          : "No registered people yet.";
      } else {
        absList.hidden = false;
        absEmpty.hidden = true;
        names.forEach((name) => {
          const li = document.createElement("li");
          li.textContent = name;
          absList.appendChild(li);
        });
      }
    }
  }

  async function postCamera(url, body, feedbackId) {
    try {
      const opts = {
        method: "POST",
        headers: { ...ACTION_HEADERS },
      };
      if (body !== undefined) {
        opts.headers["Content-Type"] = "application/json";
        opts.body = JSON.stringify(body);
      }
      const res = await fetch(url, opts);
      const data = await res.json();
      if (data.camera) {
        updateStatusPill(data.camera);
        updateButtonsAndLogs(data.camera);
      }
      if (!res.ok || !data.ok) {
        showFeedback(feedbackId, data.error || "Action failed.", "warn");
      } else {
        const msg =
          url.endsWith("/stop")
            ? "Camera stopped."
            : "Camera starting — models take some seconds to load.";
        showFeedback(feedbackId, msg, "info");
      }
      return data;
    } catch (err) {
      showFeedback(feedbackId, "Could not reach the server.", "error");
      return null;
    }
  }

  // Camera action buttons
  const heroStartBtn = document.getElementById("hero-start-btn");
  if (heroStartBtn) {
    heroStartBtn.addEventListener("click", () => {
      postCamera("/api/camera/start", undefined, "hero-feedback");
    });
  }

  const attStartBtn = document.getElementById("att-start-btn");
  if (attStartBtn) {
    attStartBtn.addEventListener("click", () => {
      postCamera("/api/camera/start", undefined, "att-action-msg");
    });
  }

  const attStopBtn = document.getElementById("att-stop-btn");
  if (attStopBtn) {
    attStopBtn.addEventListener("click", () => {
      postCamera("/api/camera/stop", undefined, "att-action-msg");
    });
  }

  const regStopBtn = document.getElementById("reg-stop-btn");
  if (regStopBtn) {
    regStopBtn.addEventListener("click", () => {
      postCamera("/api/camera/stop", undefined, "register-msg");
    });
  }

  const registerForm = document.getElementById("register-form");
  const registerInput = document.getElementById("register-name");
  if (registerForm && registerInput) {
    registerForm.addEventListener("submit", (e) => {
      e.preventDefault();
      const name = registerInput.value.trim();
      if (!name) {
        showFeedback("register-msg", "Please enter a non-empty name.", "warn");
        return;
      }
      postCamera("/api/camera/register", { name }, "register-msg");
    });
  }

  // Reports filters + rendering
  function getReportFilterParams() {
    const startEl = document.getElementById("filter-start");
    const endEl = document.getElementById("filter-end");
    const listEl = document.getElementById("filter-names-list");
    const params = new URLSearchParams();
    if (startEl && startEl.value) params.set("start", startEl.value);
    if (endEl && endEl.value) params.set("end", endEl.value);
    if (listEl) {
      listEl.querySelectorAll('input[type="checkbox"]:checked').forEach((cb) => {
        params.append("names", cb.value);
      });
    }
    return params;
  }

  function syncCsvHref() {
    const btn = document.getElementById("csv-download-btn");
    if (!btn) return;
    const params = getReportFilterParams();
    const qs = params.toString();
    btn.href = "/api/reports/export" + (qs ? "?" + qs : "");
  }

  function syncNameCheckboxes(users) {
    const listEl = document.getElementById("filter-names-list");
    if (!listEl || !Array.isArray(users)) return;
    const existing = Array.from(listEl.querySelectorAll('input[type="checkbox"]')).map((cb) => cb.value);
    if (existing.length === users.length && existing.every((v, i) => v === users[i])) {
      return;
    }
    const checked = new Set(
      Array.from(listEl.querySelectorAll('input[type="checkbox"]:checked')).map((cb) => cb.value)
    );
    listEl.replaceChildren();
    if (users.length === 0) {
      const note = document.createElement("span");
      note.className = "helper-note";
      note.textContent = "No registered people yet.";
      listEl.appendChild(note);
      return;
    }
    users.forEach((name) => {
      const label = document.createElement("label");
      label.className = "name-chip";
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.value = name;
      cb.checked = checked.has(name);
      cb.addEventListener("change", refreshReports);
      const span = document.createElement("span");
      span.textContent = name;
      label.appendChild(cb);
      label.appendChild(span);
      listEl.appendChild(label);
    });
  }

  function renderReports(rep) {
    if (!rep) return;
    syncNameCheckboxes(rep.users);
    syncCsvHref();

    const tbody = document.getElementById("reports-records-body");
    const wrap = document.getElementById("reports-records-wrap");
    const empty = document.getElementById("reports-records-empty");
    const count = document.getElementById("reports-records-count");
    if (tbody && wrap && empty) {
      const rows = rep.shown || [];
      if (count) count.textContent = String(rows.length);
      tbody.replaceChildren();
      if (rows.length === 0) {
        wrap.hidden = true;
        empty.hidden = false;
        empty.textContent = rep.has_data
          ? "No attendance records match the selected date range or name filter."
          : "No data yet. Register people and record attendance first.";
      } else {
        wrap.hidden = false;
        empty.hidden = true;
        rows.forEach((r) => {
          const tr = document.createElement("tr");
          tr.appendChild(makeCell(r.Name));
          tr.appendChild(makeCell(r.Date, "mono"));
          tr.appendChild(makeCell(r.Time, "mono"));
          const statusTd = document.createElement("td");
          statusTd.appendChild(makeBadge(r.Status));
          tr.appendChild(statusTd);
          tbody.appendChild(tr);
        });
      }
    }

    const sumBody = document.getElementById("summary-body");
    const sumWrap = document.getElementById("summary-wrap");
    const sumEmpty = document.getElementById("summary-empty");
    const daysNote = document.getElementById("working-days-note");
    const chartEl = document.getElementById("summary-chart");
    const chartEmpty = document.getElementById("chart-empty");

    const sumRows = rep.summary || [];
    if (daysNote) {
      daysNote.textContent =
        rep.working_days > 0
          ? "Based on " + rep.working_days + " day(s) with any attendance in range."
          : "";
    }

    if (sumBody && sumWrap && sumEmpty) {
      sumBody.replaceChildren();
      if (sumRows.length === 0) {
        sumWrap.hidden = true;
        sumEmpty.hidden = false;
      } else {
        sumWrap.hidden = false;
        sumEmpty.hidden = true;
        sumRows.forEach((row) => {
          const tr = document.createElement("tr");
          tr.appendChild(makeCell(row.Name));
          tr.appendChild(makeCell(String(row.Days_Present), "mono"));
          tr.appendChild(makeCell(String(row.Days_Late), "mono"));
          tr.appendChild(makeCell(String(row.Attendance_Pct) + "%", "mono"));
          sumBody.appendChild(tr);
        });
      }
    }

    if (chartEl && chartEmpty) {
      chartEl.replaceChildren();
      if (sumRows.length === 0) {
        chartEl.hidden = true;
        chartEmpty.hidden = false;
      } else {
        chartEl.hidden = false;
        chartEmpty.hidden = true;
        const maxDays = Math.max(1, ...sumRows.map((r) => r.Days_Present));
        sumRows.forEach((row) => {
          const barRow = document.createElement("div");
          barRow.className = "bar-row";

          const lbl = document.createElement("div");
          lbl.className = "bar-label";
          lbl.textContent = row.Name;

          const track = document.createElement("div");
          track.className = "bar-track";
          const fill = document.createElement("div");
          fill.className = "bar-fill";
          fill.style.width = ((row.Days_Present / maxDays) * 100).toFixed(1) + "%";
          track.appendChild(fill);

          const val = document.createElement("div");
          val.className = "bar-val mono";
          val.textContent = String(row.Days_Present);

          barRow.appendChild(lbl);
          barRow.appendChild(track);
          barRow.appendChild(val);
          chartEl.appendChild(barRow);
        });
      }
    }
  }

  async function refreshReports() {
    syncCsvHref();
    try {
      const params = getReportFilterParams();
      const res = await fetch("/api/reports?" + params.toString(), { cache: "no-store" });
      if (!res.ok) return;
      const data = await res.json();
      updateStatusPill(data.camera);
      renderReports(data);
    } catch (_err) {
      // ignore transient poll error
    }
  }

  if (page === "reports") {
    const startEl = document.getElementById("filter-start");
    const endEl = document.getElementById("filter-end");
    const clearBtn = document.getElementById("clear-names-btn");
    const listEl = document.getElementById("filter-names-list");
    if (startEl) startEl.addEventListener("change", refreshReports);
    if (endEl) endEl.addEventListener("change", refreshReports);
    if (listEl) {
      listEl.querySelectorAll('input[type="checkbox"]').forEach((cb) => {
        cb.addEventListener("change", refreshReports);
      });
    }
    if (clearBtn && listEl) {
      clearBtn.addEventListener("click", () => {
        listEl.querySelectorAll('input[type="checkbox"]').forEach((cb) => {
          cb.checked = false;
        });
        refreshReports();
      });
    }
    syncCsvHref();
  }

  async function pollState() {
    if (page === "home" || page === "attendance") {
      try {
        const res = await fetch("/api/overview", { cache: "no-store" });
        if (!res.ok) return;
        const data = await res.json();
        updateStatusPill(data.camera);
        updateButtonsAndLogs(data.camera);
        renderOverview(data);
      } catch (_err) {
        // ignore transient poll error
      }
    } else if (page === "reports") {
      await refreshReports();
    } else {
      try {
        const res = await fetch("/api/status", { cache: "no-store" });
        if (!res.ok) return;
        const data = await res.json();
        updateStatusPill(data.camera);
        updateButtonsAndLogs(data.camera);
      } catch (_err) {
        // ignore transient poll error
      }
    }
  }

  setInterval(pollState, 5000);
})();
