/* Verwaltungsbereich – Interaktionen (CSP-konform, ohne Abhängigkeiten) */
(function () {
  "use strict";
  function $(s, c) { return (c || document).querySelector(s); }
  function $$(s, c) { return Array.prototype.slice.call((c || document).querySelectorAll(s)); }
  function csrf() { var el = $("input[name=csrfmiddlewaretoken]"); return el ? el.value : ""; }

  /* Mobile Navigation */
  var side = $("#dash-side");
  $$("[data-dash-nav]").forEach(function (b) {
    b.addEventListener("click", function () {
      var open = !side.classList.contains("is-open");
      side.classList.toggle("is-open", open);
      b.setAttribute("aria-expanded", open ? "true" : "false");
    });
  });
  document.addEventListener("click", function (e) {
    if (side && side.classList.contains("is-open") && !side.contains(e.target) && !e.target.closest("[data-dash-nav]")) side.classList.remove("is-open");
  });

  /* Sicherheitsabfrage (statt confirm(), das in manchen Umgebungen blockiert ist) */
  $$("[data-confirm]").forEach(function (btn) {
    btn.addEventListener("click", function (e) {
      if (btn.dataset.confirmed) return;
      e.preventDefault();
      var original = btn.innerHTML;
      btn.dataset.confirmed = "1";
      btn.classList.add("is-confirming");
      btn.title = btn.getAttribute("data-confirm") + " – zum Bestätigen erneut klicken";
      if (btn.classList.contains("icon-btn")) { btn.style.borderColor = "var(--danger)"; btn.style.color = "var(--danger)"; }
      else { btn.textContent = "Wirklich? Erneut klicken"; }
      setTimeout(function () { delete btn.dataset.confirmed; btn.innerHTML = original; btn.style.borderColor = ""; btn.style.color = ""; }, 4000);
    });
  });

  /* Einstellungs-Tabs (mit Anker, damit nach dem Speichern derselbe Tab offen ist) */
  var settings = $("[data-tabs-settings]");
  if (settings) {
    var tabs = $$("[role=tab]", settings), input = $("[data-tab-input]", settings);
    function select(key) {
      tabs.forEach(function (t) {
        var on = t.dataset.key === key;
        t.setAttribute("aria-selected", on ? "true" : "false");
        $("#" + t.getAttribute("aria-controls")).hidden = !on;
      });
      input.value = key;
    }
    tabs.forEach(function (t) { t.addEventListener("click", function () { select(t.dataset.key); history.replaceState(null, "", "#" + t.dataset.key); }); });
    var firstErr = $(".has-error", settings);
    if (firstErr) { select(firstErr.closest("[role=tabpanel]").id.replace("panel-", "")); }
    else if (location.hash && $("#panel-" + location.hash.slice(1))) { select(location.hash.slice(1)); }
  }

  /* Termin verschieben: freie Zeiten laden */
  var resched = $("[data-reschedule]");
  if (resched) {
    var dateIn = $("[name=date]", resched), timeSel = $("[name=time]", resched), hint = $("[data-reschedule-hint]", resched);
    dateIn.addEventListener("change", function () {
      if (!dateIn.value) return;
      hint.textContent = "Lade freie Zeiten …";
      fetch(resched.dataset.slotsUrl + "?datum=" + encodeURIComponent(dateIn.value), { headers: { Accept: "application/json" } })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          timeSel.innerHTML = "";
          (d.slots || []).forEach(function (t) { var o = document.createElement("option"); o.value = t; o.textContent = t + " Uhr"; timeSel.appendChild(o); });
          hint.textContent = (d.slots || []).length ? (d.slots.length + " freie Zeitfenster") : "An diesem Tag ist kein Zeitfenster frei (Öffnungszeiten/Schließtage prüfen).";
        })
        .catch(function () { hint.textContent = "Zeiten konnten nicht geladen werden."; });
    });
  }

  /* Bildreihenfolge per Drag & Drop */
  var sortable = $("[data-sortable]");
  if (sortable) {
    var dragged = null;
    $$(".img-tile", sortable).forEach(function (tile) {
      tile.addEventListener("dragstart", function (e) { dragged = tile; tile.classList.add("is-dragging"); e.dataTransfer.effectAllowed = "move"; });
      tile.addEventListener("dragend", function () { tile.classList.remove("is-dragging"); $$(".is-over", sortable).forEach(function (t) { t.classList.remove("is-over"); }); });
      tile.addEventListener("dragover", function (e) { e.preventDefault(); if (tile !== dragged) tile.classList.add("is-over"); });
      tile.addEventListener("dragleave", function () { tile.classList.remove("is-over"); });
      tile.addEventListener("drop", function (e) {
        e.preventDefault(); tile.classList.remove("is-over");
        if (!dragged || dragged === tile) return;
        var tiles = $$(".img-tile", sortable);
        if (tiles.indexOf(dragged) < tiles.indexOf(tile)) tile.after(dragged); else tile.before(dragged);
        var ids = $$(".img-tile", sortable).map(function (t) { return t.dataset.id; });
        fetch(sortable.dataset.sortUrl, {
          method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() }, body: JSON.stringify(ids)
        }).then(function (r) { if (r.ok) location.reload(); });
      });
    });
  }

  /* Upload-Zone: Dateien per Drag & Drop */
  $$("[data-upload-zone]").forEach(function (zone) {
    var input = $("input[type=file]", zone);
    ["dragenter", "dragover"].forEach(function (ev) { zone.addEventListener(ev, function (e) { e.preventDefault(); zone.classList.add("is-over"); }); });
    ["dragleave", "drop"].forEach(function (ev) { zone.addEventListener(ev, function () { zone.classList.remove("is-over"); }); });
    zone.addEventListener("drop", function (e) {
      e.preventDefault();
      if (e.dataTransfer.files.length) { input.files = e.dataTransfer.files; zone.submit(); }
    });
    input.addEventListener("change", function () { if (input.files.length) zone.submit(); });
  });
})();
