# Gestão assistencia

Sistema web para organizar as ordens de serviço de uma assistência técnica. Esta primeira versão cobre o atendimento desde a entrada do equipamento até a conclusão do reparo.

## O problema que o projeto resolve

Em oficinas pequenas, informações do cliente, defeito, orçamento e prazo costumam ficar espalhadas em conversas e planilhas. O OficinaFlow centraliza esses dados em uma ordem e guarda o histórico das mudanças de status.

## Tecnologias

- **Python 3.10+ e FastAPI:** API e regras de transição das ordens.
- **SQLite e SQL:** armazenamento relacional local, com chaves estrangeiras, restrições e índices.
- **HTML, CSS e JavaScript:** painel responsivo servido pelo mesmo backend.

Escolhi SQLite para que a primeira versão funcione sem instalar um servidor de banco de dados. O módulo padrão `sqlite3` do Python faz a conexão; em uma etapa posterior, o projeto pode migrar para PostgreSQL. FastAPI serve os arquivos estáticos e gera documentação interativa para a API. Veja a [documentação de arquivos estáticos](https://fastapi.tiangolo.com/tutorial/static-files/) e de [bancos relacionais](https://fastapi.tiangolo.com/tutorial/sql-databases/).

## O que já funciona

- Painel com quantidade de ordens abertas, orçamentos aguardando aprovação, serviços em reparo e prazos vencidos.
- Busca por código da ordem, cliente, telefone, equipamento e defeito relatado.
- Filtro por status.
- Cadastro de cliente, equipamento, problema e prazo combinado.
- Reutilização do cadastro de cliente quando o telefone já existe.
- Avanço controlado do fluxo: recebida → em orçamento → aguardando aprovação → em reparo → concluída.
- Registro do valor do orçamento e histórico de cada mudança de status.
- Dados de demonstração fictícios criados automaticamente no primeiro início.

O botão **Aprovar e iniciar** representa a confirmação da aprovação do cliente pela equipe. Uma próxima melhoria pode trocar essa confirmação interna por um link seguro enviado ao cliente.

## Rodar no Windows

Instale Python 3.10 ou superior e, no terminal, entre nesta pasta. Depois execute:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Abra `http://127.0.0.1:8000` no navegador. A documentação interativa da API fica em `http://127.0.0.1:8000/docs`.

Se o PowerShell bloquear a ativação do ambiente virtual, use o executável diretamente:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

O banco é criado em `data/oficina_flow.db` e não é enviado ao Git. Apague esse arquivo para recriar o banco e os dados de demonstração.

## Rotas principais

| Método | Rota | Uso |
|---|---|---|
| `GET` | `/api/health` | Verificar se a API está ativa. |
| `GET` | `/api/dashboard` | Consultar os indicadores do painel. |
| `GET` | `/api/orders` | Listar ordens; aceita `q` e `status` como filtros. |
| `GET` | `/api/orders/{id}` | Consultar uma ordem e seu histórico. |
| `POST` | `/api/orders` | Abrir uma ordem de serviço. |
| `PATCH` | `/api/orders/{id}/status` | Avançar uma ordem respeitando as regras do fluxo. |

## Estrutura

```text
app/
  database.py   conexão, tabelas e dados de demonstração
  main.py       rotas, validações de fluxo e servidor FastAPI
  schemas.py    validação dos dados recebidos pela API
frontend/
  index.html    estrutura do painel e formulário
  styles.css    estilos responsivos
  app.js        interação com a API
data/           banco SQLite local (gerado ao iniciar)
```

## Próximas etapas

1. Permitir cancelar uma ordem e consultar seu histórico na interface.
2. Separar permissões para atendente e técnico.
3. Criar cadastro e movimentação de peças.
4. Adicionar testes automatizados para regras de negócio e endpoints.
5. Migrar para PostgreSQL e preparar o deploy.
