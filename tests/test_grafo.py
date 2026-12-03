import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import persistencia

_dados_temporarios = tempfile.TemporaryDirectory()
persistencia.CAMINHO_REDE_JSON = Path(_dados_temporarios.name) / "rede.json"

import app as aplicacao
from estrutura.grafo import Grafo


class TestPercursosGrafo(unittest.TestCase):
    def setUp(self):
        vertices = [
            {"codigo": codigo, "pais": codigo, "latitude": indice, "longitude": indice}
            for indice, codigo in enumerate(("A", "B", "C", "D"))
        ]
        arestas = [
            {"origem": "A", "destino": "B", "latencia_ms": 1},
            {"origem": "A", "destino": "C", "latencia_ms": 1},
            {"origem": "B", "destino": "C", "latencia_ms": 1},
        ]
        self.grafo = Grafo(vertices, arestas)

    def test_bfs_retorna_as_arestas_de_descoberta_na_direcao_correta(self):
        ordem, arestas, passos = self.grafo.bfs_com_passos("A")

        self.assertEqual(ordem, ["A", "B", "C"])
        self.assertEqual(
            arestas,
            [
                {"origem": "A", "destino": "B"},
                {"origem": "A", "destino": "C"},
            ],
        )
        self.assertEqual(self.grafo.bfs("A"), ordem)
        enfileiramento_b = next(passo for passo in passos if "Descobre B" in passo["acao"])
        self.assertEqual(enfileiramento_b["estrutura"], ["B"])
        self.assertEqual(enfileiramento_b["visitados"], ["A", "B"])
        enfileiramento_c = next(passo for passo in passos if "Descobre C" in passo["acao"])
        self.assertEqual(enfileiramento_c["estrutura"], ["B", "C"])
        self.assertEqual(enfileiramento_c["visitados"], ["A", "B", "C"])

    def test_dfs_retorna_as_arestas_de_descoberta_na_direcao_correta(self):
        ordem, arestas, passos = self.grafo.dfs_com_passos("A")

        self.assertEqual(ordem, ["A", "B", "C"])
        self.assertEqual(
            arestas,
            [
                {"origem": "A", "destino": "B"},
                {"origem": "B", "destino": "C"},
            ],
        )
        self.assertEqual(self.grafo.dfs("A"), ordem)
        empilhamento_b = next(passo for passo in passos if "Empilha B" in passo["acao"])
        self.assertEqual(empilhamento_b["estrutura"], ["C", "B"])
        self.assertEqual(empilhamento_b["visitados"], ["A"])

    def test_origem_inexistente_retorna_percurso_e_arestas_vazios(self):
        self.assertEqual(self.grafo.bfs_com_arestas("Z"), ([], []))
        self.assertEqual(self.grafo.dfs_com_arestas("Z"), ([], []))
        self.assertEqual(self.grafo.bfs_com_passos("Z"), ([], [], []))
        self.assertEqual(self.grafo.dfs_com_passos("Z"), ([], [], []))

    def test_template_recebe_as_arestas_reais_do_percurso(self):
        with patch.object(aplicacao, "grafo_rede", self.grafo):
            resposta = aplicacao.app.test_client().get(
                "/rede",
                query_string={"algoritmo": "dfs", "origem_percurso": "A"},
            )

        self.assertEqual(resposta.status_code, 200)
        pagina = resposta.get_data(as_text=True)
        self.assertIn('const algoritmo = "dfs";', pagina)
        self.assertIn("Ver passo a passo da pilha (DFS)", pagina)
        self.assertIn("Pilha · topo à direita", pagina)
        self.assertIn('id="passo-anterior"', pagina)
        self.assertIn('id="passo-proximo"', pagina)
        self.assertIn("const passosPercurso =", pagina)
        self.assertIn("Empilha B, vizinho de A.", pagina)
        correspondencia = re.search(r"const arestasMapa = (.*);", pagina)
        self.assertIsNotNone(correspondencia)
        self.assertEqual(
            json.loads(correspondencia.group(1)),
            [
                {"origem": "A", "destino": "B"},
                {"origem": "B", "destino": "C"},
            ],
        )


if __name__ == "__main__":
    unittest.main()
