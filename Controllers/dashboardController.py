"""Dashboard de inicio: un resumen con datos reales según el rol de la sesión.

Un solo endpoint (GET /api/dashboard). El rol y la empresa se leen de la base
de datos (usuario_en_sesion / perfil_de_carga), nunca del navegador, y no
acepta parámetros. Solo se cuentan filas con func.count y se devuelven, como
mucho, 5 elementos por listado con los campos indispensables: sin correos,
teléfonos, matrículas, CV ni hashes (esos datos siguen en sus páginas).
"""
from flask import Blueprint, jsonify, session
from sqlalchemy import func

from Database.database import db
from Models.models import (
    Usuario, Alumno, Empresa, Vacante, Postulacion, Evento, UsuarioEvento, Sugerencia,
)
from Controllers.vacantesController import (
    usuario_en_sesion, perfil_de_carga, filtro_vacantes_visibles, _iso,
    PERFIL_ADMINISTRADOR, PERFIL_EMPRESA,
)
from Controllers.postulacionesController import ESTADO_EN_REVISION, RESULTADOS
from Controllers.buzonController import ESTADOS as ESTADOS_SUGERENCIA

dashboard_bp = Blueprint('dashboard', __name__)

# Estados válidos de una postulación (CHECK chk_postulacion_estado en Neon)
ESTADO_RECIBIDA = 'Recibida'
ESTADOS_POSTULACION = (ESTADO_RECIBIDA, ESTADO_EN_REVISION) + RESULTADOS
LIMITE_LISTA = 5


def _por_estado(consulta, estados):
    """{estado: total} con todos los estados válidos (los que no aparecen, en 0)."""
    conteo = dict(consulta.all())
    return {estado: int(conteo.get(estado, 0)) for estado in estados}


def _nombre(usuario):
    return f'{usuario.nombre} {usuario.apellido or ""}'.strip()


def _eventos_abiertos(usuario_id):
    """Eventos con inscripción abierta: la misma regla que /api/eventos."""
    abiertos = Evento.query.filter(Evento.publicado.is_(True), Evento.activo.is_(True))
    total = abiertos.count()
    eventos = abiertos.order_by(Evento.fecha_inicio, Evento.id).limit(LIMITE_LISTA).all()
    inscritos = {
        evento_id for (evento_id,) in
        db.session.query(UsuarioEvento.evento_id).filter_by(usuario_id=usuario_id).all()
    }
    return {'total': total, 'lista': [{
        'id': e.id,
        'titulo': e.titulo,
        'descripcion': e.descripcion,
        'fecha_inicio': _iso(e.fecha_inicio),
        'ubicacion': e.ubicacion,
        'inscrito': e.id in inscritos,
    } for e in eventos]}


# =========================================================================
# RESÚMENES POR ROL
# =========================================================================
def _resumen_alumno(usuario):
    vacantes = Vacante.query.filter(Vacante.activo.is_(True)).count()
    alumno = Alumno.query.filter_by(usuario_id=usuario.id).first()
    por_estado = {estado: 0 for estado in ESTADOS_POSTULACION}
    recientes = []
    if alumno:
        por_estado = _por_estado(
            db.session.query(Postulacion.estado, func.count(Postulacion.id))
            .filter(Postulacion.alumno_id == alumno.id)
            .group_by(Postulacion.estado),
            ESTADOS_POSTULACION)
        filas = (db.session.query(Postulacion, Vacante, Empresa.nombre)
                 .join(Vacante, Postulacion.vacante_id == Vacante.id)
                 .outerjoin(Empresa, Vacante.empresa_id == Empresa.id)
                 .filter(Postulacion.alumno_id == alumno.id)
                 .order_by(Postulacion.creado_en.desc(), Postulacion.id.desc())
                 .limit(LIMITE_LISTA).all())
        recientes = [{
            'vacante_titulo': v.titulo,
            'empresa': empresa or '',
            'vacante_activa': bool(v.activo),
            'estado': p.estado,
            'enviada_en': _iso(p.creado_en),
        } for p, v, empresa in filas]

    return {
        'rol': 'Alumno',
        'vacantes_disponibles': vacantes,
        'postulaciones': {
            'total': sum(por_estado.values()),
            'en_proceso': por_estado[ESTADO_RECIBIDA] + por_estado[ESTADO_EN_REVISION],
            'por_estado': por_estado,
            'recientes': recientes,
        },
        'eventos': _eventos_abiertos(usuario.id),
    }


