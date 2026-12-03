import json
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from math import isfinite
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from flask import Flask, flash, jsonify, redirect, render_template, request, url_for
from estrutura.arvore_b import ArvoreB
from estrutura.grafo import Grafo
from estrutura.gerador_clientes import PACOTES, gerar_clientes
from estrutura.tabela_hash import TabelaHash

from persistencia import (
    carregar_clientes,
    carregar_dados,
    salvar_clientes,
    salvar_dados,
    carregar_rede,
    salvar_rede,
)

app = Flask(__name__)
app.secret_key = "globalsim-ed2-chave-secreta"
GEOCODER_URL = os.environ.get(
    "GLOBALSIM_GEOCODER_URL",
    "https://nominatim.openstreetmap.org/search",
).strip()
_geocoding_cache = {}
_geocoding_lock = threading.Lock()
_geocoding_last_request = 0.0
ANTIFRAUDE_JANELA = timedelta(hours=2)
ANTIFRAUDE_MINIMO_SALTOS = 2
tamanho = 53
tabela_paises = TabelaHash(tamanho)

dados_iniciais = carregar_dados()
for pais in dados_iniciais:
    tabela_paises.inserir(pais)

dados_rede = carregar_rede()
grafo_rede = Grafo(dados_rede.get("vertices", []), dados_rede.get("arestas", []))
grafo_rede.sincronizar_paises(dados_iniciais)
salvar_rede(grafo_rede.serializar())

arvore_clientes = ArvoreB(grau_minimo=3)
df_clientes = carregar_clientes()
if df_clientes.empty or "cpf" not in df_clientes.columns:
    df_clientes = gerar_clientes(1000)
    salvar_clientes(df_clientes)

for linha in df_clientes.itertuples():
    try:
        arvore_clientes.inserir(linha.cpf, int(linha.posicao))
    except (KeyError, TypeError, ValueError):
        continue


def _historico_antifraude(cliente):
    historico = cliente.get("incidentes_antifraude")
    if not isinstance(historico, list):
        return []
    return [evento.copy() for evento in historico if isinstance(evento, dict)]


def _definir_historico_antifraude(posicao, historico):
    coluna = "incidentes_antifraude"
    if coluna not in df_clientes.columns:
        df_clientes[coluna] = [[] for _ in range(len(df_clientes))]
    else:
        df_clientes[coluna] = df_clientes[coluna].apply(
            lambda valor: valor if isinstance(valor, list) else []
        )
    df_clientes.at[posicao, coluna] = historico


def _avaliar_antifraude(ultimo_acesso, agora, quantidade_saltos):
    try:
        instante = datetime.fromisoformat(str(ultimo_acesso))
        if instante.tzinfo is None:
            instante = instante.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return "O horário do último acesso está ausente ou inválido.", None

    intervalo = agora - instante
    if intervalo < timedelta(0):
        return "O horário do último acesso está no futuro; revisão necessária.", intervalo.total_seconds()
    if intervalo < ANTIFRAUDE_JANELA and quantidade_saltos >= ANTIFRAUDE_MINIMO_SALTOS:
        horas = ANTIFRAUDE_JANELA.total_seconds() / 3600
        return (
            f"Transição de {quantidade_saltos} conexões em menos de {horas:g} horas.",
            intervalo.total_seconds(),
        )
    return None, intervalo.total_seconds()


