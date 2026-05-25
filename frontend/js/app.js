const API = "";

const ROOM_AMENITIES = {
  Single: ["Wi‑Fi", "AC", "City view"],
  Double: ["Wi‑Fi", "AC", "King bed", "Mini bar"],
  Suite: ["Wi‑Fi", "AC", "Lounge", "Premium bath"],
};

function $(sel) {
  return document.querySelector(sel);
}

function showLoading(on) {
  $("#loading").classList.toggle("hidden", !on);
}

function toast(message, typeOrError = "info") {
  const type =
    typeOrError === true ? "error" : typeOrError === false ? "info" : typeOrError;
  const el = $("#toast");
  const icons = { success: "✓", error: "✕", info: "ℹ" };
  const titles = {
    success: typeof message === "object" ? message.title : "Success",
    error: typeof message === "object" ? message.title : "Error",
    info: typeof message === "object" ? message.title : "",
  };
  const text = typeof message === "object" ? message.message : message;

  el.className = `toast ${type}`;
  el.querySelector(".toast-icon").textContent = icons[type] || icons.info;
  el.querySelector(".toast-title").textContent = titles[type] || "";
  el.querySelector(".toast-message").textContent = text;
  el.classList.remove("hidden", "hiding");

  clearTimeout(el._t);
  el._t = setTimeout(() => {
    el.classList.add("hiding");
    setTimeout(() => el.classList.add("hidden"), 250);
  }, 4000);
}

let _confirmResolve = null;

function confirmCancel({ bookingId, guest, room, dates, total }) {
  return new Promise((resolve) => {
    _confirmResolve = resolve;
    const modal = $("#confirm-modal");
    $("#confirm-message").textContent =
      "This action cannot be undone. The room will be released immediately.";
    const details = $("#confirm-details");
    details.classList.remove("hidden");
    details.innerHTML = `
      <strong>${bookingId}</strong><br>
      ${guest} · Room ${room}<br>
      ${dates}${total ? `<br>${total}` : ""}`;
    modal.classList.remove("hidden");
    document.body.style.overflow = "hidden";
    $("#confirm-yes").focus();
  });
}

function closeConfirm(result) {
  $("#confirm-modal").classList.add("hidden");
  document.body.style.overflow = "";
  if (_confirmResolve) {
    _confirmResolve(result);
    _confirmResolve = null;
  }
}

$("#confirm-yes")?.addEventListener("click", () => closeConfirm(true));
$("#confirm-no")?.addEventListener("click", () => closeConfirm(false));
$("#confirm-modal")?.querySelector(".modal-backdrop")?.addEventListener("click", () =>
  closeConfirm(false)
);
document.addEventListener("keydown", (e) => {
  if (!$("#confirm-modal")?.classList.contains("hidden")) {
    if (e.key === "Escape") closeConfirm(false);
  }
});

