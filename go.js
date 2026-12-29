// Stable entry point: looks up the current tunnel address in links.json and redirects to the first one that answers.
(function () {
  var svc = document.documentElement.getAttribute("data-svc");
  var msg = document.getElementById("msg");
  var alt = document.getElementById("alt");
  var tries = 0;

  function say(t) { msg.textContent = t; }

  function ping(url) {
    var ctl = new AbortController();
    var timer = setTimeout(function () { ctl.abort(); }, 7000);
    return fetch(url.replace(/\/$/, "") + "/ping?t=" + Date.now(), { mode: "cors", cache: "no-store", signal: ctl.signal })
      .then(function (r) { clearTimeout(timer); return r.ok; })
      .catch(function () { clearTimeout(timer); return false; });
  }

  function go(url) {
    say("Membuka…");
    location.replace(url.replace(/\/$/, "") + "/" + location.hash);
  }

  function run() {
    tries++;
    say(tries > 1 ? "Server sedang dinyalakan ulang, mencoba lagi (" + tries + ")…" : "Mencari alamat server terbaru…");
    fetch("../links.json?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .catch(function () { return {}; })
      .then(function (links) {
        var L = links[svc] || {};
        alt.innerHTML = "";
        [["Cloudflare", L.cloudflare], ["Cadangan (Dev Tunnels)", L.devtunnel]].forEach(function (x) {
          if (!x[1]) return;
          var a = document.createElement("a");
          a.href = x[1]; a.textContent = x[0]; a.rel = "noopener";
          alt.appendChild(a);
        });
        var first = L.cloudflare ? ping(L.cloudflare) : Promise.resolve(false);
        return first.then(function (ok) {
          if (ok) return go(L.cloudflare);
          if (L.devtunnel) return ping(L.devtunnel).then(function (ok2) {
            // Dev Tunnels may answer with its own confirmation page instead of /ping, so it is still opened as the fallback.
            if (ok2 || tries >= 2) return go(L.devtunnel);
            setTimeout(run, 15000);
          });
          setTimeout(run, 15000);
        });
      });
  }
  run();
})();
