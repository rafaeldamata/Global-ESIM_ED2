# 🌍 GlobalSIM - Serviço Internacional de Internet por eSIM

Projeto prático desenvolvido para a disciplina de Estruturas de Dados II do curso de Bacharelado em Sistemas de Informação da UNEB - DCET/I.

O GlobalSIM é uma aplicação Web em Python/Flask para administrar países atendidos, clientes e eSIMs de uma rede internacional simulada, com o objetivo de aplicar na prática as estruturas de dados estudadas na disciplina.

**Professora:** Maria Inés Restovic

**Equipe:**
- Victor César do Rosário Calheiros
- Rafael Fernandes Da Mata

---

## 🚀 Como Executar o Projeto

1. Clone o repositório para a sua máquina:

   ```bash
   git clone https://github.com/VeectorVt/Global-ESIM_ED2.git
   cd Global-ESIM_ED2
   ```

2. Crie e ative um ambiente virtual. No Windows PowerShell:

   ```bash
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

   No Git Bash, ative com `source venv/Scripts/activate`.

3. Instale as dependências declaradas pelo projeto:
   ```bash
   python -m pip install -r requirements.txt
   ```

4. Execute o servidor da aplicação:

   ```bash
   python app.py
   ```

5. Acesse o sistema pelo navegador:

   `http://127.0.0.1:5001`

O arquivo `requirements.txt` contém Flask e pandas. Se o PowerShell bloquear a ativação do ambiente virtual, use o terminal Git Bash ou execute o Python pelo caminho `venv\Scripts\python.exe`.

## 🧪 Executar os testes

Com o ambiente virtual ativado, execute:

```bash
python -m unittest discover -s tests -v
```

---

## 🧠 Estruturas de Dados Implementadas

Na Etapa 1, o gerenciamento de Países Atendidos foi implementado com uma **Tabela Hash** construída do zero, mantendo a lógica da estrutura separada das rotas Web do Flask.

- **Mecanismo da Tabela Hash:** Foi criada a classe `TabelaHash`, onde a chave de espalhamento (hash) é a abreviação do país (código de duas letras). O cálculo de posição foi projetado de forma determinística, somando os valores ASCII dos caracteres para garantir a estabilidade do índice de memória durante as execuções. O tratamento de colisões é feito por meio de encadeamento direto (listas internas).

- **Persistência de Dados:** Os dados são persistidos em um arquivo `paises.json`. Durante a inicialização do Flask, o arquivo é lido e os registros são carregados em memória para a Tabela Hash. Todas as operações de busca, alteração e remoção manipulam exclusivamente a estrutura de dados em memória, refletindo o estado atualizado no arquivo JSON posteriormente, sem utilizar bibliotecas prontas como mecanismo principal de busca.

## 📦 Etapa 2 — Clientes e pacotes

O CPF é o identificador único do cliente e a chave da Árvore B, que guarda a posição do registro no DataFrame. A listagem apresenta 20 clientes por página; o botão **Editar** abre o formulário logo abaixo da linha selecionada. O catálogo de pacotes usado no cadastro e na consulta integrada segue os valores do enunciado:

| Código | Pacote | Franquia | Validade |
| --- | --- | ---: | ---: |
| 101 | Europa Basic | 5 GB | 15 dias |
| 102 | Europa Plus | 10 GB | 30 dias |
| 201 | América Basic | 5 GB | 15 dias |
| 202 | América Plus | 15 GB | 30 dias |
| 301 | Global | 20 GB | 30 dias |

---

## 🌐 Etapa 3 — Grafo e integração final

A rede é um grafo não direcionado, persistido em `arquivos/rede.json`. Os vértices identificam países por código e guardam coordenadas para o mapa; as arestas guardam latência simulada positiva em milissegundos. A classe `Grafo` em `estrutura/grafo.py` implementa BFS, DFS e Dijkstra sem delegar esses algoritmos a uma biblioteca externa.

A página `/rede` apresenta os vértices e as arestas no mapa Leaflet. Nela é possível cadastrar conexões entre países existentes na Tabela Hash, informar a latência simulada, executar BFS/DFS e calcular uma rota de menor latência com Dijkstra escolhendo origem e destino. Os percursos BFS e DFS destacam no mapa as arestas efetivamente usadas para descobrir os vértices e indicam o sentido com setas. Um dropdown opcional oferece controles **Anterior/Próximo** para avançar ou voltar por cada operação, mostrando a fila/pilha, os vértices visitados e o progresso. As novas conexões são persistidas pela aplicação em `rede.json`. Ao cadastrar um país novo, latitude e longitude são opcionais; informe ambas para que o marcador e as arestas dele apareçam no mapa. A consulta integrada usa `ultimo_pais` como origem, valida o destino na Tabela Hash, recupera o cliente pela Árvore B, apresenta o pacote e calcula a rota de menor latência. A rota aparece destacada no mapa da consulta.

No cadastro da página inicial, o botão **Localizar no globo** consulta as coordenadas do país pelo serviço Nominatim do OpenStreetMap. A busca só ocorre quando acionada pelo usuário; os resultados ficam em cache durante a execução, e latitude/longitude continuam editáveis caso o serviço esteja indisponível. O uso respeita o limite de uma requisição por segundo, não implementa autocomplete e exibe atribuição ao OpenStreetMap. O serviço padrão pode ser trocado por um endpoint compatível usando a variável de ambiente `GLOBALSIM_GEOCODER_URL`. A política do serviço público está em <https://operations.osmfoundation.org/policies/nominatim/>. Depois de salvar o país, ele entra como vértice no globo; para ter rotas, ainda é preciso cadastrar conexões na página `/rede`.

## ⭐ Diferencial da equipe: heurística antifraude com topologia

Na consulta, uma troca de país em menos de duas horas que exija atravessar duas ou mais conexões da rede é sinalizada como suspeita. O eSIM é bloqueado, e o incidente persistido registra horário, origem, destino, caminho, latência simulada e motivo. Horários ausentes, inválidos ou no futuro também bloqueiam o acesso para revisão, em vez de serem tratados como um acesso antigo.

Um responsável pode revisar o bloqueio em **Clientes e eSIMs**, informar uma justificativa e liberar o cliente; a decisão fica registrada no histórico. Esse fluxo é demonstrativo e não tem autenticação de operadores. A regra continua sendo uma heurística didática baseada na topologia, não uma estimativa de tempo de viagem ou prova de fraude: a latência simulada escolhe a rota, enquanto a quantidade de conexões e o intervalo desde o último acesso determinam o alerta. Os limites devem ser explicados na apresentação e o diferencial alinhado com a aprovação da professora.
