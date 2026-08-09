"""
swarm.py — Multi-Agent Autonomous Swarm System for KANIX AI Base

Coordinates specialized AI agents working together to solve multi-step complex goals:
1. PlannerAgent (Task planning & decomposition)
2. SearchAgent (Web & information discovery)
3. CoderAgent (Software synthesis & debugging)
4. VerifierAgent (Validation & result summarization)
"""

import time
from typing import Dict, Any, List, Optional
from core.smart_router import route_llm_query

class AgentSwarm:
    def __init__(self, goal: str):
        self.goal = goal
        self.steps: List[str] = []
        self.results: Dict[str, Any] = {}

    def run(self) -> Dict[str, Any]:
        """Executes the autonomous multi-agent swarm workflow."""
        print(f"[AgentSwarm] 🚀 Starting Swarm Execution for Goal: '{self.goal}'")

        # Step 1: Planner Agent
        plan = self._planner_agent()
        self.results["plan"] = plan

        # Step 2: Search Agent (if research required)
        if "search" in plan.lower() or "research" in self.goal.lower():
            research_info = self._search_agent()
            self.results["research"] = research_info

        # Step 3: Coder Agent (if programming required)
        if "code" in plan.lower() or "program" in self.goal.lower() or "build" in self.goal.lower():
            code_result = self._coder_agent()
            self.results["code"] = code_result

        # Step 4: Verifier Agent
        final_summary = self._verifier_agent()
        self.results["summary"] = final_summary

        return self.results

    def _planner_agent(self) -> str:
        sys_prompt = "You are PlannerAgent. Decompose the user goal into 3 clear action steps."
        res = route_llm_query(f"Create execution plan for goal: {self.goal}", system_prompt=sys_prompt)
        print(f"[Swarm - Planner] 📋 Plan generated")
        return res.get("text", "")

    def _search_agent(self) -> str:
        from actions.web_search import web_search
        try:
            r = web_search({"query": self.goal})
            print("[Swarm - Search] 🔍 Research complete")
            return r
        except Exception as e:
            return f"Search error: {e}"

    def _coder_agent(self) -> str:
        sys_prompt = "You are CoderAgent. Write clean, complete Python code to solve the goal."
        res = route_llm_query(f"Write code for: {self.goal}", system_prompt=sys_prompt)
        print("[Swarm - Coder] 💻 Code generated")
        return res.get("text", "")

    def _verifier_agent(self) -> str:
        sys_prompt = "You are VerifierAgent. Review all step outputs and provide a crisp final solution."
        summary_prompt = f"Goal: {self.goal}\nPlan: {self.results.get('plan')}\nData: {self.results}"
        res = route_llm_query(summary_prompt, system_prompt=sys_prompt)
        print("[Swarm - Verifier] ✅ Task verified")
        return res.get("text", "")


def run_agent_swarm(goal: str) -> Dict[str, Any]:
    swarm = AgentSwarm(goal)
    return swarm.run()
