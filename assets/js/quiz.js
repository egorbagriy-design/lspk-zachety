/* Движок прохождения зачёта: теория (выбор/ввод), практика со скриншотами,
   итоговый HTML-отчёт с вложением файлов и встроенным JSON. */
(function () {
  "use strict";

  var quiz = null;
  var qs = [], idx = 0, selected = null, answers = [];
  var sec = 0, psec = 0, timer = null;
  var losses = 0, exits = 0;
  var student = "", group = "", variant = "";
  var testStart = null, testEnd = null, practiceStart = null, practiceEnd = null;

  function $(x) { return document.getElementById(x); }
  function shuffle(a) {
    for (var i = a.length - 1; i > 0; i--) {
      var j = Math.floor(Math.random() * (i + 1));
      var t = a[i]; a[i] = a[j]; a[j] = t;
    }
    return a;
  }
  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function norm(v) {
    return String(v == null ? "" : v).toLowerCase().trim()
      .replace(/[ё]/g, "е").replace(/[\s.,;:()[\]₀₁₂₃₄₅₆₇₈₉]/g, "");
  }
  function clock(el, n) {
    el.textContent = String(Math.floor(Math.max(0, n) / 60)).padStart(2, "0") + ":" +
      String(Math.max(0, n) % 60).padStart(2, "0");
  }
  function grade5(p) { return p >= 90 ? 5 : p >= 75 ? 4 : p >= 60 ? 3 : 2; }
  function show(id) {
    ["intro", "exam", "practice", "done", "missing"].forEach(function (x) {
      $(x).classList.toggle("hidden", x !== id);
    });
  }
  function practiceTasks() {
    var p = quiz.practice || {};
    return p[group] || p["*"] || p["default"] || [];
  }
  function teacherName() {
    var map = quiz.teacherByGroup || {};
    return map[group] || quiz.teacher || "не указан";
  }

  /* ---------- старт ---------- */
  function init() {
    var params = new URLSearchParams(location.search);
    var id = params.get("id") || params.get("quiz");
    quiz = id ? Store.getQuiz(id) : null;
    if (!quiz || quiz.published === false) { show("missing"); return; }

    document.title = (quiz.title || quiz.code || "Зачёт") + " · Портал зачётов ЛСПК";
    $("quizTitle").textContent = (quiz.code ? quiz.code + " · " : "") + (quiz.discipline || "");
    $("quizHeading").textContent = quiz.title || "Дифференцированный зачёт";
    $("quizDiscipline").textContent = quiz.discipline || "";
    $("quizDescription").textContent = quiz.description || "";

    var meta = [];
    if ((quiz.questions || []).length) meta.push((quiz.questions.length) + " вопросов · " + (quiz.testMinutes || 35) + " мин");
    var tasks = quiz.practice ? Object.keys(quiz.practice).reduce(function (n, k) {
      return Math.max(n, (quiz.practice[k] || []).length);
    }, 0) : 0;
    if (tasks) meta.push("практика · " + tasks + " зад. · " + (quiz.practiceMinutes || 50) + " мин");
    if (quiz.passScore) meta.push("минимум " + quiz.passScore + "% для «зачтено»");
    $("quizMeta").innerHTML = meta.map(function (m) {
      return '<span style="background:#f0f4f8;padding:9px 12px;border-radius:9px;font-weight:650">' + esc(m) + "</span>";
    }).join("");

    var groups = (quiz.groups && quiz.groups.length) ? quiz.groups : ["Группа"];
    $("group").innerHTML = '<option value="">Выберите группу</option>' +
      groups.map(function (g) { return "<option>" + esc(g) + "</option>"; }).join("");

    $("start").textContent = (quiz.questions || []).length ? "Начать теоретическую часть" : "Начать работу";
    show("intro");
    $("fio").focus();
  }

  function start() {
    student = $("fio").value.trim();
    group = $("group").value;
    if (!student || !group) {
      var err = $("introError");
      err.classList.remove("hidden");
      err.textContent = "Введите ФИО и выберите группу.";
      return;
    }
    variant = group;
    $("studentInfo").textContent = student + " · " + group;
    testStart = new Date();

    if ((quiz.questions || []).length) {
      qs = shuffle((quiz.questions || []).map(function (q) {
        var opts = (q.options || []).map(function (v, i) { return { v: v, ok: i === q.answer }; });
        shuffle(opts);
        return Object.assign({}, q, { opts: opts });
      }));
      idx = 0; answers = [];
      sec = (quiz.testMinutes || 35) * 60;
      show("exam");
      render();
      clock($("clock"), sec);
      if (document.documentElement.requestFullscreen) {
        document.documentElement.requestFullscreen().catch(function () {});
      }
      timer = setInterval(tickTest, 1000);
    } else {
      openPractice();
    }
  }

  /* ---------- теория ---------- */
  function render() {
    selected = null;
    var q = qs[idx];
    $("progress").textContent = "Вопрос " + (idx + 1) + " из " + qs.length;
    $("fill").style.width = (idx / qs.length * 100) + "%";
    $("topic").textContent = q.topic || "";
    $("question").textContent = q.q;
    var box = $("options");
    box.innerHTML = "";

    if (q.type === "input") {
      var lab = document.createElement("label");
      lab.textContent = "Введите ответ:";
      var inp = document.createElement("input");
      inp.type = "text";
      inp.id = "typedAnswer";
      inp.className = "answer-input";
      inp.placeholder = "Ваш ответ";
      inp.autocomplete = "off";
      inp.addEventListener("input", function () { $("next").disabled = !inp.value.trim(); });
      inp.addEventListener("keydown", function (e) {
        if (e.key === "Enter" && inp.value.trim()) advance();
      });
      box.append(lab, inp);
      $("next").disabled = true;
      setTimeout(function () { inp.focus(); }, 50);
    } else {
      (q.opts || []).forEach(function (o, i) {
        var d = document.createElement("div");
        d.className = "option";
        d.innerHTML = '<span class="letter">' + String.fromCharCode(65 + i) + "</span><span></span>";
        d.children[1].textContent = o.v;
        d.onclick = function () {
          selected = i;
          Array.prototype.forEach.call($("options").children, function (n, k) {
            n.classList.toggle("selected", k === i);
          });
          $("next").disabled = false;
        };
        box.appendChild(d);
      });
      $("next").disabled = true;
    }
    $("next").textContent = idx === qs.length - 1 ? "Завершить тест" : "Ответить и далее";
  }

  function save() {
    var q = qs[idx];
    if (q.type === "input") {
      var field = document.getElementById("typedAnswer");
      var val = field ? field.value.trim() : "";
      var ok = (q.accepted || []).some(function (a) { return norm(a) === norm(val); });
      answers.push({
        question: q.q, topic: q.topic || "", chosen: val || "Пропуск",
        correct: ok, correctAnswer: q.expected || (q.accepted || []).join(" / "), type: "input"
      });
    } else {
      var right = (q.opts || []).filter(function (x) { return x.ok; })[0];
      answers.push({
        question: q.q, topic: q.topic || "",
        chosen: selected === null ? "Пропуск" : q.opts[selected].v,
        correct: selected !== null && q.opts[selected].ok,
        correctAnswer: right ? right.v : "", type: "choice"
      });
    }
  }
  function advance() { save(); idx++; if (idx >= qs.length) finishTest(false); else render(); }
  function skip() { selected = null; advance(); }
  function tickTest() {
    sec--;
    clock($("clock"), sec);
    if (sec <= 0) finishTest(true);
  }

  function finishTest(auto) {
    if ($("exam").classList.contains("hidden")) return;
    clearInterval(timer);
    while (idx < qs.length) { save(); idx++; }
    testEnd = new Date();
    if (document.fullscreenElement) document.exitFullscreen().catch(function () {});
    if (practiceTasks().length) openPractice();
    else finishAll(auto);
  }

  /* ---------- практика ---------- */
  function openPractice() {
    var tasks = practiceTasks();
    $("practiceWho").textContent = student + " · " + group + " · вариант " + variant;
    var box = $("tasks");
    box.innerHTML = "";
    tasks.forEach(function (t, i) {
      var card = document.createElement("div");
      card.className = "task";
      var h = document.createElement("h3");
      h.textContent = t.title || ("Задание " + (i + 1));
      var p = document.createElement("p");
      p.className = "muted";
      p.textContent = t.prompt || "";
      var area = document.createElement("textarea");
      area.id = "ans" + i;
      area.placeholder = "Введите ответ, расчёты и обоснование...";
      var ev = document.createElement("div");
      ev.className = "evidence";
      var evLab = document.createElement("label");
      evLab.textContent = "Скриншот-подтверждение (желательно приложить):";
      var evInp = document.createElement("input");
      evInp.type = "file";
      evInp.accept = "image/png,image/jpeg,image/webp";
      evInp.multiple = true;
      evInp.className = "taskEvidence";
      ev.append(evLab, evInp);
      card.append(h, p, area, ev);
      box.appendChild(card);
    });
    show("practice");
    practiceStart = new Date();
    psec = (quiz.practiceMinutes || 50) * 60;
    clock($("practiceClock"), psec);
    clearInterval(timer);
    timer = setInterval(function () {
      psec--;
      clock($("practiceClock"), psec);
      if (psec <= 0) {
        clearInterval(timer);
        alert("Время практической части истекло. Сформируйте итоговый файл сейчас.");
      }
    }, 1000);
  }

  function fileToData(file) {
    return new Promise(function (resolve, reject) {
      var r = new FileReader();
      r.onload = function () {
        resolve({ name: file.name, type: file.type || "application/octet-stream", data: r.result });
      };
      r.onerror = reject;
      r.readAsDataURL(file);
    });
  }

  /* ---------- итог ---------- */
  async function makeReport() {
    var status = $("reportStatus"), button = $("makeReport");
    function say(message, kind) {
      status.classList.remove("hidden");
      status.textContent = message;
      status.className = "notice " + (kind || "warn");
      status.scrollIntoView({ behavior: "smooth", block: "center" });
    }
    var printWindow = null;
    try {
      var tasks = practiceTasks();
      var arr = tasks.map(function (t, i) {
        return {
          title: t.title || ("Задание " + (i + 1)),
          prompt: t.prompt || "",
          answer: ($("ans" + i) ? $("ans" + i).value : "").trim()
        };
      });
      if (arr.some(function (x) { return !x.answer; })) {
        say("Внимание: некоторые ответы не заполнены. Отчёт будет сформирован, незаполненные поля отмечены в документе.");
      }
      button.disabled = true;
      button.textContent = "Подготавливаем отчёт…";

      var evidenceInputs = Array.prototype.slice.call(document.querySelectorAll(".taskEvidence"));
      var missing = evidenceInputs
        .map(function (x, i) { return x.files.length ? null : arr[i].title; })
        .filter(Boolean);
      var evidenceComplete = missing.length === 0;
      if (!evidenceComplete && arr.length) {
        say("ПРЕДУПРЕЖДЕНИЕ: не приложены скриншоты к заданиям: " + missing.join("; ") +
          ". Отчёт формируется, но практическая часть не засчитывается до предоставления подтверждений.");
      } else if (arr.length) {
        say("Все комплекты скриншотов приложены. Формируем отчёт со статусом «Файлы на проверке».", "ok");
      }

      printWindow = window.open("about:blank", "_blank");
      var evidenceByTask = await Promise.all(evidenceInputs.map(async function (x, i) {
        return { title: arr[i].title, files: await Promise.all(Array.prototype.slice.call(x.files).map(fileToData)) };
      }));
      var files = evidenceByTask.reduce(function (acc, x) { return acc.concat(x.files); }, []);
      var extra = await Promise.all(Array.prototype.slice.call($("files").files).map(fileToData));
      files = files.concat(extra);
      arr.forEach(function (a, i) { a.evidence = evidenceByTask[i] ? evidenceByTask[i].files : []; });

      var score = answers.filter(function (a) { return a.correct; }).length;
      var total = answers.length || 1;
      var percent = Math.round(score / total * 100);
      practiceEnd = new Date();
      var teacher = teacherName();
      var testMark = answers.length ? grade5(percent) : null;
      var report = {
        title: "Итоговый отчёт · " + (quiz.title || quiz.code || ""),
        institution: "ГАПОУ КК «Ленинградский социально-педагогический колледж»",
        quizId: quiz.id, code: quiz.code || "", discipline: quiz.discipline || "",
        teacher: teacher, student: student, group: group, variant: variant,
        test: {
          started: fmt(testStart), ended: fmt(testEnd), score: score, total: total,
          percent: percent, mark: testMark, losses: losses, exits: exits,
          autoFinished: sec <= 0, answers: answers
        },
        practice: {
          started: fmt(practiceStart), ended: fmt(practiceEnd), tasks: arr,
          files: files, evidenceComplete: evidenceComplete,
          status: arr.length
            ? (evidenceComplete ? "Файлы на проверке" : "Нет полного комплекта скриншотов — практический результат не засчитывается до предоставления подтверждений")
            : "Практическая часть не предусмотрена",
          missingEvidence: missing
        }
      };

      Store.addResult({
        at: new Date().toISOString(), quizId: quiz.id, quizTitle: quiz.title || quiz.code,
        student: student, group: group, score: score, total: total, percent: percent,
        mark: testMark, losses: losses, exits: exits,
        evidenceComplete: evidenceComplete, files: files.length
      });

      var serialized = JSON.stringify(report).replace(/</g, "\\u003c");
      var doc = buildDoc(report, serialized, files);

      if (!printWindow) {
        Store.download("Отчет_" + (quiz.code || quiz.id) + "_" + group + "_" + student.replace(/\s+/g, "_") + ".html", doc, "text/html");
        say("Браузер заблокировал новое окно. Скачан резервный HTML-отчёт — откройте его и нажмите «Печать / сохранить в PDF».", "err");
      } else {
        printWindow.document.open();
        printWindow.document.write(doc);
        printWindow.document.close();
        printWindow.focus();
        say("Отчёт открыт в новой вкладке. Нажмите в ней «Печать / сохранить в PDF» и выберите «Сохранить как PDF».", "ok");
      }
      clearInterval(timer);
      finishAll(sec <= 0, { score: score, total: total, percent: percent, mark: testMark, teacher: teacher, evidenceComplete: evidenceComplete });
    } catch (err) {
      console.error(err);
      if (printWindow && !printWindow.closed) printWindow.close();
      say("ОШИБКА ФОРМИРОВАНИЯ ОТЧЁТА: " + ((err && err.message) || err) + ". Сообщите преподавателю и попробуйте ещё раз.", "err");
      button.disabled = false;
      button.textContent = "Повторить формирование отчёта";
    }
  }

  function fmt(d) { return d ? d.toLocaleString("ru-RU") : "—"; }

  function finishAll(auto, info) {
    show("done");
    var text = student + " · " + group;
    if (info) {
      text += " · теория: " + info.score + "/" + info.total + " (" + info.percent + "%)" +
        (info.mark ? ", оценка " + info.mark : "") +
        " · практика: " + (info.evidenceComplete ? "файлы на проверке" : "не хватает скриншотов") +
        " · преподаватель: " + info.teacher + ".";
    }
    if (auto) text += " Время истекло — работа завершена автоматически.";
    $("finalInfo").textContent = text;
  }

  function buildDoc(report, serialized, files) {
    var t = report.test, pr = report.practice;
    var logo = "assets/img/logo.jpg";
    return '<!doctype html><html lang="ru"><meta charset="utf-8"><title>Отчёт ' + esc(report.student) + "</title>" +
      "<style>" +
      "body{font:15px Arial;max-width:950px;margin:35px auto;padding:0 20px;color:#172235}" +
      "h1{font-size:26px}h2{margin-top:28px;color:#234e83}" +
      "table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccd5df;padding:8px;text-align:left;vertical-align:top}" +
      "pre{white-space:pre-wrap;background:#f3f6f9;padding:14px;border-radius:8px}" +
      "img.evidence{max-width:100%;max-height:700px;display:block;margin:12px 0}" +
      ".muted{color:#66758a}.status{padding:12px;border:1px solid #d5a84c;border-radius:8px;background:#fff5e8}" +
      ".no-print{margin:15px 0;padding:12px;background:#eef4ff;border-radius:8px}" +
      "@media print{.no-print{display:none!important}body{margin:12mm auto}}" +
      "</style>" +
      '<div class="no-print"><b>СОХРАНЕНИЕ В PDF:</b> нажмите «Печать / сохранить в PDF», выберите «Сохранить как PDF» и нажмите «Сохранить».<br>' +
      '<button onclick="window.print()">Печать / сохранить в PDF</button></div>' +
      '<div style="display:flex;align-items:center;gap:18px"><img src="' + logo + '" style="width:110px;height:110px;object-fit:contain">' +
      "<div><b>" + esc(report.institution) + "</b><br>" + esc(report.code ? report.code + " · " + report.discipline : report.discipline) + "</div></div>" +
      "<h1>" + esc(report.title) + "</h1>" +
      "<p><b>Преподаватель:</b> " + esc(report.teacher) + "<br><b>Студент:</b> " + esc(report.student) +
      "<br><b>Группа:</b> " + esc(report.group) + " · <b>Вариант:</b> " + esc(report.variant) + "</p>" +
      "<h2>Теоретическая часть</h2>" +
      (t.total ? "<p>Результат: <b>" + t.score + "/" + t.total + " (" + t.percent + "%)</b><br>Оценка за тестовую часть: <b>" +
        (t.mark || "—") + "</b><br>Потери фокуса: " + t.losses + "<br>Выходы из полного экрана: " + t.exits +
        "<br>Начало: " + esc(t.started) + "<br>Окончание: " + esc(t.ended) + "</p>" +
        "<table><tr><th>№</th><th>Вопрос</th><th>Ответ студента</th><th>Верный ответ</th><th>Результат</th></tr>" +
        t.answers.map(function (a, i) {
          return "<tr><td>" + (i + 1) + "</td><td>" + esc(a.question) + "</td><td>" + esc(a.chosen) +
            "</td><td>" + esc(a.correctAnswer) + "</td><td>" + (a.correct ? "Верно" : "Неверно") + "</td></tr>";
        }).join("") + "</table>"
        : "<p>Теоретическая часть не предусмотрена вариантом.</p>") +
      "<h2>Практическая часть</h2>" +
      "<p class=\"status\"><b>Статус: " + (pr.evidenceComplete ? "ФАЙЛЫ НА ПРОВЕРКЕ" : "НЕТ ПОЛНОГО КОМПЛЕКТА ПОДТВЕРЖДЕНИЙ") + "</b><br>" +
      (pr.evidenceComplete
        ? "Практические файлы получены и ожидают проверки преподавателем."
        : "Не приложены скриншоты к заданиям: " + pr.missingEvidence.map(esc).join("; ") +
          ". Практический результат не будет засчитан без подтверждений выполнения.") + "</p>" +
      "<p>Вариант " + esc(report.variant) + "; время: " + esc(pr.started) + " — " + esc(pr.ended) + "</p>" +
      (pr.tasks.length ? pr.tasks.map(function (a, i) {
        return "<h3>" + esc(a.title) + "</h3><p>" + esc(a.prompt) + "</p><pre>" +
          esc(a.answer || "Ответ не заполнен") + "</pre>";
      }).join("") : "<p class=\"muted\">Практические задания отсутствуют.</p>") +
      (pr.tasks.length ? pr.tasks.map(function (a, i) {
        return "<h4>Подтверждение задания " + (i + 1) + "</h4>" +
          ((a.evidence || []).length
            ? a.evidence.map(function (f) { return "<p>" + esc(f.name) + '</p><img class="evidence" src="' + f.data + '">'; }).join("")
            : "<p class='muted'>Скриншот не приложен.</p>");
      }).join("") : "") +
      "<h2>Оценивание</h2><table><tr><th>Часть</th><th>Вес</th><th>Результат</th></tr>" +
      "<tr><td>Теория</td><td>40%</td><td>" + (t.mark ? t.mark + " (" + t.score + "/" + t.total + ")" : "—") + "</td></tr>" +
      "<tr><td>Практика</td><td>60%</td><td>" + (pr.tasks.length ? "Файлы на проверке" : "—") + "</td></tr>" +
      "<tr><td>Итоговая оценка</td><td>100%</td><td>Ожидает проверки преподавателя</td></tr></table>" +
      '<p class="muted">Итоговую оценку выставляет преподаватель после проверки ответов и подтверждающих материалов.</p>' +
      '<script type="application/json" id="embedded-data">' + serialized + "<\/script></html>";
  }

  document.addEventListener("visibilitychange", function () {
    if (document.hidden && !$("exam").classList.contains("hidden")) {
      losses++;
      $("losses").textContent = losses;
    }
  });
  document.addEventListener("fullscreenchange", function () {
    if (!$("exam").classList.contains("hidden") && !document.fullscreenElement) {
      exits++;
      $("exits").textContent = exits;
    }
  });

  $("start").onclick = start;
  $("next").onclick = advance;
  $("skip").onclick = skip;
  $("makeReport").onclick = makeReport;
  $("again").onclick = function () { location.href = "./"; };
  Store.load().then(init);
})();