def _buscar_coordenadas_pais(nome):
    global _geocoding_last_request
    chave = nome.casefold()
    ausente = object()

    with _geocoding_lock:
        resultado_cache = _geocoding_cache.get(chave, ausente)
        if resultado_cache is not ausente:
            return resultado_cache

        espera = 1.0 - (time.monotonic() - _geocoding_last_request)
        if espera > 0:
            time.sleep(espera)
        _geocoding_last_request = time.monotonic()

        parametros = urlencode({
            "q": nome,
            "format": "jsonv2",
            "limit": 1,
            "featuretype": "country",
            "accept-language": "pt-BR",
        })
        requisicao = Request(
            f"{GEOCODER_URL}?{parametros}",
            headers={
                "User-Agent": "GlobalSIM-ED2/1.0 (https://github.com/VeectorVt/Global-ESIM_ED2)",
                "Accept": "application/json",
            },
        )
        with urlopen(requisicao, timeout=6) as resposta:
            resultados = json.loads(resposta.read().decode("utf-8"))

        if not isinstance(resultados, list):
            raise ValueError("Resposta inesperada do serviço de geocodificação.")
        if not resultados:
            _geocoding_cache[chave] = None
            return None

        primeiro = resultados[0]
        latitude = float(primeiro["lat"])
        longitude = float(primeiro["lon"])
        if (
            not isfinite(latitude)
            or not isfinite(longitude)
            or not -90 <= latitude <= 90
            or not -180 <= longitude <= 180
        ):
            raise ValueError("O serviço retornou coordenadas inválidas.")

        coordenadas = {
            "latitude": latitude,
            "longitude": longitude,
            "localizacao": primeiro.get("display_name", nome),
        }
        _geocoding_cache[chave] = coordenadas
        return coordenadas


@app.route("/")
def inicio():
    dados_grafo = grafo_rede.serializar()
    return render_template(
        "index.html",
        total_clientes=arvore_clientes.quantidade,
        total_paises=len(tabela_paises.listar_paises()),
        total_conexoes=len(dados_grafo["arestas"]),
        dados_grafo=dados_grafo,
    )


@app.route("/geocodificar-pais", methods=["GET"])
def geocodificar_pais():
    nome = request.args.get("nome", "").strip()
    if not nome or len(nome) > 100:
        return jsonify({"erro": "Informe o nome do país (até 100 caracteres)."}), 400

    try:
        coordenadas = _buscar_coordenadas_pais(nome)
    except (
        HTTPError,
        URLError,
        TimeoutError,
        json.JSONDecodeError,
        UnicodeDecodeError,
        ValueError,
        TypeError,
        KeyError,
    ) as erro:
        app.logger.warning("Falha ao consultar o serviço de geocodificação: %s", erro)
        return jsonify({
            "erro": "Não foi possível localizar o país agora. Tente novamente ou informe as coordenadas manualmente."
        }), 502

    if coordenadas is None:
        return jsonify({"erro": "País não localizado. Confira o nome ou informe as coordenadas manualmente."}), 404
    return jsonify(coordenadas)


