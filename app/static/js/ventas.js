// Edición dinámica de filas en la tabla de validación de ventas.
// Sin manejadores inline (onclick): usamos addEventListener para respetar la CSP.
document.addEventListener("DOMContentLoaded", function () {
  var tbody = document.getElementById("filas-venta");
  var template = document.getElementById("fila-template");
  var addBtn = document.getElementById("add-fila");

  if (addBtn && template && tbody) {
    addBtn.addEventListener("click", function () {
      tbody.appendChild(template.content.cloneNode(true));
    });
  }

  // Delegación: funciona para filas existentes y para las agregadas luego.
  document.addEventListener("click", function (event) {
    var target = event.target;
    if (target && target.classList && target.classList.contains("quitar-fila")) {
      var row = target.closest("tr");
      if (row) {
        row.remove();
      }
    }
  });
});
