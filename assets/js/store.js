/* Хранилище данных «Портала зачётов ЛСПК».
   Каталог и тексты зачётов берутся из репозитория (data/…), а изменения
   преподавателя хранятся в localStorage браузера и накладываются поверх. */
(function (global) {
  "use strict";

  var LS = {
    quiz: "lspk.quiz.",
    session: "lspk.session",
    secret: "lspk.secret",
    results: "lspk.results"
  };

  /* ---------- SHA-256 (чтобы пароль не лежал в репозитории открытым текстом) ---------- */
  var K = [
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2
  ];

  function sha256(text) {
    var bytes = new TextEncoder().encode(String(text));
    var H = [
      0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
      0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19
    ];
    var len = bytes.length;
    var withOne = len + 1;
    var blocks = Math.ceil((withOne + 8) / 64);
    var total = blocks * 64;
    var buf = new Uint8Array(total);
    buf.set(bytes);
    buf[len] = 0x80;
    var bitLen = len * 8;
    var dv = new DataView(buf.buffer);
    dv.setUint32(total - 4, bitLen >>> 0, false);
    dv.setUint32(total - 8, Math.floor(bitLen / 4294967296), false);

    var w = new Int32Array(64);
    for (var b = 0; b < blocks; b++) {
      var off = b * 64;
      for (var i = 0; i < 16; i++) w[i] = dv.getInt32(off + i * 4, false);
      for (i = 16; i < 64; i++) {
        var x = w[i - 15], y = w[i - 2];
        var s0 = (rotr(x, 7) ^ rotr(x, 18) ^ (x >>> 3)) | 0;
        var s1 = (rotr(y, 17) ^ rotr(y, 19) ^ (y >>> 10)) | 0;
        w[i] = (w[i - 16] + s0 + w[i - 7] + s1) | 0;
      }
      var a = H[0], bb = H[1], c = H[2], d = H[3], e = H[4], f = H[5], g = H[6], h = H[7];
      for (i = 0; i < 64; i++) {
        var S1 = (rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25)) | 0;
        var ch = ((e & f) ^ (~e & g)) | 0;
        var t1 = (h + S1 + ch + K[i] + w[i]) | 0;
        var S0 = (rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22)) | 0;
        var maj = ((a & bb) ^ (a & c) ^ (bb & c)) | 0;
        var t2 = (S0 + maj) | 0;
        h = g; g = f; f = e; e = (d + t1) | 0;
        d = c; c = bb; bb = a; a = (t1 + t2) | 0;
      }
      H[0] = (H[0] + a) | 0; H[1] = (H[1] + bb) | 0; H[2] = (H[2] + c) | 0; H[3] = (H[3] + d) | 0;
      H[4] = (H[4] + e) | 0; H[5] = (H[5] + f) | 0; H[6] = (H[6] + g) | 0; H[7] = (H[7] + h) | 0;
    }
    var out = "";
    for (i = 0; i < 8; i++) out += ("00000000" + (H[i] >>> 0).toString(16)).slice(-8);
    return out;
  }
  function rotr(x, n) { return ((x >>> n) | (x << (32 - n))) >>> 0; }

  /* Растяжение пароля: солью и итерациями, чтобы по открытому коду сайта
     пароль нельзя было ни прочитать, ни быстро подобрать. */
  var PW_ITERATIONS = 3000;

  function randomHex(bytes) {
    var buf = new Uint8Array(bytes);
    (global.crypto || global.msCrypto).getRandomValues(buf);
    var out = "";
    for (var i = 0; i < buf.length; i++) out += ("0" + buf[i].toString(16)).slice(-2);
    return out;
  }

  function derive(password, salt, iterations) {
    var digest = sha256(salt + "|" + password);
    for (var i = 1; i < iterations; i++) {
      digest = sha256(digest + "|" + salt + "|" + i);
    }
    return digest;
  }

  function buildVerifier(password) {
    var salt = randomHex(16);
    return { salt: salt, iterations: PW_ITERATIONS, hash: derive(password, salt, PW_ITERATIONS) };
  }

  function verify(password, verifier) {
    if (!verifier || !verifier.salt || !verifier.hash) return false;
    var rounds = verifier.iterations || PW_ITERATIONS;
    var digest = derive(password, verifier.salt, rounds);
    // сравнение без раннего выхода, чтобы не измерять время подбора
    var a = digest, b = verifier.hash, diff = a.length !== b.length ? 1 : 0;
    for (var i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
    return diff === 0;
  }

  /* ---------- localStorage ---------- */
  function read(key, fallback) {
    try {
      var raw = localStorage.getItem(key);
      return raw === null ? fallback : JSON.parse(raw);
    } catch (e) {
      return fallback;
    }
  }
  function write(key, value) {
    try {
      localStorage.setItem(key, JSON.stringify(value));
      return true;
    } catch (e) {
      return false;
    }
  }
  function drop(key) {
    try { localStorage.removeItem(key); } catch (e) { /* приватный режим — пропускаем */ }
  }

  /* ---------- доступ к файлам репозитория ---------- */
  function base() {
    var el = document.getElementById("app-base");
    return (el && el.getAttribute("data-base")) || ".";
  }
  function fetchJson(rel) {
    return fetch(base() + "/" + rel, { cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }

  /* ---------- каталог зачётов ---------- */
  function seedQuizzes() {
    return (global.SEED_QUIZZES || []).map(function (q) { return JSON.parse(JSON.stringify(q)); });
  }

  /* Зачёты, подгруженные из data/catalog.json (публикации других преподавателей). */
  var fileQuizzes = [];
  var loadPromise = null;

  function load() {
    if (loadPromise) return loadPromise;
    loadPromise = fetchJson("data/catalog.json")
      .then(function (catalog) {
        var items = Array.isArray(catalog) ? catalog : (catalog.quizzes || []);
        var wanted = items.filter(function (x) {
          return x && x.file && seedQuizzes().every(function (s) { return s.id !== x.id; });
        });
        return Promise.all(wanted.map(function (item) {
          return fetchJson(item.file).then(function (quiz) {
            quiz.published = item.published === false ? false : quiz.published !== false;
            quiz._fromFile = item.file;
            return quiz;
          }).catch(function () { return null; });
        }));
      })
      .then(function (list) {
        fileQuizzes = list.filter(Boolean);
        return fileQuizzes;
      })
      .catch(function () {
        /* data/catalog.json недоступен (открытие через file://) — работаем по seed.js */
        fileQuizzes = [];
        return fileQuizzes;
      });
    return loadPromise;
  }

  function localQuizzes() {
    var list = [];
    Object.keys(localStorage).forEach(function (key) {
      if (key.indexOf(LS.quiz) === 0) {
        var q = read(key, null);
        if (q && q.id) list.push(q);
      }
    });
    return list;
  }

  /* Каталог = файлы репозитория + то, что добавил преподаватель в этом браузере.
     Порядок: сначала новые (локальные), затем опубликованные из репозитория. */
  function catalog() {
    var seed = seedQuizzes();
    var local = localQuizzes();
    var byId = {};

    function put(quiz, source) {
      if (!quiz || !quiz.id) return;
      var prev = byId[quiz.id];
      if (!prev || quiz.updatedAt > prev.updatedAt) {
        byId[quiz.id] = Object.assign({}, quiz, { _source: prev ? prev._source : source });
      }
    }

    seed.forEach(function (q) { put(q, "repo"); });
    fileQuizzes.forEach(function (q) { put(q, "file"); });
    /* запись преподавателя всегда важнее версии из репозитория */
    local.forEach(function (q) { put(q, "local"); });

    var list = Object.keys(byId).map(function (id) { return byId[id]; });
    list.sort(function (a, b) {
      var pa = a.published === false ? 1 : 0, pb = b.published === false ? 1 : 0;
      if (pa !== pb) return pa - pb;
      return String(a.code || "").localeCompare(String(b.code || ""), "ru");
    });
    return list;
  }

  function published() {
    return catalog().filter(function (q) { return q.published !== false; });
  }

  function getQuiz(id) {
    var local = read(LS.quiz + id, null);
    var repo = catalog().filter(function (q) { return q.id === id; })[0] || null;
    if (local && repo) return local.updatedAt >= repo.updatedAt ? local : repo;
    return local || repo;
  }

  function saveQuiz(quiz) {
    quiz.updatedAt = new Date().toISOString();
    if (!quiz.id) quiz.id = makeId(quiz.title || quiz.code || "quiz");
    write(LS.quiz + quiz.id, quiz);
    return quiz;
  }

  function removeQuiz(id) {
    drop(LS.quiz + id);
    fileQuizzes = fileQuizzes.filter(function (q) { return q.id !== id; });
  }

  function makeId(text) {
    var slug = String(text).toLowerCase().replace(/[^a-zа-я0-9]+/gi, "-").replace(/^-+|-+$/g, "");
    var baseId = slug.slice(0, 40) || "quiz";
    var id = baseId, n = 2;
    while (getQuiz(id)) { id = baseId + "-" + n; n++; }
    return id;
  }

  /* ---------- вход преподавателя ----------
     Сам нигде не хранится и нигде не показывается. В открытом коде сайта лежит
     только верификатор (случайная соль + число итераций + хэш), восстановить
     из него пароль нельзя. Свой верификатор после смены пароля — в localStorage. */

  function baseVerifier() {
    var fromFile = global.QUIZ_ACCESS;
    if (fromFile && fromFile.salt && fromFile.hash) return fromFile;
    return null;
  }

  function secretVerifier() {
    return read(LS.secret, null) || baseVerifier();
  }

  function isDefaultPassword() {
    return read(LS.secret, null) === null;
  }

  function setPassword(plain) {
    return write(LS.secret, buildVerifier(plain));
  }

  function checkPassword(plain) {
    var verifier = secretVerifier();
    if (!verifier) return false;
    return verify(plain, verifier);
  }

  /* Возврат к паролю из data/access.js (его знает только владелец репозитория). */
  function resetPassword() {
    drop(LS.secret);
  }

  function passwordConfigured() {
    return !!secretVerifier();
  }

  function login(plain) {
    if (!checkPassword(plain)) return false;
    write(LS.session, { at: Date.now() });
    return true;
  }
  function authed() {
    var s = read(LS.session, null);
    return !!(s && s.at && Date.now() - s.at < 12 * 3600 * 1000);
  }
  function logout() {
    drop(LS.session);
  }

  /* ---------- локальные отчёты (резервные копии с этой машины) ---------- */
  function addResult(record) {
    var list = read(LS.results, []);
    list.unshift(record);
    write(LS.results, list.slice(0, 200));
    return list;
  }
  function results() {
    return read(LS.results, []);
  }
  function clearResults() {
    drop(LS.results);
  }

  /* ---------- публикация в репозиторий ---------- */
  function quizToJson(quiz) {
    var copy = Object.assign({}, quiz);
    delete copy._source;
    delete copy._fromFile;
    return copy;
  }

  function exportFile(quiz) {
    var data = "data/quizzes/" + quiz.id + ".json";
    var json = JSON.stringify(quizToJson(quiz), null, 2);
    var lines = [
      "# Публикация зачёта «" + (quiz.title || quiz.id) + "»",
      "",
      "## 1. Файл зачёта",
      "Создайте файл `" + data + "` и вставьте в него содержимое:",
      "",
      "```json",
      json,
      "```",
      "",
      "## 2. Регистрация в каталоге",
      "Откройте `data/catalog.json` и добавьте объект в конец массива `quizzes`",
      "(если такой записи ещё нет):",
      "",
      "```json",
      JSON.stringify({
        id: quiz.id,
        code: quiz.code || "",
        title: quiz.title || "",
        discipline: quiz.discipline || "",
        file: data,
        published: quiz.published !== false
      }, null, 2),
      "```",
      "",
      "## 3. Отправка изменений",
      "```bash",
      "git add " + data + " data/catalog.json",
      'git commit -m "feat(quizzes): публикация ' + (quiz.code || quiz.id) + '"',
      "git push origin main",
      "```",
      "",
      "После завершения GitHub Actions пересоберёт и опубликует портал",
      "на GitHub Pages — зачёт появится у студентов в списке."
    ].join("\n");
    return { json: json, markdown: lines, path: data };
  }

  function download(name, text, mime) {
    var blob = new Blob([text], { type: (mime || "text/plain") + ";charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
  }

  global.Store = {
    keys: LS,
    load: load,
    catalog: catalog,
    published: published,
    getQuiz: getQuiz,
    saveQuiz: saveQuiz,
    removeQuiz: removeQuiz,
    makeId: makeId,
    login: login,
    logout: logout,
    authed: authed,
    checkPassword: checkPassword,
    setPassword: setPassword,
    resetPassword: resetPassword,
    isDefaultPassword: isDefaultPassword,
    passwordConfigured: passwordConfigured,
    buildVerifier: buildVerifier,
    verify: verify,
    addResult: addResult,
    results: results,
    clearResults: clearResults,
    exportFile: exportFile,
    download: download,
    fetchJson: fetchJson,
    sha256: sha256
  };
})(window);
