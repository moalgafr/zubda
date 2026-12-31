// Stands in for the server in demo.html. SAVED holds its recorded answers (see make_demo.py).
{
  const NOT_HERE = {
    code: "NOT_IN_DEMO",
    detail: "",
    title: { en: "This page only has finished examples", ar: "هذه الصفحة تضم أمثلة جاهزة فقط" },
    help: {
      en: "To process this video, start the app as README.md describes.",
      ar: "لمعالجة هذا الفيديو شغّل التطبيق كما يشرح README.md.",
    },
  };
  const answer = (body, status = 200) => new Response(JSON.stringify(body), { status });

  window.fetch = async (path, init) => {
    const saved = SAVED.answers;
    if (path.startsWith("/api/jobs?")) return answer({ id: null }); // nothing is being worked on
    if (path !== "/api/jobs") return answer(saved[path] ?? { error: NOT_HERE }, saved[path] ? 200 : 404);
    const ask = JSON.parse(init.body);
    const id = ask.url.match(/[\w-]{11}(?![\w-])/)?.[0];
    const result = saved[`/api/results/${id}?lang=${ask.lang}`];
    // A saved result can't stand for a run without the route it came from.
    const possible = result && !ask.disabled?.includes(result.transcript.route);
    if (possible) return answer({ status: "done", result });
    return answer({ error: SAVED.failures[id] ?? NOT_HERE }, 404);
  };

  // The download links have no server to go to either.
  addEventListener("click", (e) => {
    const link = e.target.closest?.('a[href^="/api/results/"]');
    if (!link) return;
    e.preventDefault();
    const path = link.getAttribute("href");
    const q = new URLSearchParams(path.split("?")[1]);
    const file = document.createElement("a");
    file.href = URL.createObjectURL(new Blob([SAVED.answers[path]], { type: "text/plain" }));
    file.download = `${path.split("/")[3]}.${q.get("text")}.${q.get("format")}`;
    file.click();
    setTimeout(() => URL.revokeObjectURL(file.href), 1000);
  });

  // Some browsers do not let a page opened from a folder change its address.
  const push = history.pushState.bind(history);
  history.pushState = (...args) => {
    try {
      push(...args);
    } catch {}
  };
}
