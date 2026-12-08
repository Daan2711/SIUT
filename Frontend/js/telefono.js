// Mensaje claro cuando un teléfono no cumple el formato (input[type=tel][pattern]).
// Sin esto, Edge y Chrome muestran el genérico «Hazlo coincidir con el formato
// solicitado». No cambia qué se acepta (eso lo decide el pattern y, al final,
// el servidor con TELEFONO_RE). El texto es el mismo que MENSAJE_TELEFONO en
// Controllers/postulacionesController.py.
// Archivo propio (sin JavaScript dentro del HTML) para cumplir la CSP: script-src 'self'.
(function () {
  const MENSAJE = 'Escribe un teléfono de 8 a 30 caracteres, solo con números, espacios, +, ( ) y -. Ej. 81 1234 5678';

  function esTelefono(elemento) {
    return elemento instanceof HTMLInputElement && elemento.type === 'tel' && elemento.hasAttribute('pattern');
  }

  function revisar(campo) {
    campo.setCustomValidity('');   // se limpia para que el navegador vuelva a evaluar el pattern
    if (campo.validity.patternMismatch) campo.setCustomValidity(MENSAJE);
  }

  // Al escribir, y también justo antes de validar o enviar: algunos valores se
  // cargan por código (p. ej. el teléfono precargado del alumno) sin evento «input».
  ['input', 'change'].forEach(tipo => document.addEventListener(tipo, evento => {
    if (esTelefono(evento.target)) revisar(evento.target);
  }));
  document.addEventListener('submit', evento => {
    evento.target.querySelectorAll('input[type="tel"][pattern]').forEach(revisar);
  }, true);
  document.addEventListener('invalid', evento => {
    if (esTelefono(evento.target)) revisar(evento.target);
  }, true);
})();
