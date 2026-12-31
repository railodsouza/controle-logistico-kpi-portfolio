/**
 * =====================================================================
 * SISTEMA DE CONTROLE LOGISTICO & PRECIFICACAO (SCL)
 * Camada de Automacao: Torre de Controle & auditoria de timestamp
 *
 * Planilha esperada: aba "Viagens", linha 1 com cabecalhos. As colunas
 * sao localizadas PELO CABECALHO (nao pela posicao), entao reordenar
 * colunas nao quebra o script. Cabecalhos aceitos com espacos/acentos
 * ou snake_case (ex.: "Data Prevista" ou "data_prevista"):
 *   codigo_viagem | cliente | data_prevista | data_realizada |
 *   status_entrega | ultimo_alerta
 * A coluna ultimo_alerta guarda o ultimo e-mail enviado por viagem e
 * evita realerta em menos de CONFIG.deduplicacaoHoras.
 *
 * Instalacao: onEdit e gatilho simples (automatico ao colar o codigo).
 * torreControlePreventiva precisa de gatilho de tempo (ex.: diario),
 * criado em Extensoes > Apps Script > Acionadores.
 * =====================================================================
 */

var CONFIG = {
  abaViagens: 'Viagens',
  emailTorre: 'gestao.logistica@empresa.com', // destinatario configuravel
  janelaAlertaHoras: 24,      // alerta se vence em menos de X h (ou venceu)
  deduplicacaoHoras: 24,      // nao realerta a mesma viagem neste prazo
  statusEmTransito: 'Em Trânsito',
  statusEntregaFinal: ['No Prazo', 'Atrasado', 'Entregue'],
  cabecalhos: {
    codigo: 'codigo_viagem',
    cliente: 'cliente',
    dataPrevista: 'data_prevista',
    dataRealizada: 'data_realizada',
    status: 'status_entrega',
    ultimoAlerta: 'ultimo_alerta'
  }
};