@app.route("/clientes")
def listar_clientes():
    busca_cpf = "".join(filter(str.isdigit, request.args.get("cpf", "").strip()))
    cliente_encontrado = None
    posicao_encontrada = None

    if busca_cpf:
        # Busca indexada na Árvore B (O(log n)): recupera a posição no arquivo físico
        posicao = arvore_clientes.buscar(busca_cpf)
        if posicao is not None and 0 <= posicao < len(df_clientes):
            posicao_encontrada = posicao
            cliente_encontrado = df_clientes.iloc[posicao].to_dict()
            cliente_encontrado["incidentes_antifraude"] = _historico_antifraude(cliente_encontrado)
        else:
            flash(f"CPF {busca_cpf} não encontrado na Árvore B.", "erro")

    # Lista os registros ordenados pelas chaves da Árvore B acessando o DataFrame físico
    pares = arvore_clientes.listar_em_ordem()
    lista_clientes = []
    for _, pos in pares:
        if 0 <= pos < len(df_clientes):
            cliente = df_clientes.iloc[pos].to_dict()
            cliente["incidentes_antifraude"] = _historico_antifraude(cliente)
            lista_clientes.append(cliente)

    clientes_por_pagina = 20
    total_registros = len(lista_clientes)
    total_paginas = max(1, (total_registros + clientes_por_pagina - 1) // clientes_por_pagina)
    try:
        pagina_solicitada = int(request.args.get("pagina", "1"))
    except ValueError:
        flash("Número de página inválido; exibindo a primeira página.", "erro")
        pagina_solicitada = 1

    pagina = min(max(pagina_solicitada, 1), total_paginas)
    if pagina != pagina_solicitada:
        flash(f"Página fora do intervalo; exibindo a página {pagina}.", "erro")

    inicio = (pagina - 1) * clientes_por_pagina
    clientes_da_pagina = lista_clientes[inicio:inicio + clientes_por_pagina]

    return render_template(
        "clientes.html",
        clientes=clientes_da_pagina,
        cliente_buscado=cliente_encontrado,
        posicao_buscada=posicao_encontrada,
        pacotes=PACOTES,
        total=arvore_clientes.quantidade,
        total_registros=total_registros,
        pagina=pagina,
        total_paginas=total_paginas,
        inicio_exibicao=inicio + 1 if total_registros else 0,
        fim_exibicao=min(inicio + clientes_por_pagina, total_registros),
        cpf_busca=busca_cpf,
    )


@app.route("/clientes/cadastrar", methods=["POST"])
def cadastrar_cliente():
    global df_clientes
    cpf_bruto = request.form.get("cpf", "").strip()
    cpf_limpo = "".join(filter(str.isdigit, cpf_bruto))
    
    try:
        pacote = int(request.form.get("pacote", ""))
    except ValueError:
        flash("Selecione um pacote válido.", "erro")
        return redirect(url_for("listar_clientes"))

    nome = request.form.get("nome", "").strip()
    email = request.form.get("email", "").strip().lower()

    if len(cpf_limpo) != 11:
        flash("O CPF deve conter exatamente 11 dígitos numéricos.", "erro")
        return redirect(url_for("listar_clientes"))

    if not nome or "@" not in email or pacote not in PACOTES:
        flash("Preencha nome completo, e-mail válido e pacote.", "erro")
        return redirect(url_for("listar_clientes"))

    if arvore_clientes.buscar(cpf_limpo) is not None:
        flash("Já existe um cliente cadastrado com este CPF na Árvore B.", "erro")
        return redirect(url_for("listar_clientes"))

    nova_posicao = len(df_clientes)
    cliente = {
        "cpf": cpf_limpo,
        "posicao": nova_posicao,
        "nome": nome,
        "email": email,
        "esim": request.form.get("esim", "").strip() or f"GSIM-{nova_posicao + 1:08d}",
        "pacote": pacote,
        "status": "ativo",
        "ultimo_pais": "BR",
        "ultimo_acesso": (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(),
    }

    if not arvore_clientes.inserir(cpf_limpo, nova_posicao):
        flash("Erro ao indexar CPF na Árvore B.", "erro")
    else:
        df_clientes.loc[nova_posicao] = cliente
        salvar_clientes(df_clientes)
        flash(f"Cliente cadastrado e indexado na Árvore B! Posição física no DataFrame: linha #{nova_posicao}.", "sucesso")

    return redirect(url_for("listar_clientes"))


@app.route("/clientes/alterar", methods=["POST"])
def alterar_cliente():
    global df_clientes
    cpf = "".join(filter(str.isdigit, request.form.get("cpf", "").strip()))
    try:
        pacote = int(request.form.get("pacote", ""))
    except ValueError:
        flash("Pacote inválido.", "erro")
        return redirect(url_for("listar_clientes"))

    # Busca a posição física na Árvore B
    posicao = arvore_clientes.buscar(cpf)
    if posicao is None or posicao < 0 or posicao >= len(df_clientes) or pacote not in PACOTES:
        flash("Cliente não encontrado na Árvore B ou pacote inválido.", "erro")
        return redirect(url_for("listar_clientes"))

    nome = request.form.get("nome", "").strip()
    email = request.form.get("email", "").strip().lower()
    esim = request.form.get("esim", "").strip()

    if not nome or "@" not in email or not esim:
        flash("Preencha nome, e-mail válido e identificador do eSIM.", "erro")
    else:
        df_clientes.at[posicao, "nome"] = nome
        df_clientes.at[posicao, "email"] = email
        df_clientes.at[posicao, "esim"] = esim
        df_clientes.at[posicao, "pacote"] = pacote
        salvar_clientes(df_clientes)
        flash(f"Dados do cliente (CPF {cpf}) atualizados na posição física #{posicao}.", "sucesso")

    return redirect(url_for("listar_clientes"))


@app.route("/clientes/remover", methods=["POST"])
def remover_cliente():
    global df_clientes
    cpf = "".join(filter(str.isdigit, request.form.get("cpf", "").strip()))
    posicao = arvore_clientes.buscar(cpf)
    if posicao is not None and arvore_clientes.remover(cpf):
        df_clientes.at[posicao, "status"] = "inativo"
        salvar_clientes(df_clientes)
        flash(f"Cliente (CPF {cpf}) removido do índice da Árvore B e marcado como inativo na linha #{posicao}.", "sucesso")
    else:
        flash("Cliente não encontrado na Árvore B.", "erro")
    return redirect(url_for("listar_clientes"))


@app.route("/consulta-integrada", methods=["GET", "POST"])
def consulta_integrada():
    global df_clientes
    resultado = None
    if request.method == "POST":
        cpf = "".join(filter(str.isdigit, request.form.get("cpf", "").strip()))
        destino = request.form.get("destino", "").strip().upper()

        # 1. Busca indexada na Árvore B: retorna a posição da linha física
        posicao = arvore_clientes.buscar(cpf)
        cliente = df_clientes.iloc[posicao].to_dict() if (posicao is not None and 0 <= posicao < len(df_clientes)) else None

        # 2. Busca na Tabela Hash: valida cobertura do destino
        pais = tabela_paises.buscar(destino)

        if cliente is None:
            flash(f"Cliente com CPF '{cpf}' não encontrado na Árvore B.", "erro")
        elif pais is None:
            flash(f"Destino '{destino}' sem cadastro de cobertura na Tabela Hash.", "erro")
        elif cliente.get("status") == "bloqueado_suspeita":
            historico = _historico_antifraude(cliente)
            incidente = next(
                (evento for evento in reversed(historico) if evento.get("status") == "pendente"),
                None,
            )
            cliente["incidentes_antifraude"] = historico
            resultado = {
                "cliente": cliente,
                "posicao_fisica": posicao,
                "pais": pais,
                "bloqueado": True,
                "motivo_antifraude": (
                    incidente.get("motivo") if incidente else "Bloqueio pendente de revisão manual."
                ),
            }
            flash("eSIM bloqueado por suspeita. Revise o cadastro antes de liberar.", "erro")
        else:
            origem = str(cliente.get("ultimo_pais", "")).strip().upper()
            rota = grafo_rede.dijkstra(origem, destino)
            if rota is None:
                flash(f"Não existe rota de rede entre {origem or 'origem desconhecida'} e {destino}.", "erro")
                return render_template("consulta.html", resultado=None, dados_grafo=grafo_rede.serializar())

            quantidade_saltos = len(rota["caminho"]) - 1
            agora = datetime.now(timezone.utc)
            motivo_antifraude, intervalo_segundos = _avaliar_antifraude(
                cliente.get("ultimo_acesso"),
                agora,
                quantidade_saltos,
            )

            if motivo_antifraude:
                historico = _historico_antifraude(cliente)
                historico.append({
                    "registrado_em": agora.isoformat(),
                    "status": "pendente",
                    "origem": origem,
                    "destino": destino,
                    "motivo": motivo_antifraude,
                    "caminho": rota["caminho"],
                    "latencia_ms": rota["latencia_ms"],
                    "intervalo_segundos": intervalo_segundos,
                })
                df_clientes.at[posicao, "status"] = "bloqueado_suspeita"
                _definir_historico_antifraude(posicao, historico)
                salvar_clientes(df_clientes)
                cliente["status"] = "bloqueado_suspeita"
                cliente["incidentes_antifraude"] = historico
                resultado = {
                    "cliente": cliente,
                    "posicao_fisica": posicao,
                    "pais": pais,
                    "pacote": PACOTES.get(int(cliente.get("pacote", 0))),
                    "bloqueado": True,
                    "rota": rota,
                    "origem": origem,
                    "destino": destino,
                    "motivo_antifraude": motivo_antifraude,
                }
                flash("ALERTA ANTIFRAUDE: acesso bloqueado e registrado para revisão manual.", "erro")
            else:
                agora_iso = agora.isoformat()
                df_clientes.at[posicao, "ultimo_pais"] = destino
                df_clientes.at[posicao, "ultimo_acesso"] = agora_iso
                salvar_clientes(df_clientes)
                cliente["ultimo_pais"] = destino
                cliente["ultimo_acesso"] = agora_iso
                resultado = {"cliente": cliente, "posicao_fisica": posicao, "pais": pais, "pacote": PACOTES.get(int(cliente.get("pacote", 0))), "bloqueado": False, "rota": rota, "origem": origem, "destino": destino}
                flash(f"Consulta aprovada! Cliente localizado na posição física #{posicao} via Árvore B.", "sucesso")

    return render_template("consulta.html", resultado=resultado, dados_grafo=grafo_rede.serializar())


@app.route("/clientes/revisar-antifraude", methods=["POST"])
def revisar_antifraude():
    cpf = "".join(filter(str.isdigit, request.form.get("cpf", "").strip()))
    responsavel = request.form.get("responsavel", "").strip()
    observacao = request.form.get("observacao", "").strip()
    if not responsavel or len(responsavel) > 80 or not observacao or len(observacao) > 500:
        flash("Informe responsável (até 80 caracteres) e observação (até 500 caracteres) para a revisão.", "erro")
        return redirect(url_for("listar_clientes"))

    posicao = arvore_clientes.buscar(cpf)
    if posicao is None or not 0 <= posicao < len(df_clientes):
        flash("Cliente não encontrado na Árvore B.", "erro")
        return redirect(url_for("listar_clientes"))

    cliente = df_clientes.iloc[posicao].to_dict()
    if cliente.get("status") != "bloqueado_suspeita":
        flash("Este cliente não possui bloqueio antifraude pendente.", "erro")
        return redirect(url_for("listar_clientes"))

    historico = _historico_antifraude(cliente)
    incidente = next(
        (evento for evento in reversed(historico) if evento.get("status") == "pendente"),
        None,
    )
    agora_iso = datetime.now(timezone.utc).isoformat()
    if incidente is None:
        incidente = {
            "registrado_em": agora_iso,
            "status": "pendente",
            "motivo": "Bloqueio anterior sem registro detalhado de incidente.",
        }
        historico.append(incidente)

    incidente["status"] = "liberado_apos_revisao"
    incidente["revisado_em"] = agora_iso
    incidente["responsavel_revisao"] = responsavel
    incidente["observacao_revisao"] = observacao
    if incidente.get("destino"):
        df_clientes.at[posicao, "ultimo_pais"] = incidente["destino"]
        df_clientes.at[posicao, "ultimo_acesso"] = incidente["registrado_em"]
    df_clientes.at[posicao, "status"] = "ativo"
    _definir_historico_antifraude(posicao, historico)
    salvar_clientes(df_clientes)
    flash(f"Revisão registrada por {responsavel}; o cliente foi liberado.", "sucesso")
    return redirect(url_for("listar_clientes"))


@app.route("/rede")
def visualizar_rede():
    dados = grafo_rede.serializar()
    algoritmo = request.args.get("algoritmo", "").lower()
    origem_percurso = request.args.get("origem_percurso", "").strip().upper()
    percurso = None
    arestas_percurso = []
    passos_percurso = []
    if algoritmo in {"bfs", "dfs"} and origem_percurso:
        if algoritmo == "bfs":
            percurso, arestas_percurso, passos_percurso = grafo_rede.bfs_com_passos(origem_percurso)
        else:
            percurso, arestas_percurso, passos_percurso = grafo_rede.dfs_com_passos(origem_percurso)

    origem_rota = request.args.get("origem_rota", "").strip().upper()
    destino_rota = request.args.get("destino_rota", "").strip().upper()
    resultado_rota = None
    if origem_rota and destino_rota:
        resultado_rota = grafo_rede.dijkstra(origem_rota, destino_rota)
    caminho_mapa = resultado_rota["caminho"] if resultado_rota else (percurso or [])
    arestas_mapa = (
        [
            {"origem": origem, "destino": destino}
            for origem, destino in zip(
                resultado_rota["caminho"],
                resultado_rota["caminho"][1:],
            )
        ]
        if resultado_rota
        else arestas_percurso
    )
    return render_template(
        "rede.html",
        dados_grafo=dados,
        paises=tabela_paises.listar_paises(),
        algoritmo=algoritmo,
        origem_percurso=origem_percurso,
        percurso=percurso,
        passos_percurso=passos_percurso,
        arestas_percurso=arestas_percurso,
        origem_rota=origem_rota,
        destino_rota=destino_rota,
        resultado_rota=resultado_rota,
        caminho_mapa=caminho_mapa,
        arestas_mapa=arestas_mapa,
    )


@app.route("/rede/conexoes", methods=["POST"])
def cadastrar_conexao():
    origem = request.form.get("origem", "").strip().upper()
    destino = request.form.get("destino", "").strip().upper()
    try:
        latencia = float(request.form.get("latencia_ms", ""))
        if tabela_paises.buscar(origem) is None or tabela_paises.buscar(destino) is None:
            raise ValueError("Selecione países cadastrados na Tabela Hash.")
        grafo_rede.adicionar_aresta(origem, destino, latencia)
    except ValueError as erro:
        flash(str(erro) or "Informe uma latência numérica positiva.", "erro")
    else:
        salvar_rede(grafo_rede.serializar())
        flash(f"Conexão {origem} ↔ {destino} cadastrada com latência de {latencia:g} ms.", "sucesso")
    return redirect(url_for("visualizar_rede"))

@app.route("/inserir_pais", methods=["POST"])
def inserir():
    codigo_limpo = request.form.get("codigo", "").strip().upper()
    latitude_txt = request.form.get("latitude", "").strip()
    longitude_txt = request.form.get("longitude", "").strip()
    if bool(latitude_txt) != bool(longitude_txt):
        flash("Informe latitude e longitude juntas, ou deixe ambas vazias.", "erro")
        return redirect("/")
    coordenadas = {}
    if latitude_txt and longitude_txt:
        try:
            latitude, longitude = float(latitude_txt), float(longitude_txt)
            if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                raise ValueError
        except ValueError:
            flash("Coordenadas inválidas. Latitude: -90 a 90; longitude: -180 a 180.", "erro")
            return redirect("/")
        coordenadas = {"latitude": latitude, "longitude": longitude}

    novo_pais = {
        "codigo": codigo_limpo,
        "ddi": request.form.get("ddi"),
        "pais": request.form.get("pais"),
        "regiao": request.form.get("regiao"),
        "operadora": request.form.get("operadora"),
        "tecnologia": request.form.get("tecnologia"),
        **coordenadas,
    }

    inserido = tabela_paises.inserir(novo_pais)

    if inserido:
        salvar_dados(tabela_paises.listar_paises())
        grafo_rede.sincronizar_paises(tabela_paises.listar_paises())
        salvar_rede(grafo_rede.serializar())
    
    return redirect("/listagem_paises")

@app.route("/buscar_pais", methods=["GET"])
def buscar_pais():
    codigo_limpo = request.args.get("codigo", "").strip().upper()
    pais = tabela_paises.buscar(codigo_limpo)
    return render_template("paises.html", pais=pais)

@app.route("/listagem_paises")
def listar_paises():
    lista_paises = tabela_paises.listar_paises()
    return render_template("paises.html", paises=lista_paises)

@app.route("/alterar_pais", methods=["POST"])
def alterar_pais():
    codigo_limpo = request.form.get("codigo", "").strip().upper()
    ddi = request.form.get("ddi")
    pais = request.form.get("pais")
    regiao = request.form.get("regiao")
    operadora = request.form.get("operadora")
    tecnologia = request.form.get("tecnologia")

    alterado = tabela_paises.alterar(codigo_limpo, ddi, pais, regiao, operadora, tecnologia)
    
    if alterado:
        salvar_dados(tabela_paises.listar_paises())
        grafo_rede.sincronizar_paises(tabela_paises.listar_paises())
        salvar_rede(grafo_rede.serializar())
        
    return redirect("/listagem_paises")

@app.route("/remover_pais", methods=["POST"])
def remover_pais():
    codigo_limpo = request.form.get("codigo", "").strip().upper()
    removido = tabela_paises.remover(codigo_limpo)

    if removido:
        salvar_dados(tabela_paises.listar_paises())
        grafo_rede.sincronizar_paises(tabela_paises.listar_paises())
        salvar_rede(grafo_rede.serializar())
        
    return redirect("/listagem_paises")

if __name__ == "__main__":
    app.run(debug=True,port=5001)
