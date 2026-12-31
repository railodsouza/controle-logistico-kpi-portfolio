"""
Calculo de pedagio por origem e destino, com provedores intercambiaveis.

Avaliacao de provedores (31/12/2026):
- TNS QualP (qualp.com.br): rota, pedagio praca a praca, combustivel
  e piso ANTT. Portal gratuito manual, planilha e API paga para
  empresas, sem preco publico de API. Aqui entra como provedor
  corporativo configuravel: informe a URL do seu contrato/proxy.
- Simples API: endpoint de pedagio por coordenadas, eixos de 2 a 9,
  free flow e rota legal para pesados. Avulso em torno de
  R$ 0,10 por rota com credito inicial, exige chave. E o adaptador
  online padrao deste modulo.
- CalcularPedagio: API por cidade/UF ou coordenadas, chave e plano
  pago. Extratta: corporativa, com CNPJ e token.

Regra de seguranca: nenhuma chave fica no codigo nem no dashboard
publico (GitHub Pages e estatico). A chave vive em variavel de
ambiente no Python local ou no proxy do usuario. Sem chave, o modo
manual/estruturado por pracas e o fallback honesto.

Contrato do provedor: consultar(origem, destino, eixos, data=None)
retorna ResultadoPedagio com distancia_km, pracas detalhadas e
total. Origem/destino aceitam texto "Cidade/UF" ou (lat, lon).
"""

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENTAVO = Decimal("0.01")


def _decimal(valor, nome):
    if isinstance(valor, bool) or valor is None:
        raise TypeError(f"{nome} deve ser numerico")
    try:
        resultado = valor if isinstance(valor, Decimal) else Decimal(
            str(valor).replace(",", "."))
    except InvalidOperation:
        raise ValueError(f"{nome} nao e numero valido: {valor!r}") from None
    if not resultado.is_finite():
        raise ValueError(f"{nome} deve ser finito")
    return resultado


def _moeda(valor):
    return _decimal(valor, "valor").quantize(CENTAVO, rounding=ROUND_HALF_UP)


def _validar_eixos(eixos):
    if isinstance(eixos, bool) or not isinstance(eixos, int):
        raise TypeError("eixos deve ser inteiro")
    if eixos < 2 or eixos > 9:
        raise ValueError(f"eixos deve ser entre 2 e 9, nao {eixos}")
    return eixos


@dataclass(frozen=True)
class PracaPedagio:
    nome: str
    tarifa: Decimal
    concessionaria: str = None
    rodovia: str = None
    km: Decimal = None
    tipo: str = "praca"  # praca | free_flow

    def __post_init__(self):
        tarifa = _decimal(self.tarifa, "tarifa")
        if tarifa < 0:
            raise ValueError("tarifa nao pode ser negativa")
        object.__setattr__(self, "tarifa", _moeda(tarifa))
        if self.tipo not in ("praca", "free_flow"):
            raise ValueError("tipo deve ser praca ou free_flow")


@dataclass(frozen=True)
class ResultadoPedagio:
    provedor: str
    modo: str  # online | manual | proxy
    origem: object
    destino: object
    eixos: int
    distancia_km: Decimal = None
    pracas: tuple = field(default_factory=tuple)
    total: Decimal = Decimal("0.00")
    observacao: str = None

    @property
    def quantidade_pracas(self):
        return len(self.pracas)


def _montar_resultado(provedor, modo, origem, destino, eixos,
                      distancia_km, pracas, observacao=None):
    pracas = tuple(pracas)
    total = _moeda(sum((p.tarifa for p in pracas), Decimal("0")))
    distancia = None
    if distancia_km is not None:
        distancia = _decimal(distancia_km, "distancia_km")
        if distancia <= 0:
            raise ValueError("distancia_km deve ser > 0")
    return ResultadoPedagio(
        provedor=provedor, modo=modo, origem=origem, destino=destino,
        eixos=eixos, distancia_km=distancia, pracas=pracas,
        total=total, observacao=observacao)


class ProvedorPedagioManual:
    """Fallback sem chave: pracas informadas ou tarifa por eixo.

    pracas: lista de dicts {nome, tarifa} ou {nome, tarifa_por_eixo}
    (multiplica pelos eixos), com concessionaria/rodovia/km/tipo
    opcionais. distancia_km e a distancia da rota informada.
    """

    nome = "manual"

    def __init__(self, pracas=(), distancia_km=None):
        self._pracas_brutas = list(pracas)
        self._distancia_km = distancia_km

    def consultar(self, origem, destino, eixos, data=None):
        eixos = _validar_eixos(eixos)
        pracas = []
        for item in self._pracas_brutas:
            if isinstance(item, PracaPedagio):
                pracas.append(item)
                continue
            if "tarifa" in item:
                tarifa = _decimal(item["tarifa"], "tarifa")
            elif "tarifa_por_eixo" in item:
                tarifa = _decimal(item["tarifa_por_eixo"],
                                  "tarifa_por_eixo") * eixos
            else:
                raise ValueError(
                    "cada praca precisa de tarifa ou tarifa_por_eixo")
            pracas.append(PracaPedagio(
                nome=item.get("nome", "Praca sem nome"),
                tarifa=tarifa,
                concessionaria=item.get("concessionaria"),
                rodovia=item.get("rodovia"),
                km=item.get("km"),
                tipo=item.get("tipo", "praca")))
        return _montar_resultado(
            self.nome, "manual", origem, destino, eixos,
            self._distancia_km, pracas,
            observacao="Pedagio informado praca a praca, sem consulta "
                       "online. Confira tarifas vigentes.")


