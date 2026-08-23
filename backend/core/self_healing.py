import time
from typing import Dict, Any, List, Optional, Tuple

from backend.actions.window_manager import window_manager
from backend.actions.input_controller import input_controller
from backend.vision.screen_capture import screen_capturer

class SelfHealingEngine:
    """
    Autonomous Auto-Recovery & Self-Healing Loop for OMEN.
    Detects failed actions, unresponsive UI states, 0% screen diff loops,
    and automatically executes recovery strategies to keep agent progress unblocked.
    """

    def __init__(self, max_consecutive_stuck: int = 2):
        self.max_consecutive_stuck = max_consecutive_stuck
        self.consecutive_stuck_count = 0
        self.last_action_type: Optional[str] = None
        self.last_action_params: Dict[str, Any] = {}
        self.last_action_diff: float = 0.0
        self.recovery_history: List[Dict[str, Any]] = []

    def reset(self):
        """Resets recovery counters for a new task."""
        self.consecutive_stuck_count = 0
        self.last_action_type = None
        self.last_action_params = {}
        self.last_action_diff = 0.0
        self.recovery_history = []

    def assess_step(
        self,
        action: str,
        params: Dict[str, Any],
        action_success: bool,
        screen_diff_pct: float,
        target_app: str = ""
    ) -> Tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
        """
        Assesses the outcome of an executed step.
        Returns:
            (is_stuck, diagnostic_message, recovery_hint_dict)
        """
        self.last_action_type = action
        self.last_action_params = params
        self.last_action_diff = screen_diff_pct

        is_interactive = action in ["click", "double_click", "right_click", "type", "press_key", "hotkey", "launch_app"]

        # Check if an interactive action produced no visual or OS change
        if is_interactive and (not action_success or screen_diff_pct < 0.1):
            self.consecutive_stuck_count += 1
        else:
            self.consecutive_stuck_count = max(0, self.consecutive_stuck_count - 1)

        if self.consecutive_stuck_count >= self.max_consecutive_stuck:
            diagnostic, recovery_hint = self._generate_recovery_strategy(action, params, target_app)
            return True, diagnostic, recovery_hint

        return False, None, None

    def _generate_recovery_strategy(
        self,
        action: str,
        params: Dict[str, Any],
        target_app: str = ""
    ) -> Tuple[str, Dict[str, Any]]:
        """Determines best auto-recovery intervention based on failed action."""
        if action in ["click", "double_click"]:
            diagnostic = f"Click at {params.get('x')}, {params.get('y')} produced 0% screen change. Element may need focus or coordinate adjustment."
            hint = {
                "strategy": "focus_and_jitter",
                "recommendation": "Bring target application to foreground first or adjust click position.",
                "retry_action": "focus_window",
                "jitter_offset": 6
            }
        elif action == "type":
            diagnostic = f"Typing produced 0% screen change. Input field might not be focused."
            hint = {
                "strategy": "click_before_type",
                "recommendation": "Click directly inside the text input box before typing.",
                "retry_action": "click_target"
            }
        elif action == "launch_app":
            app = params.get("app_name", "")
            diagnostic = f"App launch '{app}' did not bring up a new window."
            hint = {
                "strategy": "shell_fallback",
                "recommendation": f"Use PowerShell Start-Process or direct execution for '{app}'.",
                "retry_action": "run_shell"
            }
        else:
            diagnostic = f"Action '{action}' produced no visible state change."
            hint = {
                "strategy": "dismiss_modals",
                "recommendation": "Press ESC to dismiss possible blocking overlays or check open windows.",
                "retry_action": "press_key_esc"
            }

        self.recovery_history.append({
            "timestamp": time.time(),
            "action": action,
            "stuck_count": self.consecutive_stuck_count,
            "diagnostic": diagnostic,
            "hint": hint
        })

        return diagnostic, hint

    def execute_auto_recovery(self, hint: Dict[str, Any], target_app: str = "") -> Dict[str, Any]:
        """
        Actively executes an autonomous physical healing action on the OS
        to unblock the user interface.
        """
        strat = hint.get("strategy")
        if strat == "focus_and_jitter" and target_app:
            focused = window_manager.focus_window_by_title(target_app)
            return {"action": "window_refocused", "success": focused, "app": target_app}
        elif strat == "dismiss_modals":
            input_controller.press_key("esc")
            return {"action": "esc_key_pressed", "success": True}
        return {"action": "hint_logged", "success": True}

    def format_self_healing_prompt_feedback(self) -> str:
        """Formats self-healing context to inject into the LLM's next prompt."""
        if self.consecutive_stuck_count == 0 or not self.recovery_history:
            return ""

        last = self.recovery_history[-1]
        diag = last.get("diagnostic", "")
        rec = last.get("hint", {}).get("recommendation", "")

        return (
            f"\n\n[AUTO-RECOVERY & SELF-HEALING ACTIVE]:\n"
            f"- Issue Detected: {diag}\n"
            f"- Corrective Action: {rec}\n"
            f"- Do NOT repeat the exact same failed action. Re-verify the window focus and try an alternate strategy."
        )

self_healing_engine = SelfHealingEngine()
