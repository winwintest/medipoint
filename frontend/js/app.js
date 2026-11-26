"use strict";

// HTTP-запросы всегда асинхронные. URL сервера задаётся в config.js.
const API_BASE = String(window.MEDIPOINT_API_BASE_URL || "").trim().replace(/\/+$/, "");
const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => Array.from(document.querySelectorAll(selector));
const form = $("#booking-form");
const titles = {home: "MediPoint", doctors: "Специалисты", booking: "Запись на приём", appointments: "Мои записи"};
let doctors = [];
let appointments = [];
let currentPage = "home";
let previousFocus = null;
let activeRequests = 0;

function setBusy(isBusy, message = "Загрузка данных…") {
  activeRequests += isBusy ? 1 : -1;
  activeRequests = Math.max(0, activeRequests);
  $("#loading-label").textContent = message;
  $("#global-loader").hidden = activeRequests === 0;
}

function toast(message, type = "error") {
  const container = $("#toast-container");
  const item = document.createElement("div");
  item.className = `toast toast-${type}`;
  item.role = type === "error" ? "alert" : "status";
  item.textContent = message;
  container.append(item);
  setTimeout(() => item.remove(), 6000);
}

function setConnectionError(message) {
  $("#network-banner").textContent = message;
  $("#network-banner").hidden = false;
  toast(message, "error");
}
function clearConnectionError() { $("#network-banner").hidden = true; }

async function request(path, options = {}, message = "Загрузка данных…") {
  setBusy(true, message);
  try {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 12000);
    let response;
    try {
      response = await fetch(`${API_BASE}/api${path}`, {
        ...options,
        headers: {"Accept": "application/json", ...(options.body ? {"Content-Type": "application/json"} : {}), ...options.headers},
        signal: controller.signal
      });
    } finally { clearTimeout(timeout); }
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      const details = payload.detail;
      let message = typeof details === "string" ? details : `Сервер вернул ошибку ${response.status}.`;
      if (response.status === 422) message = "Проверьте корректность данных формы.";
      throw new Error(message);
    }
    clearConnectionError();
    return response.status === 204 ? null : response.json();
  } catch (error) {
    if (error.name === "AbortError") throw new Error("Сервер слишком долго не отвечает. Повторите попытку.");
    if (error instanceof TypeError) throw new Error("Нет связи с API. Проверьте интернет и адрес сервера.");
    throw error;
  } finally { setBusy(false); }
}

function textNode(value) { return document.createTextNode(String(value)); }
function element(tag, className, content) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content !== undefined) node.append(textNode(content));
  return node;
}
function today() {
  const d = new Date();
  return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, "0"), String(d.getDate()).padStart(2, "0")].join("-");
}
function formatDate(value) {
  const [year, month, day] = value.split("-").map(Number);
  return new Intl.DateTimeFormat("ru-RU", {day: "numeric", month: "long", year: "numeric"}).format(new Date(year, month - 1, day));
}