async function api(path, options = {}) {
  const res = await fetch(API + path, {
    headers: { "Content-Type": "application/json", ...options.headers },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data.detail || data.message || res.statusText;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return data;
}

function formatRs(n) {
  return "Rs. " + Number(n).toLocaleString("en-PK");
}

/** Fix $ / USD in AI chat text (backend should too; this catches stale or missed cases). */
function normalizeChatCurrency(text) {
  if (!text) return text;
  return String(text)
    .replace(/\bUS\s*[$\uFF04]\s*([\d,]+(?:\.\d+)?)/gi, (_, raw) =>
      formatRs(Number(String(raw).replace(/,/g, "")))
    )
    .replace(/[$\uFF04]\s*([\d,]+(?:\.\d+)?)/g, (_, raw) =>
      formatRs(Number(String(raw).replace(/,/g, "")))
    )
    .replace(/([\d,]+(?:\.\d+)?)\s*[$\uFF04]/g, (_, raw) =>
      formatRs(Number(String(raw).replace(/,/g, "")))
    )
    .replace(/([\d,]+)\s*(?:USD|dollars?)\b/gi, (_, raw) =>
      formatRs(Number(String(raw).replace(/,/g, "")))
    )
    .replace(/\bUSD\b/gi, "PKR");
}

function roomBadgeClass(type) {
  const t = (type || "").toLowerCase();
  if (t === "suite") return "suite";
  if (t === "single") return "single";
  return "";
}

function amenityTags(type) {
  const list = ROOM_AMENITIES[type] || ["Wi‑Fi", "AC"];
  return list.map((a) => `<span class="amenity">${a}</span>`).join("");
}

function setServerStatus(online, label) {
  const pill = $("#server-status");
  if (!pill) return;
  pill.classList.toggle("online", online);
  pill.classList.toggle("offline", !online);
  pill.querySelector(".status-text").textContent = label;
}

function setDefaultDates() {
  const today = new Date();
  const inDate = new Date(today);
  inDate.setDate(inDate.getDate() + 7);
  const outDate = new Date(inDate);
  outDate.setDate(outDate.getDate() + 3);
  const fmt = (d) => d.toISOString().slice(0, 10);
  const form = $("#search-form");
  form.check_in.value = fmt(inDate);
  form.check_out.value = fmt(outDate);
}

let lastAvailabilitySearch = null;

function searchParamsFromForm(form = $("#search-form")) {
  const fd = new FormData(form);
  return {
    check_in: fd.get("check_in"),
    check_out: fd.get("check_out"),
    room_type: fd.get("room_type") || null,
  };
}

function renderAvailabilityResults(data) {
  const grid = $("#rooms-results");
  grid.classList.remove("hidden");

  if (!data.available_rooms?.length) {
    grid.innerHTML = `
      <div class="empty-state card" style="grid-column:1/-1">
        <div class="empty-state-icon">🏨</div>
        <p class="empty-state-title">No rooms available</p>
        <p>Try different dates or another room type.</p>
      </div>`;
    return;
  }

  grid.innerHTML = data.available_rooms
    .map(
      (r) => `
      <article class="room-card">
        <div class="room-card-header">
          <div class="room-card-top">
            <h3>Room ${r.room_id}</h3>
            <span class="room-type-badge ${roomBadgeClass(r.type)}">${r.type}</span>
          </div>
        </div>
        <div class="room-card-body">
          <p class="room-price">${formatRs(r.price_per_night)} <span>/ night</span></p>
          <p class="room-total">Total ${formatRs(r.total_price)} · ${data.nights} night${data.nights !== 1 ? "s" : ""}</p>
          <div class="room-amenities">${amenityTags(r.type)}</div>
          <button type="button" class="btn btn-gold btn-select-room"
            data-room="${r.room_id}"
            data-check-in="${data.check_in}"
            data-check-out="${data.check_out}"
            data-type="${r.type}"
            data-total="${r.total_price}"
            data-nights="${data.nights}">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 6 9 17l-5-5"/></svg>
            Reserve
          </button>
        </div>
      </article>`
    )
    .join("");

  grid.querySelectorAll(".btn-select-room").forEach((btn) => {
    btn.addEventListener("click", () => openBookForm(btn.dataset));
  });
}

async function runAvailabilitySearch(params, { silent = false, showToast = true } = {}) {
  lastAvailabilitySearch = params;
  if (!silent) showLoading(true);
  $("#book-form").classList.add("hidden");

  try {
    const data = await api("/api/availability", {
      method: "POST",
      body: JSON.stringify(params),
    });
    renderAvailabilityResults(data);
    if (showToast && !silent && data.available_rooms?.length) {
      toast(`${data.available_rooms.length} room(s) available`, "info");
    }
    return data;
  } catch (err) {
    if (!silent) toast(err.message, "error");
    throw err;
  } finally {
    if (!silent) showLoading(false);
  }
}

// Tabs
document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((t) => {
      t.classList.remove("active");
      t.setAttribute("aria-selected", "false");
    });
    document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
    tab.classList.add("active");
    tab.setAttribute("aria-selected", "true");
    $("#panel-" + tab.dataset.tab).classList.add("active");
    if (tab.dataset.tab === "bookings") loadBookings();
    if (tab.dataset.tab === "search" && lastAvailabilitySearch) {
      const grid = $("#rooms-results");
      if (!grid.classList.contains("hidden")) {
        runAvailabilitySearch(lastAvailabilitySearch, { silent: true, showToast: false });
      }
    }
  });
});

// Search availability
$("#search-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  await runAvailabilitySearch(searchParamsFromForm(e.target));
});

function openBookForm(d) {
  $("#book-room-id").value = d.room;
  $("#book-check-in").value = d.checkIn;
  $("#book-check-out").value = d.checkOut;
  $("#book-summary").textContent =
    `Room ${d.room} · ${d.type} · ${d.checkIn} → ${d.checkOut} · ${d.nights} nights · ${formatRs(d.total)}`;
  $("#book-form").classList.remove("hidden");
  $("#book-form").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

$("#book-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  showLoading(true);
  try {
    const data = await api("/api/book", {
      method: "POST",
      body: JSON.stringify({
        check_in: fd.get("check_in"),
        check_out: fd.get("check_out"),
        guest_name: fd.get("guest_name"),
        room_id: fd.get("room_id"),
      }),
    });
    toast(
      {
        title: "Reservation confirmed",
        message: `Booking ${data.booking.booking_id} is active. View it under My Bookings.`,
      },
      "success"
    );
    e.target.reset();
    $("#book-form").classList.add("hidden");
    const searchParams = searchParamsFromForm();
    if (searchParams.check_in && searchParams.check_out) {
      await runAvailabilitySearch(searchParams, { silent: true, showToast: false });
    } else {
      $("#rooms-results").innerHTML = "";
      $("#rooms-results").classList.add("hidden");
    }
    document.querySelector('[data-tab="bookings"]').click();
  } catch (err) {
    toast(err.message, "error");
  } finally {
    showLoading(false);
  }
});

