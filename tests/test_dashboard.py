"""Dashboard de inicio por rol (GET /api/dashboard y páginas index.html / panel-admin.html)."""
import json
import os
import re
from datetime import datetime, timezone

import pytest

from conftest import VACANTE, postular, hacer_login
from Database.database import db
from Models.models import Evento, UsuarioEvento, Vacante

FRONTEND = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'Frontend')
SUGERENCIA = {'nombre': 'Ana', 'grupo': '3A', 'departamento': 'Sistemas', 'descripcion': 'Falla el wifi'}
# Datos personales que el dashboard nunca debe enviar al navegador
PRIVADOS = ('email', 'correo', 'telefono', 'matricula', 'password', 'hash', 'cv_', 'habilidades')


def resumen(cliente):
    respuesta = cliente.get('/api/dashboard')
    assert respuesta.status_code == 200, respuesta.get_json()
    datos = respuesta.get_json()
    assert datos['ok'] is True
    return datos


def claves(valor):
    """Todas las claves de un JSON anidado."""
    if isinstance(valor, dict):
        return set(valor) | {c for v in valor.values() for c in claves(v)}
    if isinstance(valor, list):
        return {c for v in valor for c in claves(v)}
    return set()


def sin_datos_privados(datos):
    for clave in claves(datos):
        assert not any(p in clave.lower() for p in PRIVADOS), clave


def crear_evento(app, titulo, publicado=True, activo=True, dia=1):
    with app.app_context():
        evento = Evento(titulo=titulo, descripcion=f'Descripción de {titulo}',
                        fecha_inicio=datetime(2026, 12, dia, 10, tzinfo=timezone.utc),
                        publicado=publicado, activo=activo)
        db.session.add(evento)
        db.session.commit()
        return evento.id


@pytest.fixture
def otra_empresa(crear_usuario_empresa, cliente_de):
    """Segunda empresa (Acme) con su usuario y sesión."""
    crear_usuario_empresa('acme@x.mx', 'Acme', nombre='Ace')
    return cliente_de('acme@x.mx')


# --- Acceso -----------------------------------------------------------------------
def test_sin_sesion_responde_401(anon):
    assert anon.get('/api/dashboard').status_code == 401


def test_con_cambio_de_contrasena_pendiente_responde_403(crear_usuario, cliente_de):
    crear_usuario('nuevo@x.mx', primer_login=True)
    assert cliente_de('nuevo@x.mx').get('/api/dashboard').status_code == 403


def test_cuenta_dada_de_baja_no_recibe_datos(app, crear_usuario, crear_alumno, cliente_de):
    usuario_id = crear_usuario('baja@x.mx')
    crear_alumno(usuario_id)
    cliente = cliente_de('baja@x.mx')
    with app.app_context():
        from Models.models import Usuario
        db.session.get(Usuario, usuario_id).activo = False
        db.session.commit()
    assert cliente.get('/api/dashboard').status_code == 401


def test_no_acepta_otros_metodos(alumno):
    assert alumno.post('/api/dashboard', json={}).status_code == 405


def test_el_rol_no_se_puede_forzar_desde_el_navegador(alumno):
    datos = alumno.get('/api/dashboard?rol=Administrador').get_json()
    assert datos['rol'] == 'Alumno'
    assert 'alumnos' not in datos and 'sugerencias' not in datos


# --- Alumno -----------------------------------------------------------------------
def test_alumno_sin_postulaciones_recibe_ceros(alumno):
    datos = resumen(alumno)
    assert datos['rol'] == 'Alumno'
    assert datos['nombre'] == 'Alu Prueba'
    assert datos['vacantes_disponibles'] == 0
    assert datos['postulaciones']['total'] == 0
    assert datos['postulaciones']['en_proceso'] == 0
    assert datos['postulaciones']['recientes'] == []
    assert datos['eventos'] == {'total': 0, 'lista': []}


