(function () {
  function getCookie(name) {
    const value = "; " + document.cookie;
    const parts = value.split("; " + name + "=");
    if (parts.length === 2) return parts.pop().split(";").shift();
    return "";
  }

  window.getCsrfToken = function () {
    return getCookie("csrftoken");
  };

  document.addEventListener("submit", function (e) {
    const form = e.target;
    if (!form || !form.matches("form[data-confirm]")) return;
    const msg = form.getAttribute("data-confirm") || "Are you sure?";
    if (!window.confirm(msg)) {
      e.preventDefault();
    }
  });
})();
