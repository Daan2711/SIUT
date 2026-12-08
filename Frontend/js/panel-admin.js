// Panel (panel-admin.html): dashboard del Administrador y de la Empresa.
// Una sola petición (GET /api/dashboard) con conteos hechos en el servidor:
// antes se descargaban 4 listados completos para contarlos aquí.
// La sección visible la decide <body data-rol> (data-solo-admin / data-solo-empresa);
// los datos de cada empresa los filtra el servidor según la sesión.
document.addEventListener('DOMContentLoaded', () => {
  const D = window.SIUTDashboard;
  const main = document.getElementById('dashboard');
  // Orden del flujo (CHECK chk_postulacion_estado y chk_sugerencia_estado en Neon)
  const ESTADOS_POSTULACION = ['Recibida', 'En revisión', 'Aceptada', 'Rechazada'];
  const ESTADOS_SUGERENCIA = ['Recibida', 'En revisión', 'Atendida', 'Rechazada'];

  const hoy = document.getElementById('fechaHoy');
  if (hoy) {
    const texto = new Intl.DateTimeFormat('es-MX', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }).format(new Date());
    hoy.textContent = texto.charAt(0).toUpperCase() + texto.slice(1);
  }

  function pintarAdministrador(datos) {
    D.cifra('totalAlumnos', datos.alumnos);
    D.cifra('totalEmpresas', datos.empresas.con_cuenta);
    D.nota('notaEmpresas', `con cuenta · ${datos.empresas.catalogo} en el catálogo`);
    D.cifra('totalVacantes', datos.vacantes.activas);
    D.cifra('totalPostulaciones', datos.postulaciones.total);
    D.nota('notaPostulacionesAdmin', `${datos.postulaciones.por_estado['Recibida']} sin revisar`);
    D.cifra('totalPendientes', datos.sugerencias.pendientes);
    D.cifra('totalInscripciones', datos.inscripciones.sin_confirmar);
    D.nota('notaInscripciones', `de ${D.plural(datos.inscripciones.total, 'inscripción', 'inscripciones')} en total`);

    D.barras('graficaPostulaciones', D.desdeEstados(datos.postulaciones.por_estado, ESTADOS_POSTULACION), 'Todavía no hay postulaciones.');
    D.barras('graficaSugerencias', D.desdeEstados(datos.sugerencias.por_estado, ESTADOS_SUGERENCIA), 'Todavía no hay sugerencias.');
    D.barras('graficaAreas', datos.vacantes.por_area, 'No hay vacantes activas.');
    D.barras('graficaEventos', datos.inscripciones.por_evento, 'Todavía no hay inscripciones a eventos.');
  }

  function pintarEmpresa(datos) {
    const nombre = document.getElementById('nombreEmpresa');
    if (nombre && datos.empresa) nombre.textContent = datos.empresa;
    const v = datos.vacantes;
    const p = datos.postulaciones;
    D.cifra('empresaVacantes', v.total);
    D.cifra('empresaActivas', v.activas);
    D.cifra('empresaPostulaciones', p.total);
    D.nota('notaEmpresaPostulaciones', p.total
      ? `${D.plural(p.por_estado['Aceptada'], 'aceptada', 'aceptadas')} · ${D.plural(p.por_estado['Rechazada'], 'rechazada', 'rechazadas')}`
      : 'aún sin postulaciones');
    D.cifra('empresaSinRevisar', p.sin_revisar);

    D.lista('listaVacantesEmpresa', v.recientes.map(r => ({
      titulo: r.titulo,
      meta: [D.fecha(r.publicada_en) && `Publicada el ${D.fecha(r.publicada_en)}`,
        D.plural(r.postulaciones, 'postulación', 'postulaciones')].filter(Boolean).join(' · '),
      lado: [r.activa ? D.estado('Activa', 'estado-activa') : D.estado('Cerrada', 'estado-cerrada')],
    })), { texto: 'Aún no has publicado vacantes.', enlace: 'Cargar una vacante', href: 'cargar-vacantes.html' });

    D.lista('listaCandidatos', p.recientes.map(r => ({
      titulo: r.alumno,
      meta: [r.vacante_titulo, D.fecha(r.recibida_en)].filter(Boolean).join(' · '),
      lado: [D.estado(r.estado)],
    })), { texto: 'Aún no recibes postulaciones.' });
  }

  async function iniciar() {
    main.setAttribute('aria-busy', 'true');
    try {
      const datos = await D.cargar();
      if (datos.rol === 'Administrador') pintarAdministrador(datos);
      else if (datos.rol === 'Empresa') pintarEmpresa(datos);
    } catch (e) {
      if (e.message !== 'sin sesión') D.error('avisoPanel', iniciar);
    } finally {
      main.setAttribute('aria-busy', 'false');
    }
  }

  iniciar();
});