def test_alumno_sin_registro_de_alumno_no_falla(crear_usuario, cliente_de):
    crear_usuario('solo@x.mx')        # rol Alumno sin fila en 'alumnos'
    datos = resumen(cliente_de('solo@x.mx'))
    assert datos['postulaciones']['total'] == 0


def test_alumno_ve_sus_cifras_reales(app, alumno, reclutador, vacante_id):
    otra = reclutador.post('/api/vacantes', json=dict(VACANTE, titulo='Soporte')).get_json()['id']
    reclutador.post('/api/vacantes', json=dict(VACANTE, titulo='Diseñador'))
    assert postular(alumno, vacante_id).status_code == 201
    assert postular(alumno, otra).status_code == 201
    # La empresa marca una como recibida (pasa a «En revisión») y rechaza la otra
    ids = [p['id'] for p in reclutador.get('/api/postulaciones').get_json()['postulaciones']]
    reclutador.post(f'/api/postulaciones/{ids[0]}/recibido')
    reclutador.post(f'/api/postulaciones/{ids[1]}/comentario',
                    json={'comentario': 'Gracias', 'resultado': 'Rechazada'})
    reclutador.post(f'/api/vacantes/{otra}/baja')

    datos = resumen(alumno)
    assert datos['vacantes_disponibles'] == 2          # la dada de baja ya no cuenta
    p = datos['postulaciones']
    assert p['total'] == 2
    assert p['por_estado'] == {'Recibida': 0, 'En revisión': 1, 'Aceptada': 0, 'Rechazada': 1}
    assert p['en_proceso'] == 1
    assert [r['vacante_titulo'] for r in p['recientes']] == ['Soporte', 'Desarrollador']
    assert p['recientes'][0]['vacante_activa'] is False
    assert p['recientes'][0]['empresa'] == 'TecnoNova'
    sin_datos_privados(datos)


def test_alumno_solo_ve_sus_postulaciones(alumno, crear_usuario, crear_alumno, cliente_de, vacante_id):
    otro_id = crear_usuario('otro@x.mx', nombre='Otro')
    crear_alumno(otro_id, matricula='B999')
    otro = cliente_de('otro@x.mx')
    assert postular(otro, vacante_id).status_code == 201
    assert resumen(alumno)['postulaciones']['total'] == 0
    assert resumen(otro)['postulaciones']['total'] == 1


def test_alumno_ve_eventos_con_inscripcion_abierta(app, alumno):
    abierto = crear_evento(app, 'Hackathon', dia=1)
    crear_evento(app, 'Borrador', publicado=False)
    crear_evento(app, 'Cancelado', activo=False)
    crear_evento(app, 'UT Canta', dia=5)
    alumno.post(f'/api/eventos/{abierto}/inscripcion', json={'nombre': 'Alu', 'correo': 'alu@x.mx'})

    eventos = resumen(alumno)['eventos']
    assert eventos['total'] == 2
    assert [(e['titulo'], e['inscrito']) for e in eventos['lista']] == [('Hackathon', True), ('UT Canta', False)]


def test_listados_limitados_a_cinco(app, alumno):
    for n in range(7):
        crear_evento(app, f'Evento {n}', dia=n + 1)
    eventos = resumen(alumno)['eventos']
    assert eventos['total'] == 7
    assert len(eventos['lista']) == 5


# --- Profesor ---------------------------------------------------------------------
def test_profesor_solo_recibe_la_bienvenida(crear_usuario, cliente_de):
    crear_usuario('prof@x.mx', rol='Profesor', nombre='Laura', apellido='Ruiz')
    datos = resumen(cliente_de('prof@x.mx'))
    assert datos == {'ok': True, 'nombre': 'Laura Ruiz', 'rol': 'Profesor'}