function openMenu() {
  previousFocus = document.activeElement;
  $("#mobile-menu").classList.add("open");
  $("#mobile-menu").setAttribute("aria-hidden", "false");
  $("#menu-backdrop").hidden = false;
  $("#menu-open").setAttribute("aria-expanded", "true");
  $("#menu-close").focus();
}
function closeMenu() {
  const open = $("#mobile-menu").classList.contains("open");
  $("#mobile-menu").classList.remove("open");
  $("#mobile-menu").setAttribute("aria-hidden", "true");
  $("#menu-backdrop").hidden = true;
  $("#menu-open").setAttribute("aria-expanded", "false");
  if (open && previousFocus?.isConnected) previousFocus.focus();
}
function showPage(page) {
  if (!(page in titles)) return;
  currentPage = page;
  $$(".page").forEach(s => s.classList.toggle("active", s.id === page));
  $$("[data-page]").forEach(button => {
    const active = button.dataset.page === page;
    button.classList.toggle("active", active);
    if (active) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  $("#mobile-title").textContent = titles[page];
  closeMenu();
  history.replaceState(null, "", "#" + page);
  window.scrollTo(0, 0);
  if (page === "appointments") loadAppointments();
}
function setDoctorsOptions() {
  const select = $("#doctor");
  select.querySelectorAll("option:not(:first-child)").forEach(option => option.remove());
  doctors.forEach(doctor => {
    const option = document.createElement("option");
    option.value = doctor.id;
    option.textContent = `${doctor.full_name} — ${doctor.specialty}`;
    select.append(option);
  });
}
function renderDoctors(filter = "") {
  const target = $("#doctor-list");
  target.replaceChildren();
  const selected = doctors.filter(d => `${d.full_name} ${d.specialty}`.toLowerCase().includes(filter.trim().toLowerCase()));
  $("#no-results").hidden = selected.length > 0;
  if (!selected.length) $("#no-results").textContent = "Специалисты не найдены.";
  for (const doctor of selected) {
    const card = element("article", "doctor-card");
    card.append(element("div", "doctor-avatar", "✚"), element("h2", "", doctor.full_name),
      element("p", "", `${doctor.specialty} · ${doctor.experience_years} лет опыта`),
      element("span", "badge", doctor.availability));
    const button = element("button", "btn", "Записаться");
    button.type = "button";
    button.addEventListener("click", () => { form.elements.doctor.value = doctor.id; showPage("booking"); });
    card.append(button);
    target.append(card);
  }
}
async function loadDoctors() {
  $("#retry-doctors").hidden = true;
  try {
    doctors = await request("/doctors", {}, "Загружаем специалистов…");
    setDoctorsOptions();
    renderDoctors($("#doctor-search").value);
  } catch (error) {
    $("#no-results").textContent = "Не удалось загрузить специалистов.";
    $("#no-results").hidden = false;
    $("#retry-doctors").hidden = false;
    setConnectionError(error.message);
  }
}
function renderAppointments() {
  const list = $("#appointment-list");
  list.replaceChildren();
  $("#empty-appointments").hidden = appointments.length > 0;
  for (const appt of appointments) {
    const doctor = doctors.find(item => item.id === appt.doctor_id);
    const card = element("article", "appointment-card");
    const info = element("div");
    info.append(element("h2", "", `${doctor?.specialty || "Специалист"} — ${doctor?.full_name || "Неизвестный врач"}`),
      element("p", "", `${formatDate(appt.appointment_date)} · ${appt.appointment_time} · ${appt.patient_name}`));
    const actions = element("div", "appointment-actions");
    const cancel = element("button", "cancel", "Отменить");
    cancel.type = "button";
    cancel.addEventListener("click", async () => {
      cancel.disabled = true;
      try {
        await request(`/appointments/${appt.id}`, {method: "DELETE"}, "Удаляем запись…");
        appointments = appointments.filter(item => item.id !== appt.id);
        renderAppointments();
        toast("Запись отменена и удалена из базы данных.", "success");
      } catch (error) { toast(error.message); cancel.disabled = false; }
    });
    actions.append(element("span", "badge", "Подтверждено"), cancel);
    card.append(info, actions); list.append(card);
  }
}
async function loadAppointments() {
  $("#retry-appointments").hidden = true;
  try {
    appointments = await request("/appointments", {}, "Загружаем записи…");
    renderAppointments();
  } catch (error) {
    $("#appointment-list").replaceChildren();
    $("#empty-appointments").hidden = true;
    $("#retry-appointments").hidden = false;
    setConnectionError(error.message);
  }
}
function openModal(message) {
  previousFocus = document.activeElement;
  $("#modal-message").textContent = message;
  $("#modal-backdrop").hidden = false;
  $("#modal-action").focus();
}
function closeModal() {
  if ($("#modal-backdrop").hidden) return;
  $("#modal-backdrop").hidden = true;
  if (previousFocus?.isConnected) previousFocus.focus();
}

$$("[data-page]").forEach(b => b.addEventListener("click", () => showPage(b.dataset.page)));
$$("[data-go]").forEach(b => b.addEventListener("click", event => { event.preventDefault(); showPage(b.dataset.go); }));
$$("[data-specialty]").forEach(b => b.addEventListener("click", () => {
  showPage("doctors");
  $("#doctor-search").value = b.dataset.specialty;
  renderDoctors(b.dataset.specialty);
}));
$("#search-form").addEventListener("submit", event => { event.preventDefault(); renderDoctors($("#doctor-search").value); });
$("#doctor-search").addEventListener("input", event => renderDoctors(event.target.value));
$("#retry-doctors").addEventListener("click", loadDoctors);
$("#retry-appointments").addEventListener("click", loadAppointments);
$("#menu-open").addEventListener("click", openMenu);
$("#menu-close").addEventListener("click", closeMenu);
$("#menu-backdrop").addEventListener("click", closeMenu);
$("#date").min = today();
form.addEventListener("submit", async event => {
  event.preventDefault();
  const patient = form.elements.patient.value.trim();
  const doctor = form.elements.doctor.value;
  const date = form.elements.date.value;
  const time = form.elements.time.value;
  const phone = form.elements.phone.value.trim();
  let error = "";
  if (patient.length < 2) error = "Введите имя и фамилию (не менее двух символов).";
  else if (!doctor) error = "Выберите специалиста.";
  else if (!date || date < today()) error = "Укажите будущую дату приёма.";
  else if (!time) error = "Выберите время приёма.";
  else if (!/^\+?[0-9\s()+-]{10,25}$/.test(phone) || ![10,11,12,13,14,15].includes(phone.replace(/\D/g, "").length)) error = "Укажите телефон с 10–15 цифрами.";
  $("#form-error").textContent = error;
  $("#form-error").hidden = !error;
  if (error) return;
  const submit = form.querySelector('button[type="submit"]');
  submit.disabled = true;
  try {
    const created = await request("/appointments", {
      method: "POST",
      body: JSON.stringify({patient_name: patient, doctor_id: doctor, appointment_date: date, appointment_time: time, phone})
    }, "Сохраняем запись…");
    appointments.push(created);
    renderAppointments();
    const selected = doctors.find(item => item.id === doctor);
    openModal(`Вы записаны к специалисту ${selected?.full_name || ""} на ${formatDate(date)} в ${time}.`);
    toast("Запись успешно сохранена в базе данных.", "success");
    form.reset();
    $("#date").min = today();
  } catch (e) { $("#form-error").textContent = e.message; $("#form-error").hidden = false; toast(e.message); }
  finally { submit.disabled = false; }
});
$("#modal-close").addEventListener("click", closeModal);
$("#modal-action").addEventListener("click", () => { closeModal(); showPage("appointments"); });
$("#modal-backdrop").addEventListener("click", event => { if (event.target === event.currentTarget) closeModal(); });
document.addEventListener("keydown", event => { if (event.key === "Escape") {closeMenu(); closeModal();} });
window.addEventListener("hashchange", () => showPage(location.hash.slice(1) || "home"));

(async function start() {
  await loadDoctors();
  showPage(titles[location.hash.slice(1)] ? location.hash.slice(1) : "home");
})();
