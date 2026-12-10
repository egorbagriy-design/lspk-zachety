/* Кабинет преподавателя: создание, редактирование и публикация зачётов. */
(function () {
  "use strict";

  if (!Store.authed()) { location.href = "./"; return; }

  function $(x) { return document.getElementById(x); }
  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function splitList(text) {
    return String(text || "").split(",").map(function (s) { return s.trim(); }).filter(Boolean);
  }
  function parseTeacherMap(text) {
    var map = {};
    String(text || "").split(/[;\n]+/).forEach(function (part) {
      var m = part.split(/\s+[—–-]\s+/);
      if (m.length === 2 && m[0].trim() && m[1].trim()) map[m[0].trim()] = m[1].trim();
    });
    return map;
  }
  function teacherMapText(map) {
    return Object.keys(map || {}).map(function (k) { return k + " — " + map[k]; }).join("; ");
  }

  var draft = null;          // редактируемый зачёт
  var activeGroup = "";      // активная вкладка практических заданий

  /* ---------------- список зачётов ---------------- */
  function renderList() {
    var list = Store.catalog();
    $("adminList").innerHTML = list.length ? list.map(function (q) {
      var questions = (q.questions || []).length;
      var tasks = q.practice ? Object.keys(q.practice).reduce(function (n, k) {
        return Math.max(n, (q.practice[k] || []).length);
      }, 0) : 0;
      var published = q.published !== false;
      return '<div class="admin-item">' +
        '<div class="info">' +
          "<h3>" + esc(q.code ? q.code + " · " : "") + esc(q.title || "") + "</h3>" +
          '<div class="badges" style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px">' +
            (published ? '<span class="badge ok">опубликован</span>' : '<span class="badge warn">черновик</span>') +
            (q._source === "local" ? '<span class="badge">локальный</span>' : '<span class="badge brand">в репозитории</span>') +
            '<span class="badge">' + questions + " вопр.</span>" +
            '<span class="badge">' + tasks + " практич.</span>" +
            '<span class="badge">' + esc((q.groups || []).join(", ") || "без групп") + "</span>" +
          "</div>" +
          '<div class="muted small">Обновлён: ' + esc((q.updatedAt || "").slice(0, 10) || "—") +
            (q.discipline ? " · " + esc(q.discipline) : "") + "</div>" +
        "</div>" +
        '<div class="btn-row">' +
          '<a class="btn ghost small" href="quiz.html?id=' + encodeURIComponent(q.id) + '" target="_blank" rel="noopener">Открыть</a>' +
          '<button class="btn secondary small" data-edit="' + esc(q.id) + '" type="button">Изменить</button>' +
          '<button class="btn ghost small" data-toggle="' + esc(q.id) + '" type="button">' +
            (published ? "Снять с публикации" : "Опубликовать") + "</button>" +
          '<button class="btn ghost small" data-dup="' + esc(q.id) + '" type="button">Дублировать</button>' +
          '<button class="btn ghost small" data-export="' + esc(q.id) + '" type="button">Опубликовать на GitHub</button>' +
          '<button class="btn danger small" data-del="' + esc(q.id) + '" type="button">Удалить</button>' +
        "</div></div>";
    }).join("") : '<div class="notice info">Зачётов пока нет. Нажмите «+ Новый зачёт».</div>';
  }

  $("adminList").addEventListener("click", function (e) {
    var btn = e.target.closest("button[data-edit],button[data-toggle],button[data-dup],button[data-export],button[data-del]");
    if (!btn) return;
    var id = btn.getAttribute("data-edit") || btn.getAttribute("data-toggle") ||
      btn.getAttribute("data-dup") || btn.getAttribute("data-export") || btn.getAttribute("data-del");
    var quiz = Store.getQuiz(id);
    if (!quiz) return;

    if (btn.hasAttribute("data-edit")) openEditor(quiz);
    else if (btn.hasAttribute("data-toggle")) {
      quiz.published = quiz.published === false;
      Store.saveQuiz(quiz);
      renderList();
    } else if (btn.hasAttribute("data-dup")) {
      var copy = JSON.parse(JSON.stringify(quiz));
      delete copy._source;
      copy.id = Store.makeId("copy-" + (copy.code || copy.title || "quiz"));
      copy.title = (copy.title || "Зачёт") + " (копия)";
      copy.published = false;
      Store.saveQuiz(copy);
      renderList();
    } else if (btn.hasAttribute("data-export")) {
      publish(quiz);
    } else if (btn.hasAttribute("data-del")) {
      if (confirm("Удалить зачёт «" + (quiz.title || quiz.id) + "»? Действие необратимо.")) {
        Store.removeQuiz(quiz.id);
        renderList();
      }
    }
  });

  function publish(quiz) {
    var out = Store.exportFile(quiz);
    Store.download(quiz.id + ".json", out.json, "application/json");
    setTimeout(function () {
      Store.download("публикация_" + quiz.id + ".md", out.markdown, "text/markdown");
    }, 400);
    alert("Скачаны два файла:\n\n1) " + quiz.id + ".json — содержимое для data/quizzes/" + quiz.id + ".json\n" +
      "2) публикация_" + quiz.id + ".md — пошаговая инструкция и фрагмент для data/catalog.json\n\n" +
      "Загрузите их в репозиторий GitHub — через 1–2 минуты зачёт появится у студентов на всех устройствах.");
  }

  /* ---------------- редактор ---------------- */
  function emptyQuiz() {
    return {
      id: "", code: "", title: "", discipline: "", description: "",
      kind: "mixed", groups: splitList($("defGroups").value || "И2А, И2Б"),
      teacher: "", teacherByGroup: {}, testMinutes: 35, practiceMinutes: 50,
      passScore: 60, published: false, questions: [], practice: {}
    };
  }

  function openEditor(quiz) {
    draft = JSON.parse(JSON.stringify(quiz));
    delete draft._source;
    $("editorTitle").textContent = quiz.id ? "Редактирование: " + (quiz.title || quiz.id) : "Новый зачёт";
    $("fCode").value = draft.code || "";
    $("fTitle").value = draft.title || "";
    $("fDisc").value = draft.discipline || "";
    $("fKind").value = draft.kind || "mixed";
    $("fDesc").value = draft.description || "";
    $("fGroups").value = (draft.groups || []).join(", ");
    $("fTeacher").value = draft.teacher || "";
    $("fTeacherByGroup").value = teacherMapText(draft.teacherByGroup);
    $("fTestMin").value = draft.testMinutes || 35;
    $("fPrMin").value = draft.practiceMinutes || 50;
    $("fPass").value = draft.passScore == null ? 60 : draft.passScore;
    $("editorError").classList.add("hidden");
    draft.practice = draft.practice || {};
    activeGroup = (draft.groups || [])[0] || "";
    renderQuestions();
    renderPracticeTabs();
    $("editor").classList.remove("hidden");
    $("editor").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function closeEditor() {
    $("editor").classList.add("hidden");
    draft = null;
    renderList();
  }

  /* --- вопросы --- */
  function renderQuestions() {
    var box = $("qList");
    box.innerHTML = draft.questions.map(function (q, i) {
      var head = '<div class="q-head"><b>Вопрос ' + (i + 1) + "</b>" +
        '<span class="btn-row">' +
        '<button class="btn secondary small" data-qmove-up="' + i + '" type="button">↑</button>' +
        '<button class="btn secondary small" data-qmove-down="' + i + '" type="button">↓</button>' +
        '<button class="btn danger small" data-qdel="' + i + '" type="button">Удалить</button></span></div>';
      var text = '<label>Текст вопроса</label><textarea data-qtext="' + i + '" style="min-height:70px">' +
        esc(q.q) + "</textarea>";
      var topic = '<div class="field-row"><div><label>Тема / раздел</label>' +
        '<input type="text" data-qtopic="' + i + '" value="' + esc(q.topic || "") + '"></div>' +
        '<div><label>Тип</label><select data-qtype="' + i + '">' +
        '<option value="choice"' + (q.type !== "input" ? " selected" : "") + ">Выбор одного ответа</option>" +
        '<option value="input"' + (q.type === "input" ? " selected" : "") + ">Ввод ответа</option>" +
        "</select></div></div>";

      var body = "";
      if (q.type === "input") {
        body = '<label>Правильный ответ (показывается в отчёте)</label>' +
          '<input type="text" data-qexpected="' + i + '" value="' + esc(q.expected || "") + '">' +
          '<label>Засчитываемые варианты (через запятую, без учёта регистра)</label>' +
          '<input type="text" data-qaccepted="' + i + '" value="' + esc((q.accepted || []).join(", ")) + '">';
      } else {
        var opts = (q.options && q.options.length) ? q.options : ["", ""];
        body = '<label>Варианты ответов (отметьте верный)</label>' +
          opts.map(function (o, k) {
            return '<div class="opt-row"><input type="radio" name="qa' + i + '" data-qanswer="' + i +
              '" value="' + k + '"' + (q.answer === k ? " checked" : "") + ">" +
              '<input type="text" data-qopt="' + i + ":" + k + '" value="' + esc(o) + '" placeholder="Вариант ' +
              String.fromCharCode(65 + k) + '">' +
              '<button class="btn danger small" data-odel="' + i + ":" + k + '" type="button">×</button></div>';
          }).join("") +
          '<button class="btn ghost small" data-oadd="' + i + '" type="button" style="margin-top:6px">+ вариант</button>';
      }
      return '<div class="q-editor">' + head + text + topic + body + "</div>";
    }).join("") || '<p class="muted small">Вопросов нет — работа будет только практической.</p>';
  }

  function readQuestion(node, i) {
    var q = draft.questions[i];
    var text = node.querySelector('[data-qtext="' + i + '"]');
    var topic = node.querySelector('[data-qtopic="' + i + '"]');
    var type = node.querySelector('[data-qtype="' + i + '"]');
    if (text) q.q = text.value.trim();
    if (topic) q.topic = topic.value.trim();
    if (type) q.type = type.value;
    if (q.type === "input") {
      var exp = node.querySelector('[data-qexpected="' + i + '"]');
      var acc = node.querySelector('[data-qaccepted="' + i + '"]');
      if (exp) q.expected = exp.value.trim();
      if (acc) q.accepted = splitList(acc.value);
      delete q.options;
      delete q.answer;
    } else {
      var opts = [];
      node.querySelectorAll('[data-qopt^="' + i + ':"]').forEach(function (inp) {
        opts.push(inp.value.trim());
      });
      var checked = node.querySelector('[data-qanswer="' + i + '"]:checked');
      q.options = opts.filter(function (o) { return o; });
      var answerIndex = checked ? parseInt(checked.value, 10) : -1;
      var kept = 0, mapped = -1;
      for (var k = 0; k < opts.length; k++) {
        if (!opts[k]) continue;
        if (k === answerIndex) mapped = kept;
        kept++;
      }
      q.answer = mapped;
      delete q.accepted;
      delete q.expected;
    }
  }

  function syncQuestions() {
    Array.prototype.forEach.call($("qList").querySelectorAll(".q-editor"), function (node, i) {
      readQuestion(node, i);
    });
  }

  $("qList").addEventListener("click", function (e) {
    var b = e.target.closest("button");
    if (!b) return;
    syncQuestions();
    if (b.hasAttribute("data-qdel")) {
      draft.questions.splice(parseInt(b.getAttribute("data-qdel"), 10), 1);
    } else if (b.hasAttribute("data-qmove-up")) {
      var i = parseInt(b.getAttribute("data-qmove-up"), 10);
      if (i > 0) { var t = draft.questions[i - 1]; draft.questions[i - 1] = draft.questions[i]; draft.questions[i] = t; }
    } else if (b.hasAttribute("data-qmove-down")) {
      var j = parseInt(b.getAttribute("data-qmove-down"), 10);
      if (j < draft.questions.length - 1) { var t2 = draft.questions[j + 1]; draft.questions[j + 1] = draft.questions[j]; draft.questions[j] = t2; }
    } else if (b.hasAttribute("data-oadd")) {
      var qi = parseInt(b.getAttribute("data-oadd"), 10);
      draft.questions[qi].options = (draft.questions[qi].options || []).concat([""]);
    } else if (b.hasAttribute("data-odel")) {
      var pair = b.getAttribute("data-odel").split(":");
      var qr = parseInt(pair[0], 10), oi = parseInt(pair[1], 10);
      var arr = draft.questions[qr].options || [];
      if (arr.length <= 2) return;
      arr.splice(oi, 1);
      if (draft.questions[qr].answer >= arr.length) draft.questions[qr].answer = arr.length - 1;
    } else return;
    renderQuestions();
  });

  $("addChoice").onclick = function () {
    syncQuestions();
    draft.questions.push({ q: "", topic: "", type: "choice", options: ["", "", "", ""], answer: 0 });
    renderQuestions();
  };
  $("addInput").onclick = function () {
    syncQuestions();
    draft.questions.push({ q: "", topic: "", type: "input", expected: "", accepted: [] });
    renderQuestions();
  };

  $("importQuestions").onclick = function () { $("importQuestionsFile").click(); };
  $("importQuestionsFile").onchange = function (e) {
    var file = e.target.files[0];
    if (!file) return;
    var r = new FileReader();
    r.onload = function () {
      try {
        var data = JSON.parse(r.result);
        var arr = Array.isArray(data) ? data : (data.questions || []);
        syncQuestions();
        arr.forEach(function (q) {
          if (!q || !q.q) return;
          draft.questions.push({
            q: String(q.q), topic: String(q.topic || ""),
            type: q.type === "input" ? "input" : "choice",
            options: q.options || undefined,
            answer: typeof q.answer === "number" ? q.answer : 0,
            expected: q.expected || (q.accepted || [])[0] || "",
            accepted: q.accepted || []
          });
        });
        renderQuestions();
      } catch (err) {
        alert("Не удалось прочитать JSON: " + err.message);
      }
      e.target.value = "";
    };
    r.readAsText(file, "utf-8");
  };

  /* --- практика --- */
  function renderPracticeTabs() {
    var groups = draft.groups || [];
    if (groups.length && groups.indexOf(activeGroup) === -1) activeGroup = groups[0];
    $("prTabs").innerHTML = groups.map(function (g) {
      return '<button class="tab' + (g === activeGroup ? " active" : "") + '" data-pgroup="' + esc(g) +
        '" type="button">' + esc(g) + "</button>";
    }).join("");
    $("copyFrom").innerHTML = groups.filter(function (g) { return g !== activeGroup; })
      .map(function (g) { return "<option>" + esc(g) + "</option>"; }).join("");
    renderPracticeList();
  }

  function renderPracticeList() {
    var tasks = (draft.practice && draft.practice[activeGroup]) || [];
    $("prList").innerHTML = tasks.map(function (t, i) {
      return '<div class="q-editor"><div class="q-head"><b>Задание ' + (i + 1) + "</b>" +
        '<button class="btn danger small" data-tdel="' + i + '" type="button">Удалить</button></div>' +
        '<label>Название задания (полное, не номер)</label>' +
        '<input type="text" data-ttitle="' + i + '" value="' + esc(t.title || "") + '">' +
        '<label>Формулировка задания</label>' +
        '<textarea data-tprompt="' + i + '">' + esc(t.prompt || "") + "</textarea></div>";
    }).join("") || '<p class="muted small">Для группы ' + esc(activeGroup || "—") + ' заданий нет.</p>';
  }

  function syncPractice() {
    if (!activeGroup) return;
    var tasks = [];
    Array.prototype.forEach.call($("prList").querySelectorAll(".q-editor"), function (node, i) {
      var title = node.querySelector('[data-ttitle="' + i + '"]');
      var prompt = node.querySelector('[data-tprompt="' + i + '"]');
      tasks.push({ title: title ? title.value.trim() : "", prompt: prompt ? prompt.value.trim() : "" });
    });
    draft.practice[activeGroup] = tasks;
  }

  $("prTabs").addEventListener("click", function (e) {
    var b = e.target.closest("button[data-pgroup]");
    if (!b) return;
    syncPractice();
    activeGroup = b.getAttribute("data-pgroup");
    renderPracticeTabs();
  });

  $("prList").addEventListener("click", function (e) {
    var b = e.target.closest("button[data-tdel]");
    if (!b) return;
    syncPractice();
    draft.practice[activeGroup].splice(parseInt(b.getAttribute("data-tdel"), 10), 1);
    renderPracticeList();
  });

  $("addTask").onclick = function () {
    syncPractice();
    if (!activeGroup) { alert("Сначала укажите группы в поле «Группы»."); return; }
    draft.practice[activeGroup] = draft.practice[activeGroup] || [];
    draft.practice[activeGroup].push({ title: "", prompt: "" });
    renderPracticeList();
  };

  /* Список групп в редакторе меняет и вкладки практики — иначе задания
     останутся привязанными к группе, которую преподаватель уже убрал. */
  $("fGroups").addEventListener("change", function () {
    if (!draft) return;
    syncPractice();
    draft.groups = splitList($("fGroups").value);
    if (draft.groups.indexOf(activeGroup) === -1) activeGroup = draft.groups[0] || "";
    draft.groups.forEach(function (g) { draft.practice[g] = draft.practice[g] || []; });
    renderPracticeTabs();
  });

  $("copyTasks").onclick = function () {
    var sel = $("copyFrom");
    var from = sel.value;
    if (!from) { alert("Нет другой группы для копирования."); return; }
    syncPractice();
    var src = (draft.practice[from] || []).map(function (t) { return { title: t.title, prompt: t.prompt }; });
    if (!src.length) { alert("В группе " + from + " заданий нет."); return; }
    draft.practice[activeGroup] = src;
    renderPracticeList();
  };

  /* --- сохранение --- */
  function collect(publish) {
    syncQuestions();
    syncPractice();

    draft.code = $("fCode").value.trim();
    draft.title = $("fTitle").value.trim();
    draft.discipline = $("fDisc").value.trim();
    draft.kind = $("fKind").value;
    draft.description = $("fDesc").value.trim();
    draft.groups = splitList($("fGroups").value);
    draft.teacher = $("fTeacher").value.trim();
    draft.teacherByGroup = parseTeacherMap($("fTeacherByGroup").value);
    draft.testMinutes = parseInt($("fTestMin").value, 10) || 35;
    draft.practiceMinutes = parseInt($("fPrMin").value, 10) || 50;
    draft.passScore = parseInt($("fPass").value, 10);
    if (isNaN(draft.passScore)) draft.passScore = 60;
    draft.published = publish;

    // удаляем группы, которых больше нет, и подчищаем пустые задания
    var pr = {};
    draft.groups.forEach(function (g) {
      pr[g] = (draft.practice[g] || []).filter(function (t) { return t.title || t.prompt; });
    });
    draft.practice = pr;
    draft.questions = draft.questions.filter(function (q) { return q.q; });

    if (draft.kind === "test") draft.practice = {};
    if (draft.kind === "practice") draft.questions = [];

    var errors = [];
    if (!draft.title) errors.push("Укажите название зачёта.");
    if (!draft.groups.length) errors.push("Укажите хотя бы одну группу.");
    draft.questions.forEach(function (q, i) {
      if (q.type === "choice") {
        if ((q.options || []).filter(function (o) { return o; }).length < 2) {
          errors.push("Вопрос " + (i + 1) + ": нужно минимум два непустых варианта.");
        } else if (q.answer == null || q.answer < 0) {
          errors.push("Вопрос " + (i + 1) + ": не отмечен правильный вариант.");
        }
      } else if (!q.expected && !(q.accepted || []).length) {
        errors.push("Вопрос " + (i + 1) + ": укажите правильный ответ.");
      }
    });
    if (publish && !draft.questions.length && !Object.keys(draft.practice).some(function (g) { return draft.practice[g].length; })) {
      errors.push("Публиковать нечего: добавьте вопросы или практические задания.");
    }
    return errors;
  }

  function save(publish, thenExport) {
    var errors = collect(publish);
    var errBox = $("editorError");
    if (errors.length) {
      errBox.classList.remove("hidden");
      errBox.innerHTML = "<b>Проверьте работу:</b><br>" + errors.slice(0, 8).map(esc).join("<br>");
      errBox.scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }
    errBox.classList.add("hidden");
    if (!draft.id) draft.id = Store.makeId(draft.code || draft.title);
    Store.saveQuiz(draft);
    closeEditor();
    if (thenExport) {
      publish(draft);
    } else {
      alert(publish
        ? "Зачёт сохранён и опубликован — он появился в списке у студентов на этом компьютере.\n\nДля доступа с других устройств нажмите «Опубликовать на GitHub» в списке зачётов."
        : "Черновик сохранён. Студенты его не видят.");
    }
  }

  $("newBtn").onclick = function () { openEditor(emptyQuiz()); };
  $("closeEditor").onclick = closeEditor;
  $("saveDraft").onclick = function () { save(false, false); };
  $("savePublish").onclick = function () { save(true, false); };
  $("saveExport").onclick = function () { save(true, true); };

  /* ---------------- импорт зачёта ---------------- */
  $("importBtn").onclick = function () { $("importFile").click(); };
  $("importFile").onchange = function (e) {
    var file = e.target.files[0];
    if (!file) return;
    var r = new FileReader();
    r.onload = function () {
      try {
        var data = JSON.parse(r.result);
        var list = Array.isArray(data) ? data : [data];
        list.forEach(function (q) {
          if (!q || !q.id) return;
          delete q._source;
          q.published = q.published !== false;
          Store.saveQuiz(q);
        });
        renderList();
        alert("Импортировано зачётов: " + list.length + ". Проверьте настройки и опубликуйте при необходимости.");
      } catch (err) {
        alert("Не удалось прочитать JSON: " + err.message);
      }
      e.target.value = "";
    };
    r.readAsText(file, "utf-8");
  };

  /* ---------------- вкладки ---------------- */
  document.querySelectorAll(".tab[data-tab]").forEach(function (tab) {
    tab.onclick = function () {
      document.querySelectorAll(".tab[data-tab]").forEach(function (t) {
        t.classList.toggle("active", t === tab);
      });
      ["list", "results", "settings", "publish"].forEach(function (name) {
        $("tab-" + name).classList.toggle("hidden", name !== tab.getAttribute("data-tab"));
      });
      if (tab.getAttribute("data-tab") === "results") renderResults();
    };
  });

  /* ---------------- локальные отчёты ---------------- */
  function renderResults() {
    var list = Store.results();
    if (!list.length) {
      $("resultsBox").innerHTML = '<div class="notice info">На этом компьютере зачёты ещё не сдавались.</div>';
      return;
    }
    var rows = list.map(function (r) {
      return "<tr><td>" + esc(r.at.slice(0, 16).replace("T", " ")) + "</td><td>" + esc(r.quizTitle || r.quizId) +
        "</td><td>" + esc(r.student) + "</td><td>" + esc(r.group) + "</td><td>" + esc(r.score + "/" + r.total) +
        "</td><td>" + esc(r.percent + "%") + "</td><td>" + esc(r.mark || "—") + "</td><td>" +
        esc(r.evidenceComplete ? "полно" : "нет скриншотов") + "</td></tr>";
    }).join("");
    $("resultsBox").innerHTML = '<div style="overflow:auto"><table style="width:100%;border-collapse:collapse;font-size:14px">' +
      "<tr>" + ["Дата", "Зачёт", "Студент", "Группа", "Тест", "%", "Оценка", "Практика"]
        .map(function (h) { return '<th style="border:1px solid #dce4ef;padding:8px;background:#f4f7fb;text-align:left">' + h + "</th>"; })
        .join("") + "</tr>" +
      rows.replace(/<td>/g, '<td style="border:1px solid #dce4ef;padding:8px">') + "</table></div>";
  }

  $("exportResults").onclick = function () {
    var list = Store.results();
    if (!list.length) { alert("Журнал пуст."); return; }
    var head = ["Дата", "Зачёт", "Студент", "Группа", "Тест", "Процент", "Оценка", "Скриншоты", "Потери фокуса", "Выходы из экрана"];
    var csv = "\uFEFF" + head.join(";") + "\n" + list.map(function (r) {
      return [r.at, r.quizTitle || r.quizId, r.student, r.group, r.score + "/" + r.total,
        r.percent + "%", r.mark || "", r.evidenceComplete ? "да" : "нет", r.losses, r.exits]
        .map(function (v) { return String(v == null ? "" : v).replace(/;/g, ","); }).join(";");
    }).join("\n");
    Store.download("Журнал_зачётов.csv", csv, "text/csv");
  };

  $("clearResults").onclick = function () {
    if (confirm("Очистить локальный журнал сдачи зачётов?")) {
      Store.clearResults();
      renderResults();
    }
  };

  /* ---------------- настройки ---------------- */
  $("savePw").onclick = function () {
    var a = $("pw1").value, b = $("pw2").value, msg = $("settingsMsg");
    msg.className = "notice";
    if (a.length < 6) {
      msg.classList.add("err");
      msg.textContent = "Пароль короче 6 символов — выберите более надёжный.";
      return;
    }
    if (a !== b) {
      msg.classList.add("err");
      msg.textContent = "Пароли не совпадают.";
      return;
    }
    Store.setPassword(a);
    msg.classList.add("ok");
    msg.textContent = "Пароль сохранён в этом браузере. Запомните его — восстановить можно только сбросом.";
    $("pw1").value = ""; $("pw2").value = "";
    checkDefault();
  };

  $("resetPw").onclick = function () {
    if (!Store.passwordConfigured()) {
      var miss = $("settingsMsg");
      miss.className = "notice err";
      miss.textContent = "Пароль не настроен: владелец портала должен назначить его "
        + "командой py tools/set_access.py и выложить файл data/access.js.";
      return;
    }
    if (confirm("Вернуть пароль, который выдал владелец портала? Локальный пароль будет удалён.")) {
      Store.resetPassword();
      var msg = $("settingsMsg");
      msg.className = "notice warn";
      msg.textContent = "Действует выданный пароль. Если вы его не знаете — запросите новый "
        + "у владельца портала.";
      checkDefault();
    }
  };

  $("saveGroups").onclick = function () {
    try { localStorage.setItem("lspk.default.groups", $("defGroups").value); } catch (e) { /* игнорируем */ }
    var msg = $("settingsMsg");
    msg.className = "notice ok";
    msg.textContent = "Группы по умолчанию сохранены.";
    if (draft) $("fGroups").value = $("defGroups").value;
  };

  function loadGroups() {
    try {
      var v = localStorage.getItem("lspk.default.groups");
      if (v) $("defGroups").value = v;
    } catch (e) { /* игнорируем */ }
  }

  function checkDefault() {
    $("pwWarn").classList.toggle("hidden", !Store.isDefaultPassword());
  }

  $("logoutBtn").onclick = function () {
    Store.logout();
    location.href = "./";
  };

  loadGroups();
  checkDefault();
  Store.load().then(renderList);
})();