# --- Empresa ----------------------------------------------------------------------
def test_empresa_ve_sus_cifras_reales(app, alumno, reclutador, vacante_id):
    segunda = reclutador.post('/api/vacantes', json=dict(VACANTE, titulo='Soporte')).get_json()['id']
    reclutador.post(f'/api/vacantes/{segunda}/baja')
    assert postular(alumno, vacante_id).status_code == 201

    datos = resumen(reclutador)
    assert datos['rol'] == 'Empresa'
    assert datos['empresa'] == 'TecnoNova'
    assert datos['vacantes']['total'] == 2          # también cuenta la dada de baja
    assert datos['vacantes']['activas'] == 1
    assert [(v['titulo'], v['activa'], v['postulaciones']) for v in datos['vacantes']['recientes']] == [
        ('Soporte', False, 0), ('Desarrollador', True, 1)]
    p = datos['postulaciones']
    assert p['total'] == 1 and p['sin_revisar'] == 1
    assert p['recientes'] == [{
        'alumno': 'Alu Prueba', 'vacante_titulo': 'Desarrollador', 'estado': 'Recibida',
        'recibida_en': p['recientes'][0]['recibida_en'],
    }]
    sin_datos_privados(datos)


def test_empresa_marcada_como_recibida_deja_de_estar_sin_revisar(alumno, reclutador, vacante_id):
    postular(alumno, vacante_id)
    postulacion = reclutador.get('/api/postulaciones').get_json()['postulaciones'][0]['id']
    reclutador.post(f'/api/postulaciones/{postulacion}/recibido')
    p = resumen(reclutador)['postulaciones']
    assert p['sin_revisar'] == 0
    assert p['por_estado']['En revisión'] == 1


def test_cada_empresa_ve_solo_lo_suyo(alumno, reclutador, otra_empresa, vacante_id):
    assert postular(alumno, vacante_id).status_code == 201
    datos = resumen(otra_empresa)
    assert datos['empresa'] == 'Acme'
    assert datos['vacantes'] == {'total': 0, 'activas': 0, 'recientes': []}
    assert datos['postulaciones']['total'] == 0
    assert datos['postulaciones']['recientes'] == []
    assert 'Alu Prueba' not in json.dumps(datos)
    # y TecnoNova no ve nada de Acme
    otra_empresa.post('/api/vacantes', json=dict(VACANTE, titulo='Vacante de Acme'))
    assert 'Vacante de Acme' not in json.dumps(resumen(reclutador))


def test_vacante_de_la_empresa_publicada_por_un_admin_cuenta_para_la_empresa(reclutador, administrador):
    administrador.post('/api/vacantes', json=dict(VACANTE, titulo='Publicada por admin'))
    datos = resumen(reclutador)
    assert datos['vacantes']['total'] == 1
    assert datos['vacantes']['recientes'][0]['titulo'] == 'Publicada por admin'


# --- Administrador ----------------------------------------------------------------
def test_administrador_ve_cifras_globales(app, alumno, reclutador, otra_empresa, administrador,
                                          crear_usuario, crear_empresa, vacante_id):
    crear_usuario('baja@x.mx', activo=False)                 # alumno dado de baja: no cuenta
    crear_empresa('Solo en catálogo')                        # empresa sin cuenta
    otra = otra_empresa.post('/api/vacantes', json=dict(VACANTE, area='Diseño')).get_json()['id']
    otra_empresa.post('/api/vacantes', json=dict(VACANTE, area='Diseño'))
    reclutador.post(f'/api/vacantes/{vacante_id}/baja')
    postular(alumno, otra)
    alumno.post('/guardar-sugerencia', json=SUGERENCIA)
    alumno.post('/guardar-sugerencia', json=SUGERENCIA)
    evento = crear_evento(app, 'Hackathon')
    alumno.post(f'/api/eventos/{evento}/inscripcion', json={'nombre': 'Alu', 'correo': 'alu@x.mx'})

    datos = resumen(administrador)
    assert datos['rol'] == 'Administrador'
    assert datos['alumnos'] == 1
    assert datos['empresas'] == {'con_cuenta': 2, 'catalogo': 3}
    assert datos['vacantes']['activas'] == 2
    assert datos['vacantes']['por_area'] == [{'etiqueta': 'Diseño', 'total': 2}]
    assert datos['postulaciones']['total'] == 1
    assert datos['postulaciones']['por_estado']['Recibida'] == 1
    assert datos['sugerencias']['pendientes'] == 2
    assert datos['sugerencias']['por_estado']['Recibida'] == 2
    assert datos['inscripciones'] == {
        'total': 1, 'sin_confirmar': 1, 'por_evento': [{'etiqueta': 'Hackathon', 'total': 1}]}
    sin_datos_privados(datos)


