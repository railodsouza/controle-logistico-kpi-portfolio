/**
 * =====================================================================
 * SISTEMA DE CONTROLE LOGÍSTICO & PRECIFICAÇÃO (SCL)
 * Camada de Automação: Torre de Controle & Auditoria de Timestamp (Apps Script)
 * =====================================================================
 */

/**
 * Gatilho automático executado sempre que uma célula da planilha é editada.
 * Implementa a blindagem de auditoria para o registro de OTD (On-Time Delivery).
 */
function onEdit(e) {
  var sheet = e.source.getActiveSheet();
  var range = e.range;
  var row = range.getRow();
  var col = range.getColumn();

  // Supondo que a aba de controle operacional se chame "Viagens" e a coluna de Status esteja na Coluna 11 (K)
  // e a coluna de Data Realizada de Entrega esteja na Coluna 10 (J)
  if (sheet.getName() === "Viagens" && col === 11 && row > 1) {
    var statusValue = range.getValue();
    var dataRealizadaCell = sheet.getRange(row, 10); // Coluna J (Data Realizada)

    // Se o operador mudou o status para "Entregue" ou "No Prazo", injeta o timestamp imutável
    if (statusValue === "No Prazo" || statusValue === "Atrasado" || statusValue === "Entregue") {
      var currentTimestamp = dataRealizadaCell.getValue();
      
      // Se a data real estiver vazia, grava o momento exato da baixa operacional
      if (!currentTimestamp) {
        dataRealizadaCell.setValue(new Date());
        dataRealizadaCell.setFontColor("#0D9488"); // Destaque visual para auditoria
      }
    }
  }
}

/**
 * Rotina diária da Torre de Controle: varre as viagens em trânsito
 * e dispara alertas preventivos de SLA em risco.
 */
function torreControlePreventiva() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sheet = ss.getSheetByName("Viagens");
  var dataRows = sheet.getDataRange().getValues();
  
  var hoje = new Date();
  var destinatario = "gestao.logistica@empresa.com"; // E-mail da Torre de Controle
  var alertasDisparados = 0;

  // Ignora o cabeçalho (i = 1)
  for (var i = 1; i < dataRows.length; i++) {
    var codigoViagem = dataRows[i][0]; // Coluna A
    var cliente = dataRows[i][1];      // Coluna B
    var dataPrevista = new Date(dataRows[i][7]); // Coluna H
    var statusEntrega = dataRows[i][10]; // Coluna K

    // Verifica se a viagem ainda está em trânsito e se a data prevista está a menos de 24h ou vencida
    if (statusEntrega === "Em Trânsito" && dataPrevista) {
      var diffHoras = (dataPrevista - hoje) / (1000 * 60 * 60);

      if (diffHoras < 24) {
        var assunto = "[ALERTA TORRE DE CONTROLE] SLA em Risco - Viagem " + codigoViagem;
        var corpo = "Prezada equipe de Logística,\n\n" +
                    "A viagem " + codigoViagem + " com destino ao cliente " + cliente + 
                    " está com o prazo previsto para " + dataPrevista.toLocaleString() + 
                    " e permanece com status 'Em Trânsito'.\n\n" +
                    "Por favor, verifique a ocorrência com o transportador imediatamente.\n\n" +
                    "Sistema de Controle Logístico (SCL)";

        // Dispara o alerta preventivo
        MailApp.sendEmail(destinatario, assunto, corpo);
        alertasDisparados++;
      }
    }
  }
  
  Logger.log("Varredura concluída. Alertas disparados: " + alertasDisparados);
}
