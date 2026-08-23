import asyncio
import time
from typing import Dict, Any, List, Optional, Callable

from backend.config import config
from backend.core.memory import memory_store
from backend.core.safety import safety_guard
from backend.actions.input_controller import input_controller
from backend.actions.system_tools import system_tools
from backend.actions.web_tools import web_tools
from backend.vision.grounder import grounder
from backend.vision.screen_capture import screen_capturer
from backend.vision.visual_diff import calculate_screen_diff_percentage

class RecipeEngine:
    """
    Macro / Recipe Recording ('Learn Mode') Engine for OMEN.
    Allows recording repeated user/agent workflows into reusable named recipes,
    saved in SQLite and executable at $0 token cost with deterministic speed.
    """

    def __init__(self):
        self.is_recording = False
        self.current_recipe_name: Optional[str] = None
        self.current_recipe_desc: str = ""
        self.recorded_steps: List[Dict[str, Any]] = []
        self.broadcast_callback: Optional[Callable[[Dict[str, Any]], Any]] = None

    def set_broadcaster(self, cb: Callable[[Dict[str, Any]], Any]):
        self.broadcast_callback = cb

    async def _broadcast(self, event_type: str, data: Dict[str, Any]):
        if self.broadcast_callback:
            try:
                msg = {"event": event_type, "data": data, "timestamp": time.time()}
                res = self.broadcast_callback(msg)
                if asyncio.iscoroutine(res):
                    await res
            except Exception:
                pass

    def start_recording(self, name: str, description: str = "") -> Dict[str, Any]:
        """Starts a new recipe recording session."""
        self.is_recording = True
        self.current_recipe_name = name.strip()
        self.current_recipe_desc = description.strip() or f"Macro recipe for {name}"
        self.recorded_steps = []
        return {"status": "recording_started", "name": self.current_recipe_name, "description": self.current_recipe_desc}

    def record_step(self, action: str, params: Dict[str, Any], thought: str = "", target_label: str = ""):
        """Appends an executed step to the currently active recording."""
        if not self.is_recording:
            return
        step_idx = len(self.recorded_steps) + 1
        step_data = {
            "step": step_idx,
            "action": action,
            "params": params,
            "thought": thought,
            "target_label": target_label,
            "timestamp": time.time()
        }
        self.recorded_steps.append(step_data)

    def stop_recording(self) -> Dict[str, Any]:
        """Stops recording and persists the macro recipe into SQLite."""
        if not self.is_recording or not self.current_recipe_name:
            return {"status": "error", "message": "No active recording session."}

        name = self.current_recipe_name
        desc = self.current_recipe_desc
        steps = list(self.recorded_steps)

        memory_store.save_recipe(name=name, description=desc, steps=steps)

        self.is_recording = False
        self.current_recipe_name = None
        self.current_recipe_desc = ""
        self.recorded_steps = []

        return {
            "status": "saved",
            "name": name,
            "description": desc,
            "total_steps": len(steps)
        }

    def list_recipes(self) -> List[Dict[str, Any]]:
        """Returns all saved macro recipes."""
        return memory_store.list_recipes()

    def get_recipe(self, name: str) -> Optional[Dict[str, Any]]:
        """Gets recipe details and steps by name."""
        return memory_store.get_recipe(name)

    def delete_recipe(self, name: str) -> bool:
        """Deletes a saved recipe."""
        return memory_store.delete_recipe(name)

    def save_from_recent_task(self, name: str, description: str = "") -> Dict[str, Any]:
        """
        Automatically extracts the steps from the most recently completed task
        in episodic memory and saves them as a macro recipe.
        """
        tasks = memory_store.get_recent_tasks(limit=1)
        if not tasks:
            return {"status": "error", "message": "No recent task found in memory to save."}

        last_task = tasks[0]
        raw_steps = last_task.get("steps", [])
        if not raw_steps:
            return {"status": "error", "message": "The recent task contained no executable steps."}

        clean_steps = []
        for s in raw_steps:
            action = s.get("action")
            if action and action not in ["finish", "summarize", "wait"]:
                clean_steps.append({
                    "step": len(clean_steps) + 1,
                    "action": action,
                    "params": s.get("params", {}),
                    "thought": s.get("thought", ""),
                    "target_label": s.get("target_label", ""),
                    "timestamp": time.time()
                })

        if not clean_steps:
            return {"status": "error", "message": "No valid interactive action steps found to convert."}

        desc = description.strip() or f"Auto-learned recipe from goal: '{last_task.get('goal', '')}'"
        memory_store.save_recipe(name=name.strip(), description=desc, steps=clean_steps)

        return {
            "status": "saved",
            "name": name.strip(),
            "description": desc,
            "total_steps": len(clean_steps),
            "source_goal": last_task.get("goal")
        }

    async def play_recipe(self, name: str, dry_run: bool = False, speed_multiplier: float = 1.0) -> Dict[str, Any]:
        """
        Replays a saved recipe sequence deterministically with safety failsafes.
        """
        recipe = self.get_recipe(name)
        if not recipe:
            return {"status": "error", "message": f"Recipe '{name}' not found."}

        steps = recipe.get("steps", [])
        if not steps:
            return {"status": "error", "message": f"Recipe '{name}' has no recorded steps."}

        safety_guard.reset()
        await self._broadcast("recipe_started", {"name": name, "total_steps": len(steps), "dry_run": dry_run})

        executed_steps = []
        all_ok = True

        for i, st in enumerate(steps):
            if safety_guard.is_stopped:
                await self._broadcast("recipe_stopped", {"name": name, "reason": "Emergency stop triggered."})
                all_ok = False
                break

            action = st.get("action", "")
            params = st.get("params", {})
            thought = st.get("thought", "")
            label = st.get("target_label", "")

            await self._broadcast("recipe_step", {
                "step": i + 1,
                "total": len(steps),
                "action": action,
                "params": params,
                "thought": thought,
                "label": label
            })

            before_img = screen_capturer.capture_pil()
            action_res = None

            if action in ["click", "double_click", "right_click", "move_to"]:
                nx = params.get("x", 500)
                ny = params.get("y", 500)
                px, py = grounder.norm_to_pixel(nx, ny)
                if safety_guard.check_corner_failsafe(px, py):
                    all_ok = False
                    break

                if not dry_run:
                    if action == "click":
                        action_res = input_controller.click(px, py)
                    elif action == "double_click":
                        action_res = input_controller.double_click(px, py)
                    elif action == "right_click":
                        action_res = input_controller.right_click(px, py)
                    elif action == "move_to":
                        action_res = input_controller.move_to(px, py)
                else:
                    action_res = True

            elif action == "type":
                text = params.get("text", "")
                if not dry_run:
                    action_res = input_controller.type_text(text)
                    if params.get("press_enter", False):
                        input_controller.press_key("enter")
                else:
                    action_res = True

            elif action == "press_key":
                k = params.get("key", "enter")
                if not dry_run:
                    action_res = input_controller.press_key(k)
                else:
                    action_res = True

            elif action == "hotkey":
                keys = params.get("keys", [])
                if not dry_run:
                    action_res = input_controller.hotkey(*keys)
                else:
                    action_res = True

            elif action == "scroll":
                amt = params.get("amount", -200)
                nx = params.get("x")
                ny = params.get("y")
                px, py = grounder.norm_to_pixel(nx, ny) if (nx is not None and ny is not None) else (None, None)
                if not dry_run:
                    action_res = input_controller.scroll(amt, px, py)
                else:
                    action_res = True

            elif action == "drag":
                sx, sy = grounder.norm_to_pixel(params.get("start_x", 0), params.get("start_y", 0))
                ex, ey = grounder.norm_to_pixel(params.get("end_x", 0), params.get("end_y", 0))
                if not dry_run:
                    action_res = input_controller.drag(sx, sy, ex, ey)
                else:
                    action_res = True

            elif action == "launch_app":
                app_name = params.get("app_name", "")
                if not dry_run:
                    action_res = system_tools.launch_app(app_name)
                else:
                    action_res = {"status": "dry_run", "app": app_name}
                await asyncio.sleep(1.0 * speed_multiplier)

            elif action == "run_command":
                cmd = params.get("command", "")
                if not dry_run:
                    action_res = system_tools.run_powershell(cmd)
                else:
                    action_res = {"status": "dry_run", "command": cmd}

            elif action == "open_url":
                url = params.get("url", "")
                if not dry_run:
                    action_res = web_tools.open_url_in_browser(url)
                else:
                    action_res = {"status": "dry_run", "url": url}
                await asyncio.sleep(1.0 * speed_multiplier)

            elif action == "wait":
                secs = float(params.get("seconds", 1.0)) * speed_multiplier
                await asyncio.sleep(secs)
                action_res = True

            # Delay between steps
            await asyncio.sleep(config.ACTION_DELAY * speed_multiplier)

            after_img = screen_capturer.capture_pil()
            diff = calculate_screen_diff_percentage(before_img, after_img)

            executed_steps.append({
                "step": i + 1,
                "action": action,
                "params": params,
                "result": action_res,
                "screen_diff": diff
            })

        summary = f"Replayed recipe '{name}' ({len(executed_steps)}/{len(steps)} steps)."
        await self._broadcast("recipe_completed", {
            "name": name,
            "status": "completed" if all_ok else "stopped",
            "summary": summary,
            "steps_executed": len(executed_steps)
        })

        return {
            "status": "completed" if all_ok else "stopped",
            "name": name,
            "summary": summary,
            "steps": executed_steps
        }

recipe_engine = RecipeEngine()
