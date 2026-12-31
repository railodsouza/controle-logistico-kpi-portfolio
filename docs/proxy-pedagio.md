# Proxy de pedágio: cálculo online por origem e destino

O dashboard é estático (GitHub Pages) e **não pode guardar chave** de
API. O cálculo online automático de pedágio exige um proxy seu: um
serviço pequeno que guarda a chave do provedor, recebe origem,
destino e eixos, consulta o provedor e devolve o JSON normalizado
que o dashboard e o Python entendem. Este documento é o exemplo
mínimo, sem deploy: quem publica é o mantenedor, na conta dele.

## Avaliação de provedores (31/12/2026)

| Provedor | O que entrega | Acesso | Custo conhecido |
| --- | --- | --- | --- |
| TNS QualP (qualp.com.br) | Rota, pedágio praça a praça, combustível e piso ANTT | Portal gratuito manual, planilha e API paga para empresas | Sem preço público de API |
| Simples API | Pedágio por coordenadas, eixos 2 a 9, free flow, rota legal para pesados | Chave de API | Em torno de R$ 0,10 por rota no avulso, com crédito inicial |
| CalcularPedagio | Pedágio por cidade/UF ou coordenadas | Chave e plano pago | Plano pago, ver site |
| Extratta | Pedágio corporativo | CNPJ e token | Corporativo |

Recomendação para este projeto: Simples API atrás do proxy pelo
custo por rota, ou QualP se já houver contrato corporativo. O
adaptador Python (`python/pedagio.py`) já fala com os dois formatos:
`ProvedorSimplesAPI` com chave em variável de ambiente e
`ProvedorProxyGenerico` para o endpoint corporativo. Sem chave nem
proxy, o modo manual por praças é o fallback.

## Contrato do proxy

Requisição (GET):

```
GET /pedagio?origem=Goiânia/GO&destino=São Paulo/SP&eixos=6&data=2027-01-10
```

Resposta (JSON normalizado):

```json
{
  "distancia_km": 920.5,
  "pracas": [
    {"nome": "Praça exemplo", "tarifa": 52.80,
     "concessionaria": "Concessionária exemplo",
     "rodovia": "BR-000", "km": 123.4, "tipo": "praca"},
    {"nome": "Pórtico free flow exemplo", "tarifa": 18.90,
     "tipo": "free_flow"}
  ],
  "total": 71.70
}
```

`tipo` é `praca` ou `free_flow`. Se `total` divergir da soma das
praças, o cliente usa a soma detalhada e registra a divergência.

## Exemplo mínimo (Python, sem dependências)

```python
import json, os, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

CHAVE = os.environ["SIMPLES_API_KEY"]  # chave só no servidor

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        query = urllib.parse.parse_qs(
            urllib.parse.urlparse(self.path).query)
        # 1. Geocodifique origem/destino se o provedor pedir
        #    coordenadas; 2. consulte o provedor com a chave;
        # 3. normalize para o contrato acima.
        corpo = json.dumps({"distancia_km": None, "pracas": []})
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(corpo.encode())

HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
```

Cuidados: restrinja CORS ao seu domínio em produção, limite taxa
por IP, cacheie rotas repetidas e nunca devolva a chave nem o erro
bruto do provedor ao navegador. No dashboard, cole a URL pública do
proxy no campo "Endpoint do seu proxy de pedágio"; no Python, use
`PEDAGIO_PROXY_URL` ou `SIMPLES_API_KEY` no ambiente.
