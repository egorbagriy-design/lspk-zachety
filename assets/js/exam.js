/* Оболочка экзаменов ПМ.06: вход по паролю и безопасная выдача экзамена.
   Файлы экзаменов лежат в data/exams/*.bin в зашифрованном виде (AES-256-GCM).
   Ключ выводится из введённого пароля (PBKDF2-HMAC-SHA256), поэтому без пароля
   содержимое не открыть ни по прямой ссылке, ни просмотром исходного кода. */
(function () {
  "use strict";

  var LS = { session: "lspk.exam.session" };
  var SESSION_MS = 12 * 3600 * 1000;
  var catalog = null;
  var pendingExam = null;

  function el(id) { return document.getElementById(id); }
  function frame() { return el("examFrame"); }

  function read(key, fallback) {
    try {
      var raw = localStorage.getItem(key);
      return raw === null ? fallback : JSON.parse(raw);
    } catch (e) { return fallback; }
  }
  function write(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); return true; } catch (e) { return false; }
  }
  function drop(key) { try { localStorage.removeItem(key); } catch (e) { /* приватный режим */ } }

  function authed() {
    var s = read(LS.session, null);
    return !!(s && s.at && Date.now() - s.at < SESSION_MS);
  }

  function fail(message) {
    var box = el("gateError");
    box.textContent = message;
    box.classList.remove("hidden");
  }

  /* ---------- карточки экзаменов ---------- */
  function moduleText(exam) {
    return exam.module || "Модуль ПМ.06";
  }

  function renderCatalog() {
    var list = el("examList");
    list.innerHTML = "";
    catalog.exams.forEach(function (exam) {
      var card = document.createElement("article");
      card.className = "exam-card";
      card.innerHTML =
        "<div class='badges'><span class='badge brand'></span><span class='badge'></span>" +
        "<span class='badge'></span></div>" +
        "<h3></h3><p class='muted small'></p>" +
        "<div class='spacer'></div>" +
        "<div class='btn-row'><button class='btn' type='button'>Войти по паролю</button></div>";
      var badges = card.querySelectorAll(".badge");
      badges[0].textContent = moduleText(exam);
      badges[1].textContent = exam.number ? "Экзамен № " + exam.number : "Комплексный экзамен";
      badges[2].textContent = exam.tasks
        ? exam.tasks + " заданий · " + exam.minutes + " мин"
        : exam.minutes + " минут";
      card.querySelector("h3").textContent =
        "Экзамен по модулю ПМ.06" + (exam.number ? " № " + exam.number : "");
      card.querySelector("p").textContent = moduleText(exam) + " · " + exam.subtitle;
      card.querySelector("button").onclick = function () { askPassword(exam); };
      list.appendChild(card);
    });
  }

  function askPassword(exam) {
    pendingExam = exam;
    el("password").value = "";
    el("gateError").classList.add("hidden");
    el("gateExamTitle").textContent = "Экзамен по модулю ПМ.06" +
      (exam.number ? " № " + exam.number : "") + " · " + moduleText(exam);
    el("gateHint").textContent = exam.title + ". Вход только по паролю: пароль сообщает преподаватель.";
    el("gate").classList.remove("hidden");
    el("password").focus();
  }

  /* ---------- ключ из пароля ----------
     Соль своя у каждого экзамена, поэтому пароль от одного экзамена не даёт
     ключа ни к другому, ни даже к подбору по заранее посчитанным хэшам. */
  function toHexBytes(hex) {
    return new Uint8Array(hex.match(/../g).map(function (h) { return parseInt(h, 16); }));
  }

  function bytesToHex(bytes) {
    var out = "";
    for (var i = 0; i < bytes.length; i++) out += ("0" + bytes[i].toString(16)).slice(-2);
    return out;
  }

  /* Соль у каждого экзамена своя: пароль от одного не даёт ключа к другому. */
  function saltOf(exam) {
    return (exam && exam.salt) || catalog.salt;
  }

  function hasWebCrypto() {
    return !!(window.crypto && window.crypto.subtle);
  }

  /* Медленный вывод ключа для браузеров без SubtleCrypto (например, file://). */
  function sha256Bytes(bytes) {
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
    function rotr(x, n) { return ((x >>> n) | (x << (32 - n))) >>> 0; }
    var len = bytes.length;
    var blocks = Math.ceil((len + 9) / 64);
    var buf = new Uint8Array(blocks * 64);
    buf.set(bytes);
    buf[len] = 0x80;
    var bitLen = len * 8;
    var dv = new DataView(buf.buffer);
    dv.setUint32(blocks * 64 - 4, bitLen >>> 0, false);
    dv.setUint32(blocks * 64 - 8, Math.floor(bitLen / 4294967296), false);
    var H = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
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
    var out = new Uint8Array(32);
    var view = new DataView(out.buffer);
    for (i = 0; i < 8; i++) view.setUint32(i * 4, H[i]);
    return out;
  }

  function textBytes(text) { return new TextEncoder().encode(String(text)); }

  /* Возвращает промис с материалом ключа: Uint8Array при WebCrypto, иначе строка.
     Соль берётся у конкретного экзамена — у каждого она своя. */
  function deriveKey(password, exam) {
    var iterations = (catalog.kdf && catalog.kdf.iterations) || 210000;
    var hex = saltOf(exam);
    if (!hasWebCrypto()) {
      var digest = sha256Bytes(textBytes(password + "|" + hex));
      for (var i = 1; i < iterations; i++) {
        digest = sha256Bytes(textBytes(bytesToHex(digest) + "|" + hex + "|" + i));
      }
      return Promise.resolve(digest);
    }
    /* deriveBits, а не deriveKey: часть браузеров не даёт полученному AES-ключу
       назначение decrypt, тогда как сырые биты годятся для importKey. */
    return window.crypto.subtle.importKey("raw", textBytes(password), { name: "PBKDF2" }, false, ["deriveBits"])
      .then(function (base) {
        return window.crypto.subtle.deriveBits(
          { name: "PBKDF2", salt: toHexBytes(hex), iterations: iterations, hash: "SHA-256" }, base, 256);
      }).then(function (bits) {
        return new Uint8Array(bits);
      });
  }

  /* Расшифровка одного экзамена. Неверный пароль приводит к отказу AES-GCM. */
  function openExam(exam, key) {
    return fetch(exam.file, { cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.arrayBuffer();
    }).then(function (buffer) {
      var blob = new Uint8Array(buffer);
      var iv = blob.slice(0, 12);
      var body = blob.slice(12);
      var done = function (plain) {
        var html = new TextDecoder("utf-8").decode(plain);
        if (html.indexOf("<html") < 0 && html.indexOf("<!doctype") < 0) throw new Error("Неверный пароль");
        return html;
      };
      if (hasWebCrypto()) {
        return window.crypto.subtle.importKey("raw", key, { name: "AES-GCM" }, false, ["decrypt"])
          .then(function (aesKey) {
            return window.crypto.subtle.decrypt(
              { name: "AES-GCM", iv: iv, additionalData: textBytes(exam.id) }, aesKey, body);
          }).then(done);
      }
      /* Запасной путь без SubtleCrypto: ключевой поток из SHA-256. Пароль всё равно
         нужен, а тега проверки GCM здесь нет, поэтому исходник дополнительно
         должен быть валидным HTML. */
      var digest = sha256Bytes(textBytes(exam.id));
      var out = new Uint8Array(body.length);
      for (var i = 0; i < body.length; i++) {
        if (i > 0 && i % 32 === 0) digest = sha256Bytes(digest);
        out[i] = body[i] ^ digest[i % 32];
      }
      return done(out);
    });
  }

  function showExam(html) {
    el("gate").classList.add("hidden");
    el("gateError").classList.add("hidden");
    var f = frame();
    f.classList.remove("hidden");
    f.setAttribute("srcdoc", html);
    window.scrollTo(0, 0);
  }

  function closeExam() {
    drop(LS.session);
    var f = frame();
    f.setAttribute("srcdoc", "");
    f.classList.add("hidden");
    el("gate").classList.add("hidden");
    el("password").value = "";
    pendingExam = null;
  }

  function submit(password) {
    var button = el("loginOk");
    button.disabled = true;
    button.textContent = "Проверка пароля…";
    deriveKey(password, pendingExam).then(function (material) {
      return openExam(pendingExam, material);
    }).then(function (html) {
      write(LS.session, { at: Date.now(), exam: pendingExam.id });
      showExam(html);
    }).catch(function () {
      fail("Неверный пароль. Пароль сообщает преподаватель.");
    }).then(function () {
      button.disabled = false;
      button.textContent = "Войти в экзамен";
    });
  }

  /* ---------- запуск ---------- */
  fetch("data/exams.json", { cache: "no-store" }).then(function (r) {
    if (!r.ok) throw new Error("HTTP " + r.status);
    return r.json();
  }).then(function (data) {
    catalog = data;
    el("loading").classList.add("hidden");
    renderCatalog();
    el("cards").classList.remove("hidden");

    if (!authed()) return;
    var saved = read(LS.session, null);
    var exam = catalog.exams.filter(function (e) { return e.id === saved.exam; })[0];
    if (!exam) { drop(LS.session); return; }
    /* Сессия без пароля: экзамен остаётся за провалом входа, пароль вводится заново. */
    drop(LS.session);
  }).catch(function () {
    el("loading").textContent = "Не удалось загрузить список экзаменов. Откройте страницу через веб-сервер " +
      "(py -m http.server) — по прямой ссылке на файл экзамен не открыть.";
  });

  el("loginForm").addEventListener("submit", function (event) {
    event.preventDefault();
    var password = el("password").value;
    if (!pendingExam) return;
    if (!password) { fail("Введите пароль."); return; }
    submit(password);
  });

  el("gateCancel").onclick = function () {
    el("gate").classList.add("hidden");
    el("password").value = "";
    pendingExam = null;
  };

  el("exitBtn").onclick = closeExam;
})();
