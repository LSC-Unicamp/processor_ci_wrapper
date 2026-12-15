import os
from functools import lru_cache
from core.bus_defines import PROTOCOLS

@lru_cache(maxsize=4)
def _ollama_client(host: str):
    from ollama import Client
    return Client(host=host)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CURRENT_DIR = os.getcwd()
BUILD_DIR = os.path.join(CURRENT_DIR, 'build')
TEMPLATES_DIR: str = os.path.normpath(
    os.path.join(BASE_DIR, '..', 'templates')
)
INTERNAL_DIR = os.path.normpath(os.path.join(BASE_DIR, '..', 'internal'))


def send_prompt(prompt: str, model: str) -> tuple[bool, str]:
    """
    Sends a prompt to the specified server and receives the model's response.

    Args:
        prompt (str): The prompt to be sent to the model.
        model (str): The explicitly selected compatibility model.

    Returns:
        tuple: A tuple containing a boolean value (indicating success)
               and the model's response as a string.
    """
    host = os.environ.get('OLLAMA_HOST') or os.environ.get('SERVER_URL')
    if not host or not host.strip():
        raise ValueError('Ollama compatibility requires OLLAMA_HOST or SERVER_URL')
    if not isinstance(model, str) or not model.strip():
        raise ValueError('Ollama compatibility requires an explicit model')
    response = _ollama_client(host).generate(prompt=prompt, model=model)

    # print("Full response:", response)  # Debug: show the full response

    if not response or 'response' not in response:
        return 0, ''

    return 1, response['response']
