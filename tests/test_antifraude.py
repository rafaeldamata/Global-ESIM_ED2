import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd
import persistencia

_dados_temporarios = tempfile.TemporaryDirectory()
persistencia.CAMINHO_REDE_JSON = Path(_dados_temporarios.name) / "rede.json"

import app as aplicacao
from estrutura.arvore_b import ArvoreB
from estrutura.gerador_clientes import PACOTES


class TestAntifraude(unittest.TestCase):
    def setUp(self):
        self.cpf = "12345678901"
        instante = aplicacao.datetime.now(aplicacao.timezone.utc)
        registro = {
            "cpf": self.cpf,
            "posicao": 0,
            "nome": "Cliente Teste",
            "email": "cliente@example.com",
            "esim": "GSIM-TESTE",
            "pacote": 301,
            "status": "ativo",
            "ultimo_pais": "BR",
            "ultimo_acesso": instante.isoformat(),
        }
        segundo_registro = {
            **registro,
            "cpf": "10987654321",
            "posicao": 1,
            "email": "outro@example.com",
        }
        self.clientes = pd.DataFrame([registro, segundo_registro])
        self.arvore = ArvoreB()
        self.arvore.inserir(self.cpf, 0)
        self.arvore.inserir(segundo_registro["cpf"], 1)

        self.grafo = Mock()
        self.grafo.dijkstra.return_value = {
            "caminho": ["BR", "IT", "JP"],
            "latencia_ms": 100.0,
        }
        self.grafo.serializar.return_value = {"vertices": [], "arestas": []}
        self.tabela_paises = Mock()
        self.tabela_paises.buscar.return_value = {
            "codigo": "JP",
            "pais": "Japão",
            "regiao": "Ásia-Pacífico",
            "operadora": "Operadora teste",
            "tecnologia": "5G",
        }
        self.salvar = Mock()

        for nome, valor in (
            ("df_clientes", self.clientes),
            ("arvore_clientes", self.arvore),
            ("grafo_rede", self.grafo),
            ("tabela_paises", self.tabela_paises),
            ("salvar_clientes", self.salvar),
        ):
            substituicao = patch.object(aplicacao, nome, valor)
            substituicao.start()
            self.addCleanup(substituicao.stop)

        self.cliente_web = aplicacao.app.test_client()

    def consultar(self):
        return self.cliente_web.post(
            "/consulta-integrada",
            data={"cpf": self.cpf, "destino": "JP"},
        )

    def test_catalogo_de_pacotes_corresponde_ao_enunciado(self):
        self.assertEqual(
            PACOTES,
            {
                101: {"nome": "Europa Basic", "franquia_gb": 5, "validade_dias": 15},
                102: {"nome": "Europa Plus", "franquia_gb": 10, "validade_dias": 30},
                201: {"nome": "América Basic", "franquia_gb": 5, "validade_dias": 15},
                202: {"nome": "América Plus", "franquia_gb": 15, "validade_dias": 30},
                301: {"nome": "Global", "franquia_gb": 20, "validade_dias": 30},
            },
        )

    def test_transicao_recente_com_dois_saltos_bloqueia_e_registra_incidente(self):
        resposta = self.consultar()

        self.assertEqual(resposta.status_code, 200)
        self.assertIn("Motivo do alerta", resposta.get_data(as_text=True))
        self.assertEqual(self.clientes.at[0, "status"], "bloqueado_suspeita")
        self.assertEqual(self.clientes.at[0, "ultimo_pais"], "BR")
        incidente = self.clientes.at[0, "incidentes_antifraude"][-1]
        self.assertEqual(incidente["status"], "pendente")
        self.assertEqual(incidente["caminho"], ["BR", "IT", "JP"])
        self.assertIn("conexões", incidente["motivo"])
        json.dumps(self.clientes.to_dict(orient="records"), allow_nan=False)
        self.salvar.assert_called_once()

    def test_horario_no_futuro_bloqueia_para_revisao(self):
        instante_futuro = aplicacao.datetime.now(aplicacao.timezone.utc) + aplicacao.timedelta(minutes=5)
        self.clientes.at[0, "ultimo_acesso"] = instante_futuro.isoformat()

        self.consultar()

        self.assertEqual(self.clientes.at[0, "status"], "bloqueado_suspeita")
        incidente = self.clientes.at[0, "incidentes_antifraude"][-1]
        self.assertIn("futuro", incidente["motivo"])

    def test_horario_invalido_bloqueia_em_vez_de_aprovar_com_fallback(self):
        self.clientes.at[0, "ultimo_acesso"] = "data-invalida"

        self.consultar()

        self.assertEqual(self.clientes.at[0, "status"], "bloqueado_suspeita")
        incidente = self.clientes.at[0, "incidentes_antifraude"][-1]
        self.assertIn("inválido", incidente["motivo"])
        self.assertIsNone(incidente["intervalo_segundos"])

    def test_acesso_antigo_aprova_e_atualiza_localizacao(self):
        instante_antigo = aplicacao.datetime.now(aplicacao.timezone.utc) - aplicacao.timedelta(hours=3)
        self.clientes.at[0, "ultimo_acesso"] = instante_antigo.isoformat()

        resposta = self.consultar()

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(self.clientes.at[0, "status"], "ativo")
        self.assertEqual(self.clientes.at[0, "ultimo_pais"], "JP")
        self.assertGreater(self.clientes.at[0, "ultimo_acesso"], instante_antigo.isoformat())
        self.salvar.assert_called_once()

    def test_revisao_com_responsavel_e_justificativa_libera_e_preserva_historico(self):
        self.consultar()
        pagina = self.cliente_web.get("/clientes")
        self.assertEqual(pagina.status_code, 200)
        self.assertIn("Registrar revisão e liberar", pagina.get_data(as_text=True))

        resposta = self.cliente_web.post(
            "/clientes/revisar-antifraude",
            data={
                "cpf": self.cpf,
                "responsavel": "Equipe de suporte",
                "observacao": "Acesso confirmado com o titular.",
            },
        )

        self.assertEqual(resposta.status_code, 302)
        self.assertEqual(self.clientes.at[0, "status"], "ativo")
        self.assertEqual(self.clientes.at[0, "ultimo_pais"], "JP")
        incidente = self.clientes.at[0, "incidentes_antifraude"][-1]
        self.assertEqual(incidente["status"], "liberado_apos_revisao")
        self.assertEqual(incidente["responsavel_revisao"], "Equipe de suporte")
        self.assertEqual(incidente["observacao_revisao"], "Acesso confirmado com o titular.")
        self.assertEqual(self.salvar.call_count, 2)

    def test_historico_antifraude_persiste_e_recarrega_do_json(self):
        self.consultar()
        with tempfile.TemporaryDirectory() as diretorio:
            caminho = Path(diretorio) / "clientes.json"
            with patch.object(persistencia, "CAMINHO_CLIENTES_JSON", caminho):
                persistencia.salvar_clientes(self.clientes)
                recarregados = persistencia.carregar_clientes()

        historico = recarregados.at[0, "incidentes_antifraude"]
        self.assertIsInstance(historico, list)
        self.assertEqual(historico[-1]["status"], "pendente")


if __name__ == "__main__":
    unittest.main()