/** Normaliza cabecalho: minusculas, sem acentos, espacos viram _. */
function normalizarCabecalho_(valor) {
  return String(valor || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .trim()
    .toLowerCase()
    .replace(/[\s-]+/g, '_');
}

/**
 * Mapa nome logico -> indice 0-based da coluna, lido do cabecalho.
 * Lanca erro listando os cabecalhos obrigatorios ausentes.
 */
function obterMapaColunas_(sheet) {
  var ultimaColuna = sheet.getLastColumn();
  if (ultimaColuna < 1) {
    throw new Error('Aba "' + sheet.getName() + '" sem cabecalho.');
  }
  var cabecalhos = sheet.getRange(1, 1, 1, ultimaColuna).getValues()[0];
  var porNome = {};
  for (var c = 0; c < cabecalhos.length; c++) {
    var nome = normalizarCabecalho_(cabecalhos[c]);
    if (nome && !(nome in porNome)) {
      porNome[nome] = c;
    }
  }
  var mapa = {};
  var ausentes = [];
  for (var chave in CONFIG.cabecalhos) {
    var esperado = normalizarCabecalho_(CONFIG.cabecalhos[chave]);
    if (esperado in porNome) {
      mapa[chave] = porNome[esperado];
    } else {
      ausentes.push(CONFIG.cabecalhos[chave]);
    }
  }
  if (ausentes.length > 0) {
    throw new Error('Cabecalhos ausentes na aba "' + sheet.getName() +
      '": ' + ausentes.join(', '));
  }
  return mapa;
}

/** Converte celula em Date valida ou null (vazio/texto invalido). */
function parseData_(valor) {
  if (valor === null || valor === undefined || valor === '') {
    return null;
  }
  var data = (valor instanceof Date) ? valor : new Date(valor);
  return isNaN(data.getTime()) ? null : data;
}

function textoCelula_(valor) {
  return String(valor === null || valor === undefined ? '' : valor).trim();
}

/**
 * Gatilho automatico de edicao. Ao baixar uma entrega (status final),
 * grava o timestamp em data_realizada SOMENTE se estiver vazia: a
 * primeira baixa e a que vale para auditoria de OTD, e edicoes
 * posteriores nao a sobrescrevem.
 * Trata colagem multipla: itera todas as linhas do range editado.
 */
function onEdit(e) {
  if (!e || !e.range || !e.source) {
    return;
  }
  var sheet = e.range.getSheet();
  if (!sheet || sheet.getName() !== CONFIG.abaViagens) {
    return;
  }

  var mapa;
  try {
    mapa = obterMapaColunas_(sheet);
  } catch (erro) {
    Logger.log('onEdit ignorado: ' + erro.message);
    return;
  }

  var colunaStatus = mapa.status + 1; // getRange usa base 1
  var primeiraColuna = e.range.getColumn();
  var ultimaColuna = primeiraColuna + e.range.getNumColumns() - 1;
  if (colunaStatus < primeiraColuna || colunaStatus > ultimaColuna) {
    return; // edicao nao tocou a coluna de status
  }

  var primeiraLinha = Math.max(2, e.range.getRow()); // linha 1 = cabecalho
  var ultimaLinha = e.range.getRow() + e.range.getNumRows() - 1;

  for (var linha = primeiraLinha; linha <= ultimaLinha; linha++) {
    try {
      var status = textoCelula_(sheet.getRange(linha, colunaStatus).getValue());
      if (CONFIG.statusEntregaFinal.indexOf(status) === -1) {
        continue;
      }
      var celulaData = sheet.getRange(linha, mapa.dataRealizada + 1);
      var atual = celulaData.getValue();
      if (atual === null || atual === undefined || atual === '') {
        celulaData.setValue(new Date());
        celulaData.setNumberFormat('yyyy-mm-dd hh:mm:ss');
        celulaData.setFontColor('#0D9488'); // destaque de auditoria
      }
    } catch (erroLinha) {
      Logger.log('onEdit linha ' + linha + ': ' + erroLinha.message);
    }
  }
}

/**
 * Rotina preventiva da torre de controle: varre viagens em transito
 * com SLA vencido ou vencendo dentro da janela e alerta por e-mail.
 * - Aba ausente ou cabecalho incompleto: registra e sai sem quebrar.
 * - Data prevista invalida/vazia: linha ignorada.
 * - Deduplicacao: nao realerta se ultimo_alerta tem menos de
 *   CONFIG.deduplicacaoHoras; so grava ultimo_alerta apos o envio.
 * - Falha em uma linha/e-mail nao interrompe as demais.
 * Retorna quantos alertas foram disparados.
 */
function torreControlePreventiva() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sheet = ss ? ss.getSheetByName(CONFIG.abaViagens) : null;
  if (!sheet) {
    Logger.log('Torre de controle: aba "' + CONFIG.abaViagens + '" nao encontrada.');
    return 0;
  }
  if (!CONFIG.emailTorre || CONFIG.emailTorre.indexOf('@') === -1) {
    Logger.log('Torre de controle: CONFIG.emailTorre invalido.');
    return 0;
  }

  var mapa;
  try {
    mapa = obterMapaColunas_(sheet);
  } catch (erro) {
    Logger.log('Torre de controle: ' + erro.message);
    return 0;
  }

  var dados = sheet.getDataRange().getValues();
  var agora = new Date();
  var alertasDisparados = 0;

  for (var i = 1; i < dados.length; i++) { // i = 0 e o cabecalho
    var linhaPlanilha = i + 1;
    try {
      var status = textoCelula_(dados[i][mapa.status]);
      if (status !== CONFIG.statusEmTransito) {
        continue;
      }
      var dataPrevista = parseData_(dados[i][mapa.dataPrevista]);
      if (!dataPrevista) {
        continue; // data invalida/vazia: nao da para avaliar o SLA
      }
      var diffHoras = (dataPrevista.getTime() - agora.getTime()) / 3600000;
      if (diffHoras >= CONFIG.janelaAlertaHoras) {
        continue; // ainda fora da janela de risco
      }

      var ultimoAlerta = parseData_(dados[i][mapa.ultimoAlerta]);
      if (ultimoAlerta &&
          (agora.getTime() - ultimoAlerta.getTime()) / 3600000 <
            CONFIG.deduplicacaoHoras) {
        continue; // ja alertado recentemente
      }

      var codigoViagem = textoCelula_(dados[i][mapa.codigo]) || '(sem codigo)';
      var cliente = textoCelula_(dados[i][mapa.cliente]) || '(sem cliente)';
      var situacao = diffHoras < 0
        ? 'SLA VENCIDO ha ' + Math.abs(diffHoras).toFixed(1) + ' h'
        : 'SLA vencendo em ' + diffHoras.toFixed(1) + ' h';
      var assunto = '[ALERTA TORRE DE CONTROLE] ' + situacao +
        ' - Viagem ' + codigoViagem;
      var corpo = 'Prezada equipe de Logistica,\n\n' +
        'A viagem ' + codigoViagem + ' com destino ao cliente ' + cliente +
        ' esta com o prazo previsto para ' + dataPrevista.toLocaleString() +
        ' e permanece com status "' + CONFIG.statusEmTransito + '" (' +
        situacao + ').\n\n' +
        'Por favor, verifique a ocorrencia com o transportador imediatamente.\n\n' +
        'Sistema de Controle Logistico (SCL)';

      try {
        MailApp.sendEmail(CONFIG.emailTorre, assunto, corpo);
      } catch (erroEmail) {
        Logger.log('Torre de controle: falha ao enviar alerta da viagem ' +
          codigoViagem + ': ' + erroEmail.message);
        continue; // sem gravar ultimo_alerta: tenta de novo na proxima varredura
      }

      sheet.getRange(linhaPlanilha, mapa.ultimoAlerta + 1).setValue(agora);
      alertasDisparados++;
    } catch (erroLinha) {
      Logger.log('Torre de controle linha ' + linhaPlanilha + ': ' +
        erroLinha.message);
    }
  }

  Logger.log('Varredura concluida. Alertas disparados: ' + alertasDisparados);
  return alertasDisparados;
}
