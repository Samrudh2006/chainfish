/* The build line, read from the record beside this page.

   The record is the source: this script renders "build <short> generated <when>, <n> files
   hashed" from docs/build.json at load, so a page and its record that disagree are visible to a
   reader rather than only to a checker. If the record is missing or incomplete it says so in
   words - it never renders "undefined", which looks like a stamp and is worse than none. */
(function () {
  var el = document.getElementById("build-line");
  if (!el) return;
  function say(text) { el.textContent = text; }
  fetch("build.json", { cache: "no-cache" })
    .then(function (res) {
      if (!res.ok) throw new Error("HTTP " + res.status);
      return res.json();
    })
    .then(function (record) {
      var sha = String(record.commit || "");
      var short = String(record.short || sha.slice(0, 9));
      var when = String(record.generated || "");
      var files = record.files && typeof record.files === "object" ? Object.keys(record.files) : [];
      if (!short || !when || !files.length) throw new Error("incomplete record");
      say("build " + short + " generated " + when + ", " + files.length + " files hashed");
    })
    .catch(function () {
      say("build record unreadable: docs/build.json is served beside this page");
    });
})();
