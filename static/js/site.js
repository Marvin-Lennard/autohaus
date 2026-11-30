/* Autohaus – Frontend-Skripte (ohne Abhängigkeiten, CSP-konform) */
(function () {
  "use strict";
  var doc = document.documentElement;
  doc.classList.remove("no-js");

  function $(sel, ctx) { return (ctx || document).querySelector(sel); }
  function $$(sel, ctx) { return Array.prototype.slice.call((ctx || document).querySelectorAll(sel)); }
  function store(key, val) {
    try {
      if (val === undefined) return JSON.parse(localStorage.getItem(key));
      localStorage.setItem(key, JSON.stringify(val));
    } catch (e) { return null; }
  }

  /* ------------------------------------------------------------ Header */
  var header = $(".site-header");
  function onScroll() { if (header) header.classList.toggle("is-scrolled", window.scrollY > 40); }
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  /* ------------------------------------------------------------ Mobile Navigation */
  var mobileNav = $("#mobile-nav");
  var lastFocus = null;
  function setNav(open) {
    if (!mobileNav) return;
    mobileNav.classList.toggle("is-open", open);
    $$("[data-nav-toggle]").forEach(function (b) { b.setAttribute("aria-expanded", open ? "true" : "false"); });
    document.body.style.overflow = open ? "hidden" : "";
    if (open) { lastFocus = document.activeElement; var c = $("[data-nav-close]", mobileNav); if (c) c.focus(); }
    else if (lastFocus) { lastFocus.focus(); }
  }
  $$("[data-nav-toggle]").forEach(function (b) { b.addEventListener("click", function () { setNav(true); }); });
  $$("[data-nav-close]").forEach(function (b) { b.addEventListener("click", function () { setNav(false); }); });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && mobileNav && mobileNav.classList.contains("is-open")) setNav(false);
  });

  /* ------------------------------------------------------------ Reveal */
  var reveals = $$(".reveal");
  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { if (en.isIntersecting) { en.target.classList.add("is-visible"); io.unobserve(en.target); } });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
    reveals.forEach(function (el) { io.observe(el); });
  } else { reveals.forEach(function (el) { el.classList.add("is-visible"); }); }

  /* ------------------------------------------------------------ Einwilligung (Cookies / externe Medien) */
  var CONSENT_KEY = "consent.v1";
  var consent = store(CONSENT_KEY) || {};
  var bar = $("#consent-bar");
  function showBar(show) {
    if (!bar) return;
    bar.hidden = !show;
    document.body.classList.toggle("has-consent-bar", show);
  }
  function saveConsent(external) {
    consent = { decided: true, external: !!external, ts: Date.now() };
    store(CONSENT_KEY, consent);
    showBar(false);
    if (external) loadMaps();
  }
  if (bar) {
    showBar(!consent.decided);
    $$("[data-consent]", bar).forEach(function (b) {
      b.addEventListener("click", function () { saveConsent(b.getAttribute("data-consent") === "all"); });
    });
  }
  $$("[data-consent-open]").forEach(function (b) {
    b.addEventListener("click", function () { showBar(true); if (bar) bar.querySelector("button").focus(); });
  });

  function loadMap(box) {
    if (box.dataset.loaded) return;
    var iframe = document.createElement("iframe");
    iframe.src = box.getAttribute("data-map-src");
    iframe.title = box.getAttribute("data-map-title") || "Karte";
    iframe.loading = "lazy";
    iframe.referrerPolicy = "no-referrer-when-downgrade";
    iframe.setAttribute("allowfullscreen", "");
    box.appendChild(iframe);
    var c = $(".map-consent", box); if (c) c.remove();
    box.dataset.loaded = "1";
  }
  function loadMaps() { $$("[data-map-src]").forEach(loadMap); }
  if (consent.external) loadMaps();
  $$("[data-map-load]").forEach(function (b) {
    b.addEventListener("click", function () {
      var box = b.closest("[data-map-src]");
      var remember = $("[data-map-remember]", box);
      if (remember && remember.checked) saveConsent(true); else loadMap(box);
    });
  });

  /* ------------------------------------------------------------ WhatsApp-Hinweis (Datenschutz) */
  var waDialog = $("#wa-dialog");
  var WA_KEY = "wa-ack.v1";
  $$("a[data-wa]").forEach(function (a) {
    a.addEventListener("click", function (e) {
      if (!waDialog || !waDialog.showModal || store(WA_KEY)) return;
      e.preventDefault();
      var go = $("[data-wa-continue]", waDialog);
      go.href = a.href;
      waDialog.showModal();
    });
  });
  if (waDialog) {
    $("[data-wa-continue]", waDialog).addEventListener("click", function () {
      var r = $("[data-wa-remember]", waDialog);
      if (r && r.checked) store(WA_KEY, true);
      waDialog.close();
    });
    $$("[data-dialog-close]", waDialog).forEach(function (b) { b.addEventListener("click", function () { waDialog.close(); }); });
  }

  /* ------------------------------------------------------------ Hersteller → Modell (Suche) */
  var modelsData = $("#models-by-make");
  if (modelsData) {
    var modelsByMake = JSON.parse(modelsData.textContent || "{}");
    $$("[data-make-select]").forEach(function (makeSel) {
      var form = makeSel.form;
      var modelSel = form.querySelector("[data-model-select]");
      if (!modelSel) return;
      function fill() {
        var current = modelSel.getAttribute("data-current") || modelSel.value;
        var models = modelsByMake[makeSel.value] || [];
        if (!makeSel.value) {
          models = [];
          Object.keys(modelsByMake).forEach(function (k) { models = models.concat(modelsByMake[k]); });
          models = models.filter(function (m, i, arr) { return arr.indexOf(m) === i; }).sort();
        }
        modelSel.innerHTML = "";
        var opt = document.createElement("option"); opt.value = ""; opt.textContent = "Alle Modelle"; modelSel.appendChild(opt);
        models.forEach(function (m) {
          var o = document.createElement("option"); o.value = m; o.textContent = m;
          if (m === current) o.selected = true;
          modelSel.appendChild(o);
        });
        modelSel.removeAttribute("data-current");
      }
      makeSel.addEventListener("change", function () { modelSel.setAttribute("data-current", ""); fill(); });
      fill();
    });
  }

  /* ------------------------------------------------------------ Fahrzeugliste */
  $$("[data-autosubmit]").forEach(function (el) { el.addEventListener("change", function () { el.form.submit(); }); });
  var filters = $("#filters");
  $$("[data-filters-open]").forEach(function (b) { b.addEventListener("click", function () { filters.classList.add("is-open"); b.setAttribute("aria-expanded", "true"); }); });
  $$("[data-filters-close]").forEach(function (b) { b.addEventListener("click", function () { filters.classList.remove("is-open"); }); });

  /* ------------------------------------------------------------ Galerie + Lightbox */
  var gallery = $("[data-gallery]");
  if (gallery) {
    var items = $$("[data-gallery-item]", gallery).map(function (b) {
      return { full: b.getAttribute("data-full"), large: b.getAttribute("data-large"), alt: b.getAttribute("data-alt"), el: b };
    });
    var mainImg = $("[data-gallery-main] img", gallery);
    var counter = $("[data-gallery-counter]", gallery);
    var index = 0;
    function show(i) {
      if (!items.length) return;
      index = (i + items.length) % items.length;
      mainImg.src = items[index].large; mainImg.alt = items[index].alt;
      items.forEach(function (it, n) { it.el.setAttribute("aria-current", n === index ? "true" : "false"); });
      if (counter) counter.textContent = (index + 1) + " / " + items.length;
      if (lb.classList.contains("is-open")) lbShow();
    }
    items.forEach(function (it, n) { it.el.addEventListener("click", function () { show(n); }); });
    $$("[data-gallery-prev]", gallery).forEach(function (b) { b.addEventListener("click", function (e) { e.stopPropagation(); show(index - 1); }); });
    $$("[data-gallery-next]", gallery).forEach(function (b) { b.addEventListener("click", function (e) { e.stopPropagation(); show(index + 1); }); });

    var lb = $("#lightbox"), lbImg = $("img", lb), lbCap = $(".lightbox__caption", lb), lbReturn = null;
    function lbShow() { lbImg.src = items[index].full; lbImg.alt = items[index].alt; lbCap.textContent = (index + 1) + " / " + items.length + " – " + items[index].alt; }
    function lbOpen() { if (!items.length) return; lbReturn = document.activeElement; lbShow(); lb.classList.add("is-open"); document.body.style.overflow = "hidden"; $(".lightbox__close", lb).focus(); }
    function lbClose() { lb.classList.remove("is-open"); document.body.style.overflow = ""; if (lbReturn) lbReturn.focus(); }
    $("[data-gallery-main]", gallery).addEventListener("click", lbOpen);
    $(".lightbox__close", lb).addEventListener("click", lbClose);
    $(".lightbox__prev", lb).addEventListener("click", function () { show(index - 1); });
    $(".lightbox__next", lb).addEventListener("click", function () { show(index + 1); });
    lb.addEventListener("click", function (e) { if (e.target === lb) lbClose(); });
    document.addEventListener("keydown", function (e) {
      if (!lb.classList.contains("is-open")) return;
      if (e.key === "Escape") lbClose();
      if (e.key === "ArrowLeft") show(index - 1);
      if (e.key === "ArrowRight") show(index + 1);
    });
    var touchX = null;
    [lb, $("[data-gallery-main]", gallery)].forEach(function (el) {
      el.addEventListener("touchstart", function (e) { touchX = e.touches[0].clientX; }, { passive: true });
      el.addEventListener("touchend", function (e) {
        if (touchX === null) return;
        var dx = e.changedTouches[0].clientX - touchX;
        if (Math.abs(dx) > 45) { show(index + (dx < 0 ? 1 : -1)); }
        touchX = null;
      });
    });
  }

  /* ------------------------------------------------------------ Tabs (Ausstattung) */
  $$("[data-tabs]").forEach(function (wrap) {
    var tabs = $$("[role=tab]", wrap);
    function select(tab) {
      tabs.forEach(function (t) {
        var on = t === tab;
        t.setAttribute("aria-selected", on ? "true" : "false");
        t.tabIndex = on ? 0 : -1;
        document.getElementById(t.getAttribute("aria-controls")).hidden = !on;
      });
    }
    tabs.forEach(function (t, i) {
      t.addEventListener("click", function () { select(t); });
      t.addEventListener("keydown", function (e) {
        var n = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : null;
        if (n === null) return;
        var next = tabs[(n + tabs.length) % tabs.length]; next.focus(); select(next);
      });
    });
  });

  /* ------------------------------------------------------------ Anfrageart (Fahrzeug) */
  var inquiryForm = $("#inquiry-form");
  if (inquiryForm) {
    var cbField = $("[data-callback-field]", inquiryForm);
    function syncKind() {
      var checked = $("input[name=kind]:checked", inquiryForm);
      if (cbField) cbField.hidden = !(checked && checked.value === "rueckruf");
    }
    $$("input[name=kind]", inquiryForm).forEach(function (r) { r.addEventListener("change", syncKind); });
    syncKind();
    $$("[data-inquiry-kind]").forEach(function (b) {
      b.addEventListener("click", function () {
        var r = $("input[name=kind][value=" + b.getAttribute("data-inquiry-kind") + "]", inquiryForm);
        if (r) { r.checked = true; syncKind(); }
      });
    });
  }

  /* ------------------------------------------------------------ Buchungskalender */
  var cal = $("[data-booking]");
  if (cal) initBooking(cal);

  function initBooking(root) {
    var form = root.closest("form");
    var dept = root.getAttribute("data-department");
    var daysUrl = root.getAttribute("data-days-url");
    var slotsUrl = root.getAttribute("data-slots-url");
    var typeSel = form.querySelector("[name=appointment_type]");
    var dateInput = form.querySelector("[name=date]");
    var timeSel = form.querySelector("[name=time]");
    var grid = $(".calendar__grid", root);
    var title = $("[data-cal-title]", root);
    var prev = $("[data-cal-prev]", root), next = $("[data-cal-next]", root);
    var slotsBox = $("[data-slots]", root);
    var hint = $("[data-slots-hint]", root);
    var MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];
    var DOW = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];
    var days = {}, firstDay = null, lastDay = null, view = null;
    var preselectTime = timeSel.value;

    // Native Felder ausblenden – Kalender übernimmt (ohne JS bleiben sie nutzbar)
    $$("[data-native-datetime]", form).forEach(function (el) { el.hidden = true; });
    root.hidden = false;

    function iso(d) { return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"); }
    function parse(s) { var p = s.split("-"); return new Date(+p[0], +p[1] - 1, +p[2]); }
    function q(url, params) { return url + "?" + new URLSearchParams(params).toString(); }

    function loadDays() {
      grid.setAttribute("aria-busy", "true");
      hint.textContent = "Verfügbare Termine werden geladen …";
      fetch(q(daysUrl, { bereich: dept, art: typeSel.value || "" }), { headers: { "Accept": "application/json" } })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          days = {};
          (data.days || []).forEach(function (d) { days[d.date] = d.free; });
          var keys = Object.keys(days);
          firstDay = keys.length ? parse(keys[0]) : new Date();
          lastDay = keys.length ? parse(keys[keys.length - 1]) : new Date();
          var anyFree = keys.some(function (k) { return days[k] > 0; });
          if (!view) {
            var start = dateInput.value && days[dateInput.value] > 0 ? parse(dateInput.value) : null;
            if (!start) { var firstFree = keys.filter(function (k) { return days[k] > 0; })[0]; start = firstFree ? parse(firstFree) : firstDay; }
            view = new Date(start.getFullYear(), start.getMonth(), 1);
          }
          render();
          if (!anyFree) { hint.textContent = "Derzeit sind online keine freien Termine verfügbar. Bitte kontaktieren Sie uns telefonisch."; }
          else if (dateInput.value && days[dateInput.value] > 0) { loadSlots(dateInput.value); }
          else { dateInput.value = ""; hint.textContent = "Bitte wählen Sie ein Datum."; slotsBox.innerHTML = ""; }
          grid.removeAttribute("aria-busy");
        })
        .catch(function () { hint.textContent = "Termine konnten nicht geladen werden. Bitte versuchen Sie es erneut."; });
    }

    function render() {
      grid.innerHTML = "";
      DOW.forEach(function (d) { var s = document.createElement("div"); s.className = "calendar__dow"; s.textContent = d; s.setAttribute("aria-hidden", "true"); grid.appendChild(s); });
      title.textContent = MONTHS[view.getMonth()] + " " + view.getFullYear();
      var offset = (view.getDay() + 6) % 7;
      for (var i = 0; i < offset; i++) grid.appendChild(document.createElement("div"));
      var dim = new Date(view.getFullYear(), view.getMonth() + 1, 0).getDate();
      for (var day = 1; day <= dim; day++) {
        var d = new Date(view.getFullYear(), view.getMonth(), day), key = iso(d);
        var b = document.createElement("button");
        b.type = "button"; b.className = "calendar__day"; b.textContent = day;
        var free = days[key] || 0;
        b.setAttribute("aria-label", d.toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "long" }) + (free ? ", " + free + " freie Zeiten" : ", nicht verfügbar"));
        if (free > 0) { b.classList.add("is-available"); b.dataset.date = key; b.addEventListener("click", pick); }
        else { b.disabled = true; }
        if (key === dateInput.value) { b.classList.add("is-selected"); b.setAttribute("aria-pressed", "true"); }
        grid.appendChild(b);
      }
      prev.disabled = !firstDay || new Date(view.getFullYear(), view.getMonth(), 0) < firstDay;
      next.disabled = !lastDay || new Date(view.getFullYear(), view.getMonth() + 1, 1) > lastDay;
    }

    function pick(e) {
      dateInput.value = e.currentTarget.dataset.date;
      timeSel.value = ""; preselectTime = "";
      render(); loadSlots(dateInput.value); updateSummary();
    }

    function loadSlots(dateStr) {
      slotsBox.innerHTML = ""; hint.textContent = "Uhrzeiten werden geladen …";
      fetch(q(slotsUrl, { bereich: dept, datum: dateStr, art: typeSel.value || "" }), { headers: { "Accept": "application/json" } })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          var slots = data.slots || [];
          timeSel.innerHTML = '<option value="">Bitte wählen</option>';
          slots.forEach(function (t) {
            var o = document.createElement("option"); o.value = t; o.textContent = t; timeSel.appendChild(o);
            var b = document.createElement("button"); b.type = "button"; b.textContent = t; b.setAttribute("aria-pressed", "false");
            b.addEventListener("click", function () {
              timeSel.value = t;
              $$("button", slotsBox).forEach(function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
              updateSummary();
            });
            if (t === preselectTime) { timeSel.value = t; b.setAttribute("aria-pressed", "true"); }
            slotsBox.appendChild(b);
          });
          var label = parse(dateStr).toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "long" });
          hint.textContent = slots.length ? "Verfügbare Uhrzeiten am " + label + ":" : "An diesem Tag ist leider keine Uhrzeit mehr frei.";
          updateSummary();
        })
        .catch(function () { hint.textContent = "Uhrzeiten konnten nicht geladen werden."; });
    }

    prev.addEventListener("click", function () { view = new Date(view.getFullYear(), view.getMonth() - 1, 1); render(); });
    next.addEventListener("click", function () { view = new Date(view.getFullYear(), view.getMonth() + 1, 1); render(); });
    typeSel.addEventListener("change", function () { loadDays(); updateSummary(); });

    var sumType = $("[data-sum-type]"), sumDate = $("[data-sum-date]"), sumVehicle = $("[data-sum-vehicle]");
    var vehicleSel = form.querySelector("[name=vehicle]");
    function updateSummary() {
      if (sumType) sumType.textContent = typeSel.value ? typeSel.options[typeSel.selectedIndex].text : "–";
      if (sumDate) {
        sumDate.textContent = dateInput.value
          ? parse(dateInput.value).toLocaleDateString("de-DE", { weekday: "short", day: "2-digit", month: "2-digit", year: "numeric" }) + (timeSel.value ? ", " + timeSel.value + " Uhr" : "")
          : "–";
      }
      if (sumVehicle && vehicleSel) sumVehicle.textContent = vehicleSel.value ? vehicleSel.options[vehicleSel.selectedIndex].text : "Kein bestimmtes Fahrzeug";
    }
    if (vehicleSel) vehicleSel.addEventListener("change", updateSummary);

    form.addEventListener("submit", function (e) {
      if (!dateInput.value || !timeSel.value) {
        e.preventDefault();
        hint.textContent = "Bitte wählen Sie ein Datum und eine Uhrzeit.";
        hint.classList.add("error");
        root.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    });

    loadDays(); updateSummary();
  }

  /* ------------------------------------------------------------ Doppeltes Absenden verhindern */
  $$("form[data-once]").forEach(function (f) {
    f.addEventListener("submit", function (e) {
      if (e.defaultPrevented) return;
      var b = f.querySelector("[type=submit]");
      if (b) { setTimeout(function () { b.disabled = true; b.textContent = "Wird gesendet …"; }, 0); }
    });
  });
})();
