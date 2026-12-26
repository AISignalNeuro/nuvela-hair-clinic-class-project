// Nuvela portal: small progressive enhancements (pages work without JavaScript, except the calendar).
(function () {
  "use strict";

  const csrf = () => (document.querySelector("meta[name=csrf-token]") || {}).content || "";

  function toast(text, isError) {
    let el = document.querySelector(".toast");
    if (!el) {
      el = document.createElement("div");
      el.className = "toast";
      el.setAttribute("role", "status");
      document.body.appendChild(el);
    }
    el.textContent = text;
    el.classList.toggle("error", Boolean(isError));
    el.classList.add("show");
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.remove("show"), 3200);
  }

  async function postForm(url, data) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "X-CSRFToken": csrf(), "X-Requested-With": "XMLHttpRequest", Accept: "application/json" },
      body: data,
      credentials: "same-origin",
    });
    const payload = await res.json().catch(() => ({}));
    if (!res.ok || payload.ok === false) throw new Error(payload.error || "Request failed");
    return payload;
  }

  // --- Mobile navigation -----------------------------------------------------------------------
  const toggle = document.querySelector(".nav-toggle");
  if (toggle) {
    toggle.addEventListener("click", () => {
      const nav = document.getElementById("main-nav");
      const open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", String(open));
    });
  }

  // --- Doctor calendar: fetch free slots for the chosen day (AJAX) -------------------------------
  const calendar = document.querySelector("[data-calendar]");
  if (calendar) {
    const slotsBox = calendar.querySelector("[data-slots]");
    const title = calendar.querySelector("[data-slots-title]");
    const slotsUrl = calendar.dataset.slotsUrl;
    const bookUrl = calendar.dataset.bookUrl;

    async function loadDay(button) {
      calendar.querySelectorAll(".cal-day").forEach((b) => b.classList.remove("selected"));
      button.classList.add("selected");
      const day = button.dataset.day;
      title.textContent = button.dataset.label;
      slotsBox.innerHTML = '<span class="muted small">Loading free times…</span>';
      try {
        const res = await fetch(`${slotsUrl}?date=${encodeURIComponent(day)}`, { headers: { Accept: "application/json" } });
        const data = await res.json();
        slotsBox.innerHTML = "";
        if (!data.slots || !data.slots.length) {
          slotsBox.innerHTML = '<span class="muted small">No free times on this day. Please pick another date.</span>';
          return;
        }
        data.slots.forEach((slot) => {
          const a = document.createElement("a");
          a.className = "slot";
          a.href = `${bookUrl}?start=${encodeURIComponent(slot.start)}`;
          a.textContent = slot.label;
          slotsBox.appendChild(a);
        });
      } catch (e) {
        slotsBox.innerHTML = '<span class="muted small">Could not load times. Please try again.</span>';
      }
    }

    calendar.querySelectorAll(".cal-day:not(.none)").forEach((button) => button.addEventListener("click", () => loadDay(button)));
    const first = calendar.querySelector(".cal-day:not(.none)");
    if (first) loadDay(first);
  }

  // --- Appointment status buttons (dashboards) ---------------------------------------------------
  document.addEventListener("submit", async (event) => {
    const form = event.target;
    if (!form.matches("[data-ajax-status]")) return;
    event.preventDefault();
    const submitter = event.submitter;
    const data = new FormData(form);
    if (submitter && submitter.name) data.set(submitter.name, submitter.value);
    if (data.get("status") === "CANCELED" && !window.confirm("Cancel this appointment?")) return;
    form.querySelectorAll("button").forEach((b) => (b.disabled = true));
    try {
      const result = await postForm(form.action, data);
      const row = form.closest("[data-row]");
      const badge = row && row.querySelector("[data-status-badge]");
      if (badge) {
        badge.textContent = result.label;
        badge.className = "badge " + ({ PENDING: "badge-warn", CONFIRMED: "badge-info", COMPLETED: "badge-ok", CANCELED: "badge-muted" }[result.status] || "badge-muted");
      }
      form.querySelectorAll("button").forEach((b) => {
        const allowed = result.next.some((n) => n.value === b.value);
        b.hidden = !allowed;
        b.disabled = false;
      });
      if (!result.next.length) form.innerHTML = '<span class="muted small">No further actions</span>';
      toast(`${result.reference}: ${result.label}`);
    } catch (e) {
      form.querySelectorAll("button").forEach((b) => (b.disabled = false));
      toast(e.message, true);
    }
  });

  // --- Lead status select & review publish toggle -------------------------------------------------
  document.addEventListener("change", async (event) => {
    const select = event.target;
    if (!select.matches("[data-ajax-lead]")) return;
    const data = new FormData();
    data.set("status", select.value);
    try {
      const result = await postForm(select.dataset.url, data);
      toast(`Message marked as ${result.label.toLowerCase()}`);
    } catch (e) {
      toast(e.message, true);
    }
  });

  document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-ajax-toggle]");
    if (!button) return;
    event.preventDefault();
    try {
      const result = await postForm(button.dataset.url, new FormData());
      button.textContent = result.published ? "Hide" : "Publish";
      const badge = button.closest("[data-row]").querySelector("[data-published]");
      badge.textContent = result.published ? "Published" : "Hidden";
      badge.className = "badge " + (result.published ? "badge-ok" : "badge-muted");
      toast(result.published ? "Review published" : "Review hidden");
    } catch (e) {
      toast(e.message, true);
    }
  });

  // --- Clinic / office map (Leaflet + OpenStreetMap) ---------------------------------------------
  document.querySelectorAll("[data-map]").forEach((el) => {
    if (!window.L) return;
    const lat = parseFloat(el.dataset.lat);
    const lng = parseFloat(el.dataset.lng);
    if (Number.isNaN(lat) || Number.isNaN(lng)) return;
    const map = window.L.map(el, { scrollWheelZoom: false }).setView([lat, lng], 15);
    window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);
    window.L.marker([lat, lng]).addTo(map).bindPopup(el.dataset.label || "Nuvela Hair Clinic");
  });
})();
