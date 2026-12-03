// Ottoke reviews: lives in the private sheet the reviews form writes to (Extensiones, Apps
// Script), deployed as a web app. It hands the answers to tools/importar_resenas.py only with
// the key kept in Script Properties as CLAVE; the sheet itself is never shared.
// Columns, in this order: Marca temporal, Calificación, Nombre, Reseña, ¿Qué compraste o a qué
// evento fuiste? (00_DLA_MAKSA\26-RESENAS-FORMULARIO.md).
function doGet(e) {
  var clave = PropertiesService.getScriptProperties().getProperty('CLAVE');
  if (!clave || !e || !e.parameter || e.parameter.clave !== clave) return json({ error: 'clave' });
  var filas = SpreadsheetApp.getActiveSpreadsheet().getSheets()[0].getDataRange().getValues().slice(1)
    .filter(function (fila) { return fila[0] instanceof Date; })
    .map(function (fila) {
      return {
        // Medellín time with its offset, so an evening answer keeps its own day; the importer
        // builds the file name from it, so this format must not change
        marca: Utilities.formatDate(fila[0], 'America/Bogota', "yyyy-MM-dd'T'HH:mm:ssXXX"),
        estrellas: fila[1],
        nombre: String(fila[2]),
        texto: String(fila[3]),
        compro: String(fila[4] || ''),
      };
    });
  return json({ filas: filas });
}

function json(data) {
  return ContentService.createTextOutput(JSON.stringify(data)).setMimeType(ContentService.MimeType.JSON);
}
