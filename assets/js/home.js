/* Титульная страница: список опубликованных зачётов и вход в кабинет преподавателя. */
(function () {
  "use strict";

  function $(x) { return document.getElementById(x); }
  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function renderList() {
    var list = Store.published();
    var box = $("quizList");
    box.innerHTML = list.map(function (q) {
      var questions = (q.questions || []).length;
      var tasks = q.practice ? Object.keys(q.practice).reduce(function (n, k) {
        return Math.max(n, (q.practice[k] || []).length);
      }, 0) : 0;
      var groups = (q.groups || []).join(", ") || "—";
      var badges = [];
      if (q.code) badges.push('<span class="badge brand">' + esc(q.code) + "</span>");
      if (q.kind === "test") badges.push('<span class="badge">только тест</span>');
      else if (q.kind === "practice") badges.push('<span class="badge">только практика</span>');
      else badges.push('<span class="badge">теория + практика</span>');
      if (q._source === "local") badges.push('<span class="badge warn">черновий файл не опубликован</span>');

      var meta = [];
      if (questions) meta.push(questions + " вопр. · " + (q.testMinutes || 35) + " мин");
      if (tasks) meta.push(tasks + " практич. зад. · " + (q.practiceMinutes || 50) + " мин");
      meta.push("группы: " + groups);

      return '<article class="quiz-card">' +
        '<div class="badges">' + badges.join("") + "</div>" +
        "<h3>" + esc(q.title || q.code || "Зачёт") + "</h3>" +
        (q.discipline ? '<p class="muted small">' + esc(q.discipline) + "</p>" : "") +
        '<div class="meta">' + meta.map(function (m) { return "<span>" + esc(m) + "</span>"; }).join("") + "</div>" +
        (q.description ? '<p class="muted small">' + esc(q.description) + "</p>" : "") +
        '<div class="spacer"></div>' +
        '<a class="btn" href="quiz.html?id=' + encodeURIComponent(q.id) + '">Начать зачёт</a>' +
        "</article>";
    }).join("");

    $("quizEmpty").classList.toggle("hidden", list.length > 1);
  }

  /* ---------- вход ---------- */
  function openLogin() {
    if (Store.authed()) { location.href = "teacher.html"; return; }
    $("loginModal").classList.remove("hidden");
    $("loginError").classList.add("hidden");
    $("pw").value = "";
    setTimeout(function () { $("pw").focus(); }, 50);
  }
  function closeLogin() { $("loginModal").classList.add("hidden"); }

  function submitLogin() {
    if (Store.login($("pw").value)) { location.href = "teacher.html"; return; }
    var err = $("loginError");
    err.classList.remove("hidden");
    err.textContent = "Неверный пароль. Обратитесь к администратору портала.";
  }

  $("teacherBtn").onclick = openLogin;
  $("loginCancel").onclick = closeLogin;
  $("loginOk").onclick = submitLogin;
  $("pw").addEventListener("keydown", function (e) { if (e.key === "Enter") submitLogin(); });
  $("loginModal").addEventListener("click", function (e) {
    if (e.target === $("loginModal")) closeLogin();
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") closeLogin();
  });

  document.querySelectorAll("[data-scroll]").forEach(function (a) {
    a.addEventListener("click", function (e) {
      var target = document.querySelector(a.getAttribute("data-scroll"));
      if (!target) return;
      e.preventDefault();
      target.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  });

  Store.load().then(renderList);
})();
