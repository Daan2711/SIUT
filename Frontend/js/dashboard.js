// Funciones comunes del dashboard (index.html y panel-admin.html).
// Los datos vienen de GET /api/dashboard: el servidor decide qué ve cada rol
// según la sesión. Todo se pinta con textContent (nunca se inserta HTML) para que
// un título o un nombre con HTML no se ejecute en la página.
window.SIUTDashboard = (() => {
  const formatoFecha = new Intl.DateTimeFormat('es-MX', { day: 'numeric', month: 'short', year: 'numeric' });

  function el(etiqueta, clase, texto) {
    const nodo = document.createElement(etiqueta);
    if (clase) nodo.className = clase;
    if (texto !== undefined && texto !== null) nodo.textContent = String(texto);
    return nodo;
  }

  function fecha(iso) {
    if (!iso) return '';
    const valor = new Date(iso);
    return Number.isNaN(valor.getTime()) ? '' : formatoFecha.format(valor);
  }

  const CLASES_ESTADO = {
    'Recibida': 'estado-recibida', 'En revisión': 'estado-revision',
    'Aceptada': 'estado-aceptada', 'Rechazada': 'estado-rechazada', 'Atendida': 'estado-atendida',
  };
  function estado(texto, clase) {
    return el('span', `dash-estado ${clase || CLASES_ESTADO[texto] || ''}`.trim(), texto);
  }

  // Pide el resumen. 401 = sin sesión → login. Cualquier otro error se lanza.
  async function cargar() {
    const response = await fetch('/api/dashboard', { credentials: 'same-origin' });
    if (response.status === 401) { window.location.href = '/login'; throw new Error('sin sesión'); }
    let datos = {};
    try { datos = await response.json(); } catch { /* respuesta sin JSON */ }
    if (!response.ok || !datos.ok) throw new Error(datos.mensaje || datos.error || 'Error');
    return datos;
  }

  // --- Cifras ------------------------------------------------------------------
  function cifra(id, valor) {
    const nodo = document.getElementById(id);
    if (!nodo) return;
    nodo.classList.remove('dash-cargando');
    nodo.textContent = String(valor);
  }
  function nota(id, texto) {
    const nodo = document.getElementById(id);
    if (nodo) nodo.textContent = texto;
  }
  const plural = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;

  // --- Listas ------------------------------------------------------------------
  // items: [{titulo, meta, lado: [nodos]}]; vacio: {texto, enlace?, href?}
  function lista(id, items, vacio) {
    const contenedor = document.getElementById(id);
    if (!contenedor) return;
    if (!items.length) {
      const aviso = el('p', 'dash-vacio', vacio.texto);
      if (vacio.href) {
        aviso.append(el('br'));
        const enlace = el('a', '', vacio.enlace);
        enlace.href = vacio.href;
        aviso.append(enlace);
      }
      contenedor.replaceChildren(aviso);
      return;
    }
    const ul = el('ul', 'dash-lista');
    items.forEach(item => {
      const li = el('li', 'dash-item');
      const texto = el('div', 'dash-item-texto');
      texto.append(el('span', 'dash-item-titulo', item.titulo));
      if (item.meta) texto.append(el('span', 'dash-item-meta', item.meta));
      li.append(texto);
      if (item.lado && item.lado.length) {
        const lado = el('div', 'dash-item-lado');
        lado.append(...item.lado);
        li.append(lado);
      }
      ul.append(li);
    });
    contenedor.replaceChildren(ul);
  }

  // --- Gráficas de barras ------------------------------------------------------
  // datos: [{etiqueta, total}]. Solo se dibuja si hay algo que contar.
  function barras(id, datos, textoVacio) {
    const contenedor = document.getElementById(id);
    if (!contenedor) return;
    const total = datos.reduce((suma, d) => suma + d.total, 0);
    if (!total) {
      contenedor.replaceChildren(el('p', 'dash-vacio', textoVacio));
      return;
    }
    const maximo = Math.max(...datos.map(d => d.total));
    const ul = el('ul', 'dash-barras');
    const rellenos = [];
    datos.forEach(d => {
      const li = el('li', 'dash-barra');
      li.setAttribute('aria-label', `${d.etiqueta}: ${d.total}`);
      const etiqueta = el('span', 'dash-barra-etiqueta', d.etiqueta);
      etiqueta.title = d.etiqueta;
      const pista = el('span', 'dash-barra-pista');
      pista.setAttribute('aria-hidden', 'true');
      const relleno = el('span', 'dash-barra-relleno');
      pista.append(relleno);
      rellenos.push([relleno, maximo ? (d.total / maximo) * 100 : 0]);
      li.append(etiqueta, pista, el('span', 'dash-barra-valor', d.total));
      ul.append(li);
    });
    contenedor.replaceChildren(ul);
    // Se anima de 0 al valor real en el siguiente cuadro
    requestAnimationFrame(() => rellenos.forEach(([nodo, ancho]) => { nodo.style.width = `${ancho}%`; }));
  }
  // El JSON llega con las claves en orden alfabético: se ordena según el flujo de estados
  const desdeEstados = (porEstado, orden) => orden.map(etiqueta => ({ etiqueta, total: porEstado[etiqueta] || 0 }));

  // --- Error con reintento ---------------------------------------------------
  function error(id, reintentar) {
    const aviso = document.getElementById(id);
    if (!aviso) return;
    const boton = el('button', '', 'Reintentar');
    boton.type = 'button';
    boton.addEventListener('click', () => { aviso.hidden = true; reintentar(); });
    aviso.replaceChildren(el('span', '', 'No se pudo cargar el resumen. Revisa tu conexión e inténtalo de nuevo.'), boton);
    aviso.hidden = false;
  }

  return { el, fecha, estado, cargar, cifra, nota, plural, lista, barras, desdeEstados, error };
})();
