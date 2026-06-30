# Manual del Operador — Krave

Guía de uso del sistema Krave para el rol **Operador**. Este manual se irá
ampliando conforme se habiliten las funciones de cada sprint.

---

## 1. Inicio de sesión

El acceso al sistema es personal: cada operador tiene su propio usuario y
contraseña, creados previamente por el SuperAdministrador.

### Pasos para ingresar

1. Abre el navegador en la dirección que te indique el administrador
   (por ejemplo, `http://127.0.0.1:8000` en el equipo local).
2. Se mostrará la pantalla **Iniciar sesión**.
3. Escribe tu **usuario** y tu **contraseña**.
4. Pulsa **Entrar**.

Si los datos son correctos, accederás a tu pantalla de inicio de Operador. Si
no, verás el mensaje *«Usuario o contraseña incorrectos»*; vuelve a
intentarlo o solicita al administrador que restablezca tu acceso.

### Recomendaciones de seguridad

- Tu contraseña tiene un mínimo de **8 caracteres**. No la compartas con nadie.
- No dejes la sesión abierta en equipos compartidos.
- Al terminar tu jornada, cierra la sesión con el botón **Salir** (esquina
  superior derecha).

### Cerrar sesión

Pulsa **Salir** en la barra superior. Volverás a la pantalla de inicio de
sesión y tu sesión quedará cerrada de forma segura.

---

## 2. Ingreso de ventas

El sistema interpreta pedidos escritos en **lenguaje natural** (por ejemplo, los
que copias directamente de WhatsApp) y los convierte en una venta. Tú siempre
revisas y confirmas antes de guardar: la IA propone, tú validas.

### Paso a paso

1. En la barra superior, entra a **Nueva venta** (o desde tu pantalla de inicio,
   la tarjeta **Ingreso de ventas**).
2. **Pega el pedido** tal cual lo recibiste en el cuadro de texto. Ejemplo:

   > *1 combo 400gr sólo bondiola + 2 chorizos con sólo patacón Rappi pago por tarjeta*

3. Pulsa **Interpretar pedido**. El sistema extrae automáticamente:
   - el **canal** (WhatsApp, Rappi, PedidosYa, Local…),
   - el **método de pago** (Efectivo, Tarjeta, Transferencia, Mercado Pago…),
   - y la lista de **productos con sus cantidades**.

### Revisar y corregir

Verás una tabla con la interpretación de la IA. **Revísala siempre**, porque la
IA puede equivocarse:

- Cada producto es un **menú desplegable** con los productos del maestro. Si la
  IA eligió mal, abre el desplegable y selecciona el producto correcto.
- Ajusta la **cantidad** de cada fila si hace falta (puedes escribir el número
  libremente, con coma o punto).
- Usa **+ Agregar producto** para sumar una fila que la IA no detectó, o
  **Quitar** para eliminar una fila sobrante.
- Confirma que el **canal** y el **método de pago** sean correctos.

> Si la IA no está disponible, verás un aviso y la tabla aparecerá vacía: en ese
> caso, carga el pedido manualmente con **+ Agregar producto**.

### Confirmar

Cuando la tabla refleje el pedido real, pulsa **Confirmar y Guardar**. El sistema:

- registra la venta (con su total), y
- **descuenta automáticamente** del inventario teórico los insumos que componen
  cada producto, según su receta.

Verás la venta en la lista de **Ventas**. Recuerda que las recetas y los
productos los define el SuperAdministrador: tú no puedes modificarlos.

---

## 3. (Solo SuperAdministrador) Registro de compras y costos

> Esta sección **no aplica al Operador**: la realiza el SuperAdministrador. Se
> documenta aquí para tener un único manual de referencia.

### Registrar una compra en lenguaje natural

1. Entra a **Compras → Nueva compra**.
2. Pega la compra tal como la anotaste. Ejemplo:

   > *Bandejas J-1 x 200 unidades 86800*
   > *Sal x 3000 gramos 7500*

3. Pulsa **Interpretar compra**. La IA (Google Gemini) mapea cada término a un
   insumo del maestro (por ejemplo, *Bandejas J-1* → *Empaque P-1*) y detecta la
   cantidad, la unidad y el costo total.
4. **Revisa y corrige** cada fila con los desplegables (igual que en ventas) y
   pulsa **Confirmar y Guardar**.

> Si no hay clave de IA configurada en `.env`, verás un aviso y podrás cargar la
> compra a mano con **+ Agregar insumo**.

### Cómo se actualizan los costos

- **Insumos medibles** (se descuentan por receta): al comprar, el sistema
  recalcula el **costo promedio ponderado** del insumo, mezclando el stock
  previo con la nueva compra. Así el costo de los platos se actualiza solo.
- **Insumos inmedibles** (sal, aderezos): no se miden por gramaje. Cada compra
  abre un **lote**; cuando el insumo se agota o se recompra, su costo se divide
  entre los **platos vendidos** durante ese periodo, generando un **Costo de
  Merma por Plato**.

En **Costos** verás el costo de producción real de cada plato (receta + merma) y
su margen. Para cerrar manualmente el lote de un inmedible agotado, usa el botón
**Marcar agotado**.

---

## 4. Roles y Caja Menor (Sprint 4)

El sistema tiene **tres niveles de usuario**:

| Rol | Acceso |
|-----|--------|
| **SuperAdministrador** | Total: datos maestros, compras (propias y compartidas), costos, usuarios, reposición de caja menor. |
| **Socio** (Gilberto) | Solo el dashboard de su línea **Clásicos Urbanos**, compras de **sus** insumos y operación de la **Caja Menor** (egresos). |
| **Operador** (Auxiliar) | Solo **ingreso de ventas** por NLP. Sin acceso a dinero, compras ni configuración. |

### Contabilidad de compras (50/50 automático)

Cada insumo tiene una **propiedad**: SuperAdmin, Socio o **Compartido**. Cuando el
SuperAdmin compra un insumo **Compartido** (p. ej. Papel Aluminio $33.000), el
sistema actualiza el stock y **divide el gasto 50/50**: la mitad a las líneas del
SuperAdmin y la mitad a la línea del Socio (Clásicos Urbanos). Se ve en **Costos →
Gastos por línea**.

### Caja Menor (fondo independiente del Socio)

- Es un **fondo físico rotatorio** que inicia con **$100.000 COP** y **no** toca
  las ventas de la registradora.
- **Egresos** (los registra Gilberto en **Caja menor → Registrar egreso**): cada
  salida se carga como gasto operativo de la línea **Barril**.
- **Alerta**: si el saldo baja a **$10.000 COP o menos**, el SuperAdmin ve una
  alerta en su panel.
- **Reposición** (solo SuperAdmin, en **Caja → Reponer**): ingresa el monto a
  recargar y puede adjuntar **foto/PDF o un enlace** del comprobante.

---

## Alcance del rol Operador

Como Operador tendrás acceso a las operaciones diarias:

- **Ingreso de ventas** ✅ (disponible — ver sección 2)
- **Inventario final** (próximo sprint)
- **Egresos diarios** (próximo sprint)

> El inventario final y los egresos se habilitarán en próximos sprints. Los **datos maestros**
> (insumos, productos y recetas) son gestionados exclusivamente por el
> SuperAdministrador y no pueden ser modificados por el Operador.
