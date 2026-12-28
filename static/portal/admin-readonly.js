(function () {
  function applyReadOnly() {
    document.body.classList.add("is-readonly");
    const actions = document.querySelector(".top-actions") || document.querySelector(".ops-actions");
    if (actions && !document.getElementById("readonly-badge")) {
      const badge = document.createElement("span");
      badge.id = "readonly-badge";
      badge.className = "badge readonly-badge";
      badge.textContent = "Read-only";
      actions.insertBefore(badge, actions.firstChild);
    }
    document.querySelectorAll("[data-admin-only]").forEach(function (node) {
      node.hidden = true;
      node.querySelectorAll("input, select, textarea, button").forEach(function (field) {
        field.disabled = true;
      });
    });
    document.querySelectorAll("form input, form select, form textarea").forEach(function (field) {
      if (field.type !== "hidden") field.disabled = true;
    });
  }

  fetch("/portal/api/bootstrap", { credentials: "same-origin" })
    .then(function (response) { return response.json(); })
    .then(function (payload) {
      if (payload.user && payload.user.role === "viewer") applyReadOnly();
    })
    .catch(function () {});
})();
