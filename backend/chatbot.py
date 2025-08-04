# chatbot.py

# Esta función simula una respuesta del bot
def respuesta(mensaje_usuario):
    """
    Recibe el mensaje del usuario y devuelve una respuesta.
    Por ahora, es una respuesta fija para pruebas.
    """
    if "hola" in mensaje_usuario.lower():
        return "¡Hola! ¿En qué puedo ayudarte con matemáticas?"
    #.lower() convierte cadena de texto a minuscula
    elif "integral" in mensaje_usuario.lower():
        return "¿Quieres ayuda resolviendo una integral? Puedo darte pasos o explicaciones."
    else:
        return "Lo siento, todavía estoy aprendiendo. Pronto podré ayudarte mejor 😊"
