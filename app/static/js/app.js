// Confirmación de formularios sin handlers inline (compatible con la CSP).
// Cualquier <form data-confirm="mensaje"> pedirá confirmación antes de enviarse.
document.addEventListener("submit", function (event) {
  var form = event.target;
  if (form && form.matches && form.matches("form[data-confirm]")) {
    if (!window.confirm(form.getAttribute("data-confirm"))) {
      event.preventDefault();
    }
  }
});