def test_cifras_del_administrador_coinciden_con_los_listados(alumno, administrador, vacante_id):
    postular(alumno, vacante_id)
    alumno.post('/guardar-sugerencia', json=SUGERENCIA)
    datos = resumen(administrador)
    assert datos['vacantes']['activas'] == len(administrador.get('/api/vacantes').get_json()['vacantes'])
    assert datos['postulaciones']['total'] == len(administrador.get('/api/postulaciones').get_json()['postulaciones'])
    conteo = administrador.get('/api/sugerencias').get_json()['conteo']
    assert datos['sugerencias']['por_estado'] == conteo


def test_administrador_sin_datos_recibe_ceros(administrador):
    datos = resumen(administrador)
    assert datos['alumnos'] == 0
    assert datos['vacantes'] == {'activas': 0, 'por_area': []}
    assert datos['postulaciones']['total'] == 0
    assert datos['inscripciones']['por_evento'] == []


@pytest.mark.parametrize('fixture, ajenas', [
    ('alumno', ('alumnos', 'sugerencias', 'inscripciones', 'empresas')),
    ('reclutador', ('alumnos', 'sugerencias', 'inscripciones', 'eventos')),
])
def test_cada_rol_recibe_solo_sus_secciones(request, fixture, ajenas):
    datos = resumen(request.getfixturevalue(fixture))
    for clave in ajenas:
        assert clave not in datos


# --- Páginas ----------------------------------------------------------------------
def leer(relativa):
    with open(os.path.join(FRONTEND, relativa), encoding='utf-8') as archivo:
        return archivo.read()


def scripts_de(texto):
    return re.findall(r'<script src="js/([^"]+)"></script>', texto)


def test_panel_para_administrador_y_empresa(anon, alumno, reclutador, administrador, crear_usuario, cliente_de):
    assert anon.get('/panel-admin.html').headers['Location'].endswith('/login')
    assert alumno.get('/panel-admin.html').headers['Location'].endswith('/index.html')
    crear_usuario('prof@x.mx', rol='Profesor')
    assert cliente_de('prof@x.mx').get('/panel-admin.html').status_code == 302
    texto = reclutador.get('/panel-admin.html').get_data(as_text=True)
    assert '<body data-rol="empresa">' in texto
    assert 'Hola, Rec Prueba' in texto
    assert administrador.get('/panel-admin.html').status_code == 200


def test_empresa_sigue_sin_entrar_a_paginas_de_administracion(reclutador):
    for pagina in ('/sugerencias-admin.html', '/nueva-cuenta.html', '/inscripciones-eventos.html'):
        assert reclutador.get(pagina).status_code == 302, pagina
    assert reclutador.get('/api/sugerencias').status_code == 403
    assert reclutador.get('/api/inscripciones-eventos').status_code == 403


@pytest.mark.parametrize('pagina', ['/panel-admin.html', '/vacantes-publicadas.html',
                                    '/cargar-vacantes.html', '/postulaciones-recibidas.html'])
def test_empresa_tiene_panel_en_su_menu(reclutador, pagina):
    texto = reclutador.get(pagina).get_data(as_text=True)
    menu = texto.split('<nav id="menuPrincipal"')[1].split('</nav>')[0]
    assert re.search(r'<a href="panel-admin.html" data-icono="panel"[^>]*data-solo-empresa>Panel</a>', menu)
    assert 'href="panel-admin.html" aria-label="Ir al panel" data-solo-empresa' in texto


