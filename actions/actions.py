# Importa o conector oficial do MySQL para Python
import mysql.connector

# Importa tipos para anotação de tipo (type hints), melhorando legibilidade e validação
from typing import Any, Text, Dict, List

# Importa as classes base do Rasa SDK para criação de ações customizadas
from rasa_sdk import Action, Tracker

# Importa o dispatcher, responsável por enviar mensagens de volta ao usuário
from rasa_sdk.executor import CollectingDispatcher


# -------------------------------------------------------
# Função auxiliar para criar a conexão com o banco de dados
# -------------------------------------------------------
def get_db_connection():
    return mysql.connector.connect(
        host="localhost",       # Endereço do servidor MySQL (máquina local)
        user="root",            # Usuário do banco de dados
        password="123456",        # Senha do usuário
        database="medicamentos" # Nome do banco de dados a ser usado
    )


# -------------------------------------------------------
# Ação 1: Consultar um medicamento pelo nome
# -------------------------------------------------------
class ActionConsultarMedicamento(Action):

    # Retorna o nome interno da ação, usado para identificá-la no Rasa
    def name(self) -> Text:
        return "action_consultar_medicamento"

    # Método executado quando a ação é acionada pelo Rasa
    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        # Obtém o valor do slot "medicamento" preenchido durante a conversa
        med_nome = tracker.get_slot("medicamento")

        # Se o slot estiver vazio, pede ao usuário que informe o nome
        if not med_nome:
            dispatcher.utter_message(text="Por favor, digite o nome do remédio.")
            return []  # Encerra a ação sem continuar

        # Abre a conexão com o banco de dados
        conn = get_db_connection()

        # Cria um cursor que retorna os resultados como dicionários (chave = nome da coluna)
        cursor = conn.cursor(dictionary=True)

        # Query SQL com JOIN para buscar medicamento e seu fabricante
        # LIKE %s permite busca parcial pelo nome (ex: "dipir" encontra "dipirona")
        query = """
            SELECT m.nome, f.nome_fantasia, m.data_validade 
            FROM medicamento m 
            JOIN fabricante f ON m.codigo_fabricante = f.codigo 
            WHERE m.nome LIKE %s
        """

        # Executa a query passando o nome com curingas (%) para busca parcial
        cursor.execute(query, (f"%{med_nome}%",))

        # Recupera apenas o primeiro resultado encontrado
        resultado = cursor.fetchone()

        # Se encontrou algum resultado, formata e envia a mensagem ao usuário
        if resultado:
            dispatcher.utter_message(
                text=f"💊 Medicamento: {resultado['nome']}\n"
                     f"🏭 Fabricante: {resultado['nome_fantasia']}\n"
                     f"📅 Validade: {resultado['data_validade']}"
            )
        else:
            # Se não encontrou, informa que o medicamento não está no estoque
            dispatcher.utter_message(text=f"Desculpe, não encontrei o medicamento '{med_nome}' em estoque.")

        # Fecha a conexão com o banco para liberar recursos
        conn.close()

        # Retorna lista vazia (sem eventos Rasa adicionais a disparar)
        return []


# -------------------------------------------------------
# Ação 2: Listar os fabricantes cadastrados no sistema
# -------------------------------------------------------
class ActionListarFabricantes(Action):

    # Retorna o nome interno da ação
    def name(self) -> Text:
        return "action_listar_fabricantes"

    # Método executado quando a ação é acionada
    def run(self, dispatcher, tracker, domain):

        # Abre a conexão com o banco de dados
        conn = get_db_connection()

        # Cria um cursor padrão (retorna tuplas, não dicionários)
        cursor = conn.cursor()

        # Busca os nomes fantasia dos 5 primeiros fabricantes cadastrados
        cursor.execute("SELECT nome_fantasia FROM fabricante LIMIT 5")

        # Recupera todos os resultados da query
        fabricantes = cursor.fetchall()

        # Monta uma string formatada com marcadores (•) para cada fabricante
        # f[0] acessa o primeiro (e único) campo de cada tupla retornada
        lista = "\n".join([f"• {f[0]}" for f in fabricantes])

        # Envia a lista formatada ao usuário
        dispatcher.utter_message(text=f"Trabalhamos com os fabricantes:\n{lista}")

        # Fecha a conexão com o banco
        conn.close()

        # Retorna lista vazia (sem eventos adicionais)
        return []

# -------------------------------------------------------
# Ação 3: Verificar se um medicamento está vencido
# -------------------------------------------------------
class ActionVerificarValidade(Action):
    def name(self) -> Text:
        return "action_verificar_validade"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        med_nome = tracker.get_slot("medicamento")

        if not med_nome:
            dispatcher.utter_message(text="Qual medicamento você deseja verificar a validade?")
            return []

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Query que compara a data_validade com a data atual (CURDATE)
        query = """
            SELECT nome, data_validade, 
            IF(data_validade < CURDATE(), 'Vencido', 'No prazo') as status 
            FROM medicamento 
            WHERE nome LIKE %s
        """
        cursor.execute(query, (f"%{med_nome}%",))
        resultado = cursor.fetchone()

        if resultado:
            status_icon = "⚠️" if resultado['status'] == 'Vencido' else "✅"
            dispatcher.utter_message(
                text=f"{status_icon} O medicamento {resultado['nome']} está {resultado['status']}.\n"
                     f"Data de validade: {resultado['data_validade']}"
            )
        else:
            dispatcher.utter_message(text="Medicamento não encontrado.")

        conn.close()
        return []

# -------------------------------------------------------
# Ação 4: Consultar histórico de compras pelo CPF
# -------------------------------------------------------
class ActionConsultarComprasCliente(Action):
    def name(self) -> Text:
        return "action_consultar_compras"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        cpf = tracker.get_slot("cpf") # Você precisará criar esse slot no domain.yml

        if not cpf:
            dispatcher.utter_message(text="Por favor, me informe o seu CPF para eu consultar suas compras.")
            return []

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Query com JOIN entre Venda e Medicamento para ver o que o cliente comprou
        query = """
            SELECT v.data_venda, m.nome, v.quantidade 
            FROM venda v
            JOIN medicamento m ON v.codigo_medicamento = m.codigo
            WHERE v.cpf_cliente = %s
            ORDER BY v.data_venda DESC
        """
        cursor.execute(query, (cpf,))
        resultados = cursor.fetchall()

        if resultados:
            msg = "🛍️ Suas últimas compras:\n"
            for item in resultados:
                msg += f"- {item['data_venda']}: {item['nome']} ({item['quantidade']} unidades)\n"
            dispatcher.utter_message(text=msg)
        else:
            dispatcher.utter_message(text="Não encontrei compras registradas para este CPF.")

        conn.close()
        return []