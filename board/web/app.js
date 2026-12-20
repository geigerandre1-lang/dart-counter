(function () {
  const statusBox = document.getElementById("statusBox");
  const statusText = document.getElementById("statusText");
  const modeText = document.getElementById("modeText");
  const camText = document.getElementById("camText");
  const calText = document.getElementById("calText");
  const errorText = document.getElementById("errorText");
  const pendingScore = document.getElementById("pendingScore");
  const pendingHint = document.getElementById("pendingHint");
  const visitList = document.getElementById("visitList");
  const journalList = document.getElementById("journalList");
  const simPanel = document.getElementById("simPanel");
  const numPad = document.getElementById("numPad");
  const uncertainToggle = document.getElementById("uncertainToggle");

  let multiplier = 1;
  let correcting = false;
  let lastBoard = null;
  let liveMode = false;
  let calibCamera = 0;
  let calibBull = null;
  let frameStamp = 0;

  function boardSvg() {
    return (
      '<svg viewBox="0 0 120 120" aria-hidden="true">' +
      '<circle cx="60" cy="60" r="56" fill="#1b4332" stroke="#d8dee9" stroke-width="3"/>' +
      '<circle cx="60" cy="60" r="42" fill="#111" stroke="#c9a227" stroke-width="6"/>' +
      '<circle cx="60" cy="60" r="28" fill="#1b4332"/>' +
      '<circle cx="60" cy="60" r="14" fill="#111" stroke="#c9a227" stroke-width="5"/>' +
      '<circle cx="60" cy="60" r="6" fill="#9b2226"/>' +
      '<circle cx="60" cy="60" r="2.4" fill="#f8f1d4"/>' +
      "</svg>"
    );
  }

  function showError(msg) {
    if (!msg) {
      errorText.hidden = true;
      errorText.textContent = "";
      return;
    }
    errorText.hidden = false;
    errorText.textContent = msg;
  }

  async function api(path, options) {
    const res = await fetch(path, options);
    let body = null;
    try {
      body = await res.json();
    } catch (_err) {
      body = null;
    }
    if (!res.ok) {
      const detail = body && (body.detail || body.message);
      throw new Error(typeof detail === "string" ? detail : "HTTP " + res.status);
    }
    return body;
  }

  function renderVisit(throws) {
    visitList.innerHTML = "";
    if (!throws || !throws.length) {
      const li = document.createElement("li");
      li.className = "empty";
      li.textContent = "noch kein Dart";
      visitList.appendChild(li);
      return;
    }
    throws.forEach(function (dart) {
      const li = document.createElement("li");
      li.textContent = dart.name;
      visitList.appendChild(li);
    });
  }

  function renderJournal(entries) {
    journalList.innerHTML = "";
    if (!entries || !entries.length) {
      const li = document.createElement("li");
      li.className = "empty";
      li.textContent = "noch keine Einträge";
      journalList.appendChild(li);
      return;
    }
    entries
      .slice()
      .reverse()
      .forEach(function (entry) {
        const li = document.createElement("li");
        const proposed = entry.proposed_score || (entry.proposed && entry.proposed.name) || "—";
        const finalScore = entry.final_score || (entry.final && entry.final.name) || "—";
        const corr = entry.corrected || entry.human_corrected ? "korrigiert" : "wie erkannt";
        li.textContent =
          (entry.action || "eintrag") +
          ": " +
          proposed +
          " → " +
          finalScore +
          " · " +
          corr +
          " · Kameras " +
          (entry.camera_count ?? entry.cameras ?? 0);
        journalList.appendChild(li);
      });
  }

  function renderBoard(board, health) {
    lastBoard = board;
    statusText.textContent = board.status || "bereit";
    statusBox.className = "status-box " + (board.status || "");
    pendingScore.textContent = board.pending ? board.pending.proposed.name : "—";
    if (correcting && (board.pending || (board.throws && board.throws.length))) {
      pendingHint.textContent = "Korrektur wählen: Multiplikator und Zahl";
    } else if (board.pending) {
      pendingHint.textContent = board.pending.uncertain
        ? "Unsicher — bitte prüfen"
        : "Wartet auf Bestätigung";
    } else if (board.status === "ziehen") {
      pendingHint.textContent = "Darts ziehen";
    } else {
      pendingHint.textContent = "Kein offener Dart";
    }
    if (!board.pending && !(board.throws && board.throws.length)) {
      correcting = false;
    }
    renderVisit(board.throws || board.visit || []);
    showError(board.last_error);
    const hasPending = Boolean(board.pending);
    document.getElementById("btnConfirm").disabled = !hasPending;
    document.getElementById("btnCorrect").disabled = !(hasPending || (board.throws && board.throws.length));
    document.getElementById("btnVoid").disabled = !(hasPending || (board.throws && board.throws.length));
    if (health) {
      modeText.textContent = health.mode;
      camText.textContent = String(health.cameras);
      calText.textContent = health.calibrated ? "ja" : "nein";
      simPanel.hidden = health.mode !== "sim";
      liveMode = health.mode === "live";
      document.getElementById("calibPanel").hidden = !liveMode;
    }
    if (liveMode) {
      frameStamp += 1;
      ["cam1", "cam2", "cam3"].forEach(function (id, index) {
        const host = document.getElementById(id);
        let img = host.querySelector("img");
        if (!img) {
          img = document.createElement("img");
          img.alt = "Kamera " + (index + 1);
          img.addEventListener("click", function (ev) {
            onCameraClick(index, img, ev);
          });
          host.innerHTML = "";
          host.appendChild(img);
        }
        img.src = "/api/cameras/" + index + "/frame.jpg?t=" + frameStamp;
      });
    } else {
      ["cam1", "cam2", "cam3"].forEach(function (id) {
        document.getElementById(id).innerHTML = boardSvg();
      });
    }
  }

  function onCameraClick(index, img, ev) {
    if (!liveMode || index !== calibCamera) return;
    const rect = img.getBoundingClientRect();
    if (!rect.width || !rect.height || !img.naturalWidth) return;
    const x = ((ev.clientX - rect.left) / rect.width) * img.naturalWidth;
    const y = ((ev.clientY - rect.top) / rect.height) * img.naturalHeight;
    const hint = document.getElementById("calibHint");
    if (!calibBull) {
      calibBull = [x, y];
      hint.textContent = "Als Nächstes: äußere Double-Kante der 20";
      return;
    }
    const twenty = [x, y];
    const bull = calibBull;
    calibBull = null;
    hint.textContent = "Kalibriere Kamera " + (index + 1) + " …";
    post("/api/calibrate/" + index, { bull: bull, twenty: twenty }).then(function () {
      hint.textContent = "Kamera " + (index + 1) + " gespeichert. Als Nächstes: Bull";
    });
  }

  async function refresh() {
    try {
      const [board, health, journal] = await Promise.all([
        api("/api/board"),
        api("/api/health"),
        api("/api/journal?n=20"),
      ]);
      renderBoard(board, health);
      renderJournal(Array.isArray(journal) ? journal : journal.entries || []);
    } catch (err) {
      showError(err.message || String(err));
    }
  }

  async function post(path, body) {
    try {
      const opts = { method: "POST", headers: { "Content-Type": "application/json" } };
      if (body !== undefined) opts.body = JSON.stringify(body);
      await api(path, opts);
      correcting = false;
      await refresh();
    } catch (err) {
      showError(err.message || String(err));
      await refresh();
    }
  }

  document.getElementById("btnConfirm").addEventListener("click", function () {
    post("/api/review/confirm");
  });
  document.getElementById("btnCorrect").addEventListener("click", function () {
    correcting = true;
    pendingHint.textContent = "Korrektur wählen: Multiplikator und Zahl";
  });
  document.getElementById("btnVoid").addEventListener("click", function () {
    post("/api/review/void");
  });
  document.getElementById("btnTakeout").addEventListener("click", function () {
    post("/api/sim/takeout");
  });

  document.querySelectorAll("[data-cam]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      calibCamera = Number(btn.getAttribute("data-cam"));
      calibBull = null;
      document.querySelectorAll("[data-cam]").forEach(function (el) {
        el.classList.toggle("active", el === btn);
      });
      document.getElementById("calibHint").textContent =
        "Kamera " + (calibCamera + 1) + ": zuerst Bull tippen";
    });
  });

  document.querySelectorAll("[data-sim]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      post("/api/sim/dart", {
        name: btn.getAttribute("data-sim"),
        uncertain: uncertainToggle.checked,
      });
    });
  });

  document.getElementById("multRow").addEventListener("click", function (ev) {
    const btn = ev.target.closest("button");
    if (!btn) return;
    const special = btn.getAttribute("data-special");
    if (special === "bull") {
      post("/api/review/correct", { segment: 25, multiplier: 1 });
      return;
    }
    if (special === "dbull") {
      post("/api/review/correct", { segment: 25, multiplier: 2 });
      return;
    }
    if (special === "miss") {
      post("/api/review/correct", { segment: 0, multiplier: 1 });
      return;
    }
    const mult = btn.getAttribute("data-mult");
    if (!mult) return;
    multiplier = Number(mult);
    document.querySelectorAll("#multRow [data-mult]").forEach(function (el) {
      el.classList.toggle("active", el === btn);
    });
  });

  for (let n = 1; n <= 20; n += 1) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn";
    btn.textContent = String(n);
    btn.addEventListener("click", function () {
      post("/api/review/correct", { segment: n, multiplier: multiplier });
    });
    numPad.appendChild(btn);
  }

  refresh();
  setInterval(refresh, 400);
})();
