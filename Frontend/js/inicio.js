// Inicio (index.html): dashboard del Alumno y bienvenida del Profesor.
// Administrador y Empresa ven un enlace a su Panel (panel-admin.html).
// Qué sección se muestra lo decide <body data-rol> (servidor); los datos los
// filtra el servidor en GET /api/dashboard según la sesión.
document.addEventListener('DOMContentLoaded', () => {
  const D = window.SIUTDashboard;
  const main = document.getElementById('dashboard');
  const rol = document.body.dataset.rol || '';

  const hoy = document.getElementById('fechaHoy');
  if (hoy) {
    const texto = new Intl.DateTimeFormat('es-MX', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }).format(new Date());
    hoy.textContent = texto.charAt(0).toUpperCase() + texto.slice(1);
  }

  function pintarAlumno(datos) {
    const p = datos.postulaciones;
    D.cifra('kpiVacantes', datos.vacantes_disponibles);
    D.cifra('kpiPostulaciones', p.total);
    D.nota('notaPostulaciones', p.total
      ? `${D.plural(p.por_estado['Aceptada'], 'aceptada', 'aceptadas')} · ${D.plural(p.por_estado['Rechazada'], 'rechazada', 'rechazadas')}`
      : 'aún sin postulaciones');
    D.cifra('kpiEnProceso', p.en_proceso);
    D.cifra('kpiEventos', datos.eventos.total);

    D.lista('listaPostulaciones', p.recientes.map(r => ({
      titulo: r.vacante_titulo,
      meta: [r.empresa, D.fecha(r.enviada_en) && `Enviada el ${D.fecha(r.enviada_en)}`].filter(Boolean).join(' · '),
      lado: [D.estado(r.estado), ...(r.vacante_activa ? [] : [D.estado('Vacante cerrada', 'estado-cerrada')])],
    })), { texto: 'Aún no tienes postulaciones.', enlace: 'Explorar vacantes', href: 'buzon.html' });

    D.lista('listaEventos', datos.eventos.lista.map(e => {
      let accion;
      if (e.inscrito) {
        accion = D.estado('Inscrito', 'estado-inscrito');
      } else {
        accion = D.el('a', 'dash-boton', 'Inscríbete');
        accion.href = `inscripcion.html?evento=${encodeURIComponent(e.titulo)}`;
      }
      return {
        titulo: e.titulo,
        meta: [D.fecha(e.fecha_inicio), e.ubicacion].filter(Boolean).join(' · '),
        lado: [accion],
      };
    }), { texto: 'No hay eventos con inscripción abierta por ahora.' });
  }

  async function iniciar() {
    // Solo el Alumno tiene cifras en el inicio; Profesor, Administrador y Empresa no las piden
    if (rol !== 'alumno') { main.setAttribute('aria-busy', 'false'); return; }
    main.setAttribute('aria-busy', 'true');
    try {
      const datos = await D.cargar();
      if (datos.rol === 'Alumno') pintarAlumno(datos);
    } catch (e) {
      if (e.message !== 'sin sesión') D.error('avisoDashboard', iniciar);
    } finally {
      main.setAttribute('aria-busy', 'false');
    }
  }

  iniciar();
});