def _http_json(url, *, headers=None, timeout=20):
    requisicao = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(requisicao, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as erro:
        raise RuntimeError(
            f"provedor de pedagio respondeu HTTP {erro.code}") from None
    except urllib.error.URLError as erro:
        raise RuntimeError(
            f"falha de rede ao consultar pedagio: {erro.reason}") from None


def _coordenadas(ponto, nome):
    if isinstance(ponto, (tuple, list)) and len(ponto) == 2:
        return float(ponto[0]), float(ponto[1])
    raise ValueError(
        f"{nome} para provedor online deve ser (latitude, longitude); "
        "texto Cidade/UF exige geocodificacao no proxy ou modo manual")


class ProvedorSimplesAPI:
    """Simples API: pedagio por coordenadas, eixos 2 a 9, free flow.

    Chave em variavel de ambiente SIMPLES_API_KEY (ou parametro no
    uso local). Nunca embuta a chave em pagina publica: em producao
    web, chame por um proxy proprio (ver docs/proxy-pedagio.md).
    O transporte HTTP e injetavel para testes (http_get).
    """

    nome = "simples_api"
    URL_BASE = "https://api.simplesapi.com.br"

    def __init__(self, chave=None, *, url_base=None, http_get=None):
        self._chave = chave or os.environ.get("SIMPLES_API_KEY")
        if not self._chave:
            raise ValueError(
                "defina SIMPLES_API_KEY no ambiente para o calculo "
                "online, ou use ProvedorPedagioManual")
        self._url_base = (url_base or self.URL_BASE).rstrip("/")
        self._http_get = http_get or _http_json

    def consultar(self, origem, destino, eixos, data=None):
        eixos = _validar_eixos(eixos)
        lat_o, lon_o = _coordenadas(origem, "origem")
        lat_d, lon_d = _coordenadas(destino, "destino")
        parametros = {
            "origem_lat": lat_o, "origem_lon": lon_o,
            "destino_lat": lat_d, "destino_lon": lon_d,
            "eixos": eixos,
        }
        if data:
            parametros["data"] = str(data)
        url = (f"{self._url_base}/pedagio?"
               + urllib.parse.urlencode(parametros))
        dados = self._http_get(
            url, headers={"Authorization": f"Bearer {self._chave}"})
        return _resultado_de_json(self.nome, "online", origem, destino,
                                  eixos, dados)


class ProvedorProxyGenerico:
    """Provedor corporativo atras de proxy/contrato (ex.: QualP).

    O endpoint proprio recebe origem, destino, eixos e data em query
    string e devolve o JSON normalizado documentado em
    docs/proxy-pedagio.md. A chave do fornecedor fica no proxy,
    nunca no navegador nem neste repositorio.
    """

    def __init__(self, url_endpoint, *, nome="proxy", http_get=None):
        if not url_endpoint or not str(url_endpoint).startswith(
                ("http://", "https://")):
            raise ValueError("url_endpoint do proxy deve ser http(s)")
        self._url = str(url_endpoint)
        self.nome = nome
        self._http_get = http_get or _http_json

    def consultar(self, origem, destino, eixos, data=None):
        eixos = _validar_eixos(eixos)
        parametros = {"origem": _texto_ponto(origem),
                      "destino": _texto_ponto(destino),
                      "eixos": eixos}
        if data:
            parametros["data"] = str(data)
        separador = "&" if "?" in self._url else "?"
        url = self._url + separador + urllib.parse.urlencode(parametros)
        dados = self._http_get(url)
        return _resultado_de_json(self.nome, "proxy", origem, destino,
                                  eixos, dados)


def _texto_ponto(ponto):
    if isinstance(ponto, (tuple, list)) and len(ponto) == 2:
        return f"{ponto[0]},{ponto[1]}"
    return str(ponto)


def _resultado_de_json(provedor, modo, origem, destino, eixos, dados):
    """Normaliza a resposta do provedor/proxy.

    Formato esperado: {"distancia_km": ..., "pracas": [{"nome": ...,
    "tarifa": ..., "concessionaria": ..., "rodovia": ..., "km": ...,
    "tipo": "praca|free_flow"}], "total": ...}. Se total vier e
    divergir da soma das pracas, prevalece a soma detalhada e a
    divergencia e registrada na observacao.
    """
    if not isinstance(dados, dict):
        raise ValueError("resposta do provedor de pedagio invalida")
    pracas = []
    for item in dados.get("pracas") or []:
        pracas.append(PracaPedagio(
            nome=item.get("nome", "Praca sem nome"),
            tarifa=_decimal(item.get("tarifa"), "tarifa"),
            concessionaria=item.get("concessionaria"),
            rodovia=item.get("rodovia"),
            km=item.get("km"),
            tipo=item.get("tipo", "praca")))
    resultado = _montar_resultado(
        provedor, modo, origem, destino, eixos,
        dados.get("distancia_km"), pracas)
    total_informado = dados.get("total")
    if total_informado is not None:
        total_informado = _moeda(total_informado)
        if total_informado != resultado.total:
            object.__setattr__(
                resultado, "observacao",
                f"Total do provedor ({total_informado}) diverge da "
                f"soma das pracas ({resultado.total}); prevalece o "
                "detalhe praca a praca.")
    return resultado


def provedor_padrao():
    """Online se houver chave no ambiente; senao, manual vazio."""
    if os.environ.get("SIMPLES_API_KEY"):
        return ProvedorSimplesAPI()
    if os.environ.get("PEDAGIO_PROXY_URL"):
        return ProvedorProxyGenerico(os.environ["PEDAGIO_PROXY_URL"])
    return ProvedorPedagioManual()
