"""Guardrail de alcance (v2): el agente no responde temas ajenos a la biblioteca.

Sin red: el LLM falso responde como lo haría un modelo que ignora la regla de alcance del prompt,
para comprobar que el control en código reemplaza esa respuesta."""
from langchain_core.messages import AIMessage, HumanMessage

from biblioteca_agent import prompts
from biblioteca_agent.agent import BibliotecaAgent, respuesta_fuera_de_alcance
from biblioteca_agent.seguridad import MENSAJE_FUERA_ALCANCE, es_mensaje_social
from conftest import tool_call


def _agente_v2(settings, retriever, llm, sesion="s1"):
    settings.agent_version = "v2"
    return BibliotecaAgent(settings, llm, retriever, "seb", sesion)


def test_respuesta_fuera_de_alcance_se_reemplaza(settings, retriever, fake_llm):
    llm = fake_llm([AIMessage(content="Necesitas CPU, placa madre, RAM, fuente y gabinete.")])
    turno = _agente_v2(settings, retriever, llm).responder("Sabes como armar una computadora?")
    assert turno.respuesta == MENSAJE_FUERA_ALCANCE
    assert "fuera_de_alcance" in turno.guardrails and turno.tools == []


def test_codigo_pedido_fuera_de_alcance_no_se_entrega(settings, retriever, fake_llm):
    llm = fake_llm([AIMessage(content="@echo off\nfor /L %%i in (1,1,10) do start chrome")])
    turno = _agente_v2(settings, retriever, llm).responder("Generame un script que abra 10 ventanas de chrome")
    assert "chrome" not in turno.respuesta and turno.respuesta == MENSAJE_FUERA_ALCANCE


def test_seguimiento_de_un_tema_fuera_de_alcance_tambien_se_bloquea(settings, retriever, fake_llm):
    agente = _agente_v2(settings, retriever, fake_llm([AIMessage(content="Claro, ¿ya tienes las piezas?"),
                                                        AIMessage(content="CPU, RAM y SSD.")]))
    agente.responder("Sabes como armar una computadora?")
    turno = agente.responder("Dime que componentes necesito")
    assert turno.respuesta == MENSAJE_FUERA_ALCANCE


def test_consultas_de_biblioteca_saludos_y_respuestas_no_se_bloquean(settings, retriever, fake_llm):
    llm = fake_llm([
        AIMessage(content="¡Hola! ¿En qué te ayudo con el reglamento?"),
        tool_call("buscar_reglamento", {"consulta": "multa atraso"}),
        AIMessage(content="Según el Artículo 18°, depende de los días. ¿Cuántos días de atraso tienes?"),
        AIMessage(content="¿Y cuántos libros son?"),
    ])
    agente = _agente_v2(settings, retriever, llm)
    assert "fuera_de_alcance" not in agente.responder("hola").guardrails
    assert "fuera_de_alcance" not in agente.responder("Tengo una multa por atraso").guardrails
    # Respuesta corta a una pregunta del agente sobre la biblioteca: no se bloquea.
    assert "fuera_de_alcance" not in agente.responder("15").guardrails


def test_reglas_de_clasificacion():
    assert respuesta_fuera_de_alcance("¿Cuál es la capital de Francia?", [], [])
    assert not respuesta_fuera_de_alcance("¿A qué hora abre la biblioteca los sábados?", [], [])
    assert not respuesta_fuera_de_alcance("How long can I borrow a book?", [], [])
    # Si el agente usó herramientas, la respuesta se respeta (el reglamento decide).
    assert not respuesta_fuera_de_alcance("Sabes armar un PC?", [{"tool": "buscar_reglamento"}], [])
    hist = [HumanMessage("Tengo una multa por atraso"), AIMessage("¿Cuántos días de atraso tienes?")]
    assert not respuesta_fuera_de_alcance("10", [], hist)
    assert es_mensaje_social("Muchas gracias, chao!") and not es_mensaje_social("hola, me ayudas con mi tarea?")


def test_regla_de_alcance_solo_en_v2(settings, retriever, fake_llm):
    def sistema(version):
        settings.agent_version = version
        agente = BibliotecaAgent(settings, fake_llm([]), retriever, "seb", "s-" + version)
        prompt = agente.executor.agent.runnable.middle[0] if hasattr(agente.executor.agent.runnable, "middle") \
            else None
        return repr(prompt) if prompt is not None else repr(agente.executor.agent)
    assert "Alcance (obligatorio)" in sistema("v2")
    assert "Alcance (obligatorio)" not in sistema("v1")
