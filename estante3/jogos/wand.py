"""Compatibilidade com módulos e testes antigos: o suporte de trainers da Estante 3 agora usa o Impulse nativo."""
import sys

from . import impulse

sys.modules[__name__] = impulse
