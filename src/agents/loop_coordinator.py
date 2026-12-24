import logging
import time
from typing import Dict, Optional

logger = logging.getLogger(__name__)

class LoopCoordinator:
    """
    Advisory coordinator that existing watchdogs and schedulers consult before acting.
    Keeps a cooldown per agent and kind of intervention to prevent
    overlapping recovery mechanisms and thrashing.
    """
    def __init__(self):
        # Maps "agent_id:intervention_type" to a cooldown expiration timestamp
        self._cooldowns: Dict[str, float] = {}
        
        # Default cooldown periods in seconds
        self._default_cooldowns = {
            "emergency_override": 60.0,
            "pm_wake_worker": 30.0,
            "stuck_loop_nudge": 45.0,
            "pm_manage_check": 15.0
        }

    def record_intervention(self, agent_id: str, intervention_type: str, custom_cooldown: Optional[float] = None):
        """Records an intervention and sets a cooldown."""
        key = f"{agent_id}:{intervention_type}"
        now = time.time()
        
        cooldown = custom_cooldown if custom_cooldown is not None else self._default_cooldowns.get(intervention_type, 30.0)
        self._cooldowns[key] = now + cooldown
        
        logger.debug(f"LoopCoordinator: Recorded '{intervention_type}' for agent '{agent_id}'. Cooldown set for {cooldown}s.")

    def should_intervene(self, agent_id: str, intervention_type: str) -> bool:
        """
        Consults the coordinator to determine if an intervention is allowed based on cooldowns.
        """
        key = f"{agent_id}:{intervention_type}"
        now = time.time()
        
        if key in self._cooldowns and now < self._cooldowns[key]:
            remaining = self._cooldowns[key] - now
            logger.debug(f"LoopCoordinator: Blocking '{intervention_type}' for agent '{agent_id}'. Cooldown active for {remaining:.1f}s.")
            return False
            
        return True

    def remaining_cooldown(self, agent_id: str, intervention_type: str) -> float:
        """Round 4l: seconds until this intervention is allowed again for the agent (0.0 if it is allowed now)."""
        expires = self._cooldowns.get(f"{agent_id}:{intervention_type}")
        return max(0.0, expires - time.time()) if expires else 0.0