def test_panel_separa_secciones_por_rol():
    texto = leer('panel-admin.html')
    admin = re.findall(r'<[^>]+data-solo-admin[^>]*>', texto.split('<main')[1])
    empresa = re.findall(r'<[^>]+data-solo-empresa[^>]*>', texto.split('<main')[1])
    assert len(admin) >= 5 and len(empresa) >= 4
    for id_ in ('totalAlumnos', 'totalEmpresas', 'totalVacantes', 'totalPostulaciones',
                'totalPendientes', 'totalInscripciones', 'graficaPostulaciones', 'graficaAreas',
                'empresaVacantes', 'empresaActivas', 'empresaPostulaciones', 'empresaSinRevisar',
                'listaVacantesEmpresa', 'listaCandidatos', 'avisoPanel'):
        assert f'id="{id_}"' in texto, id_


def test_inicio_tiene_secciones_por_rol():
    texto = leer('index.html')
    for vista in ('alumno', 'profesor', 'gestion'):
        assert f'data-vista="{vista}"' in texto
    for id_ in ('kpiVacantes', 'kpiPostulaciones', 'kpiEnProceso', 'kpiEventos',
                'listaPostulaciones', 'listaEventos', 'avisoDashboard', 'imagenSlider'):
        assert f'id="{id_}"' in texto, id_
    for destino in ('horario.html', 'maestros.html', 'buzon.html', 'sugerencias.html'):
        assert f'class="dash-acceso" href="{destino}"' in texto


def test_css_muestra_cada_vista_solo_a_su_rol(anon):
    css = anon.get('/css/style.css').get_data(as_text=True)
    assert 'body:not([data-rol="alumno"]) [data-vista="alumno"]{display:none !important}' in css
    assert 'body:not([data-rol="profesor"]) [data-vista="profesor"]{display:none !important}' in css
    assert ('body:not([data-rol="administrador"]):not([data-rol="empresa"]) '
            '[data-vista="gestion"]{display:none !important}') in css


@pytest.mark.parametrize('pagina, propio', [('index.html', 'inicio.js'), ('panel-admin.html', 'panel-admin.js')])
def test_paginas_cargan_los_scripts_del_dashboard(anon, pagina, propio):
    texto = leer(pagina)
    scripts = scripts_de(texto)
    assert scripts.index('dashboard.js') < scripts.index(propio) < scripts.index('nav.js')
    assert '<script>' not in texto and 'onclick=' not in texto      # CSP: script-src 'self'
    for nombre in ('dashboard.js', propio):
        assert anon.get(f'/js/{nombre}').status_code == 200


@pytest.mark.parametrize('pagina', ['index.html', 'panel-admin.html'])
def test_sin_cifras_de_ejemplo_en_el_html(pagina):
    # Las cifras empiezan como marcador de carga, nunca como un número inventado
    for cifra in re.findall(r'<strong id="\w+" class="dash-kpi-cifra[^"]*">([^<]*)</strong>', leer(pagina)):
        assert cifra == '…'


@pytest.mark.parametrize('script', ['dashboard.js', 'inicio.js', 'panel-admin.js'])
def test_scripts_no_usan_innerhtml(script):
    codigo = leer(os.path.join('js', script))
    assert 'innerHTML' not in codigo and 'insertAdjacentHTML' not in codigo
    assert "fetch('/api/dashboard'" in codigo or 'D.cargar()' in codigo


def test_panel_ya_no_descarga_listados_completos():
    codigo = leer(os.path.join('js', 'panel-admin.js'))
    for url in ("'/api/postulaciones'", "'/api/sugerencias'", "'/api/inscripciones-eventos'", "'/api/vacantes'"):
        assert url not in codigo


def test_saludo_con_nombre_escapado(crear_usuario, crear_alumno, cliente_de):
    usuario_id = crear_usuario('xss2@x.mx', nombre='<img src=x>', apellido='Y')
    crear_alumno(usuario_id)
    texto = cliente_de('xss2@x.mx').get('/index.html').get_data(as_text=True)
    assert '<img src=x>' not in texto
    assert 'Hola, &lt;img src=x&gt; Y' in texto
