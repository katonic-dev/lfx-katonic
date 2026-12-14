"""lfx-katonic: Katonic AI agents for Langflow.

Langflow's loader finds ``extension.json`` next to this file and registers
``KatonicAgentComponent`` as ``ext:katonic:KatonicAgentComponent@official``.
"""

from lfx_katonic.components.katonic.katonic_agent import KatonicAgentComponent

__all__ = ["KatonicAgentComponent"]