def _resumen_empresa(usuario):
    empresa = db.session.get(Empresa, usuario.empresa_id)
    de_la_empresa = Vacante.empresa_id == usuario.empresa_id

    total_vacantes = Vacante.query.filter(de_la_empresa).count()
    activas = Vacante.query.filter(de_la_empresa, Vacante.activo.is_(True)).count()

    visibles = filtro_vacantes_visibles(usuario, PERFIL_EMPRESA)
    por_estado = _por_estado(
        db.session.query(Postulacion.estado, func.count(Postulacion.id))
        .join(Vacante, Postulacion.vacante_id == Vacante.id)
        .filter(visibles)
        .group_by(Postulacion.estado),
        ESTADOS_POSTULACION)

    vacantes = (Vacante.query.filter(de_la_empresa)
                .order_by(Vacante.creado_en.desc(), Vacante.id.desc())
                .limit(LIMITE_LISTA).all())
    conteo = {}
    if vacantes:
        conteo = dict(db.session.query(Postulacion.vacante_id, func.count(Postulacion.id))
                      .filter(Postulacion.vacante_id.in_([v.id for v in vacantes]))
                      .group_by(Postulacion.vacante_id).all())

    candidatos = (db.session.query(Postulacion, Vacante.titulo, Usuario)
                  .join(Vacante, Postulacion.vacante_id == Vacante.id)
                  .join(Alumno, Postulacion.alumno_id == Alumno.id)
                  .join(Usuario, Alumno.usuario_id == Usuario.id)
                  .filter(visibles)
                  .order_by(Postulacion.creado_en.desc(), Postulacion.id.desc())
                  .limit(LIMITE_LISTA).all())

    return {
        'rol': 'Empresa',
        'empresa': empresa.nombre if empresa else '',
        'vacantes': {
            'total': total_vacantes,
            'activas': activas,
            'recientes': [{
                'titulo': v.titulo,
                'activa': bool(v.activo),
                'publicada_en': _iso(v.publicada_en or v.creado_en),
                'postulaciones': int(conteo.get(v.id, 0)),
            } for v in vacantes],
        },
        'postulaciones': {
            'total': sum(por_estado.values()),
            'sin_revisar': por_estado[ESTADO_RECIBIDA],
            'por_estado': por_estado,
            'recientes': [{
                'alumno': _nombre(u),
                'vacante_titulo': titulo,
                'estado': p.estado,
                'recibida_en': _iso(p.creado_en),
            } for p, titulo, u in candidatos],
        },
    }


def _resumen_administrador():
    activos = Usuario.activo.is_(True)
    alumnos = Usuario.query.filter(Usuario.rol == 'Alumno', activos).count()
    empresas_con_cuenta = Usuario.query.filter(Usuario.rol == 'Empresa', activos).count()
    empresas_catalogo = Empresa.query.filter(Empresa.activo.is_(True)).count()

    vacantes_activas = Vacante.query.filter(Vacante.activo.is_(True)).count()
    por_area = (db.session.query(Vacante.area, func.count(Vacante.id))
                .filter(Vacante.activo.is_(True))
                .group_by(Vacante.area)
                .order_by(func.count(Vacante.id).desc(), Vacante.area).all())

    postulaciones = _por_estado(
        db.session.query(Postulacion.estado, func.count(Postulacion.id))
        .group_by(Postulacion.estado),
        ESTADOS_POSTULACION)

    # Mismo criterio que la bandeja de sugerencias: solo las activas
    sugerencias = _por_estado(
        db.session.query(Sugerencia.estado, func.count(Sugerencia.id))
        .filter(Sugerencia.activo.is_(True))
        .group_by(Sugerencia.estado),
        ESTADOS_SUGERENCIA)

    total_inscripciones = UsuarioEvento.query.count()
    sin_confirmar = UsuarioEvento.query.filter(UsuarioEvento.confirmada.is_(False)).count()
    por_evento = (db.session.query(Evento.titulo, func.count(UsuarioEvento.id))
                  .join(UsuarioEvento, UsuarioEvento.evento_id == Evento.id)
                  .group_by(Evento.id, Evento.titulo)
                  .order_by(func.count(UsuarioEvento.id).desc(), Evento.titulo).all())

    return {
        'rol': 'Administrador',
        'alumnos': alumnos,
        'empresas': {'con_cuenta': empresas_con_cuenta, 'catalogo': empresas_catalogo},
        'vacantes': {
            'activas': vacantes_activas,
            'por_area': [{'etiqueta': area, 'total': int(n)} for area, n in por_area],
        },
        'postulaciones': {'total': sum(postulaciones.values()), 'por_estado': postulaciones},
        'sugerencias': {
            'pendientes': sugerencias['Recibida'] + sugerencias['En revisión'],
            'por_estado': sugerencias,
        },
        'inscripciones': {
            'total': total_inscripciones,
            'sin_confirmar': sin_confirmar,
            'por_evento': [{'etiqueta': titulo, 'total': int(n)} for titulo, n in por_evento],
        },
    }


# =========================================================================
# ENDPOINT
# =========================================================================
@dashboard_bp.route('/api/dashboard', methods=['GET'])
def resumen():
    if not session.get('usuario_id'):
        return jsonify({'ok': False, 'mensaje': 'No autorizado'}), 401
    usuario = usuario_en_sesion()   # None si la cuenta ya no existe o se dio de baja
    if not usuario:
        return jsonify({'ok': False, 'mensaje': 'No autorizado'}), 401

    perfil = perfil_de_carga(usuario)
    rol = (usuario.rol or '').strip().lower()
    if perfil == PERFIL_ADMINISTRADOR:
        datos = _resumen_administrador()
    elif perfil == PERFIL_EMPRESA:
        datos = _resumen_empresa(usuario)
    elif rol == 'alumno':
        datos = _resumen_alumno(usuario)
    else:
        # Profesor: todavía no tiene funciones web propias; solo la bienvenida
        datos = {'rol': 'Profesor' if rol == 'profesor' else (usuario.rol or '')}
    return jsonify({'ok': True, 'nombre': _nombre(usuario), **datos}), 200