// Bookings list
async function loadBookings() {
  const list = $("#bookings-list");
  const countEl = $("#booking-count");
  list.innerHTML = '<p class="muted skeleton-text">Loading reservations…</p>';
  if (countEl) countEl.textContent = "";

  try {
    const data = await api("/api/bookings");
    const bookings = data.bookings || [];

    if (countEl) {
      countEl.textContent = bookings.length
        ? `${bookings.length} active reservation${bookings.length !== 1 ? "s" : ""}`
        : "No active reservations";
    }

    if (!bookings.length) {
      list.innerHTML = `
        <div class="empty-state">
          <div class="empty-state-icon">📋</div>
          <p class="empty-state-title">No bookings yet</p>
          <p>Search for a room and complete a reservation to see it here.</p>
        </div>`;
      return;
    }

    list.innerHTML = bookings
      .map(
        (b) => `
      <div class="booking-item">
        <div>
          <div class="booking-id">${b.booking_id}</div>
          <div class="booking-meta">
            <strong>${b.guest_name}</strong><br>
            Room ${b.room_id} · ${b.room_type}<br>
            ${b.check_in} → ${b.check_out} · ${b.nights} nights
          </div>
        </div>
        <div class="booking-actions">
          <div class="booking-price">${formatRs(b.total_price)}</div>
          <button type="button" class="btn btn-danger btn-cancel"
            data-id="${b.booking_id}"
            data-guest="${b.guest_name}"
            data-room="${b.room_id}"
            data-type="${b.room_type}"
            data-dates="${b.check_in} → ${b.check_out}"
            data-total="${formatRs(b.total_price)}">
            Cancel
          </button>
        </div>
      </div>`
      )
      .join("");

    list.querySelectorAll(".btn-cancel").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.id;
        const confirmed = await confirmCancel({
          bookingId: id,
          guest: btn.dataset.guest,
          room: `${btn.dataset.room} (${btn.dataset.type})`,
          dates: btn.dataset.dates,
          total: btn.dataset.total,
        });
        if (!confirmed) return;

        showLoading(true);
        try {
          await api(`/api/bookings/${id}`, { method: "DELETE" });
          toast(
            {
              title: "Booking cancelled",
              message: `${id} has been removed. The room is available again.`,
            },
            "success"
          );
          loadBookings();
          if (lastAvailabilitySearch) {
            await runAvailabilitySearch(lastAvailabilitySearch, {
              silent: true,
              showToast: false,
            });
          }
        } catch (err) {
          toast(
            { title: "Cancellation failed", message: err.message },
            "error"
          );
        } finally {
          showLoading(false);
        }
      });
    });
  } catch (err) {
    list.innerHTML = `<p class="empty-state">${err.message}</p>`;
  }
}

$("#refresh-bookings").addEventListener("click", loadBookings);

// Chat — conversation history so the assistant can ask for guest name before booking
let chatHistory = [];

function appendMessage(role, text) {
  if (role === "agent") text = normalizeChatCurrency(text);
  const box = $("#chat-messages");
  const div = document.createElement("div");
  div.className = `msg msg-${role} msg-enter`;
  const label = role === "user" ? "You" : "Assistant";
  const avatar = role === "user" ? "You" : "AI";
  div.innerHTML = `
    <div class="msg-avatar" aria-hidden="true">${avatar}</div>
    <div class="msg-bubble">
      <span class="msg-label">${label}</span>
      <p></p>
    </div>`;
  div.querySelector("p").textContent = text;
  box.appendChild(div);
  box.scrollTop = box.scrollHeight;
  const suggestions = $("#chat-suggestions");
  if (suggestions && box.querySelectorAll(".msg").length > 1) {
    suggestions.classList.add("hidden");
  }
}

document.querySelectorAll(".suggestion-chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    const input = $("#chat-input");
    input.value = chip.dataset.prompt || chip.textContent;
    input.focus();
    $("#chat-form").requestSubmit();
  });
});

$("#chat-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = $("#chat-input");
  const msg = input.value.trim();
  if (!msg) return;

  appendMessage("user", msg);
  input.value = "";
  showLoading(true);

  try {
    const data = await api("/api/chat", {
      method: "POST",
      body: JSON.stringify({
        message: msg,
        provider: "groq",
        history: chatHistory,
      }),
    });
    if (data.history) chatHistory = data.history;
    appendMessage("agent", data.reply);
    const badge = $("#provider-badge");
    if (badge && data.provider) badge.textContent = data.provider;
  } catch (err) {
    appendMessage("agent", "Error: " + err.message);
    toast(err.message, "error");
  } finally {
    showLoading(false);
  }
});

// Init
async function init() {
  setDefaultDates();
  try {
    const health = await api("/api/health");
    setServerStatus(true, "System online");
    const badge = $("#provider-badge");
    if (badge && health.llm_provider) badge.textContent = health.llm_provider;
  } catch {
    setServerStatus(false, "Server offline");
  }
}

init();
