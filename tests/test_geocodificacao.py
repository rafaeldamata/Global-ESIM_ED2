import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError
from urllib.parse import parse_qs, urlparse

import persistencia

_dados_temporarios = tempfile.TemporaryDirectory()
persistencia.CAMINHO_REDE_JSON = Path(_dados_temporarios.name) / "rede.json"

import app as aplicacao


class RespostaSimulada:
    def __init__(self, dados):
        self.dados = json.dumps(dados).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        return self.dados


class TestGeocodificacao(unittest.TestCase):
    def setUp(self):
        aplicacao._geocoding_cache.clear()
        aplicacao._geocoding_last_request = 0.0
        self.cliente = aplicacao.app.test_client()

    def test_pagina_inicial_renderiza_globo_e_fluxo_de_busca(self):
        resposta = self.cliente.get("/")

        self.assertEqual(resposta.status_code, 200)
        self.assertIn(b'id="globe-canvas"', resposta.data)
        self.assertIn(b'id="buscar-coordenadas"', resposta.data)
        self.assertIn(b"openstreetmap.org/copyright", resposta.data)

    def test_busca_coordenadas_e_reutiliza_cache(self):
        resposta_api = [{
            "lat": "36.2048",
            "lon": "138.2529",
            "display_name": "Japão",
        }]
        with patch("app.urlopen", return_value=RespostaSimulada(resposta_api)) as urlopen:
            primeira = self.cliente.get("/geocodificar-pais", query_string={"nome": "Japão"})
            repetida = self.cliente.get("/geocodificar-pais", query_string={"nome": "japão"})

        self.assertEqual(primeira.status_code, 200)
        self.assertEqual(primeira.get_json()["latitude"], 36.2048)
        self.assertEqual(primeira.get_json()["longitude"], 138.2529)
        self.assertEqual(repetida.get_json(), primeira.get_json())
        urlopen.assert_called_once()

        requisicao = urlopen.call_args.args[0]
        self.assertIn("GlobalSIM-ED2", requisicao.get_header("User-agent"))
        self.assertEqual(
            parse_qs(urlparse(requisicao.full_url).query)["featuretype"],
            ["country"],
        )

    def test_nome_invalido_e_pais_nao_encontrado_sao_explicitos(self):
        resposta = self.cliente.get("/geocodificar-pais")
        self.assertEqual(resposta.status_code, 400)

        with patch("app.urlopen", return_value=RespostaSimulada([])):
            resposta = self.cliente.get(
                "/geocodificar-pais",
                query_string={"nome": "País inexistente"},
            )
        self.assertEqual(resposta.status_code, 404)
        self.assertIn("não localizado", resposta.get_json()["erro"])

    def test_falha_do_servico_permite_tratamento_pelo_usuario(self):
        with patch("app.urlopen", side_effect=URLError("offline")):
            resposta = self.cliente.get(
                "/geocodificar-pais",
                query_string={"nome": "Portugal"},
            )

        self.assertEqual(resposta.status_code, 502)
        self.assertIn("coordenadas manualmente", resposta.get_json()["erro"])


if __name__ == "__main__":
    unittest.main()
